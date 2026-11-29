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

import jsonschema
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from cbyc_pipeline import resection
from cbyc_pipeline.package import CONTRACTS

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
def save_plan(case_id: str, version: int, body: PlanIn) -> dict:
    """Save a plan as a new immutable revision (earlier revisions are never changed)."""
    result, ms = _evaluate(case_id, version, body)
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
            "author": body.author or "unknown",
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "target_structure": body.target_structure,
            "planes": [p.model_dump() for p in body.planes],
            "notes": body.notes or "",
            "results": result,
        }
        schema = json.loads((CONTRACTS / "resection-plan.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(doc, schema)
        with open(plan_dir / f"r{revision:03d}.json", "x", encoding="utf-8") as f:  # never overwrite
            json.dump(doc, f, indent=2)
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
