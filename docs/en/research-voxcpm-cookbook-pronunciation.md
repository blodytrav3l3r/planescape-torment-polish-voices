# VoxCPM2 cookbook: pronunciation, prosody and settings

Checked on 9 December 2026 against the official cookbook, Usage Guide, API Reference and OpenBMB repository. This report covers VoxCPM 2.

## Findings for specific cases

- **Sibilants:** The cookbook gives no guidance for sibilants. The Usage Guide describes phoneme input for more precise pronunciation control and gives English CMUDict-style examples such as `{HH AH0 L OW1}`. It provides no recipe for specific `s`/`sh` sounds, Polish phonetic alphabet, or guarantee for other languages. The documented phoneme path is therefore practical for English; do not guess Polish symbols from these docs. Set `normalize=False` for phonemes. [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#text-input)
- **Repeated letters:** Neither source recommends doubling letters to lengthen sounds or defines such syntax. The documented options are ordinary text and the limited phoneme examples above. The docs do not confirm the effectiveness of `ss` or `shhh`. [Cookbook](https://voxcpm.readthedocs.io/en/latest/cookbook.html) · [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#text-input)
- **Punctuation and prosody:** The Usage Guide explicitly treats punctuation as a prosody cue. Periods and question marks usually produce stronger end pauses, commas shorter ones, and ellipses hesitation or trailing off. For a stronger pause, split text into shorter sentences. The cookbook recommends sparse use of nonverbal tags such as `[sigh]`, `[laughing]`, `[Uhm]`, and `[Shh]`. They indicate sighs, laughter or hesitation and are not documented controls for sibilants. [Punctuation and pauses](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#punctuation-and-pauses) · [Nonverbal tags](https://voxcpm.readthedocs.io/en/latest/cookbook.html#3-extra-spice-non-verbal-tags)
- **Generation settings:** `cfg_value` defaults to `2.0`, with a recommended range of `1.0–3.0`. Lower values give more freedom and higher values follow conditioning more closely. `inference_timesteps` defaults to `10`, with a recommended range of `4–30`. More steps improve detail at the cost of speed. These are guidance, quality and speed settings, without documented correction of specific pronunciation errors. `normalize=True` expands numbers and dates but should be off for phoneme input. `denoise` processes reference/prompt audio, not generated speech, and does not correct pronunciation. [Parameters and quality tuning](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#generation-parameters) · [API Reference](https://voxcpm.readthedocs.io/en/latest/reference/api.html#voxcpm.VoxCPM.generate)

## What the cookbook adds

The cookbook recommends clean target-language text without an explicit language tag in most cases. It provides style control for emotion, speed and delivery, and sparse nonverbal tags. It does not discuss phonemes, sibilants, repeated letters, CFG or step counts, referring readers to the Usage Guide for API parameters. [Cookbook](https://voxcpm.readthedocs.io/en/latest/cookbook.html)

## Parameters confirmed by the API

`VoxCPM.generate()` and `generate_streaming()` support `cfg_value=2.0`, `inference_timesteps=10`, `normalize=False`, `denoise=False`, `retry_badcase=True`, `retry_badcase_max_times=3`, and `retry_badcase_ratio_threshold=6.0`, as well as `min_len` and `max_len`. `retry_badcase` retries unusually short or long audio relative to text. It is not a documented pronunciation evaluation or correction mechanism. `seed` is supported for repeatable sampling. The [API Reference](https://voxcpm.readthedocs.io/en/latest/reference/api.html#voxcpm.VoxCPM.generate) describes values and meanings, while [`core.py`](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py) confirms the signature and defaults.

## Practical interpretation

For specific pronunciation, the only official feature identified for finer control is phoneme input. Language examples cover Chinese pinyin and English CMUDict-style notation. The documentation does not define correct phonemic notation for Polish sibilants or proper names, or recommend repeating letters. Use punctuation for pauses and intonation, and choose CFG and steps for the trade-off between fidelity, quality and time without assuming an undocumented effect on a particular sound.
