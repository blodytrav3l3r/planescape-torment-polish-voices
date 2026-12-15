# Reverb-TTS assessment as an alternative engine

**Checked:** 2026-12-09
**Scope:** Reverb-TTS documentation and source code and integration with local Planescape Voice Studio. No model was installed or comparative listening performed during the assessment.

## Conclusion

Reverb-TTS is a good candidate for an **optional local engine** alongside VoxCPM2. It supports Polish, clones voices from short clips and can use English audio as a reference for Polish text. Published results are promising but do not prove that Polish character dubbing from English references will lack a foreign accent. First compare the same game lines by listening.

## Documentation findings

- The model supports seven languages, including Polish. Its examples generate Polish text with a cloned voice or preset; a voice may speak a language different from the reference, although it sounds most natural in its own language. English character reference plus Polish text is therefore supported, without a guarantee of accent removal. [README](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/README.md), [model card](https://huggingface.co/software-mansion/Reverb-TTS)
- A reference should contain about **3–10 seconds of clean speech from one person** with an accurate transcript. The docs warn that clips longer than 15 seconds degrade results. Mixed narration and dialogue, sound effects or inaccurate transcripts are especially risky. [Usage](https://huggingface.co/software-mansion/Reverb-TTS#usage)
- In the authors' Open TTS Leaderboard snapshot of 21 November 2026, Polish WER is **4.10% with a preset** and **4.73% with cloning**, second place in each table. Cloning is more relevant here. These are author benchmark results, not independent tests on Planescape dialogue. [Results](https://huggingface.co/software-mansion/Reverb-TTS#open-tts-leaderboard)
- The model has 297 million parameters plus 22 million in the codec decoder. Authors report high speeds, but the most impressive results use H200/RTX 5090 and batch size 32. No RTX 4090 single-line result was found, so measure locally before extrapolating. [Benchmarks and methodology](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/README.md#benchmarks)
- The Python API defaults to CUDA, Apple MPS or CPU. The application should explicitly require CUDA for this engine to avoid unexpectedly slow CPU execution. Variants include `fp32`, `fp16`, `int8` and `int4`; the default `int8` has about 307 MB of weights according to the model card. [API](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/reverb_tts/tts.py), [variants](https://huggingface.co/software-mansion/Reverb-TTS#safetensors)
- The package requires Python 3.10+, PyTorch and torchaudio 2.4+, Transformers 5.3–5.x, Hugging Face Hub 1.0+, SoundFile, NumPy and Verbalis. Its OS Independent classifier does not confirm full Windows testing. The project currently has PyTorch 2.11 and Transformers 5.27 within the declared ranges. Check dependencies and decoder download in an isolated Windows environment. [pyproject.toml](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/pyproject.toml)
- Package code uses Apache 2.0, while **model weights use CC BY-NC 4.0**, limiting them to noncommercial use with attribution. Treat these licenses separately. Distribution of fan audio or the mod and the legal status of game materials require separate review. The code license does not settle those questions. [Code license](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/LICENSE), [weights license](https://huggingface.co/software-mansion/Reverb-TTS#license-and-acknowledgments)

## Implications of the application code

The current integration is not yet a general TTS interface:

- `app/server.py::load_voxcpm()` loads only `openbmb/VoxCPM2`, requires CUDA and uses `local_files_only=True`.
- `generation_options()` builds VoxCPM2-specific parameters (`inference_timesteps`, `cfg_value`, `retry_badcase`, `reference_wav_path` and `prompt_text`). Reverb first creates a voice from a file and transcript (`tts.voice(..., language=...)`), then generates text in the target language.
- `tracked_generate()` and WAV writing use `model.tts_model.sample_rate`; Reverb exposes `tts.sample_rate` and returns audio samples through its own API.
- Generation splits a line into narrator and character voices. Preserve this, supplying each Reverb segment with the correct clean voice and reference language/transcript.

Adding a choice requires an engine adapter covering loading/unloading, voice references, generation, sample rate, device and model-specific settings. Switching engines should release the previous model from GPU memory. The UI should not imply that VoxCPM2 sliders affect Reverb.

## Proposed test before integration

1. Install Reverb in a separate project environment or pinned dependency set without changing the VoxCPM2 environment.
2. Prepare short English clips of 3–10 seconds for two or three characters. Listen for cleanliness and correct the transcript word for word.
3. Generate the same Polish reference set, with narrator and character speech separately, difficult Polish sounds, numbers and punctuation.
4. Compare pronunciation, accent, timbre, emotion, generation time and GPU memory with the current VoxCPM2.
5. If character voice quality is good, implement engine selection and model-specific settings as a pilot, retaining the ability to return to VoxCPM2.

**Recommendation:** Run the pilot. The smaller, potentially much faster engine supports Polish and cross-language cloning. The final choice should depend on listening to English-reference to Polish-output samples, since benchmark WER measures transcription errors and does not establish accent removal or acting quality.

## Integration in Planescape Voice Studio

The application code now supports Reverb-TTS alongside VoxCPM2:

- Select the engine in the status panel. Changing the selection safely unloads the current model first, keeping at most one model in GPU memory.
- Reverb loads FP16 safetensors with explicit `dtype=torch.float16` on CUDA and pinned weight revision `v1.0.0`. The first start downloads weights and the decoder to the local Hugging Face cache.
- Voice profiles store the reference language. English mod sources use `en`, generated Polish samples use `pl`, and the language for a custom upload can be selected in the profile.
- Reverb uses sampler settings `steps`, `speed` and `remasking`. VoxCPM2 CFG, timbre/style instructions and retry controls are hidden because Reverb does not support them through its public API.
- Reverb requires a transcript before generation. Encoded references are cached while the model is loaded, keyed by path, file metadata, transcript and language.
- WAV format, ResRef names and WeiDU compilation remain shared between engines.

Dependencies `reverb-tts==1.0.1` and `verbalis==0.1.1` were added to requirements and installed in `.venv-voices`. Package imports, syntax and dependency checks passed. Model weights had not yet been downloaded or run. The first load requires Hugging Face access; generation and comparative listening still require local verification.
