# Setup from GitHub

Research prototype. Not for clinical use.

## What you need
- Windows, Python 3.12, Git, Git LFS
- Unity 6.3 (URP, OpenXR) for the XR client, optional

## 1. Get the code
```powershell
git lfs install
git clone https://github.com/vgowtham180099-art/Cut-Before-Cut.git
cd Cut-Before-Cut
```

## 2. Start the backend and web portal
```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ..\pipeline -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```
Open http://127.0.0.1:8000/ in your browser.

## 3. Open the Unity project (optional)
1. In Unity Hub, add the `unity` folder and open it with Unity 6.3.
2. Open `Assets/_Project/Scenes/CaseViewer_XR.unity` and press Play.
3. The XR Interaction Simulator is a Hierarchy object. Tick it on to use it without a headset.

## 4. Run the tests
```powershell
cd pipeline; python -m venv .venv; .venv\Scripts\python -m pip install -e .[dev]; .venv\Scripts\python -m pytest -q
```

## Data
Patient data is not in the repo (`data/`, `sample_cases/`, `seg/` are gitignored). Build your own twin
packages with `pipeline\.venv\Scripts\python -m cbyc_pipeline.cli`. See [docs/RUNNING.md](docs/RUNNING.md).
