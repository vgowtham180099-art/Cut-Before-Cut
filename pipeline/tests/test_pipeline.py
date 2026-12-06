"""End-to-end checks against the synthetic phantom's analytically known geometry."""
import json
import math
from pathlib import Path

import numpy as np
import pytest
import trimesh

from cbyc_pipeline.cli import build
from cbyc_pipeline.coordinates import lps_mm_to_gltf_m
from cbyc_pipeline.ircadb import map_name
from cbyc_pipeline.phantom import PhantomGeometry, make_phantom

GEOM = PhantomGeometry()


def _build(tmp: Path, name: str, **phantom_kwargs) -> tuple[Path, dict]:
    raw = make_phantom(tmp / "raw" / name, **phantom_kwargs)
    pkg = build(raw / "ct.nii.gz", raw / "labels", name, tmp / "out", "synthetic phantom", "analytic ground truth")
    meas = {m["id"]: m for m in json.loads((pkg / "measurements.json").read_text())["measurements"]}
    return pkg, meas


@pytest.fixture(scope="module")
def axial(tmp_path_factory):
    return _build(tmp_path_factory.mktemp("axial"), "phantom_axial")


@pytest.fixture(scope="module")
def flipped_oblique(tmp_path_factory):
    # z flipped (feet-first style index order) and a 20 degree in-plane rotation
    a = math.radians(20)
    c, s = math.cos(a), math.sin(a)
    direction = (c, -s, 0, s, c, 0, 0, 0, -1)
    return _build(tmp_path_factory.mktemp("oblique"), "phantom_oblique",
                  size=(190, 190, 70), spacing=(0.9, 0.9, 2.0), direction=direction)


@pytest.mark.parametrize("case", ["axial", "flipped_oblique"])
def test_volumes_match_analytic(case, request):
    _, meas = request.getfixturevalue(case)
    assert meas["volume_liver"]["value"] == pytest.approx(GEOM.liver_volume_ml, rel=0.01)
    assert meas["volume_tumor_01"]["value"] == pytest.approx(GEOM.tumor_volume_ml, rel=0.04)


@pytest.mark.parametrize("case", ["axial", "flipped_oblique"])
def test_distances_match_analytic(case, request):
    _, meas = request.getfixturevalue(case)
    assert meas["min_distance_tumor_01_portal_vein"]["value"] == pytest.approx(GEOM.tumor_portal_gap_mm, abs=0.8)
    assert meas["min_distance_tumor_01_hepatic_veins"]["value"] == pytest.approx(GEOM.tumor_hepatic_gap_mm, abs=0.8)
    assert meas["surface_margin_tumor_01_liver"]["value"] == pytest.approx(GEOM.tumor_capsule_margin_mm, abs=0.8)


@pytest.mark.parametrize("case", ["axial", "flipped_oblique"])
def test_glb_position_orientation_and_normals(case, request):
    pkg, _ = request.getfixturevalue(case)
    tumor = trimesh.load(pkg / "structures" / "tumor_01.glb", force="mesh")
    # tumour centre lands where ADR 0001 says (glTF metres), so it cannot be mirrored left/right
    np.testing.assert_allclose(tumor.centroid, lps_mm_to_gltf_m(GEOM.tumor_center), atol=0.0015)
    for name in ("liver", "tumor_01", "portal_vein", "hepatic_veins"):
        m = trimesh.load(pkg / "structures" / f"{name}.glb", force="mesh")
        assert m.is_watertight, name
        assert m.volume > 0, f"{name} normals point inward"


def test_manifest_contract_and_provenance(axial):
    pkg, _ = axial
    man = json.loads((pkg / "manifest.json").read_text())
    assert man["coordinate_frame"] == {"authoritative": "DICOM_LPS", "units": "mm", "mesh_export": "GLTF_RSP_METRES"}
    assert man["research_only"] is True
    ids = {s["id"] for s in man["structures"]}
    assert ids == {"liver", "tumor_01", "portal_vein", "hepatic_veins"}
    for s in man["structures"]:
        assert s["review_status"] == "reviewed"
        assert len(s["sha256"]) == 64
        assert s["triangle_count"] <= 200_000
        if "mesh_lod1" in s:   # headset copy stays within the structure's budget (small tolerance)
            assert s["triangle_count_lod1"] < s["triangle_count"]
            assert len(s["sha256_lod1"]) == 64


def test_versions_are_immutable_and_chained(tmp_path):
    raw = make_phantom(tmp_path / "raw", size=(110, 90, 64), spacing=(1.5, 1.5, 2.5))
    p1 = build(raw / "ct.nii.gz", raw / "labels", "chain", tmp_path / "out", None, "x")
    before = (p1 / "manifest.json").read_bytes()
    p2 = build(raw / "ct.nii.gz", raw / "labels", "chain", tmp_path / "out", None, "x")
    assert p1.name.endswith("_v1") and p2.name.endswith("_v2")
    assert (p1 / "manifest.json").read_bytes() == before
    assert json.loads((p2 / "manifest.json").read_text())["parent_twin_version"] == 1


def test_tumour_touching_vessel_reports_zero_with_warning(tmp_path):
    g = PhantomGeometry(portal_axis_lp=(-40.0, -10.0))  # 15 mm from centre: overlaps 12 + 5 mm radii
    raw = make_phantom(tmp_path / "raw", geometry=g, size=(110, 90, 64), spacing=(1.5, 1.5, 2.5))
    pkg = build(raw / "ct.nii.gz", raw / "labels", "touch", tmp_path / "out", None, "x")
    meas = {m["id"]: m for m in json.loads((pkg / "measurements.json").read_text())["measurements"]}
    m = meas["min_distance_tumor_01_portal_vein"]
    assert m["value"] == 0.0 and m["warnings"]


@pytest.mark.parametrize("folder,expected", [
    ("liver", "liver"), ("portalvein", "portal_vein"), ("venoussystem", "hepatic_veins"),
    ("livertumor01", "tumor_01"), ("livertumor1", "tumor_01"), ("livertumor12", "tumor_12"),
    ("livertumors", "tumor_01"), ("artery", "hepatic_artery"), ("bone", None), ("skin", None),
])
def test_ircadb_name_mapping(folder, expected):
    assert map_name(folder) == expected


def test_independent_crosscheck_agrees(axial, tmp_path_factory):
    from cbyc_pipeline.crosscheck import crosscheck
    pkg, _ = axial
    raw = pkg.parents[1] / "raw" / "phantom_axial"
    result = crosscheck(pkg, raw / "ct.nii.gz", raw / "labels")
    assert result["total"] == 7
    assert result["passed"] == result["total"], [r for r in result["rows"] if not r["pass"]]


def test_glbs_carry_smooth_normals(axial):
    import json as _json
    import struct
    pkg, _ = axial
    for glb in sorted((pkg / "structures").glob("*.glb")):
        data = glb.read_bytes()
        assert data[:4] == b"glTF"
        (jlen,) = struct.unpack("<I", data[12:16])
        gltf = _json.loads(data[20:20 + jlen])
        attrs = gltf["meshes"][0]["primitives"][0]["attributes"]
        assert "NORMAL" in attrs, f"{glb.name} has no vertex normals (viewers would shade it flat)"
