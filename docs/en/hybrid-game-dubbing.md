# Local hybrid dubbing

This feature preserves words from the game's Polish recording and generates missing fragments using the TTS engine selected in the application. Standard VoxCPM2 and Reverb-TTS generation remains unchanged.

## Local ASR model

ASR uses Whisper large-v3-turbo through Transformers. In the **ASR Model** panel on the Hybrid Dubbing tab, the pinned model revision can be downloaded once to the default `models/asr/whisper-large-v3-turbo` directory. Download starts only on click, shows progress and can be cancelled. It requires about 1.62 GB of download space plus additional free disk space. After download, recognition runs locally and offline. Audio and text are never sent to external services.

The panel displays download, loading, running and memory-release states, the path, free space, errors and compute device. The model can be preloaded or released from GPU memory. Recognition automatically loads it if weights are present, and the panel refreshes during that work. The model is pinned to `openai/whisper-large-v3-turbo` and an approved source revision. Updates are never downloaded automatically.

The default path can be changed in `config/local.toml`:

```toml
[paths]
asr_model = "D:/Modele/whisper-large-v3-turbo"
```

Installing through the UI requires no manual file placement. Manual installation is also supported. The directory must contain model and processor configuration (`config.json`, `generation_config.json`, `preprocessor_config.json`), tokenizer files and `*.safetensors` weights. If a shard index is used, every file listed in `model.safetensors.index.json` must be beside it. Weights are not part of the repository.

Transcription sets Transformers to offline mode and loads with `local_files_only`. Audio remains in process memory; transcription and segmentation records are saved locally beside application state. They are never sent to external services.

## Hybrid Dubbing tab

The tab collects all lines with Polish game dubbing in one paginated library. Filter by recognition status, character and group, search by STRREF, ResRef or text, sort and select up to 250 items for the queue. A button on a dialogue card opens the same line in a new view.

Before adding a batch, the application shows a readiness check and reasons for skipping items. The queue processes one line at a time, displays progress by stage and persists its state locally beside the project state file. After a restart, interrupted items can be retried. The current line restarts from the beginning. The current line or entire queue can be cancelled.

## Workflow in line details

1. Expand **Preserve dubbing and fill gaps** and start local recognition.
2. Review the transcript and segments. For each fragment choose the original dubbing or AI. A game fragment requires correct time boundaries. Also select the narrator or character voice.
3. Save the segmentation as confirmed, then generate missing fragments. Long tasks show progress and can be cancelled between inference stages.
4. Listen to the separate candidate. Only **Use as active recording** creates a new variant. The original and previous recording are preserved. The new variant still needs normal audio approval before package use.

Transcription and alignment are suggestions. Proper-name pronunciation, noise, music and differences between dubbing and TLK text may reduce accuracy. If recognition detects original words absent from the Polish text, the UI shows them and blocks segmentation confirmation until the user listens and explicitly marks them as safe to omit. This prevents extra original words from disappearing silently. Segments must be reviewed before synthesis and candidates listened to before activation. Batch processing is available, while segmentation and audio activation remain manual decisions. Model benchmarking and external alignment remain separate parts of the plan.

Queue state and progress survive page refresh and server restart. An interrupted model call cannot resume midway after restart. The queue restarts the current line, while saved transcripts and confirmed segments remain available. Cancellation stops between model calls. An in-progress ASR/TTS call cannot be interrupted halfway.

## Data and security

- The client passes an ID known to the local manifest, never a file path.
- Transcription is available only for lines with assigned game dubbing.
- Audio duration and input size are limited, and invalid segment ranges are rejected.
- A candidate receives a checksum and a fingerprint of source and text. Changes to text, voice or source require a new candidate.
- Candidates are first created in a local working directory and enter the package only after activation, listening and normal approval.

Further benchmarking and development are described in the [hybrid dubbing plan](plan-hybrid-game-dubbing.md) and [local ASR model research](research/research-local-polish-asr-alignment.md).
