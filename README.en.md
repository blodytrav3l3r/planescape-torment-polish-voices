# Polish audio for Planescape: Torment EE

[Polski](README.md) · [Documentation index](docs/en/README.md)

Voice Studio is a local workspace for preparing Polish dialogue audio for Planescape: Torment Enhanced Edition and packaging it as a reversible WeiDU mod. It combines the Polish game text with dialogue and voice references from the English mod.

## Requirements

- Windows, PowerShell, Python 3.11 and Git.
- A local game installation with `lang/pl_PL/dialog.tlk` and `chitin.key`, plus the English mod source directory with its TP2, TRA and audio files.
- A compatible NVIDIA CUDA setup for the project's GPU TTS environment. Model requirements vary.
- Local WeiDU for building the installer. FFmpeg is useful for independent audio inspection.

## Install and start

```powershell
py -3.11 -m venv .venv-voices
.\.venv-voices\Scripts\python.exe -m pip install --upgrade pip
.\.venv-voices\Scripts\python.exe -m pip install torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu128
.\.venv-voices\Scripts\python.exe -m pip install -r requirements-lock.txt
.\scripts\run_voice_studio.ps1
```

The launcher asks for the game and English mod directories on first start, saves them in `config/local.toml`, validates the manifest cache and prints the loopback address. It rebuilds the manifest when source inputs change or generated outputs fail integrity checks. The default is `http://127.0.0.1:8765`. Use the printed address if that port is occupied. Stop the server with Ctrl+C. See [application guide](docs/en/application.md) for configuration and troubleshooting.

## Working with audio

1. Select a character and review the active voice reference in Voice settings. Import or save a sample if needed. A Hi-Fi prompt can supply a Polish recording and its exact transcript for VoxCPM2.
2. Select a TTS engine in the runtime panel. Models are managed in **Local models**. Downloads are explicitly initiated and can require substantial disk space.
3. Generate dialogue, monitor progress, listen and approve individual recordings. Use the pronunciation dictionary, per-character toggle and text preview to adjust synthesis input. The source translation remains unchanged.
4. Review alternatives in the dialogue card. Switching engines preserves voice assignments and shows that engine's own counts. Earlier runs remain available for playback and review.
5. In **Build mod**, choose the audio source and optionally a specific run, check readiness and build the versioned ZIP. Missing audio for the selected source must be resolved. Building does not install the mod.

VoxCPM2, Reverb-TTS and OmniVoice are local TTS options. Drama 3 Q3_K_S and Q4_K_S are experimental GGUF options requiring the local runtime and a reference transcript. Whisper large-v3-turbo performs local transcription for quality checks and hybrid dubbing. See the [application guide](docs/en/application.md) and [hybrid dubbing](docs/en/hybrid-game-dubbing.md).

## Tests

```powershell
py -3.11 -m venv .venv-tests
.\.venv-tests\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv-tests\Scripts\python.exe -m pytest --quiet --tb=short
node --check web/app.js
node --check web/i18n.js
```

Tests use fixtures and do not require model weights or a GPU. Git hooks can be installed with `.\scripts\install_git_hooks.ps1`. The pre-commit hook increments the patch version in `VERSION`.

## Privacy and licensing

Keep game and mod assets, manifests, voices, model weights, local configuration and generated audio out of Git. Model licenses differ, and rights to source recordings and game text must be assessed separately before distributing output. See the [documentation index](docs/en/README.md) for operational guides, research and historical plans.
