"""Pipeline entry point (M1). Stages are stubs until M1 starts.

Usage (planned):
    python -m cbyc_pipeline.cli build --ct <dicom_dir|nifti> --labels <dir> --case-id <id> --out sample_cases/
"""
from __future__ import annotations

import argparse

STAGES = [
    "load",        # pydicom/SimpleITK: read series, keep origin/spacing/direction (LPS)
    "validate",    # orientation, spacing, slice gaps, metadata; record warnings in manifest
    "segment",     # reference labels (3D-IRCADb) first; TotalSegmentator / MONAI later
    "review",      # import corrected masks exported from 3D Slicer; set review_status
    "mesh",        # marching cubes in LPS mm, smooth, decimate to headset budget
    "measure",     # volumes, min distances (authoritative, ADR 0002)
    "package",     # GLBs via lps_mm_to_gltf_m + manifest.json + measurements.json
]


def main() -> None:
    parser = argparse.ArgumentParser(prog="cbyc-pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="Build a twin package")
    b.add_argument("--ct", required=True)
    b.add_argument("--labels")
    b.add_argument("--case-id", required=True)
    b.add_argument("--out", default="sample_cases")
    args = parser.parse_args()
    raise SystemExit(f"Not implemented yet (M1). Planned stages: {', '.join(STAGES)}. Args: {vars(args)}")


if __name__ == "__main__":
    main()
