import importlib

import pytest
from fastapi.testclient import TestClient

from cbyc_pipeline.cli import build
from cbyc_pipeline.phantom import make_phantom

LC = [-40.0, 0.0, 0.0]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("plans")
    raw = make_phantom(tmp / "raw", size=(110, 90, 64), spacing=(1.5, 1.5, 2.5))
    build(raw / "ct.nii.gz", raw / "labels", "ph", tmp / "cases", "synthetic phantom", "x")
    mp = pytest.MonkeyPatch()
    mp.setenv("CBYC_CASES_DIR", str(tmp / "cases"))
    import app.main as main
    importlib.reload(main)
    yield TestClient(main.app)
    mp.undo()


PLANE = {"point_lps_mm": LC, "normal_lps": [1, 0, 0]}


def test_evaluate_half_liver(client):
    r = client.post("/cases/ph/twins/1/evaluate", json={"planes": [PLANE]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["results"]["remnant_fraction"] == pytest.approx(0.5, abs=0.02)
    assert body["compute_ms"] < 5000


def test_save_creates_immutable_revisions(client):
    r1 = client.post("/cases/ph/twins/1/plans", json={"plan_id": "right_hemi", "name": "Right", "planes": [PLANE]})
    assert r1.status_code == 201, r1.text
    moved = {"point_lps_mm": [-30, 0, 0], "normal_lps": [1, 0, 0]}
    r2 = client.post("/cases/ph/twins/1/plans", json={"plan_id": "right_hemi", "name": "Right (moved)", "planes": [moved]})
    assert r2.json()["revision"] == 2
    revs = client.get("/cases/ph/twins/1/plans/right_hemi").json()
    assert [r["revision"] for r in revs] == [1, 2]
    assert revs[0]["planes"][0]["point_lps_mm"] == LC  # revision 1 unchanged
    listing = client.get("/cases/ph/twins/1/plans").json()
    assert listing[0]["plan_id"] == "right_hemi" and listing[0]["revision"] == 2


@pytest.mark.parametrize("body,code", [
    ({"planes": []}, 422),
    ({"planes": [{"point_lps_mm": [0, 0], "normal_lps": [1, 0, 0]}]}, 422),
    ({"planes": [{"point_lps_mm": [0, 0, 0], "normal_lps": [0, 0, 0]}]}, 422),
    ({"planes": [PLANE], "target_structure": "spleen"}, 422),
])
def test_bad_requests(client, body, code):
    assert client.post("/cases/ph/twins/1/evaluate", json=body).status_code == code


def test_bad_plan_ids_and_unknown_twin(client):
    assert client.post("/cases/ph/twins/1/plans", json={"plan_id": "../x", "name": "n", "planes": [PLANE]}).status_code == 422
    assert client.get("/cases/ph/twins/1/plans/..%2Fx").status_code == 404
    assert client.post("/cases/nope/twins/1/evaluate", json={"planes": [PLANE]}).status_code == 404
