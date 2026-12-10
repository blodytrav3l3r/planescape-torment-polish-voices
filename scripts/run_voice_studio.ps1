param([int]$Port = 8765)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $projectRoot

$localConfig = Join-Path $projectRoot "config\local.toml"
if (-not (Test-Path -LiteralPath $localConfig -PathType Leaf)) {
    & (Join-Path $PSScriptRoot "setup_local_config.ps1") -ProjectRoot $projectRoot
    if (-not (Test-Path -LiteralPath $localConfig -PathType Leaf)) {
        throw "Nie utworzono config\local.toml. Uruchom ponownie launcher i podaj katalog gry."
    }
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

$env:HF_HOME = Join-Path $projectRoot ".tools\huggingface"
$env:TRITON_CACHE_DIR = Join-Path $projectRoot ".tools\triton-cache"
$env:TORCHINDUCTOR_CACHE_DIR = Join-Path $projectRoot ".tools\torchinductor-cache"
& $python scripts\build_dialogue_manifest.py
if ($LASTEXITCODE -ne 0) {
    throw "Nie udało się przygotować manifestu dialogów. Sprawdź lokalne ścieżki w config\local.toml."
}

Write-Host "Pracownia działa lokalnie: http://127.0.0.1:$Port"
Write-Host "Zatrzymaj serwer skrótem Ctrl+C."
& $python -m uvicorn app.server:app --host 127.0.0.1 --port $Port
