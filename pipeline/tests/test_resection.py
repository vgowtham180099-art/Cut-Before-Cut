"""Resection engine checks against the phantom's exact geometry."""
import json
import math
import time

import jsonschema
import pytest

from cbyc_pipeline.cli import build
from cbyc_pipeline.package import CONTRACTS
from cbyc_pipeline.phantom import PhantomGeometry, make_phantom
from cbyc_pipeline.resection import evaluate, load_package

G = PhantomGeometry()
LC = G.liver_center
A, B, C = G.liver_semi_axes


def cap_volume_ml(a, b, c, h):
    """Exact volume (mL) of the ellipsoid part with x > h (x along the semi-axis a)."""
    return math.pi * b * c / a**2 * (2 * a**3 / 3 - a**2 * h + h**3 / 3) / 1000.0


@pytest.fixture(scope="module")
def twin(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("res")
    raw = make_phantom(tmp / "raw")
    pkg = build(raw / "ct.nii.gz", raw / "labels", "res", tmp / "out", "synthetic phantom", "analytic ground truth")
    return pkg, load_package(pkg)


def plane(point, normal):
    return {"point_lps_mm": list(point), "normal_lps": list(normal)}


def test_package_has_masks(twin):
    pkg, (geoms, types, labels) = twin
    man = json.loads((pkg / "manifest.json").read_text())
    assert all("mask" in s and len(s["mask_sha256"]) == 64 for s in man["structures"])
    assert set(geoms) == {"liver", "tumor_01", "portal_vein", "hepatic_veins"}


def test_half_liver(twin):
    _, (geoms, types, labels) = twin
    r = evaluate(geoms, types, [plane(LC, (1, 0, 0))])
    half = G.liver_volume_ml / 2
    assert r["resected_volume_ml"] == pytest.approx(half, rel=0.01)
    assert r["remnant_fraction"] == pytest.approx(0.5, abs=0.01)


@pytest.mark.parametrize("h", [-30.0, 20.0, 50.0])
def test_offset_plane_matches_ellipsoid_cap(twin, h):
    _, (geoms, types, labels) = twin
    r = evaluate(geoms, types, [plane((LC[0] + h, LC[1], LC[2]), (1, 0, 0))])
    assert r["resected_volume_ml"] == pytest.approx(cap_volume_ml(A, B, C, h), rel=0.01)
    assert r["resected_volume_ml"] + r["remnant_volume_ml"] == pytest.approx(r["total_volume_ml"], abs=0.02)


def test_oblique_plane_is_rotation_consistent(twin):
    """A plane through the centre splits a centred ellipsoid in half whatever its orientation."""
    _, (geoms, types, labels) = twin
    r = evaluate(geoms, types, [plane(LC, (0.6, -0.48, 0.64))])
    assert r["remnant_fraction"] == pytest.approx(0.5, abs=0.01)


def test_tumour_removed_with_margin(twin):
    _, (geoms, types, labels) = twin
    # resect everything right of L = -40 (normal -L); tumour spans L in [-67, -43] -> fully removed, 3 mm margin
    r = evaluate(geoms, types, [plane((-40, 0, 0), (-1, 0, 0))])
    t = r["tumours"][0]
    assert t["status"] == "removed" and t["fraction_resected"] == 1.0
    assert t["margin_to_cut_mm"] == pytest.approx(3.0, abs=1.0)


def test_tumour_split_and_vessel_transected_are_reported(twin):
    _, (geoms, types, labels) = twin
    r = evaluate(geoms, types, [plane((-55, 0, 0), (-1, 0, 0))])  # through the tumour centre
    t = r["tumours"][0]
    assert t["status"] == "split by cut" and 0.3 < t["fraction_resected"] < 0.7
    assert any("split by the cut" in w for w in r["warnings"])
    # hepatic vein axis at L = -55 lies on this plane
    assert any(v["structure"] == "hepatic_veins" for v in r["transected_vessels"])
    assert not any(v["structure"] == "portal_vein" for v in r["transected_vessels"])


def test_wedge_of_two_planes(twin):
    _, (geoms, types, labels) = twin
    one = evaluate(geoms, types, [plane(LC, (1, 0, 0))])
    two = evaluate(geoms, types, [plane(LC, (1, 0, 0)), plane(LC, (0, 0, 1))])
    assert two["resected_volume_ml"] == pytest.approx(one["resected_volume_ml"] / 2, rel=0.02)


def test_plane_missing_liver_warns(twin):
    _, (geoms, types, labels) = twin
    r = evaluate(geoms, types, [plane((500, 0, 0), (1, 0, 0))])
    assert r["resected_volume_ml"] < 0.01 and r["warnings"]


@pytest.mark.parametrize("bad", [
    [],
    [plane((0, 0, 0), (0, 0, 0))],
    [{"point_lps_mm": [0, 0], "normal_lps": [1, 0, 0]}],
    [{"point_lps_mm": [0, 0, float("nan")], "normal_lps": [1, 0, 0]}],
    [plane((0, 0, 0), (1, 0, 0))] * 4,
])
def test_invalid_plans_rejected(twin, bad):
    _, (geoms, types, labels) = twin
    with pytest.raises(ValueError):
        evaluate(geoms, types, bad)


def test_result_matches_plan_schema_and_is_fast(twin):
    _, (geoms, types, labels) = twin
    t0 = time.perf_counter()
    r = evaluate(geoms, types, [plane(LC, (1, 0, 0))], labels=labels)
    assert time.perf_counter() - t0 < 1.0
    schema = json.loads((CONTRACTS / "resection-plan.schema.json").read_text())
    doc = {"schema_version": "0.1", "plan_id": "p1", "case_id": "res", "twin_version": 1, "revision": 1,
           "name": "test", "planes": [plane(LC, (1, 0, 0))], "results": r}
    jsonschema.validate(doc, schema)


def test_removed_tumour_touching_cut_has_zero_margin_not_negative(twin):
    _, (geoms, types, labels) = twin
    # cut exactly at the tumour's right-most surface (L = -43): removed, but touching the plane
    r = evaluate(geoms, types, [plane((-42.9, 0, 0), (-1, 0, 0))], labels=labels)
    t = r["tumours"][0]
    if t["status"] == "removed":
        assert t["margin_to_cut_mm"] >= 0.0
        if t["margin_to_cut_mm"] == 0.0:
            assert any("touches the cut" in w for w in r["warnings"])
