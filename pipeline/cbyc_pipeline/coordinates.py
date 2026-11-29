"""Coordinate conversions. The single source of truth is docs/adr/0001-coordinate-frames.md.

Authoritative space: DICOM patient LPS, millimetres.
"""
from __future__ import annotations

import numpy as np

MM_TO_M = 0.001


def lps_mm_to_unity_m(points: np.ndarray) -> np.ndarray:
    """(N,3) LPS mm -> Unity world metres: (L, S, P) * 0.001."""
    p = np.asarray(points, dtype=np.float64)
    return np.stack([p[..., 0], p[..., 2], p[..., 1]], axis=-1) * MM_TO_M


def unity_m_to_lps_mm(points: np.ndarray) -> np.ndarray:
    p = np.asarray(points, dtype=np.float64) / MM_TO_M
    return np.stack([p[..., 0], p[..., 2], p[..., 1]], axis=-1)


def lps_mm_to_gltf_m(points: np.ndarray) -> np.ndarray:
    """(N,3) LPS mm -> glTF metres: (-L, S, P) * 0.001.

    glTFast negates X on import, so these land in Unity as (L, S, P) * 0.001.
    This is a proper rotation (det = +1), so triangle winding is preserved.
    """
    p = np.asarray(points, dtype=np.float64)
    return np.stack([-p[..., 0], p[..., 2], p[..., 1]], axis=-1) * MM_TO_M


def voxel_to_lps_mm(ijk: np.ndarray, origin: np.ndarray, spacing: np.ndarray, direction: np.ndarray) -> np.ndarray:
    """Voxel index (i,j,k) -> LPS mm using the image geometry (SimpleITK convention).

    direction is the 3x3 direction-cosine matrix (row-major, as from sitk.Image.GetDirection()).
    """
    ijk = np.asarray(ijk, dtype=np.float64)
    d = np.asarray(direction, dtype=np.float64).reshape(3, 3)
    return (ijk * np.asarray(spacing, dtype=np.float64)) @ d.T + np.asarray(origin, dtype=np.float64)
