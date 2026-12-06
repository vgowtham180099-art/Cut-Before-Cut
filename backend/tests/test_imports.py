"""Scan import flow: upload -> background build -> new twin version; unsafe archives rejected."""
import importlib
import io
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from cbyc_pipeline.phantom import make_phantom


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("imp")
    raw = make_phantom(tmp / "raw", size=(110, 90, 64), spacing=(1.5, 1.5, 2.5))
    mp = pytest.MonkeyPatch()
    mp.setenv("CBYC_CASES_DIR", str(tmp / "cases"))
    import app.main as main
    importlib.reload(main)
    yield TestClient(main.app), raw, tmp / "cases"
    mp.undo()


def _wait(c, job_id, timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = c.get(f"/imports/{job_id}").json()
        if j["status"] in ("done", "failed"):
            return j
        time.sleep(0.5)
    raise AssertionError("import did not finish")


def _upload(c, raw, case_id="up1", masks=None, review="in_review"):
    ct = (raw / "ct.nii.gz").read_bytes()
    masks = masks or _zip({f"masks/{p.name}": p.read_bytes() for p in (raw / "labels").glob("*.nii.gz")})
    return c.post("/imports", files={"ct": ("ct.nii.gz", ct), "masks": ("masks.zip", masks)},
                  data={"case_id": case_id, "review_status": review, "reviewer": "dr.test"},
                  headers={"X-CBYC-User": "dr.test"})


def test_upload_builds_twin_and_logs(env):
    c, raw, root = env
    r = _upload(c, raw)
    assert r.status_code == 202, r.text
    j = _wait(c, r.json()["job_id"])
    assert j["status"] == "done", j
    assert j["result"]["twin_version"] == 1 and j["result"]["structures"] == 4
    assert len(j["uploads"]["ct"]["sha256"]) == 64
    assert not any((root / "_uploads").iterdir()), "raw uploads must be deleted"
    man = c.get("/cases/up1/twins/1/manifest").json()
    assert {s["review_status"] for s in man["structures"]} == {"in_review"}
    assert man["pipeline"]["segmentation_model"].startswith("uploaded masks")
    summary = {s["case_id"]: s for s in c.get("/cases/summary").json()}
    assert summary["up1"]["twin_version"] == 1 and summary["up1"]["has_masks"]
    actions = [e["action"] for e in c.get("/cases/up1/audit").json()["entries"]]
    assert "scan_imported" in actions


def test_reupload_creates_next_version(env):
    c, raw, _ = env
    j = _wait(c, _upload(c, raw, review="reviewed").json()["job_id"])
    assert j["status"] == "done" and j["result"]["twin_version"] == 2
    assert c.get("/cases/summary").json()[0]["twin_version"] == 2


def test_ircadb_style_masks_are_mapped(env, tmp_path):
    c, raw, _ = env
    # 3D-IRCADb names: liver, livertumor01, portalvein, venoussystem (as NIfTI here for speed)
    names = {"liver": "liver", "tumor_01": "livertumor01", "portal_vein": "portalvein", "hepatic_veins": "venoussystem"}
    import SimpleITK as sitk
    files = {}
    for sid, irc in names.items():
        img = sitk.ReadImage(str(raw / "labels" / f"{sid}.nii.gz"))
        d = tmp_path / "MASKS_DICOM" / irc
        d.mkdir(parents=True)
        # write as a one-file series the importer can read (NRRD inside a named folder is not DICOM, so use the
        # project-convention fallback check instead: folder with a single volume file)
        sitk.WriteImage(img, str(d / "mask.nrrd"))
        files[f"MASKS_DICOM/{irc}/mask.nrrd"] = (d / "mask.nrrd").read_bytes()
    j = _wait(c, _upload(c, raw, case_id="irc_style", masks=_zip(files)).json()["job_id"])
    assert j["status"] == "done", j
    assert j["result"]["structures"] == 4
    assert any("3D-IRCADb" in line and "masks:" in line for line in j["log"])


@pytest.mark.parametrize("bad_zip,msg", [
    ({"../escape.nii.gz": b"x"}, "unsafe path"),
    ({"readme.txt": b"hello"}, "no recognisable structure masks"),
])
def test_bad_mask_archives_fail_cleanly(env, bad_zip, msg):
    c, raw, root = env
    j = _wait(c, _upload(c, raw, case_id="bad", masks=_zip(bad_zip)).json()["job_id"])
    assert j["status"] == "failed" and msg in j["error"]
    assert not any((root / "_uploads").iterdir())


def test_missing_liver_is_rejected(env):
    c, raw, _ = env
    masks = _zip({"tumor_01.nii.gz": (raw / "labels" / "tumor_01.nii.gz").read_bytes()})
    j = _wait(c, _upload(c, raw, case_id="noliver", masks=masks).json()["job_id"])
    assert j["status"] == "failed" and "liver mask is required" in j["error"]


@pytest.mark.parametrize("case_id", ["../x", "John Smith", "", "a" * 49])
def test_bad_case_ids_rejected_before_upload(env, case_id):
    c, raw, _ = env
    r = c.post("/imports", files={"ct": ("ct.nii.gz", b"x"), "masks": ("m.zip", b"x")}, data={"case_id": case_id})
    assert r.status_code == 422


def test_index_page_served(env):
    c, _, _ = env
    r = c.get("/")
    assert r.status_code == 200 and "Cut Before You Cut" in r.text and "/static/js/app.js" in r.text
    assert r.headers["cache-control"] == "no-cache"
    # the intake and warning text now live in the portal modules
    imp = c.get("/static/js/views/import.js").text
    assert "Import a scan" in imp and "Use de-identified or public data only" in imp
