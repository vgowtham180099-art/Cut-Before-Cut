"""Loading CT volumes and label masks. SimpleITK reports every format in DICOM LPS physical space (mm)."""
from __future__ import annotations

from pathlib import Path

import SimpleITK as sitk

VOLUME_SUFFIXES = (".nii", ".nii.gz", ".nrrd", ".mha", ".mhd")


def _is_volume_file(p: Path) -> bool:
    return p.is_file() and any(p.name.lower().endswith(s) for s in VOLUME_SUFFIXES)


def load_volume(path: str | Path) -> tuple[sitk.Image, dict]:
    """Load a CT from a DICOM series directory or a single volume file.

    Returns (image, info). For DICOM, the series with the most slices is used and its UIDs are kept
    (hashed later) for provenance.
    """
    path = Path(path)
    info: dict = {"path": str(path)}
    if _is_volume_file(path):
        img = sitk.ReadImage(str(path))
        info["format"] = "file"
        return img, info
    if not path.is_dir():
        raise FileNotFoundError(f"No volume file or DICOM directory at {path}")

    reader = sitk.ImageSeriesReader()
    series_ids = reader.GetGDCMSeriesIDs(str(path)) or []
    if not series_ids:
        raise ValueError(f"No DICOM series found in {path}")
    best = max(series_ids, key=lambda s: len(reader.GetGDCMSeriesFileNames(str(path), s)))
    files = reader.GetGDCMSeriesFileNames(str(path), best)
    reader.SetFileNames(files)
    reader.MetaDataDictionaryArrayUpdateOn()
    reader.LoadPrivateTagsOff()
    img = reader.Execute()

    def tag(key: str) -> str | None:
        return reader.GetMetaData(0, key).strip() if reader.HasMetaDataKey(0, key) else None

    info.update(
        format="dicom",
        series_instance_uid=best,
        study_instance_uid=tag("0020|000d"),
        modality=tag("0008|0060"),
        n_files=len(files),
        n_series_in_dir=len(series_ids),
        slice_positions=[_slice_z(reader, i) for i in range(len(files))],
    )
    return img, info


def _slice_z(reader: sitk.ImageSeriesReader, i: int) -> list[float] | None:
    key = "0020|0032"  # Image Position (Patient)
    if not reader.HasMetaDataKey(i, key):
        return None
    try:
        return [float(v) for v in reader.GetMetaData(i, key).split("\\")]
    except ValueError:
        return None


def load_mask(path: str | Path, reference: sitk.Image) -> sitk.Image:
    """Load a binary mask (file or DICOM dir) and put it on the reference CT grid (nearest neighbour)."""
    img, _ = load_volume(path)
    mask = sitk.Cast(img > 0, sitk.sitkUInt8)
    return to_reference_grid(mask, reference)


def to_reference_grid(mask: sitk.Image, reference: sitk.Image, tol: float = 1e-3) -> sitk.Image:
    same = (
        mask.GetSize() == reference.GetSize()
        and all(abs(a - b) < tol for a, b in zip(mask.GetSpacing(), reference.GetSpacing()))
        and all(abs(a - b) < tol for a, b in zip(mask.GetOrigin(), reference.GetOrigin()))
        and all(abs(a - b) < tol for a, b in zip(mask.GetDirection(), reference.GetDirection()))
    )
    if same:
        mask.CopyInformation(reference)
        return mask
    return sitk.Resample(mask, reference, sitk.Transform(), sitk.sitkNearestNeighbor, 0, sitk.sitkUInt8)
