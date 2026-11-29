"""Turn uploaded files into pipeline inputs (scan import flow).

Accepts:
- CT: a .zip of a DICOM series (any folder depth) or a single .nii / .nii.gz / .nrrd / .mha file
- Masks: a .zip containing either our convention (<structure_id>.nii.gz files or DICOM folders named by structure id)
  or a 3D-IRCADb-style MASKS_DICOM layout (folders such as liver, livertumor01, portalvein)

Uploaded archives are untrusted: extraction refuses absolute paths, '..' segments, symlinks, too many files and
too many bytes (zip bombs).
"""
from __future__ import annotations

import json
import shutil
import stat
import zipfile
from pathlib import Path

import SimpleITK as sitk

from . import ircadb
from .structures import is_supported
from .volume_io import VOLUME_SUFFIXES, load_mask, load_volume

MAX_FILES = 20_000
MAX_UNCOMPRESSED_BYTES = 4 * 1024**3
REVIEW_STATUSES = {"ai_unreviewed", "in_review", "reviewed"}


class ImportError_(ValueError):
    """A problem with the uploaded files that the user can fix."""


def is_volume_file(name: str) -> bool:
    return any(name.lower().endswith(s) for s in VOLUME_SUFFIXES)


def safe_extract(zip_path: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile:
        raise ImportError_(f"{zip_path.name} is not a valid zip file")
    with zf:
        members = zf.infolist()
        if len(members) > MAX_FILES:
            raise ImportError_(f"{zip_path.name} has {len(members)} entries (limit {MAX_FILES})")
        if sum(m.file_size for m in members) > MAX_UNCOMPRESSED_BYTES:
            raise ImportError_(f"{zip_path.name} would expand beyond {MAX_UNCOMPRESSED_BYTES // 1024**3} GB")
        for m in members:
            name = m.filename.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/") or (len(name) > 1 and name[1] == ":"):
                raise ImportError_(f"unsafe path in archive: {m.filename}")
            if stat.S_ISLNK(m.external_attr >> 16):
                raise ImportError_(f"symbolic link in archive: {m.filename}")
            target = (root / name).resolve()
            if root != target and root not in target.parents:
                raise ImportError_(f"unsafe path in archive: {m.filename}")
            if m.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(m) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
    return dest


def _files(d: Path) -> list[Path]:
    return [p for p in d.iterdir() if p.is_file() and not p.name.startswith(".")]


def find_dicom_series_dir(root: Path) -> Path:
    """Folder with the most files that SimpleITK recognises as a DICOM series."""
    candidates = sorted((d for d in [root, *root.rglob("*")] if d.is_dir() and _files(d)),
                        key=lambda d: len(_files(d)), reverse=True)
    reader = sitk.ImageSeriesReader()
    for d in candidates[:20]:
        if reader.GetGDCMSeriesIDs(str(d)):
            return d
    raise ImportError_("no DICOM series found in the CT upload")


def prepare_ct(upload: Path, work: Path) -> Path:
    if is_volume_file(upload.name):
        return upload
    if upload.suffix.lower() == ".zip":
        extracted = safe_extract(upload, work / "ct")
        vols = [p for p in extracted.rglob("*") if p.is_file() and is_volume_file(p.name)]
        if len(vols) == 1:
            return vols[0]
        return find_dicom_series_dir(extracted)
    raise ImportError_("CT must be a .zip of DICOM files or a .nii / .nii.gz / .nrrd / .mha file")


def _strip_suffix(name: str) -> str:
    for s in VOLUME_SUFFIXES:
        if name.lower().endswith(s):
            return name[: -len(s)]
    return name


def prepare_labels(upload: Path, work: Path, ct_path: Path, review_status: str, reviewer: str | None,
                   log=print) -> Path:
    if review_status not in REVIEW_STATUSES:
        raise ImportError_(f"review_status must be one of {sorted(REVIEW_STATUSES)}")
    if upload.suffix.lower() != ".zip":
        raise ImportError_("masks must be uploaded as a .zip")
    extracted = safe_extract(upload, work / "masks_raw")
    labels = work / "labels"
    labels.mkdir(parents=True, exist_ok=True)

    # One pass over every file and folder. A name maps to a structure id either directly (project naming:
    # liver.nii.gz, tumor_01/, portal_vein.nrrd) or through the 3D-IRCADb names (livertumor01, portalvein, ...).
    # A folder holds either one volume file or a DICOM mask series. Masks for the same structure are merged.
    ct, _ = load_volume(ct_path)
    written: dict[str, sitk.Image] = {}
    conventions = set()
    for p in sorted(x for x in extracted.rglob("*") if x != extracted):
        key = _strip_suffix(p.name)
        if p.is_file() and is_volume_file(p.name):
            if p.parent != extracted and (is_supported(_strip_suffix(p.parent.name)) or ircadb.map_name(p.parent.name)):
                continue  # handled as its folder
            source = p
        elif p.is_dir() and _files(p):
            vols = [f for f in _files(p) if is_volume_file(f.name)]
            source = vols[0] if len(vols) == 1 else p
        else:
            continue
        if is_supported(key):
            sid = key
            conventions.add("project")
        else:
            sid = ircadb.map_name(p.name if p.is_dir() else key)
            if sid is None:
                continue
            conventions.add("3D-IRCADb")
        mask = load_mask(source, ct)
        written[sid] = sitk.Or(mask, written[sid]) if sid in written else mask
    if not written:
        raise ImportError_("no recognisable structure masks in the upload (expected e.g. liver.nii.gz, "
                           "tumor_01.nii.gz, portal_vein/ or 3D-IRCADb folders such as liver, livertumor01)")
    for sid, mask in written.items():
        sitk.WriteImage(mask, str(labels / f"{sid}.nii.gz"), useCompression=True)
    log(f"masks: {len(written)} structure(s) from {' + '.join(sorted(conventions))} naming: {', '.join(sorted(written))}")

    if "liver" not in {_strip_suffix(p.name) for p in labels.iterdir()}:
        raise ImportError_("a liver mask is required")
    (labels / "review.json").write_text(json.dumps(
        {"default": {"review_status": review_status, "reviewer": reviewer}}, indent=2), encoding="utf-8")
    return labels
