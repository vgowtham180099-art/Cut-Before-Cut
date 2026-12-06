"""QC and review endpoints, report sections, segments, and the workspace bridge."""
import importlib

import pytest
from fastapi.testclient import TestClient

from cbyc_pipeline.cli import build
from cbyc_pipeline.phantom import make_phantom

LC = [-40.0, 0.0, 0.0]
CUT = {"point_lps_mm": LC, "normal_lps": [1, 0, 0]}


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("m6")
    raw = make_phantom(tmp / "raw", size=(110, 90, 64), spacing=(1.5, 1.5, 2.5), segments=True)
    build(raw / "ct.nii.gz", raw / "labels", "ph", tmp / "cases", "synthetic phantom", "x")
    mp = pytest.MonkeyPatch()
    mp.setenv("CBYC_CASES_DIR", str(tmp / "cases"))
    import app.main as main
    importlib.reload(main)
    c = TestClient(main.app)
    c.post("/cases/ph/twins/1/plans", json={"plan_id": "half", "name": "Half", "planes": [CUT]}, headers={"X-CBYC-User": "dr.test"})
    yield c, tmp / "cases"
    mp.undo()


def test_qc_endpoint_and_cache(env):
    c, root = env
    q = c.get("/cases/ph/twins/1/qc").json()
    assert q["overall_status"] in ("PASS", "REVIEW") and q["segments"]["present"] == 8
    assert not any(k.startswith("_") for k in q)
    assert (root / "_cache" / "qc_ph_v1.json").is_file()
    assert c.get("/cases/ph/twins/1/qc").json() == q
    assert c.get("/cases/ph/twins/9/qc").status_code == 404


def test_review_is_local_and_complete(env):
    c, _ = env
    r = c.get("/cases/ph/twins/1/review").json()
    assert r["external_ai_used"] is False
    topics = [o["topic"] for o in r["observations"]]
    assert "Anatomy overview" in topics and "Liver segment volumes" in topics and any(t.startswith("Plan: Half") for t in topics)
    assert all(o["evidence"] and o["uncertainty"] for o in r["observations"])
    assert len(r["limitations"]) >= 5 and "Research prototype" in r["case_summary"]
    plan_obs = next(o for o in r["observations"] if o["topic"].startswith("Plan: Half"))
    assert "segments affected" in plan_obs["observation"]
    # no recommendation language
    text = " ".join(o["observation"] for o in r["observations"]).lower()
    for banned in ("recommend", "should be resected", "safe to", "optimal", "best plan"):
        assert banned not in text


def test_plan_results_include_segments(env):
    c, _ = env
    revs = c.get("/cases/ph/twins/1/plans/half").json()
    segs = {s["structure"]: s["fraction_resected"] for s in revs[-1]["results"]["segments"]}
    assert len(segs) == 8 and segs["liver_segment_2"] > 0.95 and segs["liver_segment_1"] < 0.05


def test_report_contains_review_quality_and_segments(env):
    c, _ = env
    rep = c.get("/cases/ph/twins/1/report.json").json()
    assert rep["case_review"]["external_ai_used"] is False and rep["quality"]["overall_status"]
    assert rep["report_version"] == "2"
    pdf = c.get("/cases/ph/twins/1/report.pdf")
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"


def test_workspace_roundtrip_and_since(env):
    c, _ = env
    w0 = c.get("/cases/ph/workspace").json()
    assert w0["revision"] == 0 and w0["cut"]["enabled"] is False
    r1 = c.put("/cases/ph/workspace", json={"client": "portal", "twin_version": 1,
                                             "cut": {"enabled": True, "plane": CUT},
                                             "layers": {"liver": {"opacity": 0.4}, "tumor_01": {"visible": False}}}).json()
    assert r1["revision"] == 1 and r1["updated_by"] == "portal"
    assert r1["layers"]["liver"]["opacity"] == 0.4 and r1["layers"]["tumor_01"]["visible"] is False
    # unchanged poll
    assert c.get("/cases/ph/workspace", params={"since": 1}).json() == {"case_id": "ph", "revision": 1, "changed": False}
    # the XR client changes only the plane; layers from the portal stay
    plane2 = {"point_lps_mm": [-30, 0, 0], "normal_lps": [0, 0, 1]}
    r2 = c.put("/cases/ph/workspace", json={"client": "unity-xr", "cut": {"plane": plane2}}).json()
    assert r2["revision"] == 2 and r2["updated_by"] == "unity-xr" and r2["layers"]["liver"]["opacity"] == 0.4
    newer = c.get("/cases/ph/workspace", params={"since": 1}).json()
    assert newer["changed"] is True and newer["cut"]["plane"]["point_lps_mm"] == [-30, 0, 0]
    # identical write does not bump the revision (no echo loops between clients)
    r3 = c.put("/cases/ph/workspace", json={"client": "portal", "cut": {"plane": plane2}}).json()
    assert r3["revision"] == 2


def test_workspace_active_plan_and_version_reset(env):
    c, _ = env
    r = c.put("/cases/ph/workspace", json={"client": "portal", "active_plan": {"plan_id": "half", "revision": 1}}).json()
    assert r["active_plan"] == {"plan_id": "half", "revision": 1}
    r = c.put("/cases/ph/workspace", json={"client": "portal", "twin_version": 2}).json()
    assert r["twin_version"] == 2 and r["active_plan"] is None and r["cut"]["plane"] is None and r["layers"] == {}


@pytest.mark.parametrize("body", [
    {"client": "x", "cut": {"plane": {"point_lps_mm": [0, 0, 0], "normal_lps": [0, 0, 0]}}},
    {"client": "x", "layers": {"liver": {"opacity": 1.5}}},
    {"client": "x", "layers": {"../etc": {"visible": True}}},
    {"client": "bad/client"},
    {"client": "x", "selected_structure": "../x"},
])
def test_workspace_rejects_bad_input(env, body):
    c, _ = env
    assert c.put("/cases/ph/workspace", json=body).status_code == 422


def test_workspace_unknown_case(env):
    c, _ = env
    assert c.put("/cases/nope/workspace", json={"client": "portal"}).status_code == 404
    assert c.get("/cases/..%2Fx/workspace").status_code == 404


def test_active_case_and_static(env):
    c, _ = env
    assert c.get("/active-case").json()["case_id"] is None
    r = c.put("/active-case", json={"case_id": "ph", "twin_version": 1, "client": "portal"}).json()
    assert r["revision"] == 1 and r["case_id"] == "ph"
    assert c.put("/active-case", json={"case_id": "ph", "twin_version": 1, "client": "portal"}).json()["revision"] == 1
    assert c.get("/active-case", params={"since": 1}).json() == {"revision": 1, "changed": False}
    assert c.put("/active-case", json={"case_id": "ph", "twin_version": 7, "client": "portal"}).status_code == 404
    assert c.get("/static/vendor/three/three.module.js").status_code == 200
    s = {x["case_id"]: x for x in c.get("/cases/summary").json()}
    assert s["ph"]["segments"] == 8 and s["ph"]["qc_status"] in ("PASS", "REVIEW", "FAIL", None)
