# Voice control in VoxCPM2

Checked on 8 December 2026 against the official OpenBMB repository and the locally installed `voxcpm==2.0.3`.

## Model capabilities

- VoxCPM2 lists Polish among 30 supported languages. The documentation distinguishes controllable cloning with a reference clip and style instruction from ultimate cloning, which also supplies a transcript and reproduces voice nuances. [Official README](https://github.com/OpenBMB/VoxCPM/blob/main/README.md#voxcpm2-tokenizer-free-tts-for-multilingual-speech-generation-creative-voice-design-and-true-to-life-cloning)
- The `generate()` API accepts `reference_wav_path` for VoxCPM2. It can use the reference alone or together with `prompt_wav_path` and its matching `prompt_text`. [API in `core.py`](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py)
- The official demo constructs the control instruction as `(<instruction>)<text>`. Examples describe a warm, gentle voice, and the repository summary lists tone, emotion, speed and expression. [Official `app.py` demo](https://github.com/OpenBMB/VoxCPM/blob/main/app.py)
- The CLI allows `--control` with the reference clip alone in controllable cloning, but rejects combining it with `--prompt-text`. The audio-and-transcript mode is intended to reproduce reference characteristics more faithfully. [CLI validation and text construction](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/cli.py)

## Accent, timbre and tone

VoxCPM2 has no separate switch to remove an English accent or numeric slider for tone or timbre. Style can be described in words, for example “natural standard Polish pronunciation, no English accent, slightly lower pitch, retain the character's recognizable timbre.” This is a generation instruction and cannot guarantee accent correction. Listen to the result.

Ultimate cloning passes English audio and source text, aiming to retain details of the original performance. It may also retain its accent. To try for Polish pronunciation, use `reference_wav_path` alone with a Polish style instruction, without the English reference transcript. A clean sample of the voice speaking Polish remains the best basis.

The documentation describes 48 kHz output. In locally installed version `2.0.3`, `core.py` supports `reference_wav_path`; the CLI uses an instruction prefix and rejects passing `--control` and `--prompt-text` together. Keep these modes distinct in the interface so users know whether they prioritize the English performance or an attempt to change pronunciation.
