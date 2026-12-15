# VoxCPM2: generation speed and Polish pronunciation

Documentation and measurements as of December 9, 2026. This analysis covers the local project integration with official VoxCPM and the public VoiceStudio repository, with optimization tests on a local GPU.

## Findings in the local project

- The project pins `voxcpm==2.0.3` in `requirements.txt` and `requirements-lock.txt`.
- `app/server.py::load_voxcpm()` requires CUDA and passes `optimize=True` to `VoxCPM.from_pretrained()`. In the official API this enables optimization through `torch.compile`. The documentation describes disabling it as debug mode.
- Default profile settings use `inference_steps=30`, `cfg_value=2.0`, `normalize=False` and retry suspicious lengths up to three times. Full generation passes these settings to `model.generate()`. Quick preview uses only six steps.
- The default `controlled` mode passes reference audio and an instruction prefix in the form `(...)`. It omits the English reference transcript. `faithful` mode also passes English `prompt_text`, so it should be avoided for Polish cloning when Polish pronunciation is the priority.
- Recorded runtime statistics show 5,909.7 seconds of computation for 575.68 seconds of audio, an RTF of about 10.26. This is a historical aggregate, not a controlled test of the current server. CUDA verification alone does not establish that compiler optimization works.

## Measurement after the change

- Test environment: Windows, PyTorch 2.11.0+cu128, VoxCPM 2.0.3, Triton Windows 3.6.0.post26, VoxCPM2, 30 steps and CFG 2.0, using the same reference and Polish input text.
- Without optimization: loading 12.68 s, synthesis 24.69 s, audio 4.48 s, RTF 5.512.
- With optimization: first loading including compilation and warm-up 132.82 s, synthesis 4.88 s, audio 4.80 s, RTF 1.018. RTF improved by about 5.4 times. First startup costs about two minutes of compilation, with cache stored in `.tools\`.
- Repeating with the existing cache: loading 23.98 s, synthesis 4.79 s, audio 4.80 s, RTF 0.998. The full compilation cost does not recur on the next startup.
- A separate `torch.compile` GPU test had a maximum numerical error of zero for a simple tensor operation. It confirms compiler operation and does not establish identical TTS outputs.
- Audio duration and synthesis results can vary with a fixed seed. The two WAV files were not compared by listening or ASR, so the measurements do not establish whether compilation improves or harms pronunciation.

## What the OpenBMB documentation says

- Official `from_pretrained()` documents `optimize=True` as the default and uses `torch.compile`. Loading performs a short warm-up. The project enables this option and pins a compatible Windows Triton version for PyTorch 2.11. [Official core.py](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py#L1016-L1056) · [Initialization and warm-up](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py#L1151-L1172)
- The official README reports RTF around 0.30 for standard PyTorch on an RTX 4090 and around 0.13 for Nano-vLLM. These are reported results on a specific GPU and do not guarantee the same speed on the user's computer. The README recommends 4–30 steps and uses 10 in its basic API example. Thirty is the upper end of the recommended range. [README API and steps](https://github.com/OpenBMB/VoxCPM#python-api) · [README performance and deployment](https://github.com/OpenBMB/VoxCPM#production-serving-nano-vllm)
- Enabling `optimize=True` incurs compilation and warm-up costs at startup or first generation. Keep the model loaded and synthesize subsequent lines in the same process. Restarting for every line loses the warm-up benefit. The streaming API can reduce time to initial playback without necessarily reducing total generation time. [Official streaming API](https://github.com/OpenBMB/VoxCPM#streaming-api)
- The official usage guide recommends plain text for most cases, normalization for numbers, dates and abbreviations, punctuation for prosody, and shorter sentences for stronger pauses. One- or two-word lines are less stable because the model was trained with a minimum audio length of about one second. Manual phonemic input is described using Chinese pinyin and English CMUDict. The documentation does not confirm a Polish phonemic standard. [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
- OpenBMB lists Polish among 30 languages. Its internal benchmark reports Polish WER of 1.90%. This does not establish flawless pronunciation of specific names, very short lines or English-to-Polish references. [README languages and ASR benchmark](https://github.com/OpenBMB/VoxCPM#performance)
- An OpenBMB issue reports extra syllables or words in single Polish utterances such as “Tak”, “Nie” and “Ja”. This is a user report and does not establish a universal failure, but it supports testing short lines separately. [Issue #357](https://github.com/OpenBMB/VoxCPM/issues/357)
- OpenBMB explains that continuation or “ultimate cloning” can copy accent, prosody and pronunciation habits from the reference. Ordinary controlled cloning allows pronunciation to depend more on the target text. [Issue #321](https://github.com/OpenBMB/VoxCPM/issues/321)

## Ideas from VoiceStudio

- VoiceStudio trims silence at the edges of references and limits them to the first 30 seconds. This may improve voice conditioning when a source contains long silences. It does not optimize the step count. [VoiceStudio VoxCPM2 engine](https://github.com/debpalash/VoiceStudio/blob/main/docs/engines/voxcpm2.md#behaviour-notes)
- VoiceStudio uses the VoxCPM2 format `(instruction)text`. Instructions are guidance whose effectiveness depends on voice and language. The local project already supports this format and controlled cloning. [VoiceStudio expressive speech](https://github.com/debpalash/VoiceStudio/blob/main/docs/expressive-speech.md#voxcpm2-opt-in)
- A pronunciation dictionary mapping terms to respellings is useful, with whole-word matching and a preview before synthesis. VoiceStudio documents engine-specific IPA/CMU support. Polish IPA/CMU should not be assumed to work in VoxCPM2. [VoiceStudio pronunciation dictionary specification](https://github.com/debpalash/VoiceStudio/blob/main/docs/specs/01-expressive-tts.md#33-pronunciation-dictionary-settings--voice--pronunciation)
- Adopt a local dictionary of respellings for proper names, foreign names and fantasy terms. There is no need to copy all of VoiceStudio or introduce untested phonetic symbols. Changes to TTS input should leave displayed Polish text and package text unchanged.

## Recommended improvement plan

1. **Optimization measured at 30 steps.** The local GPU achieved an approximately 5.4-fold lower RTF in one trial. This historical A/B measurement does not justify changing the official default.
2. **Use 10 steps by default**, following the VoxCPM2 example and default. Increase to 20–30 for selected lines if listening confirms an improvement. Treat values above 30 as experimental.
3. **Improve input text.** Test `normalize=True` for numbers, dates and abbreviations. Build an exceptions or respelling list for game names. Avoid global use until A/B samples show better Polish text and name pronunciation.
4. **For mixed and very short lines**, generate narration and character speech separately, as the project already does. Preserve punctuation and omit English `prompt_text` in controlled cloning. Test short single-word lines with adjacent context or an acoustic pause. Listen to every segment.
5. **Add pronunciation measurement.** Compare ASR of Polish audio with the Polish source text and flag differences for listening. ASR should help review rather than approve automatically, because it can misrecognize fantasy names.
6. **Consider a faster server after a local benchmark.** Nano-vLLM reports higher throughput, and vLLM-Omni also provides optimized serving and batching. Both need separate installation and integration and a larger operational change. This is a later option for the local single-job pipeline.

## Limits of the conclusions

Benchmarks and model guidance do not guarantee the quality of a particular recording. The added instruction asks the model to preserve the full text and use Polish phonetics. No listening or ASR comparison established a reduction in errors. Local statistics are aggregated and do not separate compilation, narrator or character generation, and retries. Before changing default normalization or adding a pronunciation dictionary, run a controlled test on proper names, short lines and numbers.
