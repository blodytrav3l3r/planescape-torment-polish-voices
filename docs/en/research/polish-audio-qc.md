# Local quality control for Polish TTS audio — research

## Conclusion

Do not add a second ASR model or a new audio pipeline. The application already has local Whisper `openai/whisper-large-v3-turbo` running through Transformers, a loader in `app/hybrid_dubbing.py` with `local_files_only=True`, and a separate lifecycle in `app/asr_runtime.py`. It also has `soundfile` for WAV reading and writing and existing Polish line tests. The smallest change is to use this ASR as an optional quality check for a generated candidate, presenting warnings and comparisons for user review without automatic approval.

## Verified sources and limits

- [Whisper](https://github.com/openai/whisper) describes multilingual recognition and identifies its code and weights as MIT. The [model card](https://huggingface.co/openai/whisper-large-v3-turbo) lists MIT and 99 languages. Polish support does not guarantee accurate transcription of a particular line or good WER on synthetic voices.
- [Transformers offline mode](https://github.com/huggingface/transformers/blob/main/docs/source/en/installation.md) requires files to be downloaded in advance. `local_files_only=True` loads only local files or cache. The existing runtime explicitly downloads the model; inference should work offline. Do not introduce hidden downloads into generation.
- [JiWER](https://github.com/jitsi/jiwer) provides WER, CER and text edit alignment and declares Apache-2.0. Upstream exposes `process_words` and `process_characters`; the project dependency uses RapidFuzz. This is an optional lightweight metrics module. A tested local algorithm could also calculate these values.
- [num2words](https://github.com/savoirfairelinux/num2words) supports `pl`, useful for number spellings. Its [COPYING](https://raw.githubusercontent.com/savoirfairelinux/num2words/master/COPYING) is LGPL-2.1. Do not copy or port its implementation without license analysis. A separate package can be used subject to LGPL obligations, but it is unnecessary for the ASR quality-control MVP.
- [SoundFile](https://github.com/bastibe/python-soundfile) is BSD-3-Clause and uses libsndfile, which binary packages may bundle under LGPL. The application already uses SoundFile. Preserve required license notices when distributing bundled libraries.
- [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) is MIT. Adding it separately is unnecessary if JiWER is added, since JiWER depends on it. Do not introduce both without a concrete requirement.

## Recommended implementation scope

1. After generating a candidate WAV with VoxCPM2, Reverb or OmniVoice, run quality control as a separate optional step using the already loaded local Whisper. Leave synthesis parameters and behavior unchanged.
2. Pass only the local candidate file to ASR, with language `pl`, transcription task and explicit decoder settings. Send no audio or text over the network.
3. Compare the ASR hypothesis with cleaned spoken input. Normalize conservatively and explicitly using Unicode NFC, case, punctuation and whitespace. Show numbers, abbreviations, inflected names and phonetic spellings separately. Do not normalize away real pronunciation errors.
4. Show the ASR hypothesis, WER/CER, missing, added or repeated words, and signal diagnostics such as peak/clipping, leading/trailing silence and empty or quiet files. WER/CER does not measure naturalness, emotion, timbre or voice similarity.
5. If ASR is unloaded or unavailable, mark quality control unavailable without blocking playback or normal approval. Allow the user to run it later without automatic synthesis retries.
6. Associate results with a fingerprint of text, engine, settings and audio. Mark results stale when any changes. Never replace or approve a file automatically.
7. Show the result beside candidate playback with clear status labels such as “matching”, “review” and “unavailable”. Display text differences as a listening aid.

## Criteria and risks

- WER can exceed 100% with many insertions. Minor punctuation should not inflate the metric, but Polish characters and words must not be silently removed.
- Whisper can confuse words in noise, music, sibilants, whispers, short lines, proper names and emotional speech. Do not reject or retry synthesis automatically based solely on a threshold.
- Clipping and silence measurements diagnose the signal, not acting quality. Derive thresholds from known good and bad project examples rather than arbitrary values.
- Do not default to five attempts or adaptive retry. This increases time and GPU use and risks unpredictable replacements. Any retry should be explicit, bounded and preserve variants.
- Check the lockfile before adding dependencies. An initial implementation may need only the existing ASR, conservative normalization and SoundFile. Add a pinned JiWER only after checking Python and lockfile compatibility if edit displays or WER require it.

## Project sources

- `app/asr_runtime.py` — download, status and loading of the pinned ASR model.
- `app/hybrid_dubbing.py` — local Transformers transcription with `local_files_only=True`.
- `docs/hybrid-game-dubbing.md` — model path, offline mode, lifecycle and local ASR limitations.
- `app/audio_storage.py` — existing SoundFile use.
