"""Shared workspace: the bridge between the web portal and the XR app.

One small JSON document per case holds the state both clients should agree on: which twin version is open, the
cutting plane (in DICOM LPS mm, so it means the same thing in both), layer visibility and opacity, the active plan
and the selected structure. Clients PUT partial updates and poll GET ?since=<revision>; the revision increases on
every change, so a client can tell cheaply whether anything is new. Last writer wins per field. The workspace is
convenience state, not a clinical record: plans, measurements and audit entries live in their own stores.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

_lock = threading.Lock()
_ID = re.compile(r"^[a-z0-9_]{1,48}$")
_CLIENT = re.compile(r"^[A-Za-z0-9 _.-]{1,40}$")


class PlaneState(BaseModel):
    point_lps_mm: list[float] = Field(min_length=3, max_length=3)
    normal_lps: list[float] = Field(min_length=3, max_length=3)

    @field_validator("normal_lps")
    @classmethod
    def _nonzero(cls, v):
        if sum(x * x for x in v) < 1e-12:
            raise ValueError("normal must not be zero")
        return v


class CutState(BaseModel):
    enabled: bool | None = None
    plane: PlaneState | None = None


class LayerState(BaseModel):
    visible: bool | None = None
    opacity: float | None = Field(default=None, ge=0.0, le=1.0)


class ActivePlan(BaseModel):
    plan_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    revision: int = Field(ge=1)


class WorkspacePatch(BaseModel):
    client: str = Field(default="unknown")
    twin_version: int | None = Field(default=None, ge=1)
    cut: CutState | None = None
    layers: dict[str, LayerState] | None = None
    active_plan: ActivePlan | None = None
    clear_active_plan: bool = False
    selected_structure: str | None = None

    @field_validator("client")
    @classmethod
    def _client(cls, v):
        if not _CLIENT.match(v):
            raise ValueError("client name: 1-40 letters, digits, space, _ . -")
        return v

    @field_validator("layers")
    @classmethod
    def _layers(cls, v):
        if v is not None:
            if len(v) > 64 or any(not _ID.match(k) for k in v):
                raise ValueError("bad layer ids")
        return v

    @field_validator("selected_structure")
    @classmethod
    def _sel(cls, v):
        if v is not None and v != "" and not _ID.match(v):
            raise ValueError("bad structure id")
        return v


def _path(root: Path, case_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", case_id):
        raise ValueError("bad case id")
    return root / "_workspace" / f"{case_id}.json"


def _empty(case_id: str) -> dict:
    return {"case_id": case_id, "revision": 0, "twin_version": None, "cut": {"enabled": False, "plane": None},
            "layers": {}, "active_plan": None, "selected_structure": None, "updated_by": None, "updated_at": None}


def read(root: Path, case_id: str) -> dict:
    p = _path(root, case_id)
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return _empty(case_id)


def apply(root: Path, case_id: str, patch: WorkspacePatch) -> dict:
    p = _path(root, case_id)
    with _lock:
        state = read(root, case_id)
        changed = False
        if patch.twin_version is not None and patch.twin_version != state["twin_version"]:
            state["twin_version"] = patch.twin_version
            # a plane and layer settings belong to one twin version
            state["cut"] = {"enabled": False, "plane": None}
            state["layers"], state["active_plan"], state["selected_structure"] = {}, None, None
            changed = True
        if patch.cut is not None:
            if patch.cut.enabled is not None and patch.cut.enabled != state["cut"].get("enabled"):
                state["cut"]["enabled"] = patch.cut.enabled
                changed = True
            if patch.cut.plane is not None:
                new = patch.cut.plane.model_dump()
                if new != state["cut"].get("plane"):
                    state["cut"]["plane"] = new
                    changed = True
        for sid, ls in (patch.layers or {}).items():
            cur = state["layers"].setdefault(sid, {})
            for k, v in ls.model_dump(exclude_none=True).items():
                if cur.get(k) != v:
                    cur[k] = v
                    changed = True
        if patch.clear_active_plan and state["active_plan"] is not None:
            state["active_plan"] = None
            changed = True
        if patch.active_plan is not None and patch.active_plan.model_dump() != state["active_plan"]:
            state["active_plan"] = patch.active_plan.model_dump()
            changed = True
        if patch.selected_structure is not None:
            sel = patch.selected_structure or None
            if sel != state["selected_structure"]:
                state["selected_structure"] = sel
                changed = True
        if changed:
            state["revision"] += 1
            state["updated_by"] = patch.client
            state["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
            os.replace(tmp, p)
        return state


# ---------------------------------------------------------------- the case both clients currently have open

class ActiveCase(BaseModel):
    case_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    twin_version: int = Field(ge=1)
    client: str = Field(default="unknown")

    @field_validator("client")
    @classmethod
    def _client(cls, v):
        if not _CLIENT.match(v):
            raise ValueError("client name: 1-40 letters, digits, space, _ . -")
        return v


def read_active(root: Path) -> dict:
    p = root / "_workspace" / "_active.json"
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {"revision": 0, "case_id": None, "twin_version": None, "updated_by": None, "updated_at": None}


def set_active(root: Path, a: ActiveCase) -> dict:
    p = root / "_workspace" / "_active.json"
    with _lock:
        cur = read_active(root)
        if cur["case_id"] == a.case_id and cur["twin_version"] == a.twin_version:
            return cur
        new = {"revision": cur["revision"] + 1, "case_id": a.case_id, "twin_version": a.twin_version,
               "updated_by": a.client, "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(new, indent=2), encoding="utf-8")
        os.replace(tmp, p)
        return new
