$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root 'vendor\pst-ee-forever'
$build = Join-Path $source 'build-sigil-no-pdb'
$release = Join-Path $build 'Release'
$stage = Join-Path $root '.tools\pst-ee-forever\sigil-voice-runtime'
if (-not (Test-Path -LiteralPath (Join-Path $source '.git'))) {
  & (Join-Path $PSScriptRoot 'prepare_pst_forever_source.ps1')
  if ($LASTEXITCODE -ne 0) { throw 'Nie udało się przygotować źródeł PST:EE Forever.' }
}
$cmake = Get-Command cmake -CommandType Application -ErrorAction SilentlyContinue
$cmakePath = if ($cmake) { $cmake.Source } else { $null }
if (-not $cmakePath) {
  $candidate = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe'
  if (Test-Path -LiteralPath $candidate) { $cmakePath = $candidate }
}
if (-not $cmakePath) { throw 'CMake nie jest zainstalowany. Zainstaluj CMake z Visual Studio Build Tools.' }
if (-not (Test-Path -LiteralPath (Join-Path $source 'COPYING'))) { throw 'Brak źródeł PST:EE Forever. Uzupełnij vendor/pst-ee-forever z przypiętego commita.' }
$actualCommit = (git -C $source rev-parse HEAD).Trim()
if ($actualCommit -ne 'e540cfc54b4a62ce65e7140ebf430500e7c4a8a8') { throw "Źródło PST:EE Forever ma nieobsługiwany commit: $actualCommit" }
& $cmakePath -S $source -B $build -G 'Visual Studio 17 2022' -A x64 -DPSTF_NO_PDB=ON -DCMAKE_TRY_COMPILE_CONFIGURATION=Release
if ($LASTEXITCODE -ne 0) { throw "Nie udało się skonfigurować kompilacji runtime’u głosowego Sigil." }

& $cmakePath --build $build --config Release --target version_proxy pst_forever -- /m:1
if ($LASTEXITCODE -ne 0) { throw "Kompilacja runtime’u głosowego Sigil nie powiodła się (kod $LASTEXITCODE)." }

foreach ($name in @('version.dll', 'pst_forever.dll')) {
  $file = Join-Path $release $name
  if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Brak wyniku kompilacji: $file" }
}
New-Item -ItemType Directory -Force -Path (Join-Path $stage 'pst_forever\lang') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $stage 'override') | Out-Null
Copy-Item -LiteralPath (Join-Path $release 'version.dll') -Destination (Join-Path $stage 'version.dll')
Copy-Item -LiteralPath (Join-Path $release 'pst_forever.dll') -Destination (Join-Path $stage 'pst_forever.dll')
Copy-Item -LiteralPath (Join-Path $source 'data\override\PFVOICE.BAM') -Destination (Join-Path $stage 'override\PFVOICE.BAM')
foreach ($language in @('en_US', 'pl_PL')) {
  Copy-Item -LiteralPath (Join-Path $source "data\lang\$language") -Destination (Join-Path $stage 'pst_forever\lang') -Recurse -Force
}
@'
[runtime]
voice_only=1

[voice]
examine=1
cut=0
quests=1
journal=1
bestiary=1
items=1
spells=1
biography=1
character_help=1
narration=1
narration_journal=1
narration_bestiary=1
narration_delay_ms=3000
'@ | Set-Content -LiteralPath (Join-Path $stage 'pst_forever\pst_forever.ini') -Encoding utf8

$notices = Join-Path $stage 'THIRD_PARTY_LICENSES'
New-Item -ItemType Directory -Force -Path $notices | Out-Null
Copy-Item -LiteralPath (Join-Path $source 'COPYING') -Destination (Join-Path $notices 'PST-EE-Forever-GPL-2.0-or-later.txt')
$sourceArchive = Join-Path $notices 'PST-EE-Forever-source.tar.gz'
python (Join-Path $PSScriptRoot 'archive_pst_forever_source.py') $source $actualCommit $sourceArchive
if ($LASTEXITCODE -ne 0) { throw 'Nie udało się dołączyć źródeł PST:EE Forever do paczki.' }
@'
PST:EE Forever source corresponding to the runtime DLLs in this package:
https://github.com/b5635/pst-ee-forever/tree/e540cfc54b4a62ce65e7140ebf430500e7c4a8a8

The upstream project is licensed under GPL-2.0-or-later. This runtime is built from that commit with the Sigil voice-only changes in the included corresponding source archive. The runtime configuration enables only voice playback and skips the other PST:EE Forever modules.
'@ | Set-Content -LiteralPath (Join-Path $notices 'PST-EE-Forever-SOURCE.txt') -Encoding utf8
@'
This package includes a PST:EE Forever-derived native voice runtime as a separately licensed component under GPL-2.0-or-later.
Its [runtime] voice_only=1 setting skips combat, UI redesign and gameplay modules. It reads approved VT<decimal STRREF>.WAV files for in-game journal, quest, examine, bestiary, item, spell, biography and character help text.
The complete license and corresponding source archive are included in this directory.
'@ | Set-Content -LiteralPath (Join-Path $notices 'NOTICE.txt') -Encoding utf8
Write-Host "Runtime głosowy Sigil przygotowany: $stage"
