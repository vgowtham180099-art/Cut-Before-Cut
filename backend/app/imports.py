"""Scan import jobs: uploaded CT + masks -> pipeline build -> new twin version.

One build runs at a time (they are CPU heavy). Job status is kept in memory and mirrored to
<cases>/_jobs/<id>.json so the page can show it. Raw uploads are deleted after the build because DICOM headers
can carry patient identifiers; only their SHA-256 is kept (job file and audit log). Research prototype: use
de-identified or public data only.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from cbyc_pipeline.cli import build
from cbyc_pipeline.importer import ImportError_, prepare_ct, prepare_labels

from . import audit

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cbyc-import")
_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _save(root: Path, job: dict) -> None:
    d = root / "_jobs"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{job['job_id']}.json").write_text(json.dumps(job, indent=2), encoding="utf-8")


def _update(root: Path, job_id: str, **changes) -> None:
    with _lock:
        job = _jobs[job_id]
        job.update(changes)
        job["updated_at"] = _now()
        _save(root, job)


def _log(root: Path, job_id: str, msg: str) -> None:
    with _lock:
        job = _jobs[job_id]
        job["log"].append(f"{_now()} {msg}")
        job["log"] = job["log"][-200:]
        job["updated_at"] = _now()
        _save(root, job)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def get(root: Path, job_id: str) -> dict | None:
    with _lock:
        if job_id in _jobs:
            return json.loads(json.dumps(_jobs[job_id]))
    p = root / "_jobs" / f"{job_id}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def recent(root: Path, limit: int = 20) -> list[dict]:
    d = root / "_jobs"
    files = sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit] if d.is_dir() else []
    out = []
    for f in files:
        j = json.loads(f.read_text(encoding="utf-8"))
        out.append({k: j.get(k) for k in ("job_id", "case_id", "status", "stage", "created_at", "result", "error")})
    return out


def submit(root: Path, case_id: str, ct_upload: Path, masks_upload: Path, work: Path, actor: str,
           dataset: str | None, review_status: str, reviewer: str | None) -> dict:
    job_id = work.name
    job = {
        "job_id": job_id, "case_id": case_id, "status": "queued", "stage": "queued",
        "created_at": _now(), "updated_at": _now(), "actor": actor,
        "uploads": {"ct": {"name": ct_upload.name, "sha256": sha256(ct_upload), "bytes": ct_upload.stat().st_size},
                    "masks": {"name": masks_upload.name, "sha256": sha256(masks_upload), "bytes": masks_upload.stat().st_size}},
        "review_status": review_status, "log": [], "warnings": [], "result": None, "error": None,
    }
    with _lock:
        _jobs[job_id] = job
        _save(root, job)
    _executor.submit(_run, root, job_id, case_id, ct_upload, masks_upload, work, actor, dataset, review_status, reviewer)
    return get(root, job_id)


def _run(root, job_id, case_id, ct_upload, masks_upload, work, actor, dataset, review_status, reviewer):
    log = lambda m: _log(root, job_id, m)
    final: dict = {}
    try:
        _update(root, job_id, status="running", stage="unpacking CT")
        ct_path = prepare_ct(ct_upload, work)
        log(f"CT source: {ct_path.name}")
        _update(root, job_id, stage="unpacking masks")
        labels = prepare_labels(masks_upload, work, ct_path, review_status, reviewer, log=log)
        _update(root, job_id, stage="validating and building twin")
        seg_model = {"reviewed": "uploaded masks (declared reviewed)", "in_review": "uploaded masks (review pending)",
                     "ai_unreviewed": "uploaded masks (AI, unreviewed)"}[review_status]
        pkg = build(ct_path, labels, case_id, root, dataset or "uploaded", seg_model, log=lambda m: log(m))
        manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
        result = {"case_id": case_id, "twin_version": manifest["twin_version"],
                  "structures": len(manifest["structures"])}
        audit.append(root, case_id, actor, "scan_imported", manifest["twin_version"], {
            "job_id": job_id, "ct_sha256": _jobs[job_id]["uploads"]["ct"]["sha256"],
            "masks_sha256": _jobs[job_id]["uploads"]["masks"]["sha256"], "review_status": review_status})
        final = dict(status="done", stage="done", result=result,
                     warnings=manifest["source"].get("validation_warnings", []))
    except (ImportError_, ValueError) as e:
        final = dict(status="failed", stage="failed", error=str(e))
    except Exception as e:  # unexpected: keep the trace in the job for debugging
        log(traceback.format_exc(limit=5))
        final = dict(status="failed", stage="failed", error=f"internal error: {e}")
    finally:
        # delete raw uploads before announcing the final state, so "done"/"failed" means nothing is left behind
        shutil.rmtree(work, ignore_errors=True)
        log("raw uploads deleted (only their SHA-256 is kept)")
        _update(root, job_id, **(final or dict(status="failed", stage="failed", error="interrupted")))


def new_work_dir(root: Path) -> Path:
    d = root / "_uploads" / uuid.uuid4().hex[:12]
    d.mkdir(parents=True, exist_ok=False)
    return d
