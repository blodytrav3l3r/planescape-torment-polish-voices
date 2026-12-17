# Drama 3 GGUF pilot and integration plan

## Goal and boundaries

Check whether Q3_K_S and Q4_K_S improve Polish pronunciation, acting, and voice similarity compared with approved VoxCPM2 audio. Synthesis and analysis run locally. Existing audio, TLK text, and original dubbing remain unchanged. Drama 3 starts as a pilot and becomes an optional engine after listening review.

## Current runtime behavior

Generation starts the app-owned audio.cpp server on first use. The weights load once and stay in VRAM across dialogue requests. Each line is sent as a separate request to the same server. After five minutes without work, the server releases VRAM. Switching models or settings, cancellation, and app shutdown also release only the process owned by the app.

## Local verification

On 17 December 2026, a technical Q4_K_S smoke test ran on an RTX 4090 with the short line “Ty, cóż cię tutaj sprowadza?” and the STRREF 706 Hi-Fi reference. The server loaded the model in 17.64 seconds. Two synthesis requests took 3.89 and 2.07 seconds for 2.79 seconds of audio; the server PID stayed the same. Peak GPU memory was 23,293 of 24,564 MiB, and the Windows process peak working set was 25,289 MiB. This confirms process reuse on this machine, leaves about 1.2 GiB of VRAM headroom, and does not assess speech quality. A timer test confirmed unload after five idle minutes. The test audio stayed outside the project.

## Documentation findings

- The [GGUF model card](https://huggingface.co/Jmica/Drama-3-GGUF) lists 18.93 GiB for Q3_K_S and 22.91 GiB for Q4_K_S. Expert banks are quantized, other backbone matrices use Q8_0, and the codec uses FP16. V2 is the default revision with checkpoint 78e5ab7. V1 and V2 use identical filenames, so pin the full repository revision and file SHA-256.
- The [audio.cpp documentation](https://github.com/0xShug0/audio.cpp/blob/main/docs/models/fish_drama3.md) describes the experimental fish_drama3 backend, reference audio with transcripts, event tags, and sampling settings. It requires a build of the branch supporting Drama 3. A generic GGUF loader is insufficient. The author's Windows tests used a 96 GB GPU. Polish pronunciation and perceptual compatibility remain unverified.
- The [Fish Audio license](https://huggingface.co/fishaudio/drama-3/blob/main/LICENSE) permits personal use under specified conditions and includes additional commercial terms and hosting restrictions. Review obligations and rights to voices and game materials before publishing a package. Do not include weights in the application repository.

## 1. Inventory and references

1. Read STRREF, character, Polish and English text, and assigned ResRef from the dialogue manifest. Decode Polish game audio using the existing decoder. English text serves only as narrative context.
2. Recognize Polish dubbing with local Whisper. Store proposed transcripts and times separately from game text. Review word agreement, speaker identity, noise, music, and narrator presence. For mixed recordings, crop only confirmed character speech.
3. Select a clean Polish sample with an exact transcript for each character. Prefer natural complete sentences with varied phonetics and no music. Keep a separate narrator reference. Allow English samples as experimental alternatives, with an accent warning.
4. Separate timbre from performance. Retain the Hi-Fi sample ID, transcript, source, times, and confirmation. Whisper output remains a proposal for review.

## 2. Local integration

- Keep the Drama 3 adapter behind the common synthesis interface. Run the pinned `audiocpp_server` in one app-owned process, communicating only over loopback. Reuse its resident model across requests. Do not download during generation. Pin backend version, files, and configuration.
- Store models under `models/tts/drama3-gguf` in separate revision and quantization directories. In Local models, show paths, status, size, download progress and cancellation, checksum verification, and confirmed deletion. Do not delete the active model.
- Run one TTS session at a time. Release the previous session and GPU memory before switching. Measure actual peak VRAM/RAM, loading time, and generation time. Q4 may require moving some experts to RAM. Q3 also needs space for context, codec, and buffers. A 22.91 GiB file is not guaranteed to fit in 24 GB of VRAM.
- Check process health, timeouts, cancellation, errors, and crash cleanup. Never accept file paths from clients. Expose references in a controlled working directory.
- Start with one voice and short sentences. Use exact Polish text and reference_text with audio. Preserve diacritics. Apply project pronunciation rules only after checking their effect. Do not assume IPA support.

## 3. Performance and emotion

- Reuse existing narration/character segments and hints from `app/acting_cues.py`. Use only emotions clearly assigned to the speaker. Otherwise use neutral delivery.
- Introduce an engine capability map. Documented examples include [sighs] and [laughs]. Hissing, whispering, anger, and tempo require separate trials. Do not pass Polish markers or VoxCPM2 instructions directly. Check that tags are not spoken and do not displace words.
- Compare neutral delivery with one event. If words are omitted, retain the neutral candidate and flag the issue. Add laughter or hissing only when supported by the source.
- Preserve natural punctuation, inflection, and Polish numbers. Apply an explicit dictionary to difficult names. Change synthesis text only. Split long lines by sentence and role while preserving pauses.

## 4. Comparative pilot

1. Start with STRREF 706. Use the same line and verified Deion reference. Keep the best VoxCPM2 audio at `generated/voxcpm2-qa/STRREF-706-v8/STRREF-706-polish_accent_hifi.wav` as the baseline. Evaluate “Ty!” separately from the rest of the sentence.
2. Expand to at least 40 lines covering different characters, lengths, narration, hisses, whispers, proper names, and emotions. Include Polish game samples and lines without dubbing. Separate tuning and final evaluation sets.
3. Compare Q3 and Q4 with the same revision, reference, text, and seeds. Start with temperature=1, top_p=0.9, top_k=4097, text_chunk_mode=tag_aware, and text_chunk_size=128. Set frame limits according to length and context headroom. Change one parameter at a time. Keep all results from a limited number of trials on difficult lines.
4. Record backend version, model and reference hashes, settings, seed, timings, memory, and results. Offload or backend changes may affect output even with the same seed.
5. Conduct loudness-matched blind A/B listening. Rate pronunciation, accent, timbre, emotion, fluency, word accuracy, and artifacts on a 1–5 scale. Compare pairwise results. Select a variant by listening and cost, retaining Q4 as an option for difficult lines.

## 5. Quality control and hybrid dubbing

- Local Whisper and existing WER/CER comparison flag omissions, repetitions, and substitutions. Preserve Polish characters. ASR does not measure accent or emotion. Add checks for silence, clipping, cut endings, and excessive duration.
- For hybrid dubbing, retain original fragments after verifying times and words. Generate only missing segments. Match loudness and use short transitions without overlapping words. Listen to boundaries. Keep the original unchanged.
- Reports and candidates have fingerprints of text, source, voice, model, and settings. Mark them stale when inputs change. No result becomes approved audio automatically. Require listening and explicit promotion.

## 6. Interface and tests

- Add Drama 3 Q3/Q4 selection, references, settings, and attempt count to existing panels. Show process status, progress, memory, cancellation, and candidate comparison. Preserve the application style and keyboard accessibility.
- Unit and API tests cover settings validation, tag mapping, file integrity, paths, cancellation, process crashes, memory release, unchanged approved audio, and fingerprints. UI tests cover selection, progress, errors, and playback. Hardware tests run separately by hand.
- Implement in order: CLI prototype, benchmark, process adapter, UI integration, quality checks, then batch queue. Stop production rollout if the pilot does not improve quality or memory/time costs are unacceptable.

## Decision criteria

- Collect at least three seeds per variant for difficult lines and one for the rest. Hide engine names from listeners. Include ś/si, ć/ci, sz/ż, cz/dż contrasts, nasal vowels, numbers, and short exclamations.
- Establish warning thresholds using manually reviewed samples. Each omitted word, spoken tag, clear foreign accent, or unintended speaker change requires review and correction. ASR may miss these problems.
- Enable batch production only after confirming stability and acceptable runtime on RTX 4090. Retain the chosen variant, trial history, and approval decision for each line. Keep existing audio if quality does not improve.

## Compatibility audit with the project at the time of planning

The following items describe work to implement and verify. They are not existing Drama 3 capabilities.

### Data and references

- Keep active timbre, Hi-Fi sample, and transcript separate. VoxCPM2 currently passes reference_wav_path and prompt_wav_path separately. Drama 3 describes audio with text and does not guarantee the same separation of timbre and pronunciation. Do not automatically merge the fields. Compare the active Polish reference with the chosen Hi-Fi sample and listen for timbre agreement. Mark a line not ready if no suitable voice exists.
- For Deion, verify sample f97c648411f844c28321a63f049ea176 and its transcript. The v8 manifest records its use in a test but it is unconfirmed in the library. Do not bypass validation. The currently active Deion voice is a separate choice, DEN002. Listen to determine the timbre and pronunciation references.
- Record exact paths and audio hashes, transcripts, reference mode, settings, and dictionary state in the pilot report. The v8 manifest does not record every parameter or seed, so full reproduction is not guaranteed.
- Changes or deletion of a sample, transcript, game source, or profile must invalidate the relevant report. Check default references, narrator, and shared samples too.

### Generation and history compatibility

- The common workflow covers regular generation, voice samples, previews, candidates, hybrid dubbing, and queues. Each path must explicitly handle engine capabilities. Some Hi-Fi support is shared, while performance tags are restricted to VoxCPM2. Add Drama 3 mapping and validation with warnings for unsupported tags.
- Preserve the per-character dictionary toggle and project rules. The IPA dictionary is for pronunciation previews, while TTS rules substitute text. Do not assume the model interprets IPA. Test natural spelling and substitutions separately, especially “Ty!” and “Cóż”. Do not automatically apply phonetic transcription to all words.
- The existing generation_signature does not explicitly include engine, revision, selected LoRA, or audio output profile. Add a versioned signature with these data, Drama 3 settings, seed, and reference hashes. Maintain compatibility with old signatures without invalidating all approved files. A settings change should mark a result stale relative to the new selection while preserving playback and export of approved versions.
- Freeze state at job start. Changes to profiles, dictionary, or model must not affect later segments of the same version. Before promoting a candidate, check compatibility with current state and preserve version history.
- Preserve WAV/FLAC/OGG and sample-rate settings. Verify the backend's 44.1 kHz output, resampling, loudness, role pauses, and game export. Check actual decoder parameters and timeout/file size limits.

### Operations and acceptance

- Measure available RAM, VRAM, disk space, and runtime on RTX 4090. Test full GPU and partial expert offload separately for Q3 and Q4. Record settings and peak memory. Abort with a clear message when resources are insufficient. Release the process and memory before switching engines.
- Pin a verified audio.cpp commit, dependencies, and GGUF revision. Check native Windows/CUDA on this machine. Use controlled loopback and restricted paths. Verify downloads and handle incomplete files and cancellation. The backend may not interrupt inference, so test terminating the owned process after a timeout.
- Regression tests cover existing profiles, other engines' LoRA settings, signatures, old approvals, protected dubbing, version selection, cancellation, restart, and export. Run API/UI tests with a process stub without GPU. Run separate hardware tests for both quantizations.
- Before batch integration, review representative lines with a native Polish listener. Report omissions, accent, timbre, and emotions separately. Keep VoxCPM2 as default if there is no improvement.
