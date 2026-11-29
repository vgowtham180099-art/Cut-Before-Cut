import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    pkg = tmp_path / "twin_demo_v1"
    (pkg / "structures").mkdir(parents=True)
    (pkg / "manifest.json").write_text(json.dumps({"case_id": "demo", "twin_version": 1}))
    (pkg / "structures" / "liver.glb").write_bytes(b"glTF")
    monkeypatch.setenv("CBYC_CASES_DIR", str(tmp_path))
    import importlib
    import app.main as main
    importlib.reload(main)
    return TestClient(main.app)


def test_health(client):
    assert client.get("/health").json()["research_only"] is True


def test_list_and_manifest(client):
    assert client.get("/cases").json() == [{"case_id": "demo", "twin_version": 1}]
    assert client.get("/cases/demo/twins/1/manifest").json()["case_id"] == "demo"


def test_file_and_traversal_blocked(client):
    assert client.get("/cases/demo/twins/1/files/structures/liver.glb").content == b"glTF"
    assert client.get("/cases/demo/twins/1/files/../../secret").status_code == 404
    assert client.get("/cases/demo/twins/1/files/..%2F..%2Fsecret").status_code == 404
    assert client.get("/cases/..%2Fx/twins/1/manifest").status_code == 404
    assert client.get("/cases/demo/twins/9/manifest").status_code == 404
