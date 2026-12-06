"""Cut Before You Cut API. Serves twin packages and runs authoritative calculations (ADR 0002).

Run:  ..\\tools\\start_backend.ps1   (uvicorn app.main:app --host 127.0.0.1 --port 8000, from backend/)
Research prototype. Not for clinical use.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import hashlib

import jsonschema
from fastapi import FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from cbyc_pipeline import qc as qc_engine
from cbyc_pipeline import resection
from cbyc_pipeline.package import CONTRACTS

from . import audit, imports, report, review, workspace

CASES_DIR = Path(os.environ.get("CBYC_CASES_DIR", Path(__file__).resolve().parents[2] / "sample_cases"))
_PLAN_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_plan_lock = threading.Lock()

app = FastAPI(title="Cut Before You Cut API", version="0.2.0")


def _package_dir(case_id: str, version: int) -> Path:
    d = (CASES_DIR / f"twin_{case_id}_v{version}").resolve()
    if CASES_DIR.resolve() not in d.parents or not d.is_dir():
        raise HTTPException(404, "twin not found")
    return d


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "research_only": True}


@app.get("/cases")
def list_cases() -> list[dict]:
    out = []
    for m in sorted(CASES_DIR.glob("twin_*_v*/manifest.json")):
        doc = json.loads(m.read_text(encoding="utf-8"))
        out.append({"case_id": doc["case_id"], "twin_version": doc["twin_version"]})
    return out


@app.get("/cases/{case_id}/twins/{version}/manifest")
def manifest(case_id: str, version: int) -> dict:
    return json.loads((_package_dir(case_id, version) / "manifest.json").read_text(encoding="utf-8"))


@app.get("/cases/{case_id}/twins/{version}/files/{path:path}")
def package_file(case_id: str, version: int, path: str):
    base = _package_dir(case_id, version)
    f = (base / path).resolve()
    if base not in f.parents or not f.is_file():
        raise HTTPException(404, "file not found")
    return FileResponse(f)


# ---------------------------------------------------------------- resection (M4)

class PlaneIn(BaseModel):
    point_lps_mm: list[float] = Field(min_length=3, max_length=3)
    normal_lps: list[float] = Field(min_length=3, max_length=3)


class EvaluateIn(BaseModel):
    planes: list[PlaneIn] = Field(min_length=1, max_length=resection.MAX_PLANES)
    target_structure: str = "liver"


class PlanIn(EvaluateIn):
    plan_id: str | None = None
    name: str = Field(min_length=1, max_length=120)
    author: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("plan_id")
    @classmethod
    def _plan_id(cls, v):
        if v is not None and not _PLAN_ID.match(v):
            raise ValueError("plan_id may only contain letters, digits, '_' and '-'")
        return v


@lru_cache(maxsize=4)
def _geometry(pkg_dir: str):
    return resection.load_package(pkg_dir)


def _evaluate(case_id: str, version: int, body: EvaluateIn) -> tuple[dict, float]:
    pkg = _package_dir(case_id, version)
    try:
        geoms, types, labels = _geometry(str(pkg))
    except ValueError as e:
        raise HTTPException(409, str(e))
    t0 = time.perf_counter()
    try:
        result = resection.evaluate(geoms, types, [p.model_dump() for p in body.planes], body.target_structure, labels)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return result, (time.perf_counter() - t0) * 1000.0


@app.post("/cases/{case_id}/twins/{version}/evaluate")
def evaluate_plan(case_id: str, version: int, body: EvaluateIn) -> dict:
    """Compute a hypothetical resection without saving it."""
    result, ms = _evaluate(case_id, version, body)
    return {"results": result, "compute_ms": round(ms, 1)}


def _plans_dir(case_id: str, version: int) -> Path:
    return _package_dir(case_id, version) / "plans"


def _revisions(plan_dir: Path) -> list[Path]:
    return sorted(plan_dir.glob("r*.json"))


@app.post("/cases/{case_id}/twins/{version}/plans", status_code=201)
def save_plan(case_id: str, version: int, body: PlanIn,
              x_cbyc_user: str | None = Header(default=None)) -> dict:
    """Save a plan as a new immutable revision (earlier revisions are never changed)."""
    result, ms = _evaluate(case_id, version, body)
    actor = x_cbyc_user or body.author or "unknown"
    plan_id = body.plan_id or uuid.uuid4().hex[:12]
    plan_dir = _plans_dir(case_id, version) / plan_id
    with _plan_lock:
        plan_dir.mkdir(parents=True, exist_ok=True)
        revision = len(_revisions(plan_dir)) + 1
        doc = {
            "schema_version": "0.1",
            "plan_id": plan_id,
            "case_id": case_id,
            "twin_version": version,
            "revision": revision,
            "name": body.name,
            "author": actor,
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "target_structure": body.target_structure,
            "planes": [p.model_dump() for p in body.planes],
            "notes": body.notes or "",
            "results": result,
        }
        schema = json.loads((CONTRACTS / "resection-plan.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(doc, schema)
        path = plan_dir / f"r{revision:03d}.json"
        with open(path, "x", encoding="utf-8") as f:  # never overwrite
            json.dump(doc, f, indent=2)
    audit.append(CASES_DIR, case_id, actor, "plan_saved", version, {
        "plan_id": plan_id, "revision": revision, "name": body.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "resected_volume_ml": result["resected_volume_ml"], "remnant_fraction": result["remnant_fraction"]})
    return {**doc, "compute_ms": round(ms, 1)}


@app.get("/cases/{case_id}/twins/{version}/plans")
def list_plans(case_id: str, version: int) -> list[dict]:
    out = []
    root = _plans_dir(case_id, version)
    for plan_dir in sorted(p for p in root.glob("*") if p.is_dir()) if root.is_dir() else []:
        revs = _revisions(plan_dir)
        if not revs:
            continue
        doc = json.loads(revs[-1].read_text(encoding="utf-8"))
        r = doc.get("results") or {}
        out.append({"plan_id": doc["plan_id"], "name": doc["name"], "revision": doc["revision"],
                    "created_at": doc.get("created_at"), "resected_volume_ml": r.get("resected_volume_ml"),
                    "remnant_volume_ml": r.get("remnant_volume_ml"), "remnant_fraction": r.get("remnant_fraction")})
    return out


@app.get("/cases/{case_id}/twins/{version}/plans/{plan_id}")
def get_plan(case_id: str, version: int, plan_id: str) -> list[dict]:
    if not _PLAN_ID.match(plan_id):
        raise HTTPException(404, "plan not found")
    plan_dir = _plans_dir(case_id, version) / plan_id
    revs = _revisions(plan_dir) if plan_dir.is_dir() else []
    if not revs:
        raise HTTPException(404, "plan not found")
    return [json.loads(p.read_text(encoding="utf-8")) for p in revs]


# ---------------------------------------------------------------- versions, comparison, audit, reports (M5)

def _case_ok(case_id: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", case_id):
        raise HTTPException(404, "case not found")


@app.get("/cases/{case_id}/twins")
def list_twin_versions(case_id: str) -> list[dict]:
    """All versions of one case's twin (each immutable), oldest first."""
    _case_ok(case_id)
    out = []
    for m in CASES_DIR.glob(f"twin_{case_id}_v*/manifest.json"):
        doc = json.loads(m.read_text(encoding="utf-8"))
        if doc["case_id"] != case_id:
            continue
        out.append({"twin_version": doc["twin_version"], "parent_twin_version": doc.get("parent_twin_version"),
                    "created_at": doc["created_at"], "pipeline_version": doc["pipeline"]["version"],
                    "structures": len(doc["structures"]),
                    "has_masks": all("mask" in s for s in doc["structures"]),
                    "plans": len([p for p in (m.parent / "plans").glob("*") if p.is_dir()]) if (m.parent / "plans").is_dir() else 0})
    if not out:
        raise HTTPException(404, "case not found")
    return sorted(out, key=lambda d: d["twin_version"])


def _latest_plans(case_id: str, version: int, plan_ids: list[str] | None) -> list[dict]:
    root = _plans_dir(case_id, version)
    dirs = sorted(p for p in root.glob("*") if p.is_dir()) if root.is_dir() else []
    if plan_ids:
        bad = [p for p in plan_ids if not _PLAN_ID.match(p)]
        if bad:
            raise HTTPException(422, f"bad plan id(s): {bad}")
        wanted = set(plan_ids)
        dirs = [d for d in dirs if d.name in wanted]
        missing = wanted - {d.name for d in dirs}
        if missing:
            raise HTTPException(404, f"plan(s) not found: {sorted(missing)}")
    out = []
    for d in dirs:
        revs = _revisions(d)
        if revs:
            out.append(json.loads(revs[-1].read_text(encoding="utf-8")))
    return sorted(out, key=lambda p: p.get("created_at") or "")


def _labels(case_id: str, version: int) -> dict[str, str]:
    man = json.loads((_package_dir(case_id, version) / "manifest.json").read_text(encoding="utf-8"))
    return {s["id"]: s["label"] for s in man["structures"]}


@app.get("/cases/{case_id}/twins/{version}/compare")
def compare_plans(case_id: str, version: int, plan_ids: str | None = Query(default=None)) -> dict:
    """Latest revision of each plan side by side. plan_ids: comma-separated; default all plans."""
    ids = [p for p in plan_ids.split(",") if p] if plan_ids else None
    return report.compare_rows(_latest_plans(case_id, version, ids), _labels(case_id, version))


@app.get("/cases/{case_id}/audit")
def get_audit(case_id: str) -> dict:
    _case_ok(case_id)
    entries = audit.read(CASES_DIR, case_id)
    ok, msg = audit.verify(entries)
    return {"intact": ok, "check": msg, "entries": entries}


def _report(case_id: str, version: int) -> dict:
    pkg = _package_dir(case_id, version)
    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    measurements = json.loads((pkg / "measurements.json").read_text(encoding="utf-8"))
    entries = audit.read(CASES_DIR, case_id)
    ok, msg = audit.verify(entries)
    plans = _latest_plans(case_id, version, None)
    qc = _qc(case_id, version)
    return report.build(manifest, measurements, plans, entries, msg if ok else "FAILED: " + msg,
                        qc=qc, case_review=review.build_review(manifest, measurements, qc, plans))


def _store_report(case_id: str, version: int, suffix: str, data: bytes, actor: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = CASES_DIR / "reports" / f"{case_id}_v{version}_{stamp}.{suffix}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    audit.append(CASES_DIR, case_id, actor, "report_generated", version, {"format": suffix, "file": out.name, "sha256": digest})
    return out.name


@app.get("/cases/{case_id}/twins/{version}/report.json")
def report_json(case_id: str, version: int, x_cbyc_user: str | None = Header(default=None)) -> Response:
    data = json.dumps(_report(case_id, version), indent=2).encode("utf-8")
    name = _store_report(case_id, version, "json", data, x_cbyc_user or "unknown")
    return Response(data, media_type="application/json", headers={"Content-Disposition": f'inline; filename="{name}"'})


@app.get("/cases/{case_id}/twins/{version}/report.pdf")
def report_pdf(case_id: str, version: int, x_cbyc_user: str | None = Header(default=None)) -> Response:
    data = report.to_pdf(_report(case_id, version))
    name = _store_report(case_id, version, "pdf", data, x_cbyc_user or "unknown")
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}"'})


# ---------------------------------------------------------------- scan import and case list

MAX_UPLOAD_BYTES = 2 * 1024**3
STATIC = Path(__file__).resolve().parent / "static"
class NoCacheStatic(StaticFiles):
    """Static files are revalidated on every load (ETag still avoids re-downloading unchanged files), so portal
    updates show up without a hard refresh."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


app.mount("/static", NoCacheStatic(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


def _cached_qc_status(case_id: str, version: int) -> str | None:
    """QC overall status if it was computed before (never triggers the computation)."""
    f = CASES_DIR / "_cache" / f"qc_{case_id}_v{version}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")).get("overall_status") if f.is_file() else None
    except (OSError, ValueError):
        return None


@app.get("/cases/summary")
def cases_summary() -> list[dict]:
    """One row per case: its latest twin version, for case pickers."""
    latest: dict[str, dict] = {}
    for m in CASES_DIR.glob("twin_*_v*/manifest.json"):
        doc = json.loads(m.read_text(encoding="utf-8"))
        cur = latest.get(doc["case_id"])
        if cur is None or doc["twin_version"] > cur["twin_version"]:
            plans_dir = m.parent / "plans"
            latest[doc["case_id"]] = {
                "case_id": doc["case_id"], "twin_version": doc["twin_version"], "created_at": doc["created_at"],
                "dataset": doc["source"].get("dataset"), "structures": len(doc["structures"]),
                "tumours": sum(1 for s in doc["structures"] if s["type"] == "tumor"),
                "review_status": sorted({s["review_status"] for s in doc["structures"]}),
                "has_masks": all("mask" in s for s in doc["structures"]),
                "plans": len([p for p in plans_dir.glob("*") if p.is_dir()]) if plans_dir.is_dir() else 0,
                "warnings": len(doc["source"].get("validation_warnings", [])),
                "qc_status": _cached_qc_status(doc["case_id"], doc["twin_version"]),
                "segments": sum(1 for s in doc["structures"] if s["type"] == "segment"),
            }
    return sorted(latest.values(), key=lambda d: d["case_id"])


async def _save_upload(f: UploadFile, dest: Path) -> Path:
    name = Path(f.filename or "upload").name
    out = dest / name
    size = 0
    with open(out, "wb") as w:
        while chunk := await f.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                raise HTTPException(413, f"{name} is larger than {MAX_UPLOAD_BYTES // 1024**3} GB")
            w.write(chunk)
    if size == 0:
        raise HTTPException(422, f"{name} is empty")
    return out


@app.post("/imports", status_code=202)
async def start_import(
    ct: UploadFile = File(..., description="CT: .zip of a DICOM series, or .nii/.nii.gz/.nrrd/.mha"),
    masks: UploadFile = File(..., description="Masks: .zip (project naming or 3D-IRCADb MASKS_DICOM layout)"),
    case_id: str = Form(...),
    dataset: str | None = Form(default=None),
    review_status: str = Form(default="in_review"),
    reviewer: str | None = Form(default=None),
    x_cbyc_user: str | None = Header(default=None),
) -> dict:
    """Upload a scan and its masks; builds a new twin version in the background."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", case_id):
        raise HTTPException(422, "case_id: 1-48 letters, digits, '_' or '-' (no patient names)")
    if review_status not in ("ai_unreviewed", "in_review", "reviewed"):
        raise HTTPException(422, "review_status must be ai_unreviewed, in_review or reviewed")
    work = imports.new_work_dir(CASES_DIR)
    try:
        ct_path = await _save_upload(ct, work)
        masks_path = await _save_upload(masks, work)
    except HTTPException:
        import shutil
        shutil.rmtree(work, ignore_errors=True)
        raise
    return imports.submit(CASES_DIR, case_id, ct_path, masks_path, work, x_cbyc_user or reviewer or "unknown",
                          dataset, review_status, reviewer)


@app.get("/imports")
def list_imports() -> list[dict]:
    return imports.recent(CASES_DIR)


@app.get("/imports/{job_id}")
def import_status(job_id: str) -> dict:
    if not re.fullmatch(r"[a-f0-9]{12}", job_id):
        raise HTTPException(404, "job not found")
    job = imports.get(CASES_DIR, job_id)
    if job is None:
        raise HTTPException(404, "job not found")
    return job


# ---------------------------------------------------------------- quality report and case review

_qc_lock = threading.Lock()
_qc_cache: dict[str, dict] = {}


def _qc(case_id: str, version: int) -> dict:
    """Quality report for a twin (computed once per immutable package, cached in memory and on disk)."""
    pkg = _package_dir(case_id, version)
    key = str(pkg)
    cache_file = CASES_DIR / "_cache" / f"qc_{case_id}_v{version}.json"
    with _qc_lock:
        if key in _qc_cache:
            return _qc_cache[key]
        stamp = (pkg / "manifest.json").stat().st_mtime_ns
        if cache_file.is_file():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if cached.get("_manifest_mtime_ns") == stamp and cached.get("qc_version") == qc_engine.QC_VERSION:
                    _qc_cache[key] = cached
                    return cached
            except (OSError, ValueError):
                pass
        result = qc_engine.assess_package(pkg)
        result["_manifest_mtime_ns"] = stamp
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
        _qc_cache[key] = result
        return result


@app.get("/cases/{case_id}/twins/{version}/qc")
def get_qc(case_id: str, version: int) -> dict:
    """Technical quality report: label consistency, components, meshes, geometry, completeness."""
    _package_dir(case_id, version)
    return {k: v for k, v in _qc(case_id, version).items() if not k.startswith("_")}


@app.get("/cases/{case_id}/twins/{version}/review")
def get_review(case_id: str, version: int) -> dict:
    """Deterministic case review (observations, items to verify, limitations). No external service."""
    pkg = _package_dir(case_id, version)
    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    measurements = json.loads((pkg / "measurements.json").read_text(encoding="utf-8"))
    return review.build_review(manifest, measurements, _qc(case_id, version), _latest_plans(case_id, version, None))


# ---------------------------------------------------------------- workspace bridge (portal <-> XR)

@app.get("/cases/{case_id}/workspace")
def get_workspace(case_id: str, since: int | None = Query(default=None, ge=0)) -> dict:
    """Shared state for one case. With ?since=<revision>, returns {changed: false} when nothing is newer."""
    _case_ok(case_id)
    state = workspace.read(CASES_DIR, case_id)
    if since is not None and since >= state["revision"]:
        return {"case_id": case_id, "revision": state["revision"], "changed": False}
    return {**state, "changed": True}


@app.put("/cases/{case_id}/workspace")
def put_workspace(case_id: str, patch: workspace.WorkspacePatch) -> dict:
    """Merge a partial update (any of: twin_version, cut, layers, active_plan, selected_structure)."""
    _case_ok(case_id)
    if not list(CASES_DIR.glob(f"twin_{case_id}_v*/manifest.json")):
        raise HTTPException(404, "case not found")
    return {**workspace.apply(CASES_DIR, case_id, patch), "changed": True}


@app.get("/active-case")
def get_active_case(since: int | None = Query(default=None, ge=0)) -> dict:
    """The case/twin version currently open in the shared workspace (set by the portal's "Open in XR" or by XR)."""
    a = workspace.read_active(CASES_DIR)
    if since is not None and since >= a["revision"]:
        return {"revision": a["revision"], "changed": False}
    return {**a, "changed": True}


@app.put("/active-case")
def put_active_case(body: workspace.ActiveCase) -> dict:
    if not (CASES_DIR / f"twin_{body.case_id}_v{body.twin_version}" / "manifest.json").is_file():
        raise HTTPException(404, "twin not found")
    return {**workspace.set_active(CASES_DIR, body), "changed": True}
