"""Write an immutable, versioned twin package (manifest + GLBs + measurements) per contracts/schemas."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import jsonschema
import numpy as np
import SimpleITK as sitk
import trimesh

from . import __version__
from .coordinates import lps_mm_to_gltf_m
from .mesh import MESH_METHOD

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts" / "schemas"
_CASE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_uid(uid: str | None) -> str | None:
    """Pseudonymise DICOM UIDs: keep traceability without storing the identifier itself."""
    return hashlib.sha256(uid.encode()).hexdigest()[:32] if uid else None


def next_version(out_root: Path, case_id: str) -> int:
    existing = [int(m.group(1)) for p in out_root.glob(f"twin_{case_id}_v*")
                if (m := re.fullmatch(rf"twin_{re.escape(case_id)}_v(\d+)", p.name))]
    return max(existing, default=0) + 1


def write_glb(mesh: trimesh.Trimesh, color_rgba, path: Path) -> int:
    """Export in glTF convention (-L, S, P) metres; see ADR 0001. Returns triangle count."""
    m = trimesh.Trimesh(vertices=lps_mm_to_gltf_m(mesh.vertices), faces=mesh.faces.copy(), process=False)
    rgba = (np.array(color_rgba) * 255).round().astype(np.uint8)
    material = trimesh.visual.material.PBRMaterial(
        baseColorFactor=rgba, metallicFactor=0.0, roughnessFactor=0.6,
        alphaMode="BLEND" if color_rgba[3] < 1.0 else "OPAQUE", doubleSided=False,
    )
    m.visual = trimesh.visual.TextureVisuals(material=material)
    path.write_bytes(m.export(file_type="glb", include_normals=True))  # smooth per-vertex normals
    return int(len(m.faces))


def validate_json(doc: dict, schema_name: str) -> None:
    schema = json.loads((CONTRACTS / schema_name).read_text(encoding="utf-8"))
    jsonschema.validate(doc, schema)


def write_package(
    out_root: Path,
    case_id: str,
    structures: list[dict],     # {id, spec, mesh, review_status, reviewer}
    measurements: list[dict],
    source: dict,
    segmentation_model: str,
    masks: dict | None = None,  # structure id -> SimpleITK mask (reviewed), used by the resection engine
) -> Path:
    if not _CASE_ID.match(case_id):
        raise ValueError("case_id may only contain letters, digits, '_' and '-'")
    out_root.mkdir(parents=True, exist_ok=True)
    version = next_version(out_root, case_id)
    pkg = out_root / f"twin_{case_id}_v{version}"
    tmp = out_root / f".tmp_{pkg.name}"
    (tmp / "structures").mkdir(parents=True, exist_ok=False)

    entries = []
    if masks:
        (tmp / "masks").mkdir()
    for s in structures:
        rel = f"structures/{s['id']}.glb"
        tris = write_glb(s["mesh"], s["spec"].color_rgba, tmp / rel)
        lod_entry = {}
        if s.get("mesh_lod1") is not None:
            lrel = f"structures/{s['id']}.lod1.glb"
            ltris = write_glb(s["mesh_lod1"], s["spec"].color_rgba, tmp / lrel)
            lod_entry = {"mesh_lod1": lrel, "sha256_lod1": sha256(tmp / lrel), "triangle_count_lod1": ltris}
        mask_entry = {}
        if masks and s["id"] in masks:
            mrel = f"masks/{s['id']}.nii.gz"
            sitk.WriteImage(sitk.Cast(masks[s["id"]] > 0, sitk.sitkUInt8), str(tmp / mrel), useCompression=True)
            mask_entry = {"mask": mrel, "mask_sha256": sha256(tmp / mrel)}
        entries.append({
            **mask_entry,
            **lod_entry,
            "id": s["id"],
            "type": s["spec"].type,
            "label": s["spec"].label,
            "mesh": rel,
            "sha256": sha256(tmp / rel),
            "color_rgba": list(s["spec"].color_rgba),
            "review_status": s["review_status"],
            "reviewer": s.get("reviewer"),
            "triangle_count": tris,
        })

    manifest = {
        "schema_version": "0.1",
        "case_id": case_id,
        "twin_version": version,
        "parent_twin_version": version - 1 if version > 1 else None,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "research_only": True,
        "coordinate_frame": {"authoritative": "DICOM_LPS", "units": "mm", "mesh_export": "GLTF_RSP_METRES"},
        "source": {k: v for k, v in source.items() if v is not None},
        "pipeline": {"version": __version__, "segmentation_model": segmentation_model, "mesh_method": MESH_METHOD},
        "structures": entries,
    }
    meas_doc = {"schema_version": "0.1", "case_id": case_id, "twin_version": version, "measurements": measurements}
    validate_json(manifest, "twin-manifest.schema.json")
    validate_json(meas_doc, "measurements.schema.json")

    (tmp / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (tmp / "measurements.json").write_text(json.dumps(meas_doc, indent=2), encoding="utf-8")
    (tmp / "plans").mkdir()
    tmp.rename(pkg)  # appears atomically; existing versions are never modified
    return pkg
