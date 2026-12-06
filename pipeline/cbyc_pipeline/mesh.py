"""Mask to surface mesh in DICOM LPS millimetres.

v2 (precision upgrade):
- the binary mask is Gaussian-smoothed in physical units before marching cubes, which removes the voxel staircase at
  the source instead of relying only on mesh smoothing (thin vessels use a smaller kernel so they survive)
- marching cubes runs on the structure's bounding box only (much faster on 512 x 512 volumes)
- meshes carry smooth per-vertex normals (exported to GLB, so viewers shade them smoothly instead of faceted)
- full-detail LOD0 is kept for desktop and PC VR; a decimated LOD1 is produced for standalone headsets
All measurements and volumes come from the masks (ADR 0002); the mesh is for display and surface distances.
"""
from __future__ import annotations

import numpy as np
import SimpleITK as sitk
import trimesh
from scipy import ndimage
from skimage import measure

from .coordinates import voxel_to_lps_mm

MESH_METHOD = "gaussian-presmooth+marching_cubes+taubin+quadric_lod v2"

# Gaussian kernel (sigma, mm) applied to the mask before surface extraction
PRESMOOTH_MM = {"organ": 0.8, "segment": 0.8, "tumor": 0.6, "vessel": 0.3, "other": 0.6}
LOD0_FACE_CAP = 200_000     # detail ceiling for desktop / PC VR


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
    presmooth_mm: float = 0.6,
) -> trimesh.Trimesh:
    """Full-detail surface (LOD0). `target_faces`, if given, caps the face count (otherwise LOD0_FACE_CAP applies)."""
    binary = mask_to_index_array(mask)
    if keep_largest_component:
        binary = largest_component(binary)
    if not binary.any():
        raise ValueError("Empty mask")

    spacing = np.array(mask.GetSpacing(), dtype=np.float64)
    sigma_vox = presmooth_mm / spacing if presmooth_mm > 0 else np.zeros(3)
    pad = int(np.ceil(3 * sigma_vox.max())) + 2
    sl = ndimage.find_objects(binary.astype(np.uint8))[0]
    lo = np.array([max(0, s.start - pad) for s in sl])
    hi = np.array([min(n, s.stop + pad) for s, n in zip(sl, binary.shape)])
    crop = binary[tuple(slice(a, b) for a, b in zip(lo, hi))].astype(np.float32)
    if presmooth_mm > 0:
        crop = ndimage.gaussian_filter(crop, sigma=sigma_vox, mode="constant")
    crop = np.pad(crop, 1)

    verts_idx, faces, _, _ = measure.marching_cubes(crop, level=0.5)
    verts_idx = verts_idx - 1.0 + lo  # undo padding and crop

    verts_lps = voxel_to_lps_mm(verts_idx, mask.GetOrigin(), mask.GetSpacing(), mask.GetDirection())
    mesh = trimesh.Trimesh(vertices=verts_lps, faces=faces, process=True)
    mesh.merge_vertices()
    mesh.remove_unreferenced_vertices()

    _ensure_outward(mesh)
    if smoothing_iterations > 0:
        # light Taubin pass (shrink then inflate) removes residual ripple without shrinking the volume
        trimesh.smoothing.filter_taubin(mesh, lamb=0.5, nu=-0.53, iterations=max(2, smoothing_iterations // 2))
    cap = target_faces or LOD0_FACE_CAP
    if len(mesh.faces) > cap:
        mesh = _decimate_keep_closed(mesh, cap)
    if not mesh.is_winding_consistent:
        mesh.fix_normals()
    _ensure_outward(mesh)
    return mesh


def make_lod(mesh: trimesh.Trimesh, target_faces: int) -> trimesh.Trimesh | None:
    """Display-only reduced mesh for standalone headsets. Returns None if the mesh is already within budget.

    Prefers a result that stays closed; if no setting does, returns the closest-to-target one (display only).
    """
    if len(mesh.faces) <= target_faces:
        return None
    best = None
    for aggression in (7, 5, 3, 1):
        d = mesh.simplify_quadric_decimation(face_count=target_faces, aggression=aggression)
        if best is None or len(d.faces) < len(best.faces):
            best = d
        if d.is_watertight and len(d.faces) <= target_faces * 1.25:
            best = d
            break
    if not best.is_winding_consistent:
        best.fix_normals()
    _ensure_outward(best)
    return best


def _decimate_keep_closed(mesh: trimesh.Trimesh, target_faces: int) -> trimesh.Trimesh:
    """Quadric decimation that keeps a closed surface closed (needed for inside tests and surface distances).

    Tries progressively gentler settings and a looser budget; if nothing stays closed it keeps the original.
    """
    if not mesh.is_watertight:
        return mesh.simplify_quadric_decimation(face_count=target_faces)
    for faces in (target_faces, int(target_faces * 1.4)):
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
        if trimesh.triangles.mass_properties(mesh.triangles, skip_inertia=True)["volume"] < 0:
            mesh.invert()
