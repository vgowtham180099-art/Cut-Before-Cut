"""Synthetic liver phantom with analytically known geometry, for testing without patient data.

Everything is defined in DICOM LPS millimetres, so tests can compare pipeline output with exact values.
Patient right is -L, so the liver sits at negative L like a real right-sided liver.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import SimpleITK as sitk


@dataclass(frozen=True)
class PhantomGeometry:
    liver_center: tuple[float, float, float] = (-40.0, 0.0, 0.0)
    liver_semi_axes: tuple[float, float, float] = (70.0, 55.0, 60.0)
    tumor_center: tuple[float, float, float] = (-55.0, -10.0, 10.0)
    tumor_radius: float = 12.0
    # Vessels are straight cylinders parallel to the superior axis, clipped to the liver ellipsoid.
    portal_axis_lp: tuple[float, float] = (-30.0, -10.0)   # 25 mm from tumour centre along +L
    portal_radius: float = 5.0
    hepatic_axis_lp: tuple[float, float] = (-55.0, 25.0)   # 35 mm from tumour centre along +P
    hepatic_radius: float = 4.0

    @property
    def liver_volume_ml(self) -> float:
        a, b, c = self.liver_semi_axes
        return 4.0 / 3.0 * math.pi * a * b * c / 1000.0

    @property
    def tumor_volume_ml(self) -> float:
        return 4.0 / 3.0 * math.pi * self.tumor_radius ** 3 / 1000.0

    def axis_gap(self, axis_lp, radius) -> float:
        dl = axis_lp[0] - self.tumor_center[0]
        dp = axis_lp[1] - self.tumor_center[1]
        return math.hypot(dl, dp) - self.tumor_radius - radius

    @property
    def tumor_portal_gap_mm(self) -> float:
        return self.axis_gap(self.portal_axis_lp, self.portal_radius)

    @property
    def tumor_hepatic_gap_mm(self) -> float:
        return self.axis_gap(self.hepatic_axis_lp, self.hepatic_radius)

    @property
    def tumor_capsule_margin_mm(self) -> float:
        """Approximate (numerical) distance from tumour surface to the liver ellipsoid surface."""
        c = np.array(self.liver_center); r = np.array(self.liver_semi_axes); t = np.array(self.tumor_center)
        # sample the ellipsoid surface densely and take the closest point to the tumour centre
        u, v = np.meshgrid(np.linspace(0, 2 * np.pi, 720), np.linspace(0, np.pi, 360))
        pts = np.stack([np.cos(u) * np.sin(v), np.sin(u) * np.sin(v), np.cos(v)], -1).reshape(-1, 3) * r + c
        return float(np.min(np.linalg.norm(pts - t, axis=1)) - self.tumor_radius)


def make_phantom(
    out_dir: Path,
    geometry: PhantomGeometry = PhantomGeometry(),
    size=(200, 160, 80),
    spacing=(0.8, 0.8, 2.0),
    direction=(1, 0, 0, 0, 1, 0, 0, 0, 1),
    segments: bool = False,
) -> Path:
    """Write ct.nii.gz and labels/<structure>.nii.gz under out_dir. Returns out_dir.

    segments=True also writes liver_segment_1..8: a SYNTHETIC octant split of the liver around its centre
    (sign of L, P, S). It is not Couinaud anatomy; it only exercises the segment code paths with exact geometry.
    """
    out_dir = Path(out_dir)
    (out_dir / "labels").mkdir(parents=True, exist_ok=True)
    g = geometry

    ref = sitk.Image([int(s) for s in size], sitk.sitkInt16)
    ref.SetSpacing([float(s) for s in spacing])
    ref.SetDirection([float(d) for d in direction])
    # centre the grid on the liver
    d = np.array(direction, dtype=float).reshape(3, 3)
    extent = (np.array(size) - 1) * np.array(spacing)
    origin = np.array(g.liver_center) - d @ (extent / 2.0)
    ref.SetOrigin(origin.tolist())

    # physical LPS coordinates of every voxel, as (k, j, i, 3) to match the SimpleITK array layout
    i, j, k = np.meshgrid(*(np.arange(n) for n in size), indexing="ij")
    ijk = np.stack([i, j, k], -1).astype(np.float64) * np.array(spacing)
    lps = ijk @ d.T + origin
    lps = np.transpose(lps, (2, 1, 0, 3))
    L, P, S = lps[..., 0], lps[..., 1], lps[..., 2]

    lc, la = np.array(g.liver_center), np.array(g.liver_semi_axes)
    liver = ((L - lc[0]) / la[0]) ** 2 + ((P - lc[1]) / la[1]) ** 2 + ((S - lc[2]) / la[2]) ** 2 <= 1.0
    tc = g.tumor_center
    tumor = (L - tc[0]) ** 2 + (P - tc[1]) ** 2 + (S - tc[2]) ** 2 <= g.tumor_radius ** 2
    portal = ((L - g.portal_axis_lp[0]) ** 2 + (P - g.portal_axis_lp[1]) ** 2 <= g.portal_radius ** 2) & liver
    hepatic = ((L - g.hepatic_axis_lp[0]) ** 2 + (P - g.hepatic_axis_lp[1]) ** 2 <= g.hepatic_radius ** 2) & liver
    # soft-tissue "body" slightly larger than the liver, so the grid corners stay air (-1000 HU)
    body = ((L - lc[0]) / (la[0] + 8)) ** 2 + ((P - lc[1]) / (la[1] + 8)) ** 2 + ((S - lc[2]) / (la[2] + 8)) ** 2 <= 1.0

    rng = np.random.default_rng(42)
    ct = np.full(L.shape, -1000.0)
    ct[body] = 20.0
    ct[liver] = 60.0
    ct[tumor] = 30.0
    ct[portal | hepatic] = 180.0
    ct += rng.normal(0, 8, ct.shape)

    def write(arr: np.ndarray, path: Path, dtype):
        img = sitk.GetImageFromArray(arr.astype(dtype))
        img.CopyInformation(ref)
        sitk.WriteImage(img, str(path), useCompression=True)

    write(ct, out_dir / "ct.nii.gz", np.int16)
    for name, m in (("liver", liver), ("tumor_01", tumor), ("portal_vein", portal), ("hepatic_veins", hepatic)):
        write(m, out_dir / "labels" / f"{name}.nii.gz", np.uint8)
    if segments:
        octant = (1 * (L > lc[0]) + 2 * (P > lc[1]) + 4 * (S > lc[2])).astype(int)
        for n in range(8):
            write(liver & (octant == n), out_dir / "labels" / f"liver_segment_{n + 1}.nii.gz", np.uint8)

    (out_dir / "labels" / "review.json").write_text(json.dumps({
        "default": {"review_status": "reviewed", "reviewer": "synthetic ground truth (phantom)"}
    }, indent=2), encoding="utf-8")
    (out_dir / "phantom.json").write_text(json.dumps({
        "geometry": asdict(g),
        "expected": {
            "liver_volume_ml": g.liver_volume_ml,
            "tumor_volume_ml": g.tumor_volume_ml,
            "tumor_portal_gap_mm": g.tumor_portal_gap_mm,
            "tumor_hepatic_gap_mm": g.tumor_hepatic_gap_mm,
            "tumor_capsule_margin_mm": g.tumor_capsule_margin_mm,
        },
        "grid": {"size": list(size), "spacing": list(spacing), "direction": list(direction)},
    }, indent=2), encoding="utf-8")
    return out_dir
