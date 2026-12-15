# OmniVoice and model management plan

The goal is to add OmniVoice as a local TTS engine alongside VoxCPM2 and Reverb, with clear model file management: installation, paths, validation, deletion, and reinstallation. The project is local and noncommercial. OmniVoice should be available without additional application feature restrictions.

## Scope

- Add OmniVoice as a selectable dialogue engine alongside VoxCPM2 and Reverb. Preserve the default engine and outputs of other engines.
- Provide downloads from the official source and manual placement in the same directory. Synthesis runs locally after installation. Check file completeness and version before reporting readiness.
- Show status, version, size, and exact paths for the model and dependencies. The agreed weights directory is `models/tts/omnivoice/`.
- Allow safe deletion and reinstallation without affecting other engines' files.
- Expose documented OmniVoice modes: dialogue generation, reference cloning, voice design from a description, and nonverbal tags.
- Mark Polish voice design as experimental. Automatic emotion control requires separate verification.
- Follow the application's UI rules for shared controls, hierarchy, 8 px spacing, responsive layouts, and distinctions between engine, model, reference, and active character voice.
- Verify Polish quality, dependency compatibility, file operation safety, performance, and regressions in existing engines.

## Application state at the time of planning

- [TTS adapters](../../app/tts_engines.py) isolate VoxCPM2 and Reverb APIs. The [server](../../app/server.py) registers engines, saves the selection, and manages one active model and loading/generation locks.
- The application uses a shared Hugging Face cache in `.tools/huggingface`. OmniVoice receives a separate directory. Deletion must preserve the cache and other engines' files.
- The current generation contract expects one waveform. OmniVoice returns a list of 24 kHz waveforms. The adapter must validate the result, select the appropriate waveform, and normalize it for the pipeline.
- The separate Whisper manager provides progress and status patterns for the UI. It does not currently safely delete TTS models.
- Voice design is tied to VoxCPM2 at this point. Adding an engine to the list alone cannot expose voice design. It requires a separate adapter and UI path.

## Agreed decisions

- **Use:** The mod is local and noncommercial. OmniVoice is available for generation without technical feature restrictions.
- **License:** OmniVoice code is Apache 2.0 and the model card lists CC-BY-NC for weights. UI and documentation retain attribution, noncommercial weight licensing information, and the model card's warning about unauthorized voice cloning. The plan does not assume commercial use or weight distribution. [Official model card](https://huggingface.co/k2-fsa/OmniVoice) · [Assessment and sources](research/omnivoice-assessment.md).
- **Files:** Weights and required model files go in `models/tts/omnivoice/`. The Python environment is separate from VoxCPM2 and Reverb. Its location is to be determined and deleting weights must preserve it.
- **Installation:** Download from the official source or manually place files in the directory. After completeness validation, operation is local.
- **Modes:** Generation, reference cloning, voice design, and nonverbal tags are available. Polish voice design is marked experimental. Automatic emotions are subject to verification.
- **Incomplete files:** Show specific missing or damaged files, block loading, and preserve the files. Offer deletion only after confirmation.
- **Deleting a loaded model:** Block deletion during generation. After the job ends, request confirmation, unload OmniVoice, and delete only its weights directory. Keep the engine selected with Model not installed status. Do not silently switch engines.
- **Process:** OmniVoice runs in a separate Python process and environment. The main application controls jobs and coordinates GPU use.
- **Reference transcription:** If an active sample lacks a transcript, local Whisper proposes text for listening, correction, and confirmation. Without Whisper, users enter it manually. Unconfirmed ASR output must not be used as the reference transcript.
- **Voice design language and quality:** Voice descriptions are in English and sample text in Polish regardless of UI language. Use the character's existing quality settings without new quality controls. Save parameters with the sample without changing the character settings.

## Proposed architecture and workflow

### 1. Model management

- Separate weights and tokenizer in `models/tts/omnivoice/` from the isolated Python environment, for example `.tools/venvs/omnivoice/`. Deleting weights leaves the environment intact.
- Pin the official model revision and required dependencies. Show revision, source, size, and files required for readiness. The main checkpoint and audio tokenizer are required. Whisper/ASR remains separate.
- Download into staging, report progress for each component, validate required files, and publish the installation as ready only afterward. Failure or interruption leaves files incomplete and blocks loading.
- Manual installation ends with Check files. Report missing or invalid files and paths. Never run arbitrary code found in the folder.
- The model panel shows weight and environment paths separately, status (missing, incomplete, ready, loading, in memory, error), revision, size, and disk space. Actions include download, check, load/unload, show folder, and delete.
- Restrict deletion to the canonical managed OmniVoice directory. Confirmation shows the exact path and space to be freed. Reject paths outside the directory and symlinks/junctions pointing outside it.
- Hybrid dubbing's offline mode sets Hugging Face offline variables in the server process. Downloads must run explicitly in the installer with controlled network access. The installed worker loads local files only.

### 2. Worker and engine integration

- Add a supervised worker using a separate Python interpreter. The main server controls startup, status, loading, generation, cancellation, unloading, and shutdown.
- Communicate over private local IPC only. The worker must not expose a network-accessible service. Choose the IPC transport during implementation.
- Generation requests carry operation type, text, parameters, local reference path, and transcript. Responses carry audio file/waveform, sample rate, metadata, errors, and progress.
- A shared scheduler prevents concurrent GPU use and allows at most one active TTS engine. Switching engines unloads the previous model before loading another.
- Normalize OmniVoice output to the single waveform required by the pipeline, explicitly convert 24 kHz to the target output format, and preserve timings, statistics, tokens, fingerprints, and generated-file `engine_id`.
- A crash, timeout, or worker exit must stop the affected job with a clear error, release locks, and allow restart. Do not fall back silently to VoxCPM2/Reverb.

### 3. Voice workflows and UI

- Add OmniVoice to the engine selector and runtime status. If weights are absent, keep OmniVoice selected and show installation. Generation remains unavailable until installation.
- Dialogues clone the active character reference using its language and transcript. Missing transcripts trigger a local Whisper proposal for approval, or manual entry if Whisper is unavailable. Save engine, model revision, and parameters with generated files.
- Extend sample design so OmniVoice can create a candidate from an English description and Polish text. Users listen, approve the text/transcript, and explicitly save the sample. Save its parameters without changing the character profile.
- Display and parse documented nonverbal tags in text, preserve them on save, and warn about tags unsupported by the selected engine. Avoid automatic emotion mapping from ordinary words without verified rules.
- Preserve existing UI layout and hierarchy. Put model management near engine status and reference/sample management in the voice library. Keep model weights separate from voice samples.

### 4. Local workflow diagram

```mermaid
flowchart LR
  UI[Interface] --> S[Application server and GPU scheduler]
  S -->|local IPC| W[OmniVoice worker · separate Python]
  W --> M[models/tts/omnivoice · model and tokenizer]
  W --> O[Audio candidate and metadata]
  S -->|missing transcript| ASR[Local Whisper]
  DL[Installer: explicit download or manual import] --> M
```

Network access is used only for explicit installation downloads. Synthesis, cloning, voice design, transcription, and playback work locally.

## Implementation and verification plan

1. **Worker and adapter contract:** Startup, status, IPC, errors/cancellation, 24 kHz waveform normalization, GPU scheduler, and contract tests without weights.
2. **Installer and validator:** Required file manifest, revisions, staging downloads, progress/cancellation, manual validation, paths, and error reports.
3. **Safe deletion:** Busy checks, confirmation, worker unload, path/link validation, weights-only deletion, and reinstallation.
4. **Dialogue integration:** Engine registration and selection, cloning from character samples, transcripts through Whisper plus confirmation or manual entry, metadata storage, and playback.
5. **Voice design and tags:** Candidate samples, English description and Polish text, character quality settings and parameter recording, experimental Polish label, nonverbal tags, and validation warnings.
6. **UI and documentation:** Engine/model status, locations, license/attribution, installation, import, validation, load/unload, deletion, and visual/responsive checks.
7. **Full verification:** Adapter and parser unit tests, worker lifecycle integration, UI scenarios, path/link/deletion tests, offline operation after installation, VoxCPM2/Reverb/hybrid ASR regressions, and timing and peak GPU memory on RTX 4090.

## Acceptance criteria

- Users can download or manually place all files. The application shows the exact path and never marks an incomplete installation ready.
- After installation, local load, generation, and playback work with network access disabled.
- OmniVoice weights can be deleted outside generation. The application shows the path, requires confirmation, unloads the model, and preserves the Python environment, Hugging Face cache, samples, and other engines' files.
- After deletion, OmniVoice remains selected with Model not installed status. Synthesis never silently switches engines.
- Lines, samples, and metadata preserve correct audio format/duration, voice source, engine, and model revision. VoxCPM2/Reverb outputs remain unchanged.
- Missing transcripts are proposed by local Whisper for confirmation or entered manually. Unconfirmed ASR text is not used for cloning.
- Voice design explains Polish quality limitations. Nonverbal tags remain visible, saved, and validated.
- Path manipulation, links, or manual import cannot delete files outside the OmniVoice directory or execute supplied code.

## Measurements before release

- Measure first and subsequent generation times, GPU memory, engine switching, and VRAM release on RTX 4090. Choose quality defaults by listening, without promising vendor benchmark speeds.
- Listen to a Polish control set: cloning from a Polish sample, voice design from an English description, nonverbal tags, and difficult short phrases including STRREF 706. Document results before making OmniVoice the default. VoxCPM2 remains default without a separate decision.

## Implementation status · 13 December 2026

- OmniVoice was added as the third local TTS engine with a separate worker and Python environment. Dialogue generation, reference cloning, voice design from an English description and Polish text, and documented nonverbal tags were integrated. VoxCPM2 remained the default.
- The installer adds pinned revision, progress and cancellation, manual file validation, atomic staging publication, path and size display, and confirmed weights-only deletion. Installation and deletion synchronize with loading and generation.
- Local Whisper transcript proposals require listening/correction and separate saving. Unconfirmed text is not used for cloning.
- Windows reparse point and safe worker path validation, timeouts, and worker termination on generation cancellation were added.
- Code verification at the time: full `pytest` suite **255 passed, 12 skipped**; Python and JavaScript syntax validation and `git diff --check` passed. Code and security reviews found no open blockers.
- **Still required after downloading weights on the target machine:** Trial offline loading and generation, listening to the Polish control set including STRREF 706, checking all nonverbal tags, and measuring runtime and peak GPU memory on RTX 4090. This implementation did not download weights or run the model, so quality and performance remain unconfirmed.
