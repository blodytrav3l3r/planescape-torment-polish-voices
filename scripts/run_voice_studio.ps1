param([int]$Port = 8765)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $projectRoot

$localConfig = Join-Path $projectRoot "config\local.toml"
& (Join-Path $PSScriptRoot "setup_local_config.ps1") -ProjectRoot $projectRoot
if (-not (Test-Path -LiteralPath $localConfig -PathType Leaf)) {
    throw "Local configuration was not created. Run the launcher again and provide the game and mod folders."
}

function Test-LoopbackPortAvailable([int]$CandidatePort) {
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $CandidatePort)
    try {
        $listener.Start()
        return $true
    } catch [System.Net.Sockets.SocketException] {
        return $false
    } finally {
        $listener.Stop()
    }
}

$requestedPort = $Port
if ($requestedPort -lt 1 -or $requestedPort -gt 65535) {
    throw "Port must be between 1 and 65535: $requestedPort."
}

$lastCandidatePort = [Math]::Min(65535, $requestedPort + 99)
$availablePortFound = $false
for ($candidatePort = $requestedPort; $candidatePort -le $lastCandidatePort; $candidatePort++) {
    if (Test-LoopbackPortAvailable $candidatePort) {
        $Port = $candidatePort
        $availablePortFound = $true
        break
    }
}
if (-not $availablePortFound) {
    throw "No free loopback port found in range $requestedPort-$lastCandidatePort."
}
if ($Port -ne $requestedPort) {
    Write-Host "Port $requestedPort jest zajęty; uruchamiam pracownię na porcie $Port."
}

$python = Join-Path $projectRoot ".venv-voices\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Brak środowiska .venv-voices. Najpierw przygotuj je według README.md."
}

$nativeBinary = Join-Path $projectRoot "rust\pst_game_resources\target\release\pst-game-resources.exe"
$nativeManifest = Join-Path $projectRoot "rust\pst_game_resources\Cargo.toml"
$nativeSources = Get-ChildItem (Join-Path $projectRoot "rust\pst_game_resources\src") -File -Filter "*.rs"
$nativeNeedsBuild = -not (Test-Path -LiteralPath $nativeBinary -PathType Leaf)
if (-not $nativeNeedsBuild) {
    $binaryTime = (Get-Item -LiteralPath $nativeBinary).LastWriteTimeUtc
    $nativeNeedsBuild = (Get-Item -LiteralPath $nativeManifest).LastWriteTimeUtc -gt $binaryTime
    if (-not $nativeNeedsBuild) {
        $nativeNeedsBuild = [bool]($nativeSources | Where-Object { $_.LastWriteTimeUtc -gt $binaryTime } | Select-Object -First 1)
    }
}
if ($nativeNeedsBuild -and (Get-Command cargo -ErrorAction SilentlyContinue)) {
    try {
        & (Join-Path $PSScriptRoot "build_pst_game_resources.ps1")
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Parser Rust nie został zbudowany. Aplikacja użyje parsera Python."
        }
    } catch {
        Write-Warning "Parser Rust nie został zbudowany: $_ Aplikacja użyje parsera Python."
    }
}

$modelsRoot = & $python -c 'from scripts.build_dialogue_manifest import ROOT, load_config; from app.model_storage import resolve_models_root; config, configDir = load_config(); print(resolve_models_root(ROOT, config, configDir))'
if ($LASTEXITCODE -ne 0 -or -not $modelsRoot) {
    throw "Nie udało się ustalić katalogu modeli z config\local.toml."
}
$env:PST_MODELS_ROOT = $modelsRoot.Trim()
$env:HF_HOME = Join-Path $env:PST_MODELS_ROOT "cache\huggingface"
$env:TRITON_CACHE_DIR = Join-Path $projectRoot ".tools\triton-cache"
$env:TORCHINDUCTOR_CACHE_DIR = Join-Path $projectRoot ".tools\torchinductor-cache"
& $python scripts\migrate_huggingface_models.py
if ($LASTEXITCODE -ne 0) {
    throw "Migracja cache modeli nie powiodła się. Stary cache pozostał bez zmian."
}
& $python scripts\build_dialogue_manifest.py
if ($LASTEXITCODE -ne 0) {
    throw "Unable to build the dialogue manifest. Check the game and English mod paths in config\local.toml."
}

Write-Host "Pracownia działa lokalnie: http://127.0.0.1:$Port"
Write-Host "Zatrzymaj serwer skrótem Ctrl+C."
$studioUrl = "http://127.0.0.1:$Port/"
$browserJob = Start-Job -ArgumentList $studioUrl -ScriptBlock {
    param([string]$Url)

    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        try {
            $response = Invoke-WebRequest -Uri $Url -TimeoutSec 2 -UseBasicParsing
            if ($response.StatusCode -eq 200) {
                try {
                    Start-Process -FilePath $Url -ErrorAction Stop | Out-Null
                } catch {
                    break
                }
                break
            }
        } catch {
            # The server is still starting; retry until its root page is available.
        }
        Start-Sleep -Milliseconds 500
    }
}
try {
    & $python -m uvicorn app.server:app --host 127.0.0.1 --port $Port
} finally {
    if ($browserJob.State -eq "Running") {
        Stop-Job $browserJob
    }
    Remove-Job $browserJob -Force
}
