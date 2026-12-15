# Who speaks a Polish line in Planescape: Torment EE?

In `lang/pl_PL/dialog.tlk`, a StrRef identifies a text entry and a ResRef may identify its sound. Neither field identifies the speaker. See the [TLK format](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm).

To identify a speaker, find the StrRef in DLG states, distinguish player responses in transitions, and inspect CRE and ARE references to the dialog. For party members, consult `pdialog.2da`. Preserve all possible assignments when multiple characters share a dialog. See the [format research](research-pst-polish-speaker-attribution.md).

The [manifest builder](../../scripts/build_dialogue_manifest.py) reads Polish text by StrRef and stores matching dialog resources in `game_dialog_resources`. The English mod's `*_voices.tra` filename supplies `speaker_id`. The `original_audio` field refers to the English mod's WAV and does not by itself establish the existence of Polish game audio.

The historical local audit found 797 Polish TLK entries with a sound flag and a matching identifier in the `voice.bif` index, which contained 1,696 resources. Entries 15053 and 33975, for example, refer to DAK206. These counts do not represent unique recordings or speakers. The installation may contain mod changes.
