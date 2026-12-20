$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$hookPath = Join-Path $projectRoot ".githooks\pre-commit"

if (-not (Test-Path $hookPath -PathType Leaf)) {
    throw "Brak hooka pre-commit: $hookPath"
}

git -C $projectRoot rev-parse --show-toplevel | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Ten katalog nie jest repozytorium Git."
}

git -C $projectRoot config --local core.hooksPath .githooks
if ($LASTEXITCODE -ne 0) {
    throw "Nie udało się skonfigurować lokalnych hooków Git."
}

Write-Host "Hooki projektu są aktywne. Każdy commit zwiększy wersję patch aplikacji; commity zawierające zmiany promo-site zwiększą też wersję promo-site/VERSION."
