"""Pipeline entry point. Research prototype, not for clinical use.

    python -m cbyc_pipeline.cli phantom --out ../sample_cases/_raw/phantom_01
    python -m cbyc_pipeline.cli build --ct <dicom_dir|file> --labels <dir> --case-id <id> [--out ../sample_cases]
    python -m cbyc_pipeline.cli ircadb --patient <3Dircadb1.N dir> --case-id ircadb_01

Label convention: <labels>/<structure_id>.nii.gz (or .nrrd/.mha, or a DICOM mask folder named <structure_id>),
plus optional review.json: {"default": {...}, "<structure_id>": {"review_status": ..., "reviewer": ...}}.
Corrected masks exported from 3D Slicer drop straight into this folder.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import ircadb
from .mesh import PRESMOOTH_MM, make_lod, mask_to_mesh
from .measure import build_measurements
from .package import hash_uid, write_package
from .phantom import make_phantom
from .structures import is_supported, spec_for
from .validate import validate_ct, validate_mask
from .volume_io import VOLUME_SUFFIXES, load_mask, load_volume

DEFAULT_OUT = Path(__file__).resolve().parents[2] / "sample_cases"


def _log(msg: str) -> None:
    print(f"[cbyc] {msg}", flush=True)


def discover_labels(labels_dir: Path, _log=_log) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for p in sorted(labels_dir.iterdir()):
        name = p.name
        for suf in VOLUME_SUFFIXES:
            if name.lower().endswith(suf):
                name = name[: -len(suf)]
                break
        else:
            if not p.is_dir():
                continue
        if is_supported(name):
            found[name] = p
        elif p.name != "review.json":
            _log(f"skipping unsupported label '{p.name}'")
    if not found:
        raise ValueError(f"No supported structure masks found in {labels_dir.name}")
    return found


def build(ct_path: Path, labels_dir: Path, case_id: str, out_root: Path, dataset: str | None,
          segmentation_model: str, log=None) -> Path:
    _log = log or globals()["_log"]  # progress callback (the backend import job passes its own)
    t0 = time.perf_counter()
    ct, info = load_volume(ct_path)
    report = validate_ct(ct, info)
    _log(f"CT {report.dimensions} @ {tuple(round(s, 3) for s in report.spacing_mm)} mm; {len(report.warnings)} warning(s)")
    for w in report.warnings:
        _log(f"  warning: {w}")

    review_path = labels_dir / "review.json"
    review = json.loads(review_path.read_text(encoding="utf-8")) if review_path.is_file() else {}
    default_review = review.get("default", {"review_status": "ai_unreviewed", "reviewer": None})

    masks, meshes, types, structures = {}, {}, {}, []
    warnings = list(report.warnings)
    for sid, path in discover_labels(labels_dir, _log).items():
        spec = spec_for(sid)
        mask = load_mask(path, ct)
        warnings += validate_mask(sid, mask)
        mesh = mask_to_mesh(mask, spec.keep_largest_component, spec.smoothing_iterations,
                            presmooth_mm=PRESMOOTH_MM.get(spec.type, 0.6))
        lod1 = make_lod(mesh, spec.target_faces)   # headset-sized copy; None when LOD0 already fits
        masks[sid], meshes[sid], types[sid] = mask, mesh, spec.type
        r = {**default_review, **review.get(sid, {})}
        structures.append({"id": sid, "spec": spec, "mesh": mesh, "mesh_lod1": lod1,
                           "review_status": r.get("review_status", "ai_unreviewed"), "reviewer": r.get("reviewer")})
        _log(f"{sid}: {len(mesh.faces)} faces (LOD1 {len(lod1.faces) if lod1 is not None else 'same'}), "
             f"watertight={mesh.is_watertight}")

    measurements = build_measurements(masks, meshes, types)
    source = {
        "modality": (info.get("modality") or "CT").upper() if (info.get("modality") or "CT").upper() in ("CT", "MR") else "CT",
        "dataset": dataset,
        "study_instance_uid_hash": hash_uid(info.get("study_instance_uid")),
        "series_instance_uid_hash": hash_uid(info.get("series_instance_uid")),
        "voxel_spacing_mm": list(report.spacing_mm),
        "dimensions": list(report.dimensions),
        "validation_warnings": warnings,
    }
    pkg = write_package(out_root, case_id, structures, measurements, source, segmentation_model, masks=masks)
    _log(f"wrote {pkg} in {time.perf_counter() - t0:.1f}s")
    for m in measurements:
        _log(f"  {m['id']}: {m['value']} {m['unit']}")
    return pkg


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="cbyc-pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)

    ph = sub.add_parser("phantom", help="Generate a synthetic liver phantom (CT + labels)")
    ph.add_argument("--out", type=Path, default=DEFAULT_OUT / "_raw" / "phantom_01")

    b = sub.add_parser("build", help="Build a twin package from a CT and a labels folder")
    b.add_argument("--ct", type=Path, required=True)
    b.add_argument("--labels", type=Path, required=True)
    b.add_argument("--case-id", required=True)
    b.add_argument("--out", type=Path, default=DEFAULT_OUT)
    b.add_argument("--dataset")
    b.add_argument("--segmentation-model", default="reference labels (no AI)")

    ir = sub.add_parser("ircadb", help="Convert one 3D-IRCADb-01 patient and build its twin")
    ir.add_argument("--patient", type=Path, required=True)
    ir.add_argument("--case-id", required=True)
    ir.add_argument("--out", type=Path, default=DEFAULT_OUT)

    a = parser.parse_args(argv)
    if a.cmd == "phantom":
        make_phantom(a.out)
        _log(f"phantom written to {a.out}")
    elif a.cmd == "build":
        build(a.ct, a.labels, a.case_id, a.out, a.dataset, a.segmentation_model)
    elif a.cmd == "ircadb":
        raw = a.out / "_raw" / a.case_id
        ct_dir, labels, notes = ircadb.convert(a.patient, raw)
        for n in notes:
            _log(n)
        build(ct_dir, labels, a.case_id, a.out, "3D-IRCADb-01", "reference labels (3D-IRCADb expert annotation)")


if __name__ == "__main__":
    main(sys.argv[1:])
