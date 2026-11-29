"""Minimal FastAPI service (M3). Serves twin packages from sample_cases/ for the Unity client.

Run (planned):  uvicorn app.main:app --reload --port 8000   (from backend/)
Research prototype. Not for clinical use.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

CASES_DIR = Path(os.environ.get("CBYC_CASES_DIR", Path(__file__).resolve().parents[2] / "sample_cases"))

app = FastAPI(title="Cut Before You Cut API", version="0.1.0")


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


# M4: POST /cases/{case_id}/twins/{version}/plans  -> validate plan, compute resection volumes, return results
