# Starts the local twin API on http://127.0.0.1:8000 (serves ..\sample_cases). Research prototype only.
$backend = Join-Path $PSScriptRoot "..\backend"
$py = Join-Path $backend ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Creating backend venv..."
    & "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv (Join-Path $backend ".venv")
    & $py -m pip install -r (Join-Path $backend "requirements.txt")
}
Push-Location $backend
try { & $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 }
finally { Pop-Location }
