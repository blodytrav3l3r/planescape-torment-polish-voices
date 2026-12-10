param([Parameter(Mandatory = $true)][string]$ProjectRoot)

$ErrorActionPreference = "Stop"
$configDirectory = Join-Path $ProjectRoot "config"
$configPath = Join-Path $configDirectory "local.toml"

if (Test-Path -LiteralPath $configPath -PathType Leaf) {
    return
}

Write-Host "Pierwsze uruchomienie: wskaż katalog instalacji Planescape: Torment Enhanced Edition."
Write-Host "Wymagany plik: lang\pl_PL\dialog.tlk"

$gameRoot = $null
while (-not $gameRoot) {
    $providedPath = Read-Host "Ścieżka do katalogu gry"
    try {
        $candidate = (Resolve-Path -LiteralPath $providedPath -ErrorAction Stop).Path
        $dialogTlk = Join-Path $candidate "lang\pl_PL\dialog.tlk"
        if (-not (Test-Path -LiteralPath $dialogTlk -PathType Leaf)) {
            Write-Warning "Nie znaleziono lang\pl_PL\dialog.tlk w podanym katalogu."
            continue
        }
        $gameRoot = $candidate.Replace('\', '/').Replace('"', '\"')
    } catch {
        Write-Warning "Katalog nie istnieje lub nie jest dostępny. Wprowadź pełną ścieżkę."
    }
}

New-Item -ItemType Directory -Path $configDirectory -Force | Out-Null
$contents = @"
[game]
root = "$gameRoot"
language = "pl_PL"

[source_mod]
english_root = "../EN"

[paths]
models = "../models"
generated_audio = "../generated/audio"
manifest = "../manifests/generated/dialogues.json"
"@
[System.IO.File]::WriteAllText($configPath, $contents, [System.Text.UTF8Encoding]::new($false))
Write-Host "Zapisano lokalną konfigurację w config\local.toml. Plik jest wykluczony z Git."
