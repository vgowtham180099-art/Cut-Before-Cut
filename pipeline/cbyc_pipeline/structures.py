"""Supported anatomical structures for the liver MVP and their display/mesh settings."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class StructureSpec:
    type: str                 # organ | tumor | vessel | other (twin-manifest schema)
    label: str
    color_rgba: tuple[float, float, float, float]
    target_faces: int         # decimation budget for standalone headsets
    smoothing_iterations: int
    keep_largest_component: bool


_SPECS: dict[str, StructureSpec] = {
    "liver":          StructureSpec("organ",  "Liver",          (0.60, 0.30, 0.25, 0.55), 60_000, 10, True),
    "portal_vein":    StructureSpec("vessel", "Portal vein",    (0.55, 0.20, 0.75, 1.00), 30_000, 5,  False),
    "hepatic_veins":  StructureSpec("vessel", "Hepatic veins",  (0.20, 0.35, 0.85, 1.00), 30_000, 5,  False),
    "hepatic_artery": StructureSpec("vessel", "Hepatic artery", (0.85, 0.15, 0.15, 1.00), 20_000, 5,  False),
    "vena_cava":      StructureSpec("vessel", "Inferior vena cava", (0.15, 0.25, 0.65, 1.00), 20_000, 5, True),
    "gallbladder":    StructureSpec("organ",  "Gallbladder",    (0.30, 0.60, 0.25, 0.80), 10_000, 8,  True),
}
_TUMOR = StructureSpec("tumor", "Tumour", (0.95, 0.80, 0.20, 1.00), 8_000, 6, True)
_TUMOR_ID = re.compile(r"^tumor_(\d{2})$")


def spec_for(structure_id: str) -> StructureSpec:
    if structure_id in _SPECS:
        return _SPECS[structure_id]
    m = _TUMOR_ID.match(structure_id)
    if m:
        return StructureSpec(_TUMOR.type, f"Tumour {int(m.group(1))}", _TUMOR.color_rgba,
                             _TUMOR.target_faces, _TUMOR.smoothing_iterations, _TUMOR.keep_largest_component)
    raise ValueError(f"Unsupported structure id '{structure_id}'. Supported: {sorted(_SPECS)} and tumor_NN.")


def is_supported(structure_id: str) -> bool:
    try:
        spec_for(structure_id)
        return True
    except ValueError:
        return False
