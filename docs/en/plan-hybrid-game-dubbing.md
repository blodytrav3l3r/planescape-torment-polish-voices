# Plan: preserve game dubbing and fill gaps with AI voices

**Status:** Local single-line and batch workflows are implemented. Model selection still requires a local benchmark.
**Goal:** For lines with Polish dubbing, preserve words already spoken, recognize them automatically, and generate only missing fragments with AI.
**Boundary:** Keep models, weights, and the sound of standard generation unchanged. Hybrid mode is a separate, explicit workflow.

## Product goal

Users should be able to enable **Preserve game dubbing and generate missing words** for a line. The application recognizes speech in the original file, shows its transcript and alignment with the Polish text, then assembles original and generated fragments in the correct order.

The original file remains unchanged. The hybrid result is a new audio candidate that users can listen to and approve. Approval is never automatic.

## Current application state

### Implemented in the first release

- Local Whisper large-v3-turbo adapter through Transformers, without downloading. It requires a complete `safetensors` model specified by `paths.asr_model`, defaulting to `models/asr/whisper-large-v3-turbo`.
- The dubbing card provides a transcript for review, editable source fragments, narrator/character roles, game fragment times, job progress, cancellation, candidate playback, explicit promotion, and working-file deletion.
- Transcripts are stored separately from mod text and TTS samples. Explicit promotion creates an active audio variant. Normal approval is still required before packaging.
- The API rejects changed words, unknown voices, invalid ranges, oversized jobs, and stale text/source/voice fingerprints. Data is saved atomically.
- The separate Hybrid dubbing tab provides filters, search, sorting, selection of up to 250 lines, pagination, queue preflight, and details. The dialogue card links directly to the same line in the new view.
- The persistent queue records progress locally and processes one line at a time. Users can cancel the current line or the entire queue and retry failed or interrupted items. After restart, the current line starts again; completed transcripts and approved splits are retained.
- The required test model is not included in the repository. Transcription requires a local installation. The interface displays its configured path.

### Remaining work

- Benchmark large-v3-turbo against Parakeet on a local manually annotated recording set.
- Compare aligners and VAD and select them if useful. The first release uses Whisper timestamps and requires manual correction.
- Produce a combined alignment accuracy/confidence report and listening tests on a controlled Polish recording set.

- `app/original_dubbing.py::original_sounds()` maps StrRef to the original ResRef from the Polish `dialog.tlk`, recovering the identifier from localization files when a mod has replaced the entry.
- `app/game_voices.py` locates and decodes WAVC/ACM resources to mono PCM WAV at 22.05 kHz. `/api/game-voices/{resref}/audio` provides playback without writing the unpacked original to disk.
- `app/game_voice_mapping.py` identifies the voice owner from CRE/DLG. It does not recognize spoken words or exact text boundaries.
- `app/voice_segments.py` splits text into narration and character speech, but does not align those fragments to original game audio.
- Dialogue generation currently synthesizes AI segments and combines them into one audio file. Protected dubbing excludes the line until the user permits replacement.
- At the time this earlier plan was written, the repository had no ASR/transcription service or word-to-audio alignment.

## Target workflow

1. **Select source:** Use the existing StrRef → ResRef mapping and decoder to retrieve the original.
2. **Local transcription:** ASR creates a draft Polish transcript with timestamps and confidence. `dialog.tlk` and project translations can help alignment, but cannot replace transcription. The recording may contain a different text version or only part of the line.
3. **Align with text:** Compare transcript words with the Polish line and Narrator/Character segments. Account for inflection, punctuation, translation differences, and repetitions. Send uncertain matches for manual correction.
4. **Split by source:** Show Game dubbing and Generate with AI fragments in order, highlighting their words and positions on the waveform.
5. **Correct:** Allow edits to the transcript, boundaries, and narrator/character assignment. Always offer original playback and a preview of the assembled result.
6. **Generate missing speech:** The selected engine synthesizes only text marked missing, using existing voice settings. Preserve segment synthesis logic and models.
7. **Assemble:** Arrange preserved game fragments and generated AI fragments in text order, with controlled pauses and short transitions that retain speech beginnings and endings.
8. **Listen and approve:** Label the candidate as hybrid and show the source of each fragment. Require normal listening review and explicit approval.

## Required additions

### 1. Local transcription service

- Add a separate ASR adapter such as `app/game_dubbing_transcription.py`, independent of VoxCPM2/Reverb and their parameters.
- **Default benchmark candidate:** Whisper `large-v3-turbo` through `faster-whisper`/CTranslate2, language `pl`, task `transcribe`, FP16 on supported GPUs. `beam_size=5` is a measurement starting point.
- **Fallback/comparison candidate:** Whisper `large-v3` for user-selected fragments or an explicit rule established after benchmarking. Do not automatically run it for every low-confidence result. A larger model may not resolve music, effects, or proper names.
- **Time alignment:** First measure word timestamps from faster-whisper and Parakeet. Separately compare them with WhisperX after transcript correction, using the Polish `jonatasgrosman/wav2vec2-large-xlsr-53-polish` model. WhisperX lists it as the default Polish aligner. Its quality on this game's dubbing and the need to ship it remain unverified.
- Run ASR as a separate local job. GPU FP16 is a starting point for measurement. Serialize ASR, alignment, and TTS to avoid memory contention. Keep CPU as a fallback or explicit option after measuring runtime.
- Benchmark optional VAD on silence, music, and effects. Check that offsets are preserved and quiet beginnings and endings are not cut.
- The decoder can provide PCM at 22.05 kHz. Convert explicitly to the model's required rate, 16 kHz for Whisper. Store offsets and map times back to the original audio. Convert times before cutting from the original.
- ASR should provide words and timestamps where supported. Before cutting, use the timestamp method selected in the benchmark, either native timestamps or forced alignment against corrected text. Allow boundary review. Omit a separate aligner if native timestamps meet the quality criteria.
- Return transcripts as **proposals**, with model version, language, runtime, and confidence.
- Benchmark at least `large-v3-turbo` and Parakeet on the same set. Measure WER, omissions, proper names, timestamp quality, runtime, peak memory, and TTS impact. Select the model from the results and evaluate WhisperX alignment separately.

#### Local and offline operation

- Install or select model, tokenizer, configuration, and aligner files from a local directory. Pin revisions and checksums. Do not download weights automatically during ASR startup.
- Enable library offline mode and pass local paths (`local_files_only` or equivalent). Test startup and transcription with networking blocked. A missing model must produce a clear installation error without contacting the Hub.
- Do not send audio, text, or telemetry to external services. If weights are not bundled, the installer must support supplying them from a local package or directory. Distribution depends on the model license.
- Avoid incomplete model directories. All inference and tokenization files must be present locally to prevent attempts to fetch missing resources.

### 2. Transcript alignment with audio and text

- Add comparison normalization for case, punctuation, spacing, and safe inflection variants. Preserve the original texts.
- Detect continuous matches and gaps, assigning ASR/aligner times. Identify narration, character speech, or both in the original.
- Do not assume quotation marks identify exact audio boundaries. Dubbing may contain a partial line, a different translation, or extra breaths and reactions.
- Show alignment confidence with reasons. Low confidence, differing order, or ambiguous repeated words block automatic final candidate creation while allowing manual segment correction.

### 3. Separate transcription and editing data model

Do not use the dubbing transcript as the voice reference transcript. These are separate concepts. Add local records associated with StrRef and ResRef:

- Transcript: text, language, ASR/manual source, model version, timestamp, confidence, and review status.
- Alignment: word range, start/end time, role/speaker, and game/AI/review status.
- Edit plan: ordered list of fragments with source, text, and timing.
- Audio candidate: assembled output path, original checksum, settings version, segment manifest, and listening/approval status.

Changes to text, transcript, boundaries, voice assignment, or the AI fragment profile invalidate only dependent candidates. They never delete or modify the game file.

### 4. Dialogue card and filters

- Add **Original dubbing · transcription and split** next to protected dubbing.
- Show ASR as text for review, distinct from the translation and mod text.
- Add a waveform marking game and AI fragments, individual playback, and a full preview.
- Offer Preserve original and fill gaps separately from Allow AI replacement. Original dubbing remains protected by default.
- Add filters for transcript review, uncertain alignment, ready to assemble, hybrid candidate for review, and approved hybrid audio.
- Show separate counters for transcription, segmentation, rendering, and approval. Error reports must identify the StrRef/ResRef and stage.

### 5. API and background jobs

Proposed operations:

- Start transcription for a line or selected batch.
- Retrieve status, percentage, and transcription log.
- Edit or approve the transcript and segment boundaries.
- Create or reconstruct a hybrid candidate.
- Approve, reject, or regenerate only AI fragments.

ASR has its own job type, progress, and cancellation. Long recognition must not block HTTP, dialogue lists, or TTS. The queue should limit concurrent RAM/CPU use and never run two ASR models simultaneously.

### 6. Security and performance

- Restrict inputs to known StrRef/ResRef entries in the local game index. Do not accept client file paths.
- Keep unpacked PCM in memory, limit audio size and duration, use timeouts, and control decoder output size.
- Cache transcripts by archive/clip fingerprint, model version, and configuration. Do not reprocess unchanged recordings.
- Do not share caches across game installations. Do not write text or extracted audio into tracked project files.
- Generate and assemble candidates in an application-controlled working directory, write atomically, and clean up after cancellation or failure.
- Original dubbing remains available from the archive and is never overwritten by AI output.

## Implementation stages

### Stage 0 — benchmark and representative sample

1. Collect a local set of short, long, clean, quiet, narrated, and mixed clips.
2. Prepare correct reference transcripts manually. Evaluate Polish names, inflection, hisses, laughter, and silence.
3. Compare `large-v3-turbo` and Parakeet on identical samples. Run `large-v3` only on difficult fragments as a manual retry/fallback. Measure WER, omissions, proper names, timestamp quality, runtime, memory, and TTS impact.
4. Compare word timestamps from both ASR systems with the Polish WhisperX forced aligner on manually reviewed transcripts. Alignment does not verify text truth: a model can align incorrect text and may omit timestamps for some words. Use the aligner in production only if benchmarking shows measurable improvement.
5. Measure VAD on/off with silence, SFX, music, and quiet speech. Reject settings that lose boundaries or shift times.
6. Test offline with networking blocked after preparing local weights. Confirm no dependency/model downloads or external calls occur.
7. Select the model version and thresholds that propose automatic alignment only. They must not approve audio.

### Stage 1 — transcription and correction

Add a local ASR job and a screen with text, timestamps, playback, and editing. Do not assemble or change packages yet. Quickly assess whether transcripts are useful.

### Stage 2 — line alignment

Add segmentation of original audio into present and missing text, narrator/character roles, confidence, and a waveform editor. Low confidence requires a manual decision.

### Stage 3 — hybrid candidate

Generate only missing AI fragments, combine them with unchanged game fragments, retain the manifest, and provide playback. Do not automatically replace active audio or approve the result.

### Stage 4 — batch work and mod package

Add batch transcription, queue filters, progress, recovery after failure, readiness reporting, and explicit selection of approved hybrid results for the package.

## Acceptance criteria

- ASR runs locally and preserves VoxCPM2/Reverb configuration and behavior.
- Transcription and alignment work offline with local weights. An incomplete installation reports an error without attempting downloads.
- Source transcripts remain separate from Polish TLK, draft text, and TTS reference transcripts.
- The card identifies original and AI-generated words and explains uncertain matches.
- High-confidence matches allow a hybrid preview. Low-confidence matches require correction.
- Assembly avoids repeated words and lost endings and preserves speaker order.
- Each result is a new candidate. Original dubbing and earlier audio remain available.
- Hybrid audio never enters the package without explicit approval.
- Batch processing provides progress, cancellation, recovery/error handling, and caching of unchanged clips.

## Test scope

- Unit tests: decoding and clip normalization, punctuation/inflection matching, repeated phrases, no speech, faulty transcripts, and confidence thresholds.
- Integration: STRREF → ResRef → PCM → ASR → alignment → AI fragment → WAV composition. Verify format, duration, silence, order, and source checksums.
- API contract: ASR jobs, status, cancellation, decoder errors, unknown IDs, audio limits, and cache version compatibility.
- UI: transcript and boundary editing, low-confidence views, filters, segment sources, and individual and full playback.
- Regression: standard AI generation still sends the same segments and parameters. Protected lines remain unchanged in standard mode. Hybrid mode is separate and explicit.
- Listening review of Polish names, mixed lines, short reactions, scenes with music/SFX, and recordings containing only part of a translation.

## Main risks

- ASR may confuse fantasy names, hisses, effects, and speech over music. Confidence and TLK text cannot replace listening.
- An original line may differ from the current translation or contain only a few words. Automatically matching entire sentences would be unsafe.
- Game/AI transitions may sound unnatural due to tempo, loudness, acoustics, and timbre differences. Preview, pause/gain correction, and listening are part of the MVP.
- ASR may compete with TTS for memory. Jobs must be limited and must not automatically initiate audio generation.
- Forced alignment can produce plausible timestamps for incorrect text. Run it after correcting the transcript and validate cuts by listening.
- WhisperX/aligner and Parakeet dependencies and weights may have different license and installation requirements. Pin versions, check licenses, and measure package cost before distribution.
- Preserving and distributing game voices and sounds requires local rights/license review. The plan covers processing the user's installation, with distribution of source files outside its scope.

## Proposed product decision

Preserve protected game dubbing by default. Give each line a separate **Fill missing text with AI while preserving the original** option. Automatic recognition and alignment should reduce manual work while keeping the transcript, source split, and preview visible before approval.
