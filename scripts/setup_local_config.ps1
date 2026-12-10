param([Parameter(Mandatory = $true)][string]$ProjectRoot)

$ErrorActionPreference = "Stop"
$configDirectory = Join-Path $ProjectRoot "config"
$configPath = Join-Path $configDirectory "local.toml"
$existingConfig = if (Test-Path -LiteralPath $configPath -PathType Leaf) {
    Get-Content -LiteralPath $configPath -Raw -Encoding UTF8
} else {
    ""
}

function Get-ConfigValue([string]$Content, [string]$Section, [string]$Key) {
    $sectionMatch = [regex]::Match($Content, "(?ms)^\[$([regex]::Escape($Section))\]\s*(.*?)(?=^\[|\z)")
    if (-not $sectionMatch.Success) {
        return $null
    }
    $keyPattern = '^[ \t]*{0}[ \t]*=[ \t]*(?:"([^"]*)"|''([^'']*)'')' -f [regex]::Escape($Key)
    $keyMatch = [regex]::Match($sectionMatch.Groups[1].Value, $keyPattern, [System.Text.RegularExpressions.RegexOptions]::Multiline)
    if ($keyMatch.Success) {
        if ($keyMatch.Groups[1].Success) { return $keyMatch.Groups[1].Value }
        return $keyMatch.Groups[2].Value
    }
    return $null
}

function Set-ConfigValue([string]$Content, [string]$Section, [string]$Key, [string]$Value) {
    $escapedValue = $Value.Replace('\', '/').Replace('"', '\"')
    $assignment = '"{0}"' -f $escapedValue
    $sectionPattern = "(?ms)^\[$([regex]::Escape($Section))\]\s*(.*?)(?=^\[|\z)"
    $sectionMatch = [regex]::Match($Content, $sectionPattern)
    $keyPattern = '(^[ \t]*{0}[ \t]*=[ \t]*).*$' -f [regex]::Escape($Key)
    $evaluator = [System.Text.RegularExpressions.MatchEvaluator]{
        param($match)
        return $match.Groups[1].Value + $assignment
    }.GetNewClosure()
    if ($sectionMatch.Success) {
        $sectionText = $sectionMatch.Value
        if ([regex]::IsMatch($sectionText, $keyPattern, [System.Text.RegularExpressions.RegexOptions]::Multiline)) {
            $updatedSection = [regex]::Replace($sectionText, $keyPattern, $evaluator, [System.Text.RegularExpressions.RegexOptions]::Multiline)
        } else {
            $updatedSection = $sectionText.TrimEnd() + "`r`n$Key = $assignment`r`n"
        }
        return $Content.Substring(0, $sectionMatch.Index) + $updatedSection + $Content.Substring($sectionMatch.Index + $sectionMatch.Length)
    }
    return $Content.TrimEnd() + "`r`n`r`n[$Section]`r`n$Key = $assignment`r`n"
}

function Test-GameRoot([string]$Path, [string]$Language) {
    return (Test-Path -LiteralPath (Join-Path $Path "lang\$Language\dialog.tlk") -PathType Leaf)
}

function Test-EnglishModRoot([string]$Path) {
    $modDirectory = Join-Path $Path "PST_AI_Voices"
    return (
        (Test-Path -LiteralPath (Join-Path $Path "setup-PST_AI_Voices.tp2") -PathType Leaf) -and
        (Test-Path -LiteralPath (Join-Path $modDirectory "tra\en_US") -PathType Container)
    )
}

function Resolve-ConfiguredPath([string]$RawPath, [string]$ProjectRoot, [string]$ConfigDirectory, [scriptblock]$Validator) {
    if ([string]::IsNullOrWhiteSpace($RawPath)) {
        return $null
    }
    try {
        $candidates = if ([System.IO.Path]::IsPathRooted($RawPath)) {
            @([System.IO.Path]::GetFullPath($RawPath))
        } else {
            @(
                [System.IO.Path]::GetFullPath((Join-Path $ConfigDirectory $RawPath)),
                [System.IO.Path]::GetFullPath((Join-Path $ProjectRoot $RawPath))
            ) | Select-Object -Unique
        }
        foreach ($candidate in $candidates) {
            if ((Test-Path -LiteralPath $candidate -PathType Container) -and (& $Validator $candidate)) {
                return (Resolve-Path -LiteralPath $candidate).Path
            }
        }
    } catch {
        return $null
    }
    return $null
}

function Read-ValidPath([string]$Prompt, [scriptblock]$Validator, [string]$Expected) {
    while ($true) {
        $providedPath = (Read-Host $Prompt).Trim().Trim('"')
        try {
            $candidate = (Resolve-Path -LiteralPath $providedPath -ErrorAction Stop).Path
            if ((Test-Path -LiteralPath $candidate -PathType Container) -and (& $Validator $candidate)) {
                return $candidate
            }
        } catch {
            # Show the same actionable hint for missing paths and invalid folder layouts.
        }
        Write-Warning "Nie znaleziono oczekiwanych plików: $Expected. Wprowadź pełną ścieżkę do właściwego katalogu."
    }
}

$language = Get-ConfigValue $existingConfig "game" "language"
if ([string]::IsNullOrWhiteSpace($language)) { $language = "pl_PL" }
$gameRootValidator = { param([string]$Path) Test-GameRoot $Path $language }.GetNewClosure()
$configuredGameRoot = Get-ConfigValue $existingConfig "game" "root"
$gameRoot = Resolve-ConfiguredPath $configuredGameRoot $ProjectRoot $configDirectory $gameRootValidator
$updateGameRoot = -not $gameRoot
if (-not $gameRoot) {
    Write-Host "Wskaż katalog instalacji Planescape: Torment Enhanced Edition."
    $gameRoot = Read-ValidPath "Ścieżka do katalogu gry" $gameRootValidator "lang\$language\dialog.tlk"
}

$configuredEnglishRoot = Get-ConfigValue $existingConfig "source_mod" "english_root"
$englishRoot = Resolve-ConfiguredPath $configuredEnglishRoot $ProjectRoot $configDirectory ${function:Test-EnglishModRoot}
$updateEnglishRoot = -not $englishRoot
if (-not $englishRoot) {
    Write-Host "Wskaż katalog źródłowy angielskiego moda PST_AI_Voices."
    Write-Host "Katalog musi zawierać setup-PST_AI_Voices.tp2 oraz PST_AI_Voices\tra\en_US."
    $englishRoot = Read-ValidPath "Ścieżka do katalogu źródłowego moda" ${function:Test-EnglishModRoot} "setup-PST_AI_Voices.tp2 oraz PST_AI_Voices\tra\en_US"
}

New-Item -ItemType Directory -Path $configDirectory -Force | Out-Null
if ($existingConfig) {
    if ($updateGameRoot) {
        $existingConfig = Set-ConfigValue $existingConfig "game" "root" $gameRoot
    }
    if ($updateEnglishRoot) {
        $existingConfig = Set-ConfigValue $existingConfig "source_mod" "english_root" $englishRoot
    }
    if ($updateGameRoot -or $updateEnglishRoot) {
        [System.IO.File]::WriteAllText($configPath, $existingConfig, [System.Text.UTF8Encoding]::new($false))
        Write-Host "Zaktualizowano nieprawidłowe ścieżki w config\local.toml."
    }
    return
}

$gameRootForToml = $gameRoot.Replace('\', '/').Replace('"', '\"')
$englishRootForToml = $englishRoot.Replace('\', '/').Replace('"', '\"')
$contents = @"
[game]
root = "$gameRootForToml"
language = "pl_PL"

[source_mod]
english_root = "$englishRootForToml"

[paths]
models = "../models"
generated_audio = "../generated/audio"
manifest = "../manifests/generated/dialogues.json"
"@
[System.IO.File]::WriteAllText($configPath, $contents, [System.Text.UTF8Encoding]::new($false))
Write-Host "Zapisano lokalne ścieżki gry i moda w config\local.toml. Plik jest wykluczony z Git."
