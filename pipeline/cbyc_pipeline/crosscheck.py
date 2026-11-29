"""Independent cross-check of the authoritative measurements (M3 exit criterion).

Uses different code paths from measure.py, so a bug in one is unlikely to be repeated in the other:
- volumes: SimpleITK LabelShapeStatistics physical size (vs numpy voxel count)
- distances: Maurer Euclidean distance maps on the voxel masks (vs mesh surface sampling + projection)

Voxel-based and mesh-based distances legitimately differ by up to about one voxel diagonal, so the tolerance is
scaled by the CT spacing.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import SimpleITK as sitk

from .volume_io import load_mask, load_volume


def independent_volume_ml(mask: sitk.Image) -> float:
    f = sitk.LabelShapeStatisticsImageFilter()
    f.Execute(sitk.Cast(mask > 0, sitk.sitkUInt8))
    return f.GetPhysicalSize(1) / 1000.0 if f.HasLabel(1) else 0.0


def independent_gap_mm(a: sitk.Image, b: sitk.Image) -> float:
    """Smallest gap between two structures' voxel surfaces, from a Euclidean distance map of B."""
    a8, b8 = sitk.Cast(a > 0, sitk.sitkUInt8), sitk.Cast(b > 0, sitk.sitkUInt8)
    dist_b = sitk.SignedMaurerDistanceMap(b8, insideIsPositive=False, squaredDistance=False, useImageSpacing=True)
    border_a = sitk.GetArrayFromImage(sitk.BinaryContour(a8, fullyConnected=True)) > 0
    d = sitk.GetArrayFromImage(dist_b)[border_a]
    return max(0.0, float(d.min())) if d.size else math.nan


def independent_capsule_margin_mm(tumor: sitk.Image, liver: sitk.Image) -> float:
    """Distance from the tumour's voxel surface to the outside of the liver (inner distance map of the liver)."""
    l8 = sitk.Cast(liver > 0, sitk.sitkUInt8)
    inside = sitk.SignedMaurerDistanceMap(l8, insideIsPositive=True, squaredDistance=False, useImageSpacing=True)
    border = sitk.GetArrayFromImage(sitk.BinaryContour(sitk.Cast(tumor > 0, sitk.sitkUInt8), fullyConnected=True)) > 0
    d = sitk.GetArrayFromImage(inside)[border]
    return max(0.0, float(d.min())) if d.size else math.nan


def crosscheck(package: Path, ct_path: Path, labels_dir: Path) -> dict:
    meas = json.loads((package / "measurements.json").read_text(encoding="utf-8"))["measurements"]
    ct, _ = load_volume(ct_path)
    spacing = np.array(ct.GetSpacing())
    voxel_diag = float(np.linalg.norm(spacing))
    cache: dict[str, sitk.Image] = {}

    def mask(sid: str) -> sitk.Image:
        if sid not in cache:
            path = next(p for p in labels_dir.iterdir() if p.name.split(".")[0] == sid)
            cache[sid] = load_mask(path, ct)
        return cache[sid]

    rows = []
    for m in meas:
        if m["kind"] == "volume":
            ref = independent_volume_ml(mask(m["structures"][0]))
            tol = max(0.001, 1e-6 * abs(ref))
        elif m["kind"] == "min_distance":
            ref = independent_gap_mm(mask(m["structures"][0]), mask(m["structures"][1]))
            tol = voxel_diag
        elif m["kind"] == "surface_margin":
            ref = independent_capsule_margin_mm(mask(m["structures"][0]), mask(m["structures"][1]))
            tol = voxel_diag
        else:
            continue
        diff = m["value"] - ref
        rows.append({"id": m["id"], "unit": m["unit"], "backend": m["value"], "independent": round(ref, 3),
                     "difference": round(diff, 3), "tolerance": round(tol, 3), "pass": abs(diff) <= tol})
    return {"case": package.name, "voxel_spacing_mm": spacing.round(3).tolist(), "rows": rows,
            "passed": sum(r["pass"] for r in rows), "total": len(rows)}


def to_markdown(results: list[dict]) -> str:
    out = ["# M3 measurement cross-check", "",
           "Backend values (mesh-based distances, voxel-count volumes) against an independent implementation",
           "(SimpleITK shape statistics and Maurer distance maps on the voxel masks). Distance tolerance is one",
           "voxel diagonal, because voxel and mesh surfaces legitimately differ by up to that much.", ""]
    for r in results:
        out += [f"## {r['case']}  ({r['passed']}/{r['total']} within tolerance, spacing {r['voxel_spacing_mm']} mm)", "",
                "| Measurement | Backend | Independent | Difference | Tolerance | OK |", "|---|---|---|---|---|---|"]
        for row in r["rows"]:
            out.append(f"| {row['id']} | {row['backend']} {row['unit']} | {row['independent']} | {row['difference']} | "
                       f"±{row['tolerance']} | {'yes' if row['pass'] else '**NO**'} |")
        out.append("")
    return "\n".join(out)
