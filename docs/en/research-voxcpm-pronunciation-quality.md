# VoxCPM2: documented ways to improve intelligibility

Checked on 9 December 2026 against the official OpenBMB repository and documentation. This report covers VoxCPM2 and its use for Polish dialogue.

## What the OpenBMB sources confirm

- **Polish is supported.** The cookbook lists it among 30 languages. It recommends starting with clean target text without an additional language tag. [Cookbook](https://voxcpm.readthedocs.io/en/latest/cookbook.html#1-global-ingredients-multilingual-support)
- **Ordinary text is appropriate for most utterances.** Phoneme input is documented only through pinyin for Chinese and CMUDict-style examples for English. The docs do not specify a Polish phonemic alphabet or conversion rules. Do not automatically convert Polish words to guessed phonetic notation. [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#regular-text-vs-phoneme-input)
- **Long input may accelerate, buzz or become unstable.** OpenBMB recommends splitting it into shorter parts and joining the resulting audio. Its example generates chunks separately. [Long text](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#long-text)
- **Very short inputs may sound weak.** The docs indicate that the models were trained with a minimum audio duration of about one second and that speech lasting several seconds is more stable. They do not specify an algorithm for safely adding context to short game lines. [Short text](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#short-text)
- **CFG trades freedom for text fidelity.** 2.0 is balanced. Values of 2.0–3.0 follow text more strongly but increase the risk of noise and artifacts on difficult input. For prolonged noise or buzzing, the docs suggest trying 1.5–1.6. This is not a documented Polish pronunciation correction. [CFG value](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#cfg-value)
- **More steps may improve detail and naturalness at the cost of time.** The default is 10, with a recommended range of 4–30. Higher steps do not guarantee correct pronunciation. [Generation parameters](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#generation-parameters)
- **Text normalization helps with numbers and dates but has exceptions.** Model names or proper names may require manual preparation. [Text normalization](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#text-normalization)
- **References affect timbre cloning.** OpenBMB recommends clean clips, practically 5–30 seconds. The docs do not promise to remove an English accent from Polish output. [Reference audio quality](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#audio-quality)
- **Keep control instructions short.** The cookbook recommends clean text and adding controls only when needed. Complex instructions may worsen results. Examples use English or Chinese instructions. [Cookbook](https://voxcpm.readthedocs.io/en/latest/cookbook.html#1-global-ingredients-multilingual-support) · [Controllable voice cloning](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#controllable-voice-cloning)
- **`retry_badcase` does not check pronunciation.** It retries unusually short or long output relative to the input. It does not declare ASR or word correctness checks. [API Reference](https://voxcpm.readthedocs.io/en/latest/reference/api.html#voxcpm.VoxCPM.generate)

## Conclusions for this application

1. Keep ordinary Polish text and `normalize=False` by default. Enable normalization for lines with numbers or dates and check proper names manually.
2. Split long narrator or character segments into sentences, preserving punctuation, then join audio in its original order. Do not split short lines further.
3. Shorten the default control instruction. Add timbre and style instructions only when the user sets them. Keep the reference clip as the source of timbre.
4. Keep CFG 2.0 as the baseline. Test 1.5–1.6 for long buzzing results without setting it globally before listening comparisons.
5. Use 30 steps for full synthesis when detail takes priority and time is available. This is the upper end of the recommended range and does not fix pronunciation.
6. Retain automatic retries for duration anomalies. Incorrect words require listening or separate local ASR. The API does not provide automatic verification of the generated Polish transcript.

## Limits of the evidence

The documentation confirms Polish support but publishes no Polish phonemic rules, procedure for fixing blended letters, or accent guarantee. Avoid automatically converting text to Polish IPA, inserting repeated letters or treating duration as a correctness measure. Listen to specific names and difficult sentences.
