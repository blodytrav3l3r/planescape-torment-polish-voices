$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$hookPath = Join-Path $projectRoot ".githooks\commit-msg"

if (-not (Test-Path $hookPath -PathType Leaf)) {
    throw "Brak hooka commit-msg: $hookPath"
}

git -C $projectRoot rev-parse --show-toplevel | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Ten katalog nie jest repozytorium Git."
}

git -C $projectRoot config --local core.hooksPath .githooks
if ($LASTEXITCODE -ne 0) {
    throw "Nie udało się skonfigurować lokalnych hooków Git."
}

Write-Host "Hooki projektu są aktywne. Przy każdym commicie wersja z VERSION zostanie zaktualizowana i dodana do commita."
