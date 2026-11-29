# Cut Before You Cut XR — companion workspace

Patient-specific liver digital twin and virtual resection rehearsal. **Research prototype, not for clinical use.**

| Folder | What |
|---|---|
| `docs/` | [Implementation plan](docs/IMPLEMENTATION_PLAN.md), ADRs ([coordinates](docs/adr/0001-coordinate-frames.md), [measurement authority](docs/adr/0002-measurement-authority.md)) |
| `contracts/` | JSON Schemas shared by the pipeline, backend and Unity client |
| `pipeline/` | Python offline pipeline: CT -> masks -> meshes -> twin package (M1) |
| `backend/` | FastAPI service serving twins and computing authoritative measurements (M3+) |
| `sample_cases/` | Generated twin packages (git-ignored) |
| `tools/` | Helper scripts |

Unity client: `D:\Unity\Projects\Cut_Before_You_Cut_XR` (Unity 6.3, URP, OpenXR, target Meta Quest 3, mixed reality).
Open both folders together with `CutBeforeYouCut.code-workspace`.

## Prerequisites still to install on this PC
- ~~Python~~ installed: Python 3.12 (user scope, via winget); pipeline venv in `pipeline/.venv`
- 3D Slicer (segmentation review/correction in M1)
- Docker Desktop (optional, later)

## Quick start (once Python is installed)
```powershell
cd pipeline; python -m venv .venv; .venv\Scripts\Activate.ps1; pip install -e .[dev]; pytest
```
