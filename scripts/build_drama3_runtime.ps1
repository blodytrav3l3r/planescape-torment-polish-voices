param([int]$Jobs = 4)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root '.tools/audio-cpp'
$revision = '4faef969850e2dd485e717fe2159875b91cfa3dc'
if ($Jobs -lt 1 -or $Jobs -gt 32) { throw 'Jobs must be between 1 and 32.' }
if (Test-Path $source) {
    $current = (& git -C $source rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $current -ne $revision) {
        throw "Existing audio.cpp checkout differs from pinned revision $revision. Preserve it and inspect manually."
    }
} else {
    & git clone --no-checkout https://github.com/JarodMica/audio.cpp.git $source
    if ($LASTEXITCODE -ne 0) { throw 'git clone failed.' }
    & git -C $source checkout --detach $revision
    if ($LASTEXITCODE -ne 0) { throw 'Pinned revision checkout failed.' }
}
& git -C $source -c submodule.external/audio.cpp-server-frontends.url=https://github.com/0xShug0/audio.cpp-server-frontends.git submodule update --init --recursive
if ($LASTEXITCODE -ne 0) { throw 'Submodule initialization failed.' }
& python (Join-Path $PSScriptRoot 'patch_audio_cpp_drama3_cache.py')
if ($LASTEXITCODE -ne 0) { throw 'Drama 3 reference-cache patch failed.' }
Push-Location $source
try {
    foreach ($target in @('audiocpp_server')) {
        & ./scripts/build_windows.ps1 -Preset windows-cuda-release -ModelSet custom -Models fish_drama3 -Target $target -Jobs $Jobs
        if ($LASTEXITCODE -ne 0) { throw "audio.cpp build failed for $target." }
    }
} finally {
    Pop-Location
}
