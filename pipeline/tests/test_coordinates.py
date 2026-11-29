import json
from pathlib import Path

import numpy as np

from cbyc_pipeline.coordinates import (
    lps_mm_to_gltf_m,
    lps_mm_to_unity_m,
    unity_m_to_lps_mm,
    voxel_to_lps_mm,
)

LANDMARKS = json.loads(
    (Path(__file__).resolve().parents[2] / "contracts" / "examples" / "coordinate_landmarks.json").read_text()
)["landmarks"]


def test_landmarks_unity_and_gltf():
    for lm in LANDMARKS:
        np.testing.assert_allclose(lps_mm_to_unity_m(lm["lps_mm"]), lm["unity_m"], atol=1e-9, err_msg=lm["name"])
        np.testing.assert_allclose(lps_mm_to_gltf_m(lm["lps_mm"]), lm["gltf_m"], atol=1e-9, err_msg=lm["name"])


def test_round_trip():
    pts = np.random.default_rng(0).uniform(-500, 500, size=(100, 3))
    np.testing.assert_allclose(unity_m_to_lps_mm(lps_mm_to_unity_m(pts)), pts, atol=1e-9)


def test_gltf_mapping_is_proper_rotation():
    m = np.stack([lps_mm_to_gltf_m(e) for e in np.eye(3)])
    assert np.isclose(np.linalg.det(m / 0.001), 1.0)


def test_voxel_to_lps_identity_direction():
    out = voxel_to_lps_mm([1, 2, 3], origin=[10, 20, 30], spacing=[0.5, 0.5, 2.0], direction=np.eye(3).ravel())
    np.testing.assert_allclose(out, [10.5, 21.0, 36.0])
