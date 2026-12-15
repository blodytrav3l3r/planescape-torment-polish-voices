# Local cross-lingual voice cloning

**Sources checked on 8 December 2026.** The goal is to synthesize Polish text from local weights using English character recordings as voice references. Documented language support does not guarantee a particular voice's quality or correct Polish pronunciation. Evaluate the result on the target dialogue.

## Findings

- **Best pilot candidate when flexible licensing is needed: VoxCPM2.** Official materials list 30 languages, including English and Polish, cloning from a short reference, a transcript-independent cloning path and cross-lingual support in the technical report. Code and weights use Apache-2.0. The model has 2 billion parameters; the authors estimate about 8 GB VRAM, although the docs also list CPU/MPS. **No public result for the specific English → Polish pair** was found in the reviewed materials, so compare it with XTTS-v2 on samples.
- **XTTS-v2 is a well-documented noncommercial option.** It supports PL and EN, explicitly declares cross-language cloning, and accepts `speaker_wav` and target language `pl`. The CPML license limits use of the model and its outputs to noncommercial purposes. Coqui TTS code separately uses MPL-2.0.
- **Chatterbox Multilingual V3** also supports both languages, reference audio and local execution. Code and model repository are labeled MIT, but the project has been archived and unmaintained since August 2026. Its docs warn that a mismatch between reference and target languages may transfer the source accent. It is an option for comparison.
- **VoiceCraft-X** lists PL and EN, but its repository still lists TTS inference and performance improvements in TODO. Its license is CC BY-NC 4.0. It does not appear simpler or more permissive.

## XTTS-v2 / Coqui TTS

The current XTTS-v2 card lists 17 languages, including `pl` and `en`, advertises cross-language cloning and mentions about 6 seconds of reference audio. The API example uses `speaker_wav` and `language="en"`; the CLI example uses reference audio and a target language code. Here that would be `language="pl"`. The interface supports one or several reference files. [XTTS-v2 card](https://huggingface.co/coqui/XTTS-v2), [XTTS documentation](https://docs.coqui.ai/en/stable/models/xtts.html), [CLI examples in TTS sources](https://github.com/coqui-ai/TTS/blob/dev/docs/source/models/xtts.md)

The documentation gives inconsistent reference lengths: the model card says 6 seconds, while the older Coqui page says 3 seconds. A clean clip of about 6 seconds or longer is a safe starting point; the XTTS-v2 configuration limits references to 30 seconds. [Model card](https://huggingface.co/coqui/XTTS-v2), [configuration](https://huggingface.co/coqui/XTTS-v2/blob/main/config.json)

The TTS repository code uses MPL-2.0, while XTTS-v2 weights use the **Coqui Public Model License 1.0.0 (CPML)**. CPML limits model and output use to noncommercial purposes, including private hobby use, testing and noncommercial research. The separate model license does not change the library license. [TTS code license](https://github.com/coqui-ai/TTS/blob/dev/LICENSE.txt), [XTTS-v2 weights license](https://huggingface.co/coqui/XTTS-v2/blob/main/LICENSE.txt), [maintainer explanation](https://github.com/idiap/coqui-ai-TTS/discussions/216)

## Alternatives

### VoxCPM2

OpenBMB declares 30 languages including English and Polish and describes a separate controllable cloning path: reference WAV supplies timbre without a transcript. An exact transcript is required for the separate audio continuation mode, ultimate cloning, which aims to retain more nuances. The reference is supplied at 16 kHz; the materials recommend a clean clip of at least 5 seconds. The repository lists CPU, MPS and CUDA, estimates 8 GB VRAM for the 2B variant and identifies Apache-2.0 for code and weights. [VoxCPM repository](https://github.com/OpenBMB/VoxCPM), [usage guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html), [cookbook](https://voxcpm.readthedocs.io/en/latest/cookbook.html), [technical report](https://arxiv.org/abs/2606.06928)

The technical report describes multilingual and cross-lingual synthesis, voice design, reference-controlled cloning and continuation with a transcript. The capabilities fit the task, but no published result for the specific English → Polish pair was found. Evaluate by listening and checking Polish pronunciation.

### Chatterbox Multilingual V3

The ResembleAI repository lists 23 languages including English (`en`) and Polish (`pl`), `generate(..., language_id="pl", audio_prompt_path=...)`, CPU/CUDA/MPS examples and a 500M checkpoint. The implementation loads and resamples one audio path for cloning. It truncates the reference to 10 seconds for one condition and 6 seconds for conditioning tokens. [README and examples](https://github.com/resemble-ai/chatterbox/blob/master/README.md), [multilingual implementation](https://github.com/resemble-ai/chatterbox/blob/master/src/chatterbox/mtl_tts.py)

The README warns that the model may inherit the reference language's accent when the language tag differs from the audio, and suggests reducing `cfg_weight` to `0` to limit this effect. English audio guiding Polish text makes this an important listening question. Since August 2026 Chatterbox has been marked archived research without maintenance or support. The README lists MIT for code and the Hugging Face weights repository is marked MIT. [Accent guidance and project status](https://github.com/resemble-ai/chatterbox/blob/master/README.md), [weights license](https://huggingface.co/ResembleAI/chatterbox)

### VoiceCraft-X

The authors list 11 languages including PL and EN and zero-shot TTS. The README includes a multilingual checkpoint and `speech_synthesize.ipynb`, but TODO still lists TTS inference implementation, performance and easier execution. The repository uses CC BY-NC 4.0 and directs commercial inquiries to the authors. [VoiceCraft-X repository](https://github.com/zszheng147/VoiceCraft-X), [weights card](https://huggingface.co/zhisheng01/VoiceCraft-X)

## Suggested experiment

1. Compare **VoxCPM2** and **XTTS-v2** if the project remains noncommercial. Add Chatterbox V3 if its archived status and accent behavior are acceptable.
2. Prepare a clear English clip of one character without music or overlapping voices. Do not mix characters. Give VoxCPM2 a 16 kHz reference of at least about 5 seconds, start XTTS-v2 at about 6 seconds, and note that Chatterbox effectively uses up to about 10 seconds.
3. Synthesize the same short Polish lines in each engine. Compare timbre, Polish pronunciation, consistency, prosody and carryover of the English accent. Set XTTS target language to `pl`, Chatterbox to `language_id="pl"`; VoxCPM2 accepts Polish text without a language tag.
4. Before including recordings in a mod package, check rights to original recordings, performer voices and generated audio distribution. Model licenses alone do not settle rights to references or characters.

This is a documentation review of capabilities and licenses. It is not a listening test or legal opinion.
