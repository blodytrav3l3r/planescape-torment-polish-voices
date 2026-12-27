$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root 'vendor\pst-ee-forever'
$sourceParent = Split-Path -Parent $source
$commit = 'aa8c23988a1d93a314ab1ba0b7380cb2e1e50d4e'
if (-not (Test-Path -LiteralPath (Join-Path $source '.git'))) {
  if ((Test-Path -LiteralPath $source) -and (Get-ChildItem -LiteralPath $source -Force | Select-Object -First 1)) {
    throw "Katalog źródeł PST:EE Forever istnieje, ale nie jest repozytorium Git: $source"
  }
  New-Item -ItemType Directory -Force -Path $sourceParent | Out-Null
  git clone --no-checkout https://github.com/b5635/pst-ee-forever.git $source
  if ($LASTEXITCODE -ne 0) { throw 'Nie udało się pobrać źródeł PST:EE Forever.' }
}
git -C $source fetch origin $commit
if ($LASTEXITCODE -ne 0) { throw 'Nie udało się pobrać przypiętej wersji PST:EE Forever.' }
git -C $source checkout --detach $commit
if ($LASTEXITCODE -ne 0) { throw 'Nie udało się przełączyć na przypięty commit PST:EE Forever.' }
$actual = (git -C $source rev-parse HEAD).Trim()
if ($actual -ne $commit) { throw "Źródła mają nieoczekiwany commit: $actual" }
Write-Host "Źródło PST:EE Forever gotowe: $actual"
