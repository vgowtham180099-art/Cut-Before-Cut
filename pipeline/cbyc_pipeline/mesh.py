"""Mask to surface mesh in DICOM LPS millimetres."""
from __future__ import annotations

import numpy as np
import SimpleITK as sitk
import trimesh
from scipy import ndimage
from skimage import measure

from .coordinates import voxel_to_lps_mm

MESH_METHOD = "marching_cubes+taubin+quadric_decimation v1"


def mask_to_index_array(mask: sitk.Image) -> np.ndarray:
    """SimpleITK arrays are (k, j, i); return (i, j, k) so indices match voxel_to_lps_mm."""
    return np.transpose(sitk.GetArrayFromImage(mask) > 0, (2, 1, 0))


def largest_component(binary: np.ndarray) -> np.ndarray:
    labels, n = ndimage.label(binary)
    if n <= 1:
        return binary
    sizes = ndimage.sum(binary, labels, range(1, n + 1))
    return labels == (int(np.argmax(sizes)) + 1)


def mask_to_mesh(
    mask: sitk.Image,
    keep_largest_component: bool = False,
    smoothing_iterations: int = 5,
    target_faces: int | None = None,
) -> trimesh.Trimesh:
    binary = mask_to_index_array(mask)
    if keep_largest_component:
        binary = largest_component(binary)
    if not binary.any():
        raise ValueError("Empty mask")

    padded = np.pad(binary.astype(np.float32), 1)
    verts_idx, faces, _, _ = measure.marching_cubes(padded, level=0.5)
    verts_idx -= 1.0  # undo padding

    verts_lps = voxel_to_lps_mm(verts_idx, mask.GetOrigin(), mask.GetSpacing(), mask.GetDirection())
    mesh = trimesh.Trimesh(vertices=verts_lps, faces=faces, process=True)
    mesh.merge_vertices()
    mesh.remove_unreferenced_vertices()

    _ensure_outward(mesh)
    if smoothing_iterations > 0:
        # Taubin smoothing removes the voxel staircase without shrinking the volume much.
        trimesh.smoothing.filter_taubin(mesh, lamb=0.5, nu=-0.53, iterations=smoothing_iterations)
    if target_faces and len(mesh.faces) > target_faces:
        mesh = _decimate_keep_closed(mesh, target_faces)
    if not mesh.is_winding_consistent:
        mesh.fix_normals()
    _ensure_outward(mesh)
    return mesh


def _decimate_keep_closed(mesh: trimesh.Trimesh, target_faces: int) -> trimesh.Trimesh:
    """Quadric decimation that keeps a closed surface closed (needed for cutting and inside tests later).

    Tries progressively gentler settings, then a larger face budget; returns the undecimated mesh if all fail.
    """
    if not mesh.is_watertight:
        return mesh.simplify_quadric_decimation(face_count=target_faces)
    for faces in (target_faces, target_faces * 2):
        for aggression in (7, 3, 1):
            d = mesh.simplify_quadric_decimation(face_count=faces, aggression=aggression)
            if d.is_watertight:
                return d
    return mesh


def _ensure_outward(mesh: trimesh.Trimesh) -> None:
    """Index-to-LPS can include a reflection (negative direction determinant); keep normals pointing outward."""
    if mesh.is_volume and mesh.volume < 0:
        mesh.invert()
    elif not mesh.is_volume:
        # Not closed (e.g. touching the volume edge after padding is impossible, but be safe): use signed volume anyway.
        if trimesh.triangles.mass_properties(mesh.triangles, skip_inertia=True)["volume"] < 0:
            mesh.invert()
