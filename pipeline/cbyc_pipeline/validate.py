"""Image validation (concept doc step 3): integrity, orientation, spacing and metadata checks.

Errors stop the pipeline. Warnings are recorded in the manifest so every viewer can show them.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import SimpleITK as sitk


class ValidationError(Exception):
    pass


@dataclass
class ValidationReport:
    warnings: list[str] = field(default_factory=list)
    spacing_mm: tuple[float, float, float] = (0, 0, 0)
    dimensions: tuple[int, int, int] = (0, 0, 0)


def validate_ct(img: sitk.Image, info: dict | None = None) -> ValidationReport:
    info = info or {}
    rep = ValidationReport()

    if img.GetDimension() != 3:
        raise ValidationError(f"Expected a 3D volume, got {img.GetDimension()}D.")
    rep.dimensions = tuple(int(v) for v in img.GetSize())
    rep.spacing_mm = tuple(float(v) for v in img.GetSpacing())

    if min(rep.dimensions) < 16:
        raise ValidationError(f"Volume too small for reconstruction: {rep.dimensions}.")
    if any(s <= 0 for s in rep.spacing_mm):
        raise ValidationError(f"Non-positive voxel spacing {rep.spacing_mm}.")
    if max(rep.spacing_mm[:2]) > 2.0:
        rep.warnings.append(f"Coarse in-plane spacing {rep.spacing_mm[:2]} mm; small vessels may be lost.")
    if rep.spacing_mm[2] > 5.0:
        rep.warnings.append(f"Thick slices ({rep.spacing_mm[2]:.1f} mm); geometry along the slice axis is less accurate.")

    d = np.array(img.GetDirection()).reshape(3, 3)
    if not np.allclose(d @ d.T, np.eye(3), atol=1e-3):
        raise ValidationError("Direction cosines are not orthonormal; orientation cannot be trusted.")
    if not np.allclose(np.abs(d), np.eye(3), atol=1e-3):
        rep.warnings.append("Oblique acquisition (direction matrix not axis-aligned); handled, but check orientation visually.")
    if np.linalg.det(d) < 0:
        rep.warnings.append("Left-handed voxel index frame (negative direction determinant); handled by the mesher.")

    modality = info.get("modality")
    if modality and modality.upper() != "CT":
        rep.warnings.append(f"Modality is {modality}, not CT; the liver MVP is validated for CT only.")

    arr = sitk.GetArrayViewFromImage(img)
    lo, hi = float(arr.min()), float(arr.max())
    if lo > -500 or hi < 100:
        rep.warnings.append(f"Intensity range [{lo:.0f}, {hi:.0f}] does not look like CT Hounsfield units.")

    positions = [p for p in info.get("slice_positions", []) if p is not None]
    if len(positions) > 2:
        normal = d[:, 2]
        z = np.sort(np.array(positions) @ normal)
        gaps = np.diff(z)
        if np.any(gaps < 1e-3):
            raise ValidationError("Duplicate slice positions in DICOM series.")
        if gaps.max() - gaps.min() > 0.05 * gaps.mean() + 1e-3:
            rep.warnings.append(f"Irregular slice spacing ({gaps.min():.2f} to {gaps.max():.2f} mm); possible missing slices.")
    if info.get("n_series_in_dir", 1) > 1:
        rep.warnings.append(f"{info['n_series_in_dir']} series found in folder; used the one with most slices.")
    return rep


def validate_mask(name: str, mask: sitk.Image) -> list[str]:
    n = int(np.count_nonzero(sitk.GetArrayViewFromImage(mask)))
    if n == 0:
        raise ValidationError(f"Mask '{name}' is empty.")
    warnings = []
    if n < 50:
        warnings.append(f"Mask '{name}' has only {n} voxels; geometry is unreliable.")
    return warnings
