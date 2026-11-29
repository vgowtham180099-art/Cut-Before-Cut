"""Adapter for the public 3D-IRCADb-01 dataset (IRCAD). Check the dataset's terms of use before use.

Expected layout after extracting one patient (e.g. 3Dircadb1.1):
    3Dircadb1.1/PATIENT_DICOM/            (DICOM slices, possibly inside PATIENT_DICOM.zip)
    3Dircadb1.1/MASKS_DICOM/<structure>/  (one DICOM mask series per structure, 0/255)

The adapter converts it to the pipeline's input convention:
    <out>/ct  -> the PATIENT_DICOM directory (read in place)
    <out>/labels/<structure_id>.nii.gz + review.json
"""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import SimpleITK as sitk

from .volume_io import load_mask, load_volume

# 3D-IRCADb mask folder name -> pipeline structure id (anything unmapped is skipped and reported)
NAME_MAP = {
    "liver": "liver",
    "portalvein": "portal_vein",
    "portalvein1": "portal_vein",
    "venoussystem": "hepatic_veins",
    "venacava": "vena_cava",
    "artery": "hepatic_artery",
    "gallbladder": "gallbladder",
}
_TUMOR = re.compile(r"^livertumou?rs?0*(\d+)$")
_TUMOR_ANY = re.compile(r"^livertumou?rs?$")


def map_name(folder: str) -> str | None:
    key = re.sub(r"[^a-z0-9]", "", folder.lower())
    if key in NAME_MAP:
        return NAME_MAP[key]
    if m := _TUMOR.match(key):
        return f"tumor_{int(m.group(1)):02d}"
    if _TUMOR_ANY.match(key):
        return "tumor_01"
    return None


def _extract_if_zipped(patient_dir: Path, name: str) -> Path:
    d = patient_dir / name
    z = patient_dir / f"{name}.zip"
    if not d.is_dir() and z.is_file():
        with zipfile.ZipFile(z) as zf:
            zf.extractall(patient_dir)
    if not d.is_dir():
        raise FileNotFoundError(f"{d} not found (nor {z})")
    return d


def convert(patient_dir: Path, out_dir: Path) -> tuple[Path, Path, list[str]]:
    """Returns (ct_path, labels_dir, notes)."""
    patient_dir, out_dir = Path(patient_dir), Path(out_dir)
    ct_dir = _extract_if_zipped(patient_dir, "PATIENT_DICOM")
    masks_dir = _extract_if_zipped(patient_dir, "MASKS_DICOM")
    ct, _ = load_volume(ct_dir)

    labels = out_dir / "labels"
    labels.mkdir(parents=True, exist_ok=True)
    notes, written = [], {}
    for folder in sorted(p for p in masks_dir.iterdir() if p.is_dir()):
        sid = map_name(folder.name)
        if sid is None:
            notes.append(f"skipped unsupported structure '{folder.name}'")
            continue
        mask = load_mask(folder, ct)
        if sid in written:  # e.g. two portal vein folders: union them
            mask = sitk.Or(mask, written[sid])
        written[sid] = mask
    for sid, mask in written.items():
        sitk.WriteImage(mask, str(labels / f"{sid}.nii.gz"), useCompression=True)

    (labels / "review.json").write_text(json.dumps({
        "default": {"review_status": "reviewed", "reviewer": "3D-IRCADb-01 expert reference annotation"}
    }, indent=2), encoding="utf-8")
    return ct_dir, labels, notes
