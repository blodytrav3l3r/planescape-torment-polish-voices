$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$manifest = Join-Path $projectRoot "rust\pst_game_resources\Cargo.toml"

if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    throw "Nie znaleziono Cargo. Zainstaluj Rust, aby zbudować parser zasobów gry."
}

cargo build --release --manifest-path $manifest
if ($LASTEXITCODE -ne 0) {
    throw "Budowanie parsera pst-game-resources nie powiodło się."
}

Write-Host "Parser Rust gotowy: rust\pst_game_resources\target\release\pst-game-resources.exe"
