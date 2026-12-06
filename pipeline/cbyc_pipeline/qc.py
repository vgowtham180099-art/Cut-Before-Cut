"""Technical quality report for a twin package (inspired by the LiverPlanner submission's technical risk engine).

Checks what software can verify: label consistency between masks, connected components, mesh integrity,
geometry metadata and completeness. It does NOT judge anatomical correctness or clinical suitability, and the
review points are a provisional engineering indicator, not a probability of error. Deterministic and read-only.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import SimpleITK as sitk
import trimesh
from scipy import ndimage

QC_VERSION = "1"
WEIGHTS = {"segmentation": 30, "mesh": 25, "geometry": 15, "completeness": 20, "segments": 10}
STRUCT26 = np.ones((3, 3, 3), dtype=bool)
HEADSET_TRIANGLE_BUDGET = 150_000          # per structure, Quest-class standalone headset
HEADSET_TOTAL_BUDGET = 500_000

NOT_ASSESSED = [
    "Anatomical correctness of any mask (needs expert review)",
    "Whether the scan is suitable for planning",
    "Clinical or surgical risk",
]


def _load_mask(pkg: Path, s: dict) -> np.ndarray | None:
    if "mask" not in s:
        return None
    img = sitk.ReadImage(str(pkg / s["mask"]))
    return sitk.GetArrayFromImage(img) > 0, img.GetSpacing()


def _components(arr: np.ndarray) -> tuple[int, float]:
    """(count, fraction of voxels in the largest component), 26-connectivity, on the structure's bounding box."""
    if not arr.any():
        return 0, 0.0
    sl = ndimage.find_objects(arr.astype(np.uint8))[0]
    sub = arr[sl]
    labels, n = ndimage.label(sub, structure=STRUCT26)
    if n <= 1:
        return n, 1.0
    sizes = np.bincount(labels.ravel())[1:]
    return n, float(sizes.max() / sizes.sum())


def _distance_to(target: np.ndarray, region: np.ndarray, spacing_xyz, pad: int = 40) -> float | None:
    """Smallest distance (mm) from `region` voxels to `target` voxels, computed on a padded crop. None if too far."""
    if not region.any() or not target.any():
        return None
    sl = ndimage.find_objects(region.astype(np.uint8))[0]
    sp = np.array(spacing_xyz[::-1])  # array order is (k, j, i)
    crop = tuple(slice(max(0, s.start - pad), min(n, s.stop + pad)) for s, n in zip(sl, region.shape))
    t = target[crop]
    if not t.any():
        return None
    d = ndimage.distance_transform_edt(~t, sampling=sp)
    return float(d[region[crop]].min())


def _cat(name: str, findings: list[str], evidence: list[str], points: int, missing: bool = False) -> dict:
    w = WEIGHTS[name]
    points = max(0, min(w, points))
    status = "INSUFFICIENT_DATA" if missing else "PASS" if points == 0 else "REVIEW" if points <= 0.4 * w else "FAIL"
    return {"name": name, "weight": w, "review_points": points, "status": status, "findings": findings, "evidence": evidence}


def assess_package(pkg_dir: str | Path) -> dict:
    pkg = Path(pkg_dir)
    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    structures = manifest["structures"]
    by_id = {s["id"]: s for s in structures}
    masks, spacing = {}, None
    for s in structures:
        loaded = _load_mask(pkg, s)
        if loaded:
            masks[s["id"]], spacing = loaded[0], loaded[1]

    # ---------------------------------------------------------------- per-structure facts
    facts: dict[str, dict] = {}
    for sid, arr in masks.items():
        n, largest = _components(arr)
        facts[sid] = {"voxels": int(arr.sum()), "components": n, "largest_component_fraction": round(largest, 4)}

    liver = masks.get("liver")
    consistency: list[dict] = []
    seg_findings, seg_evidence, seg_pts = [], [], 0
    if liver is None:
        seg_findings.append("No liver mask: label consistency cannot be checked.")
        cat_seg = _cat("segmentation", seg_findings, seg_evidence, 0, missing=True)
    else:
        lf = facts["liver"]
        seg_evidence.append(f"Liver: {lf['voxels']} voxels in {lf['components']} component(s).")
        if lf["components"] > 1:
            seg_pts += 5
            seg_findings.append(f"Liver mask has {lf['components']} disconnected components "
                                f"(largest holds {lf['largest_component_fraction']:.1%}); check for stray labels.")
        for sid, s in by_id.items():
            if sid == "liver" or sid not in masks or s["type"] not in ("tumor", "vessel"):
                continue
            arr = masks[sid]
            inside = float((arr & liver).sum() / max(1, arr.sum()))
            outside = int((arr & ~liver).sum())
            row = {"structure": sid, "type": s["type"], "voxels": facts[sid]["voxels"],
                   "fraction_inside_liver": round(inside, 4), "voxels_outside_liver": outside,
                   "components": facts[sid]["components"]}
            if s["type"] == "tumor" and inside < 0.5:
                d = _distance_to(liver, arr & ~liver, spacing)
                row["distance_to_liver_mm"] = None if d is None else round(d, 2)
                seg_pts += 12
                seg_findings.append(f"{s['label']}: only {inside:.1%} of its voxels lie inside the liver mask"
                                    + ("" if d is None else f" (nearest {d:.1f} mm away)")
                                    + "; needs independent anatomical review.")
            elif s["type"] == "tumor" and inside < 0.95:
                seg_pts += 3
                seg_findings.append(f"{s['label']}: {inside:.1%} inside the liver mask; the rest extends beyond it.")
            elif s["type"] == "vessel":
                # vessels legitimately leave the liver (portal trunk, vena cava): record, do not penalise
                seg_evidence.append(f"{s['label']}: {inside:.1%} of voxels inside the liver mask "
                                    f"(vessels may extend beyond the liver).")
            if s["type"] == "tumor" and facts[sid]["components"] > 1:
                seg_pts += 2
                seg_findings.append(f"{s['label']} has {facts[sid]['components']} disconnected components.")
            consistency.append(row)
        tum = [sid for sid, s in by_id.items() if s["type"] == "tumor" and sid in masks]
        for i, a in enumerate(tum):
            for b in tum[i + 1:]:
                ov = int((masks[a] & masks[b]).sum())
                if ov:
                    seg_pts += 4
                    seg_findings.append(f"{by_id[a]['label']} and {by_id[b]['label']} overlap by {ov} voxels.")
        if not seg_findings:
            seg_findings.append("No label-consistency problems detected by the automated checks.")
        cat_seg = _cat("segmentation", seg_findings, seg_evidence, seg_pts)

    # ---------------------------------------------------------------- Couinaud segments
    seg_ids = sorted(sid for sid, s in by_id.items() if s["type"] == "segment" and sid in masks)
    sf, se, sp_ = [], [], 0
    segment_report = None
    if not seg_ids:
        cat_segments = _cat("segments", ["No Couinaud segment masks in this twin."], [], 0, missing=True)
    else:
        seg_union = np.zeros_like(next(iter(masks.values())), dtype=bool)
        overlap_vox = 0
        for sid in seg_ids:
            overlap_vox += int((seg_union & masks[sid]).sum())
            seg_union |= masks[sid]
        v = float(np.prod(spacing)) / 1000.0
        covered = float((seg_union & liver).sum() / max(1, liver.sum())) if liver is not None else None
        outside = int((seg_union & ~liver).sum()) if liver is not None else None
        se.append(f"{len(seg_ids)} segment mask(s); union {seg_union.sum() * v:.1f} mL.")
        if len(seg_ids) < 8:
            sp_ += 2
            sf.append(f"Only {len(seg_ids)} of 8 segments present.")
        if overlap_vox:
            sp_ += 3
            sf.append(f"Segment masks overlap by {overlap_vox} voxels ({overlap_vox * v:.2f} mL).")
        if covered is not None and covered < 0.9:
            sp_ += 3
            sf.append(f"Segments cover {covered:.1%} of the liver mask.")
        if outside:
            sp_ += 2
            sf.append(f"{outside} segment voxels lie outside the liver mask.")
        if not sf:
            sf.append("Segments tile the liver mask without overlap.")
        segment_report = {"present": len(seg_ids), "overlap_voxels": overlap_vox,
                          "liver_coverage": None if covered is None else round(covered, 4), "voxels_outside_liver": outside}
        cat_segments = _cat("segments", sf, se, sp_)

    # ---------------------------------------------------------------- meshes
    mesh_findings, mesh_evidence, mesh_pts = [], [], 0
    mesh_rows, total_tris = [], 0
    for s in structures:
        path = pkg / s["mesh"]
        if not path.is_file():
            mesh_pts += 8
            mesh_findings.append(f"{s['label']}: mesh file missing.")
            continue
        m = trimesh.load(path, force="mesh")
        comps = len(m.split(only_watertight=False)) if len(m.faces) < 400_000 else None
        tris = int(len(m.faces))
        total_tris += tris
        row = {"structure": s["id"], "triangles": tris, "watertight": bool(m.is_watertight),
               "winding_consistent": bool(m.is_winding_consistent), "components": comps,
               "degenerate_faces": int((m.area_faces < 1e-14).sum())}
        mesh_rows.append(row)
        if not m.is_watertight:
            mesh_pts += 5
            mesh_findings.append(f"{s['label']}: mesh is not watertight (cut and volume previews may be unreliable).")
        if not m.is_winding_consistent:
            mesh_pts += 4
            mesh_findings.append(f"{s['label']}: inconsistent triangle winding.")
        if row["degenerate_faces"]:
            mesh_pts += 2
            mesh_findings.append(f"{s['label']}: {row['degenerate_faces']} degenerate triangles.")
        if comps and comps > 1 and s["type"] != "vessel":
            mesh_pts += 2
            mesh_findings.append(f"{s['label']}: mesh splits into {comps} pieces.")
        if tris > HEADSET_TRIANGLE_BUDGET:
            mesh_pts += 2
            mesh_findings.append(f"{s['label']}: {tris:,} triangles exceed the {HEADSET_TRIANGLE_BUDGET:,} headset budget.")
    mesh_evidence.append(f"{len(mesh_rows)} meshes, {total_tris:,} triangles in total.")
    if total_tris > HEADSET_TOTAL_BUDGET:
        mesh_pts += 3
        mesh_findings.append(f"Total {total_tris:,} triangles exceed the {HEADSET_TOTAL_BUDGET:,} standalone-headset budget "
                             f"(fine on desktop and PC VR).")
    if not mesh_findings:
        mesh_findings.append("All meshes are closed, consistently wound and within budget.")
    cat_mesh = _cat("mesh", mesh_findings, mesh_evidence, mesh_pts, missing=not mesh_rows)

    # ---------------------------------------------------------------- geometry metadata
    g_findings, g_evidence, g_pts = [], [], 0
    src = manifest["source"]
    sp3 = src.get("voxel_spacing_mm")
    if not sp3:
        cat_geom = _cat("geometry", ["Voxel spacing is not recorded."], [], 0, missing=True)
    else:
        g_evidence.append(f"Voxel spacing {sp3[0]:.3g} x {sp3[1]:.3g} x {sp3[2]:.3g} mm; dimensions {src.get('dimensions')}.")
        if max(sp3) / min(sp3) > 3:
            g_pts += 3
            g_findings.append(f"Strongly anisotropic voxels ({max(sp3) / min(sp3):.1f}:1); smooth surfaces along the thick axis "
                              f"are interpolated.")
        if sp3[2] > 3:
            g_pts += 3
            g_findings.append(f"Thick slices ({sp3[2]:.1f} mm); small vessels and tumours may be under-resolved.")
        w = src.get("validation_warnings") or []
        if w:
            g_pts += min(6, 2 * len(w))
            g_findings += [f"Import validation: {x}" for x in w]
        if manifest["coordinate_frame"]["authoritative"] != "DICOM_LPS":
            g_pts += 15
            g_findings.append("Authoritative frame is not DICOM LPS.")
        if not g_findings:
            g_findings.append("Geometry metadata is consistent; no validation warnings.")
        cat_geom = _cat("geometry", g_findings, g_evidence, g_pts)

    # ---------------------------------------------------------------- completeness and review
    c_findings, c_evidence, c_pts = [], [], 0
    types = {s["type"] for s in structures}
    if "liver" not in by_id:
        c_pts += 12
        c_findings.append("No liver structure.")
    if "tumor" not in types:
        c_pts += 3
        c_findings.append("No tumour structure (planning rehearsal has nothing to protect or remove).")
    if "vessel" not in types:
        c_pts += 4
        c_findings.append("No vessel structure: tumour-vessel distances and transected-vessel checks are unavailable.")
    if not all("mask" in s for s in structures):
        c_pts += 10
        c_findings.append("Twin has no voxel masks: volumes and resection need a version built with pipeline >= 0.2.")
    statuses = {}
    for s in structures:
        statuses.setdefault(s["review_status"], []).append(s["label"])
    c_evidence.append("Review status: " + "; ".join(f"{k}: {len(v)}" for k, v in sorted(statuses.items())) + ".")
    for k, pts in (("ai_unreviewed", 6), ("in_review", 3), ("rejected", 10)):
        if k in statuses:
            c_pts += pts
            c_findings.append(f"{len(statuses[k])} structure(s) are '{k}': {', '.join(statuses[k][:6])}.")
    if not c_findings:
        c_findings.append("Required structures are present and every structure is marked reviewed.")
    cat_comp = _cat("completeness", c_findings, c_evidence, c_pts)

    cats = [cat_seg, cat_mesh, cat_geom, cat_comp] + ([cat_segments] if seg_ids else [])
    rank = {"PASS": 0, "INSUFFICIENT_DATA": 1, "REVIEW": 2, "FAIL": 3}
    overall = max((c["status"] for c in cats), key=rank.get)
    return {
        "qc_version": QC_VERSION,
        "case_id": manifest["case_id"], "twin_version": manifest["twin_version"],
        "overall_status": overall,
        "review_points": sum(c["review_points"] for c in cats),
        "max_points": sum(c["weight"] for c in cats),
        "categories": cats,
        "structures": facts,
        "label_consistency": consistency,
        "segments": segment_report,
        "meshes": mesh_rows,
        "not_assessed": NOT_ASSESSED,
        "notice": "Provisional engineering indicator for review prioritisation. Not a clinical risk score, "
                  "not a probability of error, and not validated.",
    }
