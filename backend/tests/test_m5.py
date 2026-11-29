"""M5: twin versions, plan comparison, audit chain and reports."""
import importlib
import json

import pytest
from fastapi.testclient import TestClient

from cbyc_pipeline.cli import build
from cbyc_pipeline.phantom import make_phantom

RIGHT = {"point_lps_mm": [-40, 0, 0], "normal_lps": [-1, 0, 0]}   # removes the tumour side
LEFT = {"point_lps_mm": [-40, 0, 0], "normal_lps": [1, 0, 0]}     # keeps the tumour


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("m5")
    raw = make_phantom(tmp / "raw", size=(110, 90, 64), spacing=(1.5, 1.5, 2.5))
    build(raw / "ct.nii.gz", raw / "labels", "ph", tmp / "cases", "synthetic phantom", "x")
    build(raw / "ct.nii.gz", raw / "labels", "ph", tmp / "cases", "synthetic phantom", "x")  # v2
    mp = pytest.MonkeyPatch()
    mp.setenv("CBYC_CASES_DIR", str(tmp / "cases"))
    import app.main as main
    importlib.reload(main)
    c = TestClient(main.app)
    h = {"X-CBYC-User": "dr.test"}
    c.post("/cases/ph/twins/2/plans", json={"plan_id": "right", "name": "Right", "planes": [RIGHT]}, headers=h)
    c.post("/cases/ph/twins/2/plans", json={"plan_id": "left", "name": "Left", "planes": [LEFT]}, headers=h)
    c.post("/cases/ph/twins/2/plans", json={"plan_id": "right", "name": "Right r2",
                                           "planes": [{"point_lps_mm": [-35, 0, 0], "normal_lps": [-1, 0, 0]}]}, headers=h)
    yield c, tmp / "cases"
    mp.undo()


def test_twin_versions(env):
    c, _ = env
    v = c.get("/cases/ph/twins").json()
    assert [x["twin_version"] for x in v] == [1, 2]
    assert v[1]["parent_twin_version"] == 1 and v[1]["has_masks"] and v[1]["plans"] == 2
    assert c.get("/cases/nope/twins").status_code == 404


def test_compare_uses_latest_revisions(env):
    c, _ = env
    comp = c.get("/cases/ph/twins/2/compare").json()
    rows = {r["plan_id"]: r for r in comp["rows"]}
    assert rows["right"]["revision"] == 2 and rows["right"]["name"] == "Right r2"
    assert rows["right"]["tumours"]["tumor_01"]["status"] == "removed"
    assert rows["left"]["tumours"]["tumor_01"]["status"] == "kept"
    assert rows["right"]["resected_volume_ml"] + rows["left"]["resected_volume_ml"] > 0
    only = c.get("/cases/ph/twins/2/compare", params={"plan_ids": "left"}).json()
    assert [r["plan_id"] for r in only["rows"]] == ["left"]
    assert c.get("/cases/ph/twins/2/compare", params={"plan_ids": "ghost"}).status_code == 404
    assert c.get("/cases/ph/twins/2/compare", params={"plan_ids": "../x"}).status_code == 422


def test_audit_chain_records_and_detects_tampering(env):
    c, root = env
    a = c.get("/cases/ph/audit").json()
    assert a["intact"] and len(a["entries"]) >= 3
    assert all(e["actor"] == "dr.test" for e in a["entries"] if e["action"] == "plan_saved")
    # tamper with a past entry: the chain must break
    p = root / "audit" / "ph.jsonl"
    lines = p.read_text().splitlines()
    first = json.loads(lines[0])
    first["details"]["remnant_fraction"] = 0.99
    lines[0] = json.dumps(first, sort_keys=True)
    original = p.read_text()
    p.write_text("\n".join(lines) + "\n")
    try:
        b = c.get("/cases/ph/audit").json()
        assert not b["intact"] and "entry 1" in b["check"]
    finally:
        p.write_text(original)


def test_reports_json_and_pdf(env):
    c, root = env
    r = c.get("/cases/ph/twins/2/report.json", headers={"X-CBYC-User": "dr.test"})
    assert r.status_code == 200
    rep = r.json()
    assert rep["research_only"] is True and rep["case_id"] == "ph" and rep["twin"]["version"] == 2
    assert {row["plan_id"] for row in rep["comparison"]["rows"]} == {"right", "left"}
    assert any("not clinically validated" in s.lower() or "research prototype" in s.lower() for s in rep["limitations"])
    assert all(s["review_status"] for s in rep["structures"])
    pdf = c.get("/cases/ph/twins/2/report.pdf")
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-" and len(pdf.content) > 3000
    saved = sorted(p.suffix for p in (root / "reports").iterdir())
    assert ".json" in saved and ".pdf" in saved
    actions = [e["action"] for e in c.get("/cases/ph/audit").json()["entries"]]
    assert actions.count("report_generated") >= 2


def test_report_for_twin_without_plans(env):
    c, _ = env
    rep = c.get("/cases/ph/twins/1/report.json").json()
    assert rep["comparison"]["rows"] == []
    assert c.get("/cases/ph/twins/1/report.pdf").content[:5] == b"%PDF-"
