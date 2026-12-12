param([Parameter(Mandatory = $true)][string]$ProjectRoot)

$ErrorActionPreference = "Stop"
$currentApartment = [System.Threading.Thread]::CurrentThread.GetApartmentState()
if ($currentApartment -ne [System.Threading.ApartmentState]::STA) {
    $shellName = if ($PSVersionTable.PSEdition -eq "Core") { "pwsh.exe" } else { "powershell.exe" }
    $shellPath = Join-Path $PSHOME $shellName
    try {
        $global:LASTEXITCODE = $null
        & $shellPath -NoLogo -NoProfile -ExecutionPolicy Bypass -STA -File $PSCommandPath -ProjectRoot $ProjectRoot
        if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
            throw "Proces konfiguracji zakończył się kodem ${LASTEXITCODE}."
        }
    } catch {
        throw "Nie udało się uruchomić konfiguracji w trybie STA: $($_.Exception.Message)"
    }
    return
}
$configDirectory = Join-Path $ProjectRoot "config"
$configPath = Join-Path $configDirectory "local.toml"
$hasExistingConfig = Test-Path -LiteralPath $configPath -PathType Leaf
$existingConfig = if ($hasExistingConfig) {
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

function Select-GameFolder([string]$Description) {
    Add-Type -AssemblyName System.Windows.Forms
    $picker = [System.Windows.Forms.FolderBrowserDialog]::new()
    $picker.Description = $Description
    $picker.ShowNewFolderButton = $false
    $picker.RootFolder = [System.Environment+SpecialFolder]::MyComputer
    try {
        if ($picker.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
            return $picker.SelectedPath
        }
        return $null
    } finally {
        $picker.Dispose()
    }
}

function Show-GamePathWarning([string]$Message) {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show(
        $Message,
        "Planescape: Torment Voice Studio",
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Warning
    ) | Out-Null
}

function Read-ValidPath([string]$Prompt, [scriptblock]$Validator, [string]$Expected, [switch]$UseFolderPicker) {
    while ($true) {
        $providedPath = if ($UseFolderPicker) {
            Select-GameFolder $Prompt
        } else {
            (Read-Host $Prompt).Trim().Trim('"')
        }
        if ([string]::IsNullOrWhiteSpace($providedPath)) {
            throw "Nie wybrano katalogu gry. Uruchom launcher ponownie, aby wskazać lokalizację."
        }
        try {
            $candidate = (Resolve-Path -LiteralPath $providedPath -ErrorAction Stop).Path
            if ((Test-Path -LiteralPath $candidate -PathType Container) -and (& $Validator $candidate)) {
                return $candidate
            }
        } catch {
            # Show the same actionable hint for missing paths and invalid folder layouts.
        }
        if ($UseFolderPicker) {
            Show-GamePathWarning "Nie znaleziono wymaganych plików: $Expected.`r`nWybierz katalog główny gry, a nie folder lang."
        } else {
            Write-Warning "Nie znaleziono oczekiwanych plików: $Expected. Wprowadź pełną ścieżkę do właściwego katalogu."
        }
    }
}

$language = Get-ConfigValue $existingConfig "game" "language"
if ([string]::IsNullOrWhiteSpace($language)) { $language = "pl_PL" }
$gameTlkRelativePath = "lang\$language\dialog.tlk"
$gameExpectedFiles = "$gameTlkRelativePath oraz chitin.key"
$gameRootValidator = {
    param([string]$Path)
    (Test-Path -LiteralPath (Join-Path $Path $gameTlkRelativePath) -PathType Leaf) -and
    (Test-Path -LiteralPath (Join-Path $Path "chitin.key") -PathType Leaf)
}.GetNewClosure()
$configuredGameRoot = Get-ConfigValue $existingConfig "game" "root"
$gameRoot = Resolve-ConfiguredPath $configuredGameRoot $ProjectRoot $configDirectory $gameRootValidator
$updateGameRoot = -not $gameRoot
if (-not $gameRoot) {
    if ($hasExistingConfig) {
        Show-GamePathWarning "Zapisany katalog gry jest niedostępny albo nie zawiera plików: $gameExpectedFiles.`r`nWskaż nową lokalizację w następnym oknie."
    } else {
        Write-Host "Przygotuj katalog instalacji Planescape: Torment Enhanced Edition."
    }
    $gameRoot = Read-ValidPath "Wybierz katalog instalacji Planescape: Torment Enhanced Edition" $gameRootValidator $gameExpectedFiles -UseFolderPicker
}

$englishModRootValidator = {
    param([string]$Path)
    $modDirectory = Join-Path $Path "PST_AI_Voices"
    (Test-Path -LiteralPath (Join-Path $Path "setup-PST_AI_Voices.tp2") -PathType Leaf) -and
    (Test-Path -LiteralPath (Join-Path $modDirectory "tra\en_US") -PathType Container)
}
$configuredEnglishRoot = Get-ConfigValue $existingConfig "source_mod" "english_root"
$englishRoot = Resolve-ConfiguredPath $configuredEnglishRoot $ProjectRoot $configDirectory $englishModRootValidator
$updateEnglishRoot = -not $englishRoot
if (-not $englishRoot) {
    Write-Host "Wskaż katalog źródłowy angielskiego moda PST_AI_Voices."
    Write-Host "Katalog musi zawierać setup-PST_AI_Voices.tp2 oraz PST_AI_Voices\tra\en_US."
    $englishRoot = Read-ValidPath "Ścieżka do katalogu źródłowego moda" $englishModRootValidator "setup-PST_AI_Voices.tp2 oraz PST_AI_Voices\tra\en_US"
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
