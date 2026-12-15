# Local ASR and alignment for Polish dubbing — proposal review

Checked on 13 December 2026 against model cards and official source code. The goal is to select components for transcribing Polish game recordings and aligning text to time without external services during application use.

## Source findings

- **Whisper large-v3-turbo** is a multilingual Whisper model with 809 million parameters and 4 decoder layers instead of 32 in large-v3. The model card describes faster inference with a small quality loss relative to large-v3, and lists MIT and 99 languages. It is a good first local benchmark candidate, but quality for Planescape dubbing must be measured on project data. [Model card](https://huggingface.co/openai/whisper-large-v3-turbo)
- **faster-whisper** supports CUDA with `compute_type="float16"`, `int8_float16`, and CPU INT8. It has a `local_files_only` option. Offline operation requires complete local weights, tokenizer/config files and offline settings. `word_timestamps=True` returns approximate word timestamps, so WhisperX is not the only option. [README](https://github.com/SYSTRAN/faster-whisper/blob/master/README.md), [initialization code](https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/transcribe.py)
- **WhisperX** currently selects `jonatasgrosman/wav2vec2-large-xlsr-53-polish` as its default aligner for `pl`. This confirms a Polish forced-alignment path, but the model selection alone does not establish quality on game recordings. [WhisperX code](https://github.com/m-bain/whisperX/blob/main/whisperx/alignment.py)
- **Parakeet TDT 0.6B v3** officially supports Polish, declares word and segment timestamps, and uses CC-BY-4.0. It is a useful comparison candidate that can provide timestamps without a separate aligner. The official card describes NeMo/Transformers execution, which must be weighed against dependency size and installation complexity.
  [NVIDIA model card](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3)

## Revisions to the proposal

1. Do not assume WhisperX is mandatory. Compare faster-whisper word timestamps, Parakeet timestamps and WhisperX forced alignment after text correction. Choose the most reliable option for actual clips.
2. Do not automatically fall back to large-v3 based only on low confidence. Noise, music, names and effects can reduce confidence, and a larger model may not resolve the issue. Use it for explicit, limited retranscription of flagged fragments, followed by listening.
3. Keep VAD optional and benchmark it. Check offsets against the original clip so silence removal does not shift segment boundaries. VAD should preserve breaths and quiet beginnings and endings needed for editing.
4. On an RTX 4090, start benchmarking with CUDA FP16 as in the faster-whisper example. Measure GPU memory, time and quality. Confirm the RTX 4090 and 24 GB VRAM on the target machine.
5. Forced alignment fits supplied text to a signal. It does not verify the text's meaning or truth, and successful alignment alone must not authorize keeping or cutting a fragment.
6. Parakeet has more restrictive distribution terms than MIT. Include CC-BY-4.0 attribution when distributing weights or the product. Record the exact revision/hash and license of any selected model with the application.

## Recommendation for the plan

Use `faster-whisper + Whisper large-v3-turbo` as the **first candidate**. Compare it on the same local dataset with Parakeet TDT 0.6B v3. Measure native word timestamps from both engines and WhisperX Polish forced alignment on corrected text. Keep large-v3 for manual retranscription of difficult clips.

Approve a choice only after comparing WER, omissions, proper names, word boundaries, false words in silence, time, memory and impact on TTS generation. Test offline operation with network access blocked and all models present locally. Do not download models automatically when transcription is clicked.
