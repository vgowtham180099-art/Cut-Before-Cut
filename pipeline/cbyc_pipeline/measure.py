"""Authoritative geometric measurements (ADR 0002). Deterministic, versioned methods, LPS millimetres."""
from __future__ import annotations

import numpy as np
import SimpleITK as sitk
import trimesh
from scipy.spatial import cKDTree

VOLUME_METHOD = "voxel_count"
VOLUME_METHOD_VERSION = "1"
DISTANCE_METHOD = "surface_min_distance(dense samples + KD-tree candidates -> exact closest point on surface)"
DISTANCE_METHOD_VERSION = "1"


def voxel_volume_ml(mask: sitk.Image) -> float:
    n = int(np.count_nonzero(sitk.GetArrayViewFromImage(mask)))
    return n * float(np.prod(mask.GetSpacing())) / 1000.0


def _dense_points(m: trimesh.Trimesh, samples: int, seed: int) -> np.ndarray:
    return np.vstack([m.vertices, trimesh.sample.sample_surface_even(m, samples, seed=seed)[0]])


def min_surface_distance(a: trimesh.Trimesh, b: trimesh.Trimesh, samples: int = 30_000, seed: int = 0,
                         refine: int = 256):
    """Minimum distance (mm) between two surfaces and the closest point pair (a_point, b_point).

    1. Dense deterministic point sets on both surfaces; KD-tree nearest neighbours give candidate pairs.
    2. The `refine` best candidates from each side are projected exactly onto the other surface.
    Does not detect overlap; callers decide that from the voxel masks (masks_cross).
    """
    pa_all, pb_all = _dense_points(a, samples, seed), _dense_points(b, samples, seed)
    best = (np.inf, None, None)
    for src_pts, dst_pts, dst, swap in ((pa_all, pb_all, b, False), (pb_all, pa_all, a, True)):
        d0, _ = cKDTree(dst_pts).query(src_pts, workers=-1)
        cand = src_pts[np.argsort(d0)[:refine]]
        closest, dist, _ = trimesh.proximity.closest_point(dst, cand)
        i = int(np.argmin(dist))
        if dist[i] < best[0]:
            p_src, p_dst = cand[i], closest[i]
            best = (float(dist[i]), p_dst if swap else p_src, p_src if swap else p_dst)
    d, pa, pb = best
    return d, pa.tolist(), pb.tolist()


def masks_cross(a: sitk.Image, b: sitk.Image) -> bool:
    """True if two structures overlap without one containing the other (voxel test on the shared CT grid).

    A tumour fully inside the liver is nested, not crossing: its margin to the capsule is a real distance.
    """
    va = sitk.GetArrayViewFromImage(a) > 0
    vb = sitk.GetArrayViewFromImage(b) > 0
    overlap = np.logical_and(va, vb).any()
    if not overlap:
        return False
    a_outside_b = np.logical_and(va, ~vb).any()
    b_outside_a = np.logical_and(vb, ~va).any()
    return bool(a_outside_b and b_outside_a)


def reaches_outside(inner: sitk.Image, outer: sitk.Image) -> bool:
    """True if `inner` (e.g. a tumour) abuts voxels outside `outer` (e.g. the liver), i.e. touches its surface."""
    from scipy import ndimage
    vi = sitk.GetArrayViewFromImage(inner) > 0
    vo = sitk.GetArrayViewFromImage(outer) > 0
    return bool(np.logical_and(ndimage.binary_dilation(vi), ~vo).any())


def masks_touch(a: sitk.Image, b: sitk.Image) -> bool:
    """True if two structures share or abut voxels (6-connected), e.g. a tumour invading a vessel."""
    va = sitk.GetArrayViewFromImage(a) > 0
    vb = sitk.GetArrayViewFromImage(b) > 0
    from scipy import ndimage
    return bool(np.logical_and(ndimage.binary_dilation(va), vb).any())


def build_measurements(masks: dict[str, sitk.Image], meshes: dict[str, trimesh.Trimesh], types: dict[str, str]) -> list[dict]:
    out: list[dict] = []
    for sid, mask in masks.items():
        out.append({
            "id": f"volume_{sid}",
            "kind": "volume",
            "structures": [sid],
            "value": round(voxel_volume_ml(mask), 3),
            "unit": "mL",
            "method": VOLUME_METHOD,
            "method_version": VOLUME_METHOD_VERSION,
        })

    tumors = [s for s, t in types.items() if t == "tumor"]
    vessels = [s for s, t in types.items() if t == "vessel"]
    organs = [s for s, t in types.items() if t == "organ" and s == "liver"]
    for t in tumors:
        for v in vessels:
            d, pa, pb = min_surface_distance(meshes[t], meshes[v])
            warn = None
            if masks_touch(masks[t], masks[v]):
                d, warn = 0.0, "Tumour and vessel masks touch or overlap (possible contact or invasion)."
            out.append(_distance(f"min_distance_{t}_{v}", "min_distance", [t, v], d, pa, pb, warn))
        for o in organs:
            # Tumour inside the liver: distance from tumour surface to liver capsule (resection margin context).
            d, pa, pb = min_surface_distance(meshes[t], meshes[o])
            warn = None
            if masks_cross(masks[t], masks[o]):
                d, warn = 0.0, "Tumour extends beyond the liver surface."
            elif reaches_outside(masks[t], masks[o]):
                d, warn = 0.0, "Tumour reaches the liver capsule (subcapsular, no measurable margin)."
            out.append(_distance(f"surface_margin_{t}_{o}", "surface_margin", [t, o], d, pa, pb, warn))
    return out


def _distance(mid: str, kind: str, structures: list[str], d: float, pa, pb, warning: str | None = None) -> dict:
    m = {
        "id": mid,
        "kind": kind,
        "structures": structures,
        "value": round(d, 2),
        "unit": "mm",
        "method": DISTANCE_METHOD,
        "method_version": DISTANCE_METHOD_VERSION,
        "closest_points_lps_mm": [[round(x, 3) for x in pa], [round(x, 3) for x in pb]],
    }
    if warning:
        m["warnings"] = [warning]
    return m
