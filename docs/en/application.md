# Voice Studio application guide

Planescape: Torment Polish Voice Studio is a local application for preparing Polish TTS recordings for Planescape: Torment Enhanced Edition. It connects Polish TLK text with dialogues, characters and source audio from the WeiDU mod, generates and reviews Polish audio, and builds the mod installer.

## Contents

- [Scope and architecture](#scope-and-architecture)
- [Requirements](#requirements)
- [Configuration](#configuration)
- [Installation and startup](#installation-and-startup)
- [Local models and adapters](#local-models-and-adapters)
- [Data and persistence](#data-and-persistence)
- [Using the interface](#using-the-interface)
- [Generation and audio review](#generation-and-audio-review)
- [Building the WeiDU package](#building-the-weidu-package)
- [API](#api)
- [Reporting dubbing issues](#reporting-dubbing-issues)
- [Security and privacy](#security-and-privacy)
- [Tests and CI](#tests-and-ci)
- [Troubleshooting](#troubleshooting)
- [Further reading](#further-reading)

## Scope and architecture

The application runs on one computer and needs no external web service. The browser loads static files from `web/`. The local FastAPI server handles project data, audio, TTS models, generation jobs and WeiDU export.

```text
Local game and mod files
          |
          v
scripts/build_dialogue_manifest.py --> manifest + report
                                          |
                                          v
PowerShell launcher --> FastAPI / Uvicorn (127.0.0.1)
                                          |
                        +-----------------+-----------------+
                        v                 v                 v
                     web/ UI          TTS models        audio / state
                        |                 |                 |
                        +-------- generation and review ----+
                                          |
                                          v
                                   WeiDU installer ZIP
```

The manifest indexes mod EN StrRefs, source `pl_PL/dialog.tlk` text, character, group, ResRef and audio path. The builder reads mod TRA/TP2 files and game KEY/BIFF/DLG indexes. It also stores the complete STRREF-to-DLG reference index used by the local PST Revoiced comparison view. Source files stay local and are not part of the manifest published in the repository.

| Path | Role |
| --- | --- |
| `app/server.py` | HTTP API, studio state, generation jobs, voice profiles, review and package building. |
| `app/tts_engines.py` | TTS engine adapters. |
| `app/local_models.py` | Local model catalog and managed Hugging Face cache operations. |
| `app/drama3_runtime.py`, `app/drama3_w4a8_runtime.py` | Separate Drama 3 GGUF/audio.cpp and W4A8/ComfyUI/PyTorch runtimes. |
| `app/player_responses.py` | Reads player choices from game DLG/TLK files, checks response eligibility and stores audio versions. |
| `app/omnivoice_worker.py` | OmniVoice process in its own Python environment, including the selected LoRA adapter. |
| `app/voice_segments.py` | Splits dialogue into roles and synthesis segments. |
| `web/` | Static HTML, CSS and JavaScript interface. |
| `scripts/build_dialogue_manifest.py` | Reads game and mod sources and builds the manifest and report. |
| `scripts/run_voice_studio.ps1` | Checks the port, configures local caches, refreshes the manifest and starts Uvicorn. |
| `translations/pl_PL/dialogue-overrides.json` | Tracked manual Polish corrections, exclusions and silence markers. |
| `config/project.example.toml` | Example configuration without private paths. |

## Requirements

- Windows with PowerShell and Python 3.11.
- Git to obtain the code. Git LFS is optional. FFmpeg is useful for manual audio work and is optional for normal startup.
- A local Planescape: Torment Enhanced Edition installation with Polish `dialog.tlk`.
- Local English WeiDU mod sources containing TRA/TP2 and audio.
- An NVIDIA GPU and compatible CUDA driver for the PyTorch configuration in `requirements-lock.txt`. First loading may download weights and compile VoxCPM2 optimizations.
- Local WeiDU at `.tools/weidu-v250/WeiDU-Windows/weidu.exe` to build the installer.

TTS dependencies are pinned in `requirements-lock.txt`. Test dependencies are in `requirements-test.txt` and do not require model weights.

## Configuration

Local configuration lives in Git-ignored `config/local.toml`. On first startup the launcher opens a game-folder picker and requests the English mod source folder. It checks `lang/pl_PL/dialog.tlk` and `chitin.key`, plus `setup-PST_AI_Voices.tp2` and `PST_AI_Voices/tra/en_US` in the mod folder. Each startup checks the saved game location and prompts for a valid folder if it is unavailable or lacks the TLK. The Game location dialog can also change the path during a session. Finish active jobs and restart the studio after saving to rebuild the manifest. Paths remain local.

To configure manually, copy the template:

```powershell
Copy-Item config/project.example.toml config/local.toml
```

Edit `config/local.toml` to point to the game installation and English mod root. `game.root` must contain `lang/pl_PL/dialog.tlk`.

```toml
[game]
root = "D:/Games/Planescape Torment Enhanced Edition"
language = "pl_PL"

[source_mod]
english_root = "D:/ModSources/EN"
revoiced_root = "../EN2/PST_Revoiced"

[paths]
models = "../models"
generated_audio = "../generated/audio"
manifest = "../manifests/generated/dialogues.json"
```

Relative paths are resolved from the configuration file directory. `source_mod.revoiced_root` points to the extracted PST Revoiced EE source folder (default `../EN2/PST_Revoiced`) used by the coverage comparison. `paths.models` can point to an absolute path on another drive. VoxCPM2 and Reverb keep their Hugging Face cache under `cache/huggingface`. OmniVoice and Whisper have separate subdirectories. The OmniVoice Python environment remains in `.tools/venvs/omnivoice/`. Configuration also supports the game, mod sources, manifest, generated audio and transcription model locations. Studio state, imported references and samples remain in the project directories listed below. Keep `config/local.toml` out of Git.

Change the shared model directory from **Local models** with **Change location**. The app checks that the existing folder is writable, saves it in `config/local.toml`, and requires a restart through the launcher. The old directory is left untouched. On startup, the launcher copies recognized assets from the project's default model directories when available; other custom locations must be copied manually or downloaded again. The Drama 3 W4A8 runtime and weights remain under `.tools/drama3-pytorch-bench/ComfyUI` and are not moved by this option.

## Installation and startup

1. Create the project environment:

   ```powershell
   python -m venv .venv-voices
   .\.venv-voices\Scripts\python.exe -m pip install --upgrade pip
   ```

2. Install the matching CUDA PyTorch build and pinned dependencies:

   ```powershell
   .\.venv-voices\Scripts\python.exe -m pip install torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu128
   .\.venv-voices\Scripts\python.exe -m pip install -r requirements-lock.txt
   ```

   See the main [README](../../README.md) for Hugging Face cache and Triton details.

3. On first startup, choose the game and mod folders or create the local configuration manually.
4. Start the studio:

   ```powershell
   .\scripts\run_voice_studio.ps1
   ```

   Optionally pass a starting port such as `-Port 8765`. The launcher checks that port and the next 99, validates the manifest cache, rebuilds only when sources change or generated outputs fail integrity checks, and prints the actual local address. Force a rebuild with `python scripts/build_dialogue_manifest.py --force`.

5. Open the printed address, normally http://127.0.0.1:8765.

Stop the server with Ctrl+C in PowerShell. `Start Voice Studio.bat` delegates to the same launcher.

### First model load

Select and load the engine in the runtime panel. The interface works before loading, and generation can load the selected engine automatically. First loading may download weights and compile VoxCPM2 optimizations. Weights are managed under `paths.models`. On first startup after an update, the launcher copies known TTS repositories to `models/cache/huggingface`, Whisper to `models/asr/whisper-large-v3-turbo`, and existing OmniVoice, adapters and voice files to their respective directories. It verifies copies by SHA-256 and leaves sources unchanged. Complete destinations are preserved. When the destination is incomplete and the old copy is complete, the incomplete copy is kept as `.models--…incomplete-backup-…` under the hub directory. The valid copy becomes active. After verifying the model, this backup can be removed manually. Other destination conflicts are not overwritten automatically. Triton compilation cache remains in `.tools/`.

One TTS engine is active at a time: VoxCPM2, Reverb-TTS, OmniVoice, Drama 3 Q3_K_S, Drama 3 Q4_K_S or Drama 3 W4A8. Q3/Q4 use local `audio.cpp`; W4A8 starts pinned ComfyUI/PyTorch in an isolated environment. Whisper is a separate ASR engine. Switching TTS engines releases the previous model. If a voice reference has no transcript, Whisper runs before synthesis. Because it shares the GPU, a loaded TTS model is unloaded first and may be loaded again after transcription.

## Local models and adapters

The Local models view shows status, paths and operations for VoxCPM2, Reverb-TTS, OmniVoice, Drama 3 variants and Whisper. Opening it does not load weights. TTS engines share one active engine, while Whisper serves recognition.

VoxCPM2 and Reverb weights use the shared Hugging Face cache under `models/cache/huggingface/hub/`. Removal uses the library revision registry and preserves blobs used by other models. Whisper weights are managed under `models/asr/whisper-large-v3-turbo`. OmniVoice weights and LoRA adapters live under `models/tts/omnivoice/` and `models/tts/omnivoice-adapters/`. Its Python environment stays in `.tools/venvs/omnivoice/`.

Drama 3 Q3_K_S and Q4_K_S use GGUF weights and the local `audio.cpp` server. Drama 3 W4A8 uses weights and codec in an isolated ComfyUI/PyTorch environment; these files are separate from the shared model directory. See the [W4A8 guide](drama3-w4a8.md) for requirements, paths and relocation. Moving W4A8 weights does not move the runtime environment.

Removal requires path confirmation and an idle model. Removing OmniVoice also removes its adapters and active selection while preserving its Python environment, voice samples and generated audio. Whisper removal is available only for the managed directory.

Import OmniVoice LoRA adapters as ZIP files up to 128 MB containing `adapter_config.json` and `adapter_model.safetensors` for `k2-fsa/OmniVoice`. Choose one global adapter or the base model. VoxCPM2 also supports LoRA import and selection in its adapter controls. Unload the corresponding model before changing or removing an adapter. The selection applies on the next load and does not alter base weights.

## Data and persistence

| Data | Default location | Tracked in Git |
| --- | --- | --- |
| Local paths | `config/local.toml` | No |
| Manifest and report | `manifests/generated/` | No |
| Selections, review state, profiles and settings | `manifests/generated/studio-state.json` | No |
| Model timing and job statistics | `manifests/generated/runtime-stats.json` | No |
| Local voice references | `models/voices/` | No |
| Imported and generated voice samples | `generated/voice-samples/` | No |
| TTS dialogue audio | `generated/audio/` | No |
| WeiDU packages | `generated/packages/` | No |
| English mod and game sources | `EN/`, local game installation | No |
| Manual translation corrections and exclusions | `translations/pl_PL/dialogue-overrides.json` | Yes |

Browser state includes the active tab, filters and active job ID. The server saves working state in `studio-state.json`. Active generation jobs are held in process memory, so refreshing the browser restores progress while a server restart interrupts generation. Completed audio remains on disk. Package jobs have persistent status and can be inspected after a refresh.

Back up configuration, generated data, voice references and source files privately outside Git. Ignored files are not backed up by the repository.

## Using the interface

1. **Dialogues** has an in-workspace switch between project dialogue and EN2 texts. Project dialogue uses the shared roster, filters, selection, generation, playback and approval flow. EN2 keeps grouped filters for dialogue, journal, quests, descriptions and other text, plus TLK compatibility checks and a generation queue backed by the shared voice profiles and sample library.
2. **Voice settings** provides reference selection, pronunciation and style controls, sample generation and trimming.
3. **Voice library** contains imported and generated samples assigned to characters. Preview and activate a sample.
4. **Audio files** provides paginated libraries for generated NPC/Narrator lines and Nameless One responses, with filters and playback. Voice references and EN2 source audio stay in separate views, linked from this module.
5. **Local models** provides installation, status, paths, validation, weight removal and adapter management.
6. **Hybrid dubbing** provides a separate library of lines with Polish game dubbing, local recognition, status and character filters, readiness checks, a serial queue and manual review of original and AI segments.
7. **Build mod** provides audio source or version selection, readiness, release metadata, local compilation and artifact history.

The **Nameless One** player-response view opens from a button in **Dialogues**; it is not a top-level studio tab. It shows player choices from game DLG files, Polish and English text, speaker and dialogue context, voice samples, filters and counts for the active engine. Generate one reply or a selection, cancel a queue, play and approve a specific version, or remove generated files. Uncertain speaker attribution, strings shared with NPCs and text containing variables are blocked from synthesis and export until resolved. If the selected reference has no transcript, the app transcribes it with local Whisper and saves the result before synthesis begins; the transcript is also available for manual editing.

The EN2 scope has its own list and profile selector, but uses the same voice profiles, active references and sample library as the rest of the studio. The selected profile is used for the EN2 queue; an individual EN2 recording can also become that profile's active reference. Each STRREF also shows the active Polish project audio, regardless of which profile generated it. In a full release, approved entries with matching TLK text and no STRREF conflict are included: dialogue goes into a dialogue component, while manually classified journal, quest, examine, biography, bestiary, item and spell text goes into a separate read-aloud component. That component uses the bundled PST:EE Forever runtime and `VT<decimal STRREF>.WAV` files; installing Forever separately is not required. The runtime targets PST:EE 3.2.2.0 x64. The launcher installs it without reading or hashing `Torment.exe`, backs up the loader files and settings, then restores them on uninstall. The package includes the GPL-2.0-or-later license and a compressed archive of the complete corresponding source at the pinned upstream commit.

In Hybrid dubbing, select lines, check the preflight report and monitor the queue. It handles up to 250 lines sequentially and saves state locally. After a server restart, the current line restarts from the beginning. Transcription and segmentation require manual confirmation. Listen to and explicitly activate the candidate, then approve it through normal audio review.

The EN / PL button switches the interface language and remembers the choice in the browser. Dialogue text, character names, transcripts, logs and user input remain unchanged.

### Selecting dialogues

- Choose a character or group from the roster.
- Search Polish or English text, character names or StrRef.
- Filters include missing Polish text, long ResRefs, missing audio, audio awaiting review and approved audio.
- Select page affects only visible results. Select whole character includes all eligible canonical lines for that character, regardless of page or filter. Clear selection removes all selections.
- Generation selection is separate from audio approval. Excluded lines and silence entries do not go to TTS.

### Missing Polish text

Source text comes from the Polish TLK. If it is empty or a placeholder, enter a working translation in the dialogue card. Saving applies to the StrRef and all lines sharing it. Editing text invalidates approval of existing audio. Generate and review it again, or exclude the entry from the package. Local corrections and exclusions are saved in state. Project corrections can be tracked in `translations/pl_PL/dialogue-overrides.json`.

Pronunciation rules provide a spoken form globally or for a specific character. The TTS preview shows the result without changing the game translation. Rules can also be listed, added and deleted through the API.

### Audio status and approval

- **No audio** means no file exists for the line.
- **Awaiting review** means saved audio has no approval.
- **Approved** means a recording was manually accepted.
- **Generating / queued** means the line belongs to an active job.

Text, reference, voice settings or engine changes can make audio stale and require regeneration. Individual and bulk approval skip missing, stale or generating audio. Approval can be revoked.

### Voice profiles and library

Each character and the narrator have an active reference. It can come from the mod, a user file or a library sample. WAV, OGG and FLAC up to 50 MB are supported, with a maximum duration of 10 minutes, 8–96 kHz sample rate and 1–2 channels. Library import normalizes audio to local PCM WAV. Direct reference assignment preserves the source format.

The library shows samples for the selected character and a shared list for all characters and the narrator. Preview and assign a shared sample without uploading it again. Shared assignment points to the existing file and preserves the recipient's profile settings.

Listen to a new sample and activate it to change the generator reference. Import alone does not change the active voice. Samples used by any profile cannot be deleted until the assignment changes.

Clean dialogue, mixed and uncertain classifications are text and metadata heuristics. They do not identify speakers acoustically. Listen before assigning a reference.

### Audio conversion and file quality

The Audio files view converts completed recordings without rerunning TTS. The NPC/Narrator library filters by character, group, StrRef, text and format. The Nameless One library in the same tab shows every WAV and OGG version separately, including size, active engine, freshness and approval status. Users can preview either format, activate a version, approve one or multiple current versions, delete versions and sidecar files, and convert selected WAVs to OGG. Selection is preserved across pages; filters include entries with or without OGG, and bulk actions report progress. Mod builds check for a valid current OGG variant first and otherwise use the active WAV/FLAC and convert it. Voice samples, original game audio and EN2 source files use separate catalogs linked from this module.

- WAV stores lossless PCM. FLAC is lossless and smaller. OGG Vorbis is lossy and can be substantially smaller.
- OGG quality trades file size for fidelity. FLAC quality changes compression effort only. Preserve the source rate or choose 48, 32, 24 or 22.05 kHz.
- Save settings sets format, quality and rate for new and regenerated files. Output settings do not change synthesis or invalidate the generation signature.
- The source-like preset sets OGG Vorbis, compact quality and 22.05 kHz. Future TTS output remains mono. Vorbis bitrate varies with content. Save the settings after choosing the preset.
- Conversion can activate a new version or replace the active file. Previous recordings remain as variants in both modes. Preview a variant and activate it again if needed.
- Recording versions allows individual selection, page-wide selection of inactive variants or a project-wide scan. Selection persists across pages. The interface restores running scan or deletion progress after refresh.
- The active file is protected. Activate another variant before deleting it. Deletion requires confirmation with file count and estimated size, then reports progress, reclaimed space and errors. It cannot run alongside generation, conversion or building.
- Input files are limited to 32 MB and five minutes. Oversized files are skipped with an error to limit memory use.
- Conversion shows progress, skipped and failed counts, and total input and output sizes. Stop between files. Conversion, generation and package building are mutually exclusive.

The package compiler reads WAV, FLAC or OGG and produces game resources. Repeated project-wide conversions that create versions retain additional audio copies.

### Trimming references

Choose a source recording or active sample, set start and end, preview the excerpt and save it as a new reference. The range must be 1–30 seconds. The original remains unchanged and the new file is WAV. Transcription is optional for VoxCPM2. Reverb-TTS requires the exact reference text and language.

## Generation and audio review

1. Choose a character or dialogue group and select lines.
2. Choose the TTS engine in the runtime panel.
3. Check active references for all characters in the selected lines. Supply exact transcripts and languages for engines that require them.
4. Set voice controls. Global quality steps are available in Voice settings. Character profiles may have their own timbre, pitch, accent, CFG and engine parameters.
5. Generate selected lines. The panel shows queue progress, completed lines, tokens, elapsed time, ETA, current speed and recent logs.
6. Navigate to other views or refresh the tab. The client restores an active job. Keep the server running for the job to continue.
7. Listen and approve individual lines or the current selection/group. Errors remain in the job panel and logs.

Use Check pronunciation and quality on a dialogue card to compare saved audio with text using local Whisper and inspect basic signal issues. The first check may wait for Whisper to load. Recognition can be wrong. The report neither approves nor replaces audio. See [Polish audio quality](plan-polish-audio-quality.md).

The generator may skip technical notes, tags and temporary text markers that should not be spoken. The displayed and saved translation remains unchanged. Long lines are split into shorter chunks and joined into one recording.

Stop generation to cancel a job. The unfinished line is discarded and the final file is saved only after the whole line is complete. Earlier completed files remain.

### Monitoring and logs

Runtime statistics show available device, GPU memory, timing, TTS computation, file and error information. Some counters start with the server and others with the current model. The panel describes their scope.

The expandable generation logs show recent entries from a bounded in-memory server buffer. It includes selected generation messages and tqdm progress. It does not contain every CMD system message. Restarting clears the buffer.

The startup indicator animates estimated loading stages. Its percentage does not measure bytes or exact remaining time.

## Building the WeiDU package

Build mod shows included and excluded lines, missing Polish text and missing current audio. Choose active recordings, the latest recordings from a model, or a specific generation version. Per-model counts show saved and approved recordings. Readiness is evaluated for the selected source. Approved model recordings must match the current text.

Building becomes available when included StrRefs have the required text and audio and ResRefs do not conflict. The local WeiDU executable and built launcher are required only when the bundled installer option is enabled. The compiler checks missing text and audio, different text for the same ResRef, collisions after shortening names, unsupported long ResRefs without explicit mappings, and the local WeiDU executable and launcher when selected.

The ZIP in `generated/packages/` contains the WeiDU module, Polish TRA, matching audio assets and a `README.txt` linking to the issue form. By default it also includes `PST_Voices_Launcher.exe` — a graphical launcher with a Rust/Tauri backend and an HTML/CSS/JavaScript interface — and `launcher-manifest.json` with the scope, version and component list. The launcher bundles the WeiDU engine, checks `chitin.key`, the Polish `dialog.tlk` and mod payload, writes `setup-<mod>.exe` on install and runs WeiDU with the selected components. Build the binary locally with `scripts/build_mod_launcher.ps1`; it writes `.tools/mod-launcher/PST_Voices_Launcher.exe` and requires Microsoft Edge WebView2 Runtime, Rust via rustup, Node.js, and WeiDU in `.tools/weidu-v250/WeiDU-Windows/weidu.exe`. Clear **Include graphical mod installer** to build a version without an executable. Its README provides installation steps and links to the official [WeiDU site](https://weidu.org/) and [WeiDUorg/weidu source repository](https://github.com/WeiDUorg/weidu): extract the ZIP into the game folder, download `weidu.exe`, place it beside `setup-PST_PL_Voices.tp2`, rename it to `setup-PST_PL_Voices.exe`, and run it. PCM WAV input is converted in bounded chunks to mono Ogg Vorbis at 22.05 kHz under the required `.WAV` extension, avoiding a full decoded-file allocation in memory. Set a semantic version and describe changes before building. The **Nameless One responses** component does not assign audio to reply TLK entries; it patches `UI.MENU` so clicking a response plays its `PN` plus six-digit hexadecimal STRREF ResRef, looked up directly by the response STRREF in `dialogTable` (duplicate text cannot select another reply's recording). The **Nameless One in-game speaker buttons** option adds an optional experimental `>` preview button beside responses using the same map; it requires the response component and a compatible `UI.MENU`; another mod's changes may prevent the patch from applying. Verify in a separate PST:EE copy. The separate **Dialogue STRREF switch** option adds `STRREF +` and `STRREF −` buttons to the dialogue window. They call `C:StrrefOn()`/`C:StrrefOff()` and toggle numbers for NPC and Nameless One lines across every package scope. The patch requires a compatible `UI.MENU`; verify it in a separate PST:EE copy. Release history, full ZIP archives and SHA-256 checksums are saved locally. Each manifest includes version, line scope and checksums.

An Update release is also a complete standalone installer. It records the base version as release history. TP2 keeps the name and order of the four core components so WeiDU can recognize existing installations; optional dialogue tools are appended after them. Users can move directly to the chosen version. The launcher detects an existing installation in `weidu.log`; reinstalling removes the old mod version and installs the selected components cleanly. The application creates a download and never runs the installer or modifies the game directory. The build panel shows its stage, current StrRef and up to 80 log events. Text, exclusions and source audio snapshots are compared to prevent inconsistent archives. Release history checks whether each ZIP exists, its manifest can be read, and manifest-declared files are present with the recorded sizes. It does not extract audio or recompute every member checksum during display. A **Delete release** action removes the selected history entry and ZIP after confirmation. Test the installer on a game copy and respect rights to source materials.

Choose one of three **Mod scope** options: **Characters + Nameless One**, **Characters only**, or **Nameless One only**. Each scope has separate automatic version numbering, and you can enter a version manually. Updates must use a base release from the same scope. The character scopes have separate WeiDU IDs (`PST_PL_Voices` and `PST_PL_Characters`); Nameless One has its own (`PST_Nameless`). The Nameless One scope contains only current, approved responses for the selected source, its own TP2 and optional EXE installer. The Nameless One component patches response clicks in `UI.MENU` so clicking a choice plays the matching recorded response. **Add speaker buttons** adds an optional experimental `>` preview button beside responses; both require a compatible `UI.MENU`.

## API

The interface and local tools use the REST API described in the [API reference](api-reference.md). Swagger UI and ReDoc are disabled.

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/runtime
```

Mutating requests require a local Origin with the same host and port. Requests from outside loopback are rejected.

## Reporting dubbing issues

Mod users report playback issues through the public [GitHub Issues form](https://github.com/blodytrav3l3r/planescape-torment-polish-voices/issues/new?template=audio-bug.yml). Voice Studio and other tools are not required. Choosing an issue type and writing a short description is enough; STRREF, game/mod versions and screenshots are optional. See the [issue reporting guide](reporting-audio-issues.md).

## Security and privacy

- The server binds to 127.0.0.1 and has no login or user system. Use it for a local computer session.
- Do not bind to 0.0.0.0, create public tunnels or forward the port. Origin checks help protect against cross-origin requests and do not provide authentication.
- Do not commit local configuration, game/mod sources, generated audio, voice profiles, `manifests/generated/` or `models/`.
- Logs may contain character names, StrRefs, dialogue text and local environment details. Keep them private.
- Store backups of state, configuration and references in a private encrypted location.

## Tests and CI

Backend/API tests:

```powershell
py -3.11 -m venv .venv-tests
.\.venv-tests\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv-tests\Scripts\python.exe -m pytest --quiet --tb=short
```

Use the same interpreter for installing dependencies and running tests. `python-multipart` is pinned in the test requirements. A separate environment avoids mixing system and project Python.

JavaScript syntax check:

```powershell
node --check web/app.js
```

Tests in `tests/` cover API and package logic, VoxCPM2 loading optimization and TTS text cleaning. They do not load models or require a GPU. The GitHub Actions application workflow runs pytest and frontend syntax checks. A separate workflow publishes only the static `promo-site/`.

For local in-game audio checks on Windows, use the [game audio capture tools](game-audio-test-tools.md). The recorder captures WASAPI loopback output and the report lists active signal intervals.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Launcher reports missing `.venv-voices` | Create the Python environment and install dependencies using the installation instructions. |
| Manifest cannot be built | Check `config/local.toml`, the game installation, Polish TLK and EN mod sources. Run `python scripts/build_dialogue_manifest.py` for the builder error. |
| Panel does not open on port 8765 | Use the address printed by the launcher and check that the server is running. |
| Generation active or server logs endpoint returns 404 | Stop the old server, start from the current repository and refresh the browser. |
| Model fails to load or CUDA is missing | Check the NVIDIA driver, PyTorch CUDA build, terminal logs and runtime status. Initial downloads and compilation can take longer. |
| Reverb refuses generation | Enter the exact active reference transcript and select its language. |
| Reference audio cannot load | Use valid WAV, OGG or FLAC up to 50 MB, 10 minutes, 8–96 kHz and 1–2 channels. |
| Approval skips selected dialogues | Only eligible saved audio is approved. Generate missing results and listen again. |
| Package build is blocked | Read readiness, complete text and audio, resolve ResRef conflicts or exclude the line. Check WeiDU installation. |
| State reports invalid JSON | Preserve a diagnostic copy and restore the latest private `studio-state.json` backup. It may contain settings and working status. |

## Further reading

- [Studio workflow](voice-studio.md)
- [API reference](api-reference.md)
- [Game audio capture tools](game-audio-test-tools.md)
- [Voice cloning research](research-voice-cloning.md)
- [VoxCPM voice controls](research-voxcpm-voice-controls.md)
- [WeiDU packaging audit](research-weidu-audio-packaging.md)
- [Publishing the promotional site](promo-site.md)
