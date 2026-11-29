# Running Cut Before You Cut XR (no headset needed)

Research prototype, not for clinical use.

## What is installed on this PC
| Component | Where | Notes |
|---|---|---|
| Unity 6.3 (6000.3.12f1) + Android module | `D:\Unity\Editor Installs` | project at `D:\Unity\Projects\Cut_Before_You_Cut_XR` |
| XR packages | Unity project | OpenXR 1.18, Meta OpenXR 2.7, XRI 3.7 (+ Starter Assets, Interaction Simulator), XR Hands 1.10, glTFast 6.21 |
| Python 3.12 | `%LOCALAPPDATA%\Programs\Python\Python312` | installed with winget |
| Pipeline env | `pipeline\.venv` | numpy, SimpleITK, pydicom, scikit-image, scipy, trimesh, rtree, fast-simplification, jsonschema, pytest |
| Backend env | `backend\.venv` | FastAPI, uvicorn, httpx, pytest |
| Liver data | `data\ircadb\` (git-ignored) | 3D-IRCADb-01 patients 1, 2, 4. CC BY-NC-ND 4.0: research only, do not redistribute derived models |

## 1. Build twin packages (already done for phantom_01, ircadb_01, ircadb_02, ircadb_04)
```powershell
cd D:\Cut_Before_You_Cut_XR\pipeline
.venv\Scripts\python -m cbyc_pipeline.cli ircadb --patient ..\data\ircadb\3Dircadb1.1 --case-id ircadb_01
```

## 2. Start the backend
```powershell
D:\Cut_Before_You_Cut_XR\tools\start_backend.ps1
```
Check http://127.0.0.1:8000/cases lists the twins.

## 3. Run in Unity with the XR simulator
1. Open scene `Assets/_Project/Scenes/CaseViewer_XR.unity` and press **Play**.
2. The XR Interaction Simulator appears automatically (editor only). Its on-screen panel lists the keys; the common ones:
   - right mouse drag: look around; WASD: move the head
   - `Tab`: switch between left controller, right controller and head
   - `G` (grip): grab the twin; hold grip on both controllers to scale it with two hands
   - left click (trigger) on the panel: tick structures on and off
3. **Risk Radar** (right-hand panel): cyan lines join the backend's closest points between each tumour and the
   vessels or liver capsule, for pairs within 10 mm; orange dots mark contact. Values come from the backend only.
4. **Ruler (preview)**: tick "Ruler" on the Risk Radar panel, aim the right controller at a surface and pull the
   trigger twice. The magenta value is a preview computed in Unity: it is not saved or reported (ADR 0002).
5. To show another case, select `TwinRoot` and change **Case Id** on the Twin Loader (e.g. `ircadb_04`, `phantom_01`).
   Set **Source** to `Local Folder` to load straight from `sample_cases` without the backend.

## Tests
```powershell
cd D:\Cut_Before_You_Cut_XR\pipeline; .venv\Scripts\python -m pytest -q   # 23 tests
cd D:\Cut_Before_You_Cut_XR\backend;  .venv\Scripts\python -m pytest -q   # 3 tests
```
Unity: Window > General > Test Runner > EditMode (9 tests).

Independent measurement cross-check (M3): `docs/validation/M3_measurement_crosscheck.md`, 63/63 measurements on
the phantom and 3 patients agree with a separate voxel-based implementation within one voxel diagonal.

## Known limitations
- Not yet run on a Quest 3. Android builds need the headset; on device, an http backend also needs cleartext
  traffic allowed or HTTPS (to do before device testing).
- Some vessel and liver meshes stay above the Quest triangle budget (up to ~180k triangles) because decimating
  them further breaks the closed surface; LOD/remeshing is planned for M6.
- Mesh volumes run a few percent below voxel volumes for small structures; all reported numbers use voxel counts.
