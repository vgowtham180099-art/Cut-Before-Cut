# Running Cut Before You Cut XR (no headset needed)

Research prototype, not for clinical use.

## What is installed on this PC
| Component | Where | Notes |
|---|---|---|
| Unity 6.3 (6000.3.12f1) + Android module | `D:\Unity\Editor Installs` | project at `D:\Unity\Projects\Cut_Before_You_Cut_XR` |
| XR packages | Unity project | OpenXR 1.18, Meta OpenXR 2.7, XRI 3.7 (+ Starter Assets, Interaction Simulator), XR Hands 1.10, glTFast 6.21 |
| Python 3.12 | `%LOCALAPPDATA%\Programs\Python\Python312` | installed with winget |
| Pipeline env | `pipeline\.venv` | numpy, SimpleITK, pydicom, scikit-image, scipy, trimesh, rtree, fast-simplification, jsonschema, pytest |
| Backend env | `backend\.venv` | FastAPI, uvicorn, jsonschema, reportlab, the pipeline package (editable), httpx, pytest |
| Liver data | `data\ircadb\` (git-ignored) | 3D-IRCADb-01 patients 1, 2, 4. CC BY-NC-ND 4.0: research only, do not redistribute derived models |

## 1. Start the backend
```powershell
D:\Cut_Before_You_Cut_XR\tools\start_backend.ps1
```

## 2. Import a scan (desktop browser)
Open http://127.0.0.1:8000/ and fill in the form:
- **Case ID**: letters, digits, `_` or `-`; never a patient name.
- **CT scan**: a `.zip` of one DICOM series (any folder depth), or a `.nii` / `.nii.gz` / `.nrrd` / `.mha` file.
- **Structure masks**: a `.zip` holding either project names (`liver.nii.gz`, `tumor_01.nii.gz`, `portal_vein/`...)
  or a 3D-IRCADb `MASKS_DICOM` folder (`liver`, `livertumor01`, `portalvein`...). A liver mask is required.
- **Review status** and **reviewer**: recorded on every structure and in the audit log.

The twin builds in the background (about 30 s to 2 min) while the page shows progress and warnings. Uploading the
same case ID again creates the next twin version. Raw uploads are deleted after the build; only their SHA-256 is
kept. Use de-identified or public data only: there is no login yet.

Command-line alternative (what the page runs underneath):
```powershell
cd D:\Cut_Before_You_Cut_XR\pipeline
.venv\Scripts\python -m cbyc_pipeline.cli ircadb --patient ..\data\ircadb\3Dircadb1.1 --case-id ircadb_01
```

## 3. Run in Unity with the XR simulator
1. Open scene `Assets/_Project/Scenes/CaseViewer_XR.unity` and press **Play**.
2. The XR Interaction Simulator appears automatically (editor only). Its on-screen panel lists the keys; the common ones:
   - right mouse drag: look around; WASD: move the head
   - `Tab`: switch between left controller, right controller and head
   - `G` (grip): grab the twin; hold grip on both controllers to scale it with two hands
   - left click (trigger) on the panel: tick structures on and off
   - **Cases** panel (lower left): every case on the backend at its latest twin version. Press one to open it;
     press Refresh after importing a new scan.
3. **Risk Radar** (right-hand panel): cyan lines join the backend's closest points between each tumour and the
   vessels or liver capsule, for pairs within 10 mm; orange dots mark contact. Values come from the backend only.
4. **Ruler (preview)**: tick "Ruler" on the Risk Radar panel, aim the right controller at a surface and pull the
   trigger twice. The magenta value is a preview computed in Unity: it is not saved or reported (ADR 0002).
5. **Virtual resection** (panel below the twin): tick "Cutting plane", grab the cyan plane and move or tilt it
   (the orange arrow points to the side that would be removed; the model is clipped there as a preview).
   "Compute volumes" asks the backend for resected/remnant volume, tumour status and margins, and the vessels the
   cut crosses. Moving the plane marks the result out of date. "Save as plan" stores an immutable revision under
   `sample_cases\twin_<case>_v2\plans\`. Up to 3 planes are supported by the API (Unity uses 1 for now).
6. **Plans and comparison** (panel lower right): lists the saved plans for this twin with a side-by-side
   comparison of their latest revisions. "Show" puts a plan back on the model with its stored backend result.
   "Export report" saves a PDF and a JSON report (also kept under `sample_caseseports` and recorded in the audit log).
   API equivalents: `/cases/<case>/twins/<v>/compare`, `/report.pdf`, `/report.json`, `/cases/<case>/audit`, `/cases/<case>/twins`.
7. To show another case, press it on the **Cases** panel (or set **Case Id** on the Twin Loader of `TwinRoot`).
   Set **Source** to `Local Folder` to load straight from `sample_cases` without the backend.

## Tests
```powershell
cd D:\Cut_Before_You_Cut_XR\pipeline; .venv\Scripts\python -m pytest -q   # 41 tests
cd D:\Cut_Before_You_Cut_XR\backend;  .venv\Scripts\python -m pytest -q   # 15 tests
```
Unity: Window > General > Test Runner > EditMode (15 tests).

Independent measurement cross-check (M3): `docs/validation/M3_measurement_crosscheck.md`, 63/63 measurements on
the phantom and 3 patients agree with a separate voxel-based implementation within one voxel diagonal.

## Known limitations
See also `docs/MVP_STATUS.md` for the status against the MVP list.
- No accounts yet: the audit log records the name the client sends (`X-CBYC-User`).
- The cut preview clips the surfaces but does not draw solid caps on the cut face; the opened interior is shaded
  darker instead. The volumes are unaffected (they come from the voxel masks).
- Not yet run on a Quest 3. Android builds need the headset; on device, an http backend also needs cleartext
  traffic allowed or HTTPS (to do before device testing).
- Some vessel and liver meshes stay above the Quest triangle budget (up to ~180k triangles) because decimating
  them further breaks the closed surface; LOD/remeshing is planned for M6.
- Mesh volumes run a few percent below voxel volumes for small structures; all reported numbers use voxel counts.
