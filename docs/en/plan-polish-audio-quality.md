# Local quality checks for Polish audio

## Goal

Help identify mispronounced, omitted, or repeated words and basic signal problems in generated lines. The checks remain local and advisory. They do not assess emotion or acting, approve recordings, or replace them.

## Current state at the time of writing

- The application uses local Whisper large-v3-turbo through Transformers, manages its installation and memory, and transcribes Polish audio.
- SoundFile is already used to read and write audio.
- Before implementation, the dialogue view lacked a way to check transcripts of saved Polish TTS audio.

## Implemented

1. A **Check pronunciation and quality** button on cards with generated Polish audio.
2. The `POST /api/audio/{line_id}/quality-check` endpoint accepts only a manifest line ID, never a file path.
3. Reuse the existing local Whisper model. If the model or file is missing, the API returns a clear conflict instead of downloading automatically.
4. Conservative WER/CER comparison ignores case and punctuation while preserving Polish diacritics. The report shows the transcript, suspicious differences, and repetitions.
5. Basic signal checks cover duration, sample rate, leading and trailing silence, and possible clipping.
6. Audio is limited to 16 MB, 60 seconds, and 48 kHz. Only one check runs per process. Additional requests receive 409 instead of waiting and accumulating data in memory. Results are discarded if the text or active file changes during analysis.
7. The interface updates only the relevant dialogue card. Editing text or regenerating audio removes the report from the current view.

## Decisions and limitations

- Reuse the existing Whisper model instead of installing Faster-Whisper as a second ASR system. The application already has the model, local operation, and a shared GPU lock.
- ASR output is a hint. Whisper may misrecognize correct pronunciation or miss an error. WER/CER do not measure naturalness or expression.
- Normalization does not rewrite numbers, proper names, or inflections. Such changes could hide incorrect pronunciation. Polish diacritics are preserved.
- Checks do not run automatically after every synthesis. ASR may take time to load and uses the GPU. Automatic seed/CFG retries and rankings based on WER are outside this implementation.
- The check runs synchronously in a local HTTP request, without a separate queue or cancellation. First use may wait for Whisper to load. The UI communicates this and disables other check buttons until analysis finishes.
- The check uses the existing ASR/TTS synchronization mechanism. Its result is temporary and is not a persistent project record.
- Library sources and licenses are described in the [research notes](research/polish-audio-qc.md). No new dependencies were added at this stage.

## Next steps after listening reviews

1. Collect a manually reviewed set of Polish lines, including difficult names, numbers, whispers, and sibilants.
2. Compare Whisper transcripts with listening reviews and establish warning thresholds. Do not treat WER=0 as automatic approval.
3. Consider a persistent report with an audio, text, and model fingerprint if needed for reviewing many recordings.
4. Only after benchmarking, consider an additional aligner, VAD, or controlled synthesis retries. Every retry must preserve previous versions and require listening review.
