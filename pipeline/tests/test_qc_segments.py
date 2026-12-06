"""Quality report and Couinaud-segment support, on phantoms with exactly known geometry."""
import json

import pytest

from cbyc_pipeline.cli import build
from cbyc_pipeline.phantom import PhantomGeometry, make_phantom
from cbyc_pipeline.qc import assess_package
from cbyc_pipeline.resection import evaluate, load_package
from cbyc_pipeline.structures import is_supported, spec_for

G = PhantomGeometry()
LC = list(G.liver_center)
SMALL = dict(size=(110, 90, 64), spacing=(1.5, 1.5, 2.5))


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("qc_clean")
    raw = make_phantom(tmp / "raw", segments=True, **SMALL)
    pkg = build(raw / "ct.nii.gz", raw / "labels", "qc_clean", tmp / "out", "synthetic", "x")
    return pkg


def test_segment_structure_ids():
    assert is_supported("liver_segment_1") and is_supported("liver_segment_8")
    assert not is_supported("liver_segment_9") and not is_supported("liver_segment_0")
    s = spec_for("liver_segment_4")
    assert s.type == "segment" and s.label == "Segment 4"


def test_segments_in_package_and_volumes_tile_the_liver(clean):
    man = json.loads((clean / "manifest.json").read_text())
    segs = [s for s in man["structures"] if s["type"] == "segment"]
    assert len(segs) == 8 and all("mask" in s for s in segs)
    meas = {m["id"]: m["value"] for m in json.loads((clean / "measurements.json").read_text())["measurements"]}
    total = sum(meas[f"volume_liver_segment_{i}"] for i in range(1, 9))
    assert total == pytest.approx(meas["volume_liver"], rel=0.002)


def test_resection_reports_segments(clean):
    geoms, types, labels = load_package(clean)
    # remove everything on the +L side of the liver centre: octants with L > centre are segments 2, 4, 6, 8
    r = evaluate(geoms, types, [{"point_lps_mm": LC, "normal_lps": [1, 0, 0]}], labels=labels)
    frac = {s["structure"]: s["fraction_resected"] for s in r["segments"]}
    assert len(frac) == 8
    for n in (2, 4, 6, 8):
        assert frac[f"liver_segment_{n}"] > 0.98, frac
    for n in (1, 3, 5, 7):
        assert frac[f"liver_segment_{n}"] < 0.02, frac
    assert sum(s["resected_ml"] for s in r["segments"]) == pytest.approx(r["resected_volume_ml"], rel=0.01)


def test_clean_twin_qc(clean):
    qc = assess_package(clean)
    cats = {c["name"]: c for c in qc["categories"]}
    assert cats["segmentation"]["status"] == "PASS", cats["segmentation"]
    assert cats["mesh"]["status"] == "PASS", cats["mesh"]
    assert cats["segments"]["status"] == "PASS", cats["segments"]
    assert qc["segments"]["present"] == 8 and qc["segments"]["overlap_voxels"] == 0
    assert qc["segments"]["liver_coverage"] == pytest.approx(1.0, abs=0.001)
    assert "Not a clinical risk score" in qc["notice"] or "not a clinical risk score" in qc["notice"].lower()
    assert qc["structures"]["liver"]["components"] == 1
    assert qc["not_assessed"]


def test_tumour_outside_liver_is_flagged(tmp_path):
    g = PhantomGeometry(tumor_center=(-128.0, 0.0, 0.0), tumor_radius=8.0)
    raw = make_phantom(tmp_path / "raw", geometry=g, size=(140, 90, 64), spacing=(1.5, 1.5, 2.5))
    pkg = build(raw / "ct.nii.gz", raw / "labels", "outside", tmp_path / "out", "synthetic", "x")
    qc = assess_package(pkg)
    cats = {c["name"]: c for c in qc["categories"]}
    assert cats["segmentation"]["status"] in ("REVIEW", "FAIL")
    assert any("inside the liver mask" in f and "independent anatomical review" in f for f in cats["segmentation"]["findings"])
    row = next(r for r in qc["label_consistency"] if r["structure"] == "tumor_01")
    assert row["fraction_inside_liver"] < 0.05
    assert row["distance_to_liver_mm"] == pytest.approx(10.0, abs=3.0)
    assert qc["overall_status"] in ("REVIEW", "FAIL")


def test_unreviewed_structures_are_flagged(tmp_path):
    raw = make_phantom(tmp_path / "raw", **SMALL)
    (raw / "labels" / "review.json").write_text(json.dumps({"default": {"review_status": "ai_unreviewed", "reviewer": None}}))
    pkg = build(raw / "ct.nii.gz", raw / "labels", "unrev", tmp_path / "out", "synthetic", "x")
    cats = {c["name"]: c for c in assess_package(pkg)["categories"]}
    assert cats["completeness"]["status"] in ("REVIEW", "FAIL")
    assert any("ai_unreviewed" in f for f in cats["completeness"]["findings"])


def test_overlapping_segments_are_flagged(tmp_path):
    import SimpleITK as sitk
    raw = make_phantom(tmp_path / "raw", segments=True, **SMALL)
    # corrupt: make segment 2 a copy of segment 1 so they overlap completely
    sitk.WriteImage(sitk.ReadImage(str(raw / "labels" / "liver_segment_1.nii.gz")), str(raw / "labels" / "liver_segment_2.nii.gz"))
    pkg = build(raw / "ct.nii.gz", raw / "labels", "ovl", tmp_path / "out", "synthetic", "x")
    qc = assess_package(pkg)
    assert qc["segments"]["overlap_voxels"] > 0
    cats = {c["name"]: c for c in qc["categories"]}
    assert cats["segments"]["status"] != "PASS"
