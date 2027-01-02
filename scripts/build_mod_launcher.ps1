param()

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$launcherRoot = Join-Path $projectRoot "launcher"
$weidu = Join-Path $projectRoot ".tools\weidu-v250\WeiDU-Windows\weidu.exe"
$outputDir = Join-Path $projectRoot ".tools\mod-launcher"
$outputExe = Join-Path $outputDir "PST_Voices_Launcher.exe"
$runtimeSource = Join-Path $projectRoot ".tools\pst-ee-forever\sigil-voice-runtime"
$runtimeTarget = Join-Path $outputDir "PST_Voice_Runtime"
$builtExe = Join-Path $launcherRoot "src-tauri\target\release\pst-voices-launcher.exe"

if (-not (Test-Path -LiteralPath $weidu -PathType Leaf)) {
    throw "Brak pliku WeiDU: $weidu. Pobierz WeiDU v250 do .tools/weidu-v250/WeiDU-Windows."
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw "Nie znaleziono npm. Zainstaluj Node.js 22 lub nowszy."
}
$cargoPath = Join-Path $env:USERPROFILE ".cargo\bin\cargo.exe"
if (-not (Test-Path -LiteralPath $cargoPath -PathType Leaf)) {
    $cargoCommand = Get-Command cargo -ErrorAction SilentlyContinue
    if (-not $cargoCommand) { throw "Brak Cargo. Zainstaluj Rust przez rustup i uruchom ponownie skrypt." }
    $cargoPath = $cargoCommand.Source
}
$env:PATH = "$(Split-Path -Parent $cargoPath);$env:PATH"

Push-Location $launcherRoot
try {
    if (-not (Test-Path -LiteralPath (Join-Path $launcherRoot "node_modules") -PathType Container)) {
        & npm ci
        if ($LASTEXITCODE -ne 0) { throw "npm ci nie powiodło się." }
    }
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw "Budowanie launchera nie powiodło się." }
} finally {
    Pop-Location
}

if (-not (Test-Path -LiteralPath $builtExe -PathType Leaf)) {
    throw "Brak zbudowanego pliku: $builtExe"
}
New-Item -ItemType Directory -Path $outputDir -Force | Out-Null
Copy-Item -LiteralPath $builtExe -Destination $outputExe -Force
if (Test-Path -LiteralPath $runtimeSource -PathType Container) {
    if (Test-Path -LiteralPath $runtimeTarget) {
        Remove-Item -LiteralPath $runtimeTarget -Recurse -Force
    }
    Copy-Item -LiteralPath $runtimeSource -Destination $runtimeTarget -Recurse -Force
}
Write-Host "Launcher zapisany: $outputExe"
