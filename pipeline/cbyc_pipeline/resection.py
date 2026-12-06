"""Virtual resection engine (M4). Authoritative (ADR 0002): runs in the backend on the reviewed voxel masks.

A plan is 1 to 3 planes in DICOM LPS mm. Each plane's normal points to the side being removed; with several
planes the removed region is where ALL planes agree (a wedge). The engine reports geometry only: volumes, how
each tumour relates to the cut, and which vessels the cut crosses. It makes no recommendation.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import SimpleITK as sitk

from .coordinates import voxel_to_lps_mm

METHOD = "voxel_halfspace (partial-volume weighting of voxels on the cut planes)"
METHOD_VERSION = "4"  # 4: per-segment resected volumes; 3: margins of removed tumours clamped at 0 with a warning
MAX_PLANES = 3


@dataclass(frozen=True)
class Plane:
    point: np.ndarray   # LPS mm
    normal: np.ndarray  # unit, points to the resected side

    @staticmethod
    def from_dict(d: dict) -> "Plane":
        p = np.asarray(d["point_lps_mm"], dtype=np.float64)
        n = np.asarray(d["normal_lps"], dtype=np.float64)
        if p.shape != (3,) or n.shape != (3,) or not (np.all(np.isfinite(p)) and np.all(np.isfinite(n))):
            raise ValueError("plane needs finite 3-vectors point_lps_mm and normal_lps")
        length = float(np.linalg.norm(n))
        if length < 1e-9:
            raise ValueError("plane normal must not be zero")
        return Plane(p, n / length)


class MaskGeometry:
    """Voxel-centre LPS coordinates of one structure, computed once and reused for every plan."""

    def __init__(self, mask: sitk.Image):
        arr = sitk.GetArrayFromImage(mask) > 0                     # (k, j, i)
        ijk = np.argwhere(arr)[:, ::-1].astype(np.float64)          # (i, j, k)
        self.points = voxel_to_lps_mm(ijk, mask.GetOrigin(), mask.GetSpacing(), mask.GetDirection())
        self.voxel_ml = float(np.prod(mask.GetSpacing())) / 1000.0
        self.voxel_diag_mm = float(np.linalg.norm(mask.GetSpacing()))
        # voxel edge vectors in LPS (direction columns scaled by spacing), for partial-volume weighting
        d = np.asarray(mask.GetDirection(), dtype=np.float64).reshape(3, 3)
        self.edges = d * np.asarray(mask.GetSpacing(), dtype=np.float64)  # column i = edge along index i

    def extent_along(self, normal: np.ndarray) -> float:
        """Width of one voxel measured along a direction (mm)."""
        return float(np.sum(np.abs(normal @ self.edges)))

    def resected_fraction(self, planes: list["Plane"]) -> np.ndarray:
        """Per-voxel fraction on the resected side. Voxels the plane passes through count partially
        (linear approximation of the clipped box), which removes the half-voxel bias of centre counting."""
        frac = np.ones(len(self.points))
        for pl in planes:
            w = self.extent_along(pl.normal)
            frac *= np.clip(0.5 + ((self.points - pl.point) @ pl.normal) / w, 0.0, 1.0)
        return frac

    @property
    def volume_ml(self) -> float:
        return len(self.points) * self.voxel_ml


def signed_distances(points: np.ndarray, planes: list[Plane]) -> np.ndarray:
    """(N, P) signed distance of each point to each plane; positive = resected side."""
    return np.stack([(points - pl.point) @ pl.normal for pl in planes], axis=1)


def in_resected(points: np.ndarray, planes: list[Plane]) -> np.ndarray:
    return np.all(signed_distances(points, planes) > 0, axis=1)


def evaluate(geoms: dict[str, MaskGeometry], types: dict[str, str], plane_dicts: list[dict],
             target: str = "liver", labels: dict[str, str] | None = None) -> dict:
    if not 1 <= len(plane_dicts) <= MAX_PLANES:
        raise ValueError(f"a plan needs 1 to {MAX_PLANES} planes")
    if target not in geoms:
        raise ValueError(f"target structure '{target}' is not in this twin")
    planes = [Plane.from_dict(d) for d in plane_dicts]
    labels = labels or {}
    warnings: list[str] = []

    liver = geoms[target]
    resected_ml = float(liver.resected_fraction(planes).sum()) * liver.voxel_ml
    total_ml = liver.volume_ml
    remnant_ml = total_ml - resected_ml
    if resected_ml < liver.voxel_ml:
        warnings.append("The cut does not remove any liver (planes miss the liver or point away from it).")
    elif remnant_ml < liver.voxel_ml:
        warnings.append("The cut removes the whole liver.")

    tumours = []
    for sid, t in types.items():
        if t != "tumor" or sid not in geoms:
            continue
        g = geoms[sid]
        d = signed_distances(g.points, planes)
        inside = np.all(d > 0, axis=1)
        frac = float(inside.mean()) if len(inside) else 0.0
        # margin: smallest distance from the tumour to the cut surface, measured on the resected side
        margin = float(np.min(np.min(d, axis=1))) if len(d) else math.nan
        status = "removed" if frac == 1.0 else ("kept" if frac == 0.0 else "split by cut")
        if status == "split by cut":
            warnings.append(f"{labels.get(sid, sid)} is split by the cut ({frac:.0%} on the resected side).")
        margin_mm = None
        if status == "removed":
            # voxel centres lie half a voxel inside the tumour surface; a margin below that is not measurable
            margin_mm = round(max(0.0, margin - 0.5 * g.voxel_diag_mm), 2)
            if margin_mm == 0.0:
                warnings.append(f"{labels.get(sid, sid)} is removed but touches the cut (no measurable margin).")
        tumours.append({
            "structure": sid,
            "status": status,
            "fraction_resected": round(frac, 4),
            "margin_to_cut_mm": margin_mm,
        })

    segments = []
    for sid, t in sorted(types.items()):
        if t != "segment" or sid not in geoms:
            continue
        g = geoms[sid]
        frac = g.resected_fraction(planes)
        removed_ml = float(frac.sum()) * g.voxel_ml
        segments.append({
            "structure": sid,
            "volume_ml": round(g.volume_ml, 2),
            "resected_ml": round(removed_ml, 2),
            "fraction_resected": round(removed_ml / g.volume_ml, 4) if g.volume_ml else 0.0,
        })

    transected = []
    liver_bounds = (liver.points.min(axis=0) - liver.voxel_diag_mm, liver.points.max(axis=0) + liver.voxel_diag_mm)
    for sid, t in types.items():
        if t != "vessel" or sid not in geoms:
            continue
        g = geoms[sid]
        pts = g.points[np.all((g.points >= liver_bounds[0]) & (g.points <= liver_bounds[1]), axis=1)]
        if len(pts) == 0:
            continue
        d = signed_distances(pts, planes)
        inside = np.all(d > 0, axis=1)
        if inside.any() and not inside.all():
            # voxels lying on the cut surface: within half a voxel diagonal of one plane, inside the others
            near = np.zeros(len(pts), dtype=bool)
            for k in range(len(planes)):
                others = np.all(np.delete(d, k, axis=1) > 0, axis=1) if len(planes) > 1 else True
                near |= (np.abs(d[:, k]) <= 0.5 * g.voxel_diag_mm) & others
            if near.any():
                transected.append({"structure": sid, "cut_surface_voxels": int(near.sum())})

    return {
        "resected_volume_ml": round(resected_ml, 2),
        "remnant_volume_ml": round(remnant_ml, 2),
        "total_volume_ml": round(total_ml, 2),
        "remnant_fraction": round(remnant_ml / total_ml, 4) if total_ml else 0.0,
        "target_structure": target,
        "tumours": tumours,
        "transected_vessels": transected,
        "segments": segments,
        "method": METHOD,
        "method_version": METHOD_VERSION,
        "computed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "warnings": warnings,
    }


def load_package(pkg_dir) -> tuple[dict[str, MaskGeometry], dict[str, str], dict[str, str]]:
    """Read the reviewed masks of a twin package (checksums verified) for the resection engine."""
    import hashlib
    import json
    from pathlib import Path

    pkg_dir = Path(pkg_dir)
    manifest = json.loads((pkg_dir / "manifest.json").read_text(encoding="utf-8"))
    geoms, types, labels = {}, {}, {}
    for s in manifest["structures"]:
        rel = s.get("mask")
        if not rel:
            continue
        path = (pkg_dir / rel).resolve()
        if pkg_dir.resolve() not in path.parents:
            raise ValueError(f"mask path escapes package: {rel}")
        if s.get("mask_sha256") and hashlib.sha256(path.read_bytes()).hexdigest() != s["mask_sha256"]:
            raise ValueError(f"mask checksum mismatch for {s['id']}")
        geoms[s["id"]] = MaskGeometry(sitk.ReadImage(str(path)))
        types[s["id"]] = s["type"]
        labels[s["id"]] = s["label"]
    if not geoms:
        raise ValueError("twin package has no masks; rebuild it with pipeline >= 0.2 to enable resection")
    return geoms, types, labels
