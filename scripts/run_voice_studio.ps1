param([int]$Port = 8765)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $projectRoot

$python = Join-Path $projectRoot ".venv-voices\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Brak środowiska .venv-voices. Najpierw przygotuj je według README.md."
}

$env:HF_HOME = Join-Path $projectRoot ".tools\huggingface"
& $python scripts\build_dialogue_manifest.py
if ($LASTEXITCODE -ne 0) {
    throw "Nie udało się przygotować manifestu dialogów. Sprawdź lokalne ścieżki w config\local.toml."
}

Write-Host "Pracownia działa lokalnie: http://127.0.0.1:$Port"
Write-Host "Zatrzymaj serwer skrótem Ctrl+C."
& $python -m uvicorn app.server:app --host 127.0.0.1 --port $Port
