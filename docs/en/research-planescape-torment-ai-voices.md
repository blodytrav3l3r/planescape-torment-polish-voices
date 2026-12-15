# Planescape: Torment EE — Polish audio

Analysis of public sources and local files. Checked on 2026-12-08. The mod installer was not run, game files were not changed and no audio was generated.

## Local inspection scope

The analysis used the local game installation and a local copy of the English mod. Resource paths are omitted.

The game contains `lang\pl_PL\dialog.tlk` (8,750,065 B) and `lang\pl_PL\data\voice.bif` (69,560,969 B). English `lang\en_US\dialog.tlk` is also present. Both TLK tables have 106,854 entries. No `PST_AI_Voices`, `weidu.log` or `override` was found in the game root. The `lang\pl_PL\override` directory contains localization resources. This does not establish whether mods are installed elsewhere.

The mod directory contains `README.txt`, `setup-PST_AI_Voices.tp2`, the WeiDU installer and `PST_AI_Voices`. The mod has four audio group directories and 481 `.tra` files.

## What the English mod does

The TP2 has only `LANGUAGE ~English~ ~en_US~` and English TRA files. Each of four components copies its audio group into `override`, then runs `STRING_SET` on TLK entries. No DLG file changes were found in the TP2. A sample TRA entry is `@986 = ~English text~ [MO0986V]`: the index identifies TLK text and the brackets contain the sound resource name. WeiDU documents `STRING_SET` as replacing a TLK entry, and its installer tracks component changes and supports uninstall.

This is a good basis for the port. Preserve text indices, character groups and audio resource names, and replace TRA text with Polish content from the local TLK. Do not run the English installer directly against the Polish game. It has no `pl_PL` language or Polish TRA. Add a Polish language variant and test installation on a game copy, ensuring WeiDU selects the correct `lang\pl_PL\dialog.tlk`.

## Mod file inventory

| Group | WAV files in directory | README count |
|---|---:|---:|
| Companions | 2,401 | 2,401 |
| Key NPCs | 749 | 749 |
| Side NPCs | 1,284 | 1,284 |
| Minor NPCs | 9,890 | 9,970 |
| **Total** | **14,324** | **14,404** |

TP2 contains 14,404 `STRING_SET` operations. TRA files have 14,408 definitions, 14,402 with audio ResRefs. Each of these ResRefs has a matching audio file. There are 14,322 unique resource names and two WAV files not referenced by TRA. The README, public description and package disagree. Nexus lists 14,372 lines and 477 characters; the local README lists 14,404 lines and 480 characters. Treat actual directory contents as the source of truth and retain a discrepancy report.

Files have the `.WAV` extension, but all 14,324 start with `OggS`. FFprobe identifies the sample as mono Vorbis at 22,050 Hz. Total size is about 1.25 GB. The generator may produce a different WAV format, so reproduce the mod's container and extension and test in game before converting the entire package.

In TRA files, 101 StrRef indices occur repeatedly and 21 have different ResRefs in different character files. Since `STRING_SET` stores sound with the TLK entry, one entry cannot reference several recordings. TP2 ordering shows all 21 collisions in component `BEGIN @4`. The Polish package selects the last `STRING_SET` for each StrRef and associates it with the character and DLG resources. A [separate audit](research-weidu-audio-packaging.md) explains the mapping and its limits.

## Matching the Polish version

Both local TLK tables have 106,854 entries. Matching by StrRef is appropriate for this installation. A full Polish-file audit found 78 canonical StrRefs with placeholders: 69 periods, seven `[no text]`, one `NULL NODE` and one `(.)`. Supply translations or explicitly exclude these entries in the application.

English audio is a timbre reference for the same character. The mod describes its voices as TTS-generated and assigns different profiles to characters, but the local package contains finished lines, not profiles. Select a clean clip from each character's English files and synthesize the Polish TLK text with that voice. VoxCPM2 is the current candidate, supporting Polish, English, reference-based timbre cloning and local execution. The [voice cloning research](research-voice-cloning.md) covers details and alternatives. English-to-Polish quality still needs a listening pilot.

## Implementation plan

### Stage 1 — freeze the base and build a manifest

1. Keep a copy of the clean game installation and do not install the English mod yet.
2. Export Polish TLK text for all StrRefs in TRA.
3. Build a CSV/JSON manifest with `StrRef`, Polish text, TRA file/character, ResRef, group, narration/speech split status and audio status.
4. Report missing and duplicate StrRefs, ResRefs, unreferenced WAVs and the 14,404 versus 14,324 difference.
5. Retain the 21 StrRef decisions based on the last TP2 `STRING_SET` and report DLG contexts referencing the shared StrRef.

### Stage 2 — local TTS pilot

1. Use local VoxCPM2. Prepare one or more English references per character and take Polish text from TLK. Do not mix characters in one reference.
2. Prepare 50–100 lines involving Morte, Annah, the narrator and several NPCs, including Polish characters, long speech, quotations and narration within dialogue. Compare timbre, Polish pronunciation, rhythm and stability first.
3. Retain the `character → audio reference` mapping in the manifest. Main characters and the narrator need manual sample selection. For secondary characters, select representative files and listen to them.
4. Generate samples and check pronunciation, pace, pauses, loudness and intelligibility. Measure local throughput before estimating time for 14,000 lines.

### Stage 3 — audio and WeiDU package

1. Generate Polish text from the manifest, preserving the assigned character or narrator and exact ResRef.
2. Convert to the existing package format: mono Vorbis, 22,050 Hz and `.WAV` resources in a container accepted by the engine. Confirm with an in-game pilot and do not rely solely on FFprobe.
3. Add `pl_PL` and Polish TRA files to the installer, leaving the separate English component intact. Use `STRING_SET` for the correct Polish TLK and copy audio into mod resources.
4. Preserve four installable groups and WeiDU uninstall support. Install on a game copy and check the WeiDU log and TLK checksums before and after.

### Stage 4 — QA

1. Set the game to Polish and check one short and one long line in each group, plus lines with narration.
2. Check dialogue transitions, repeated playback, save/load, missing files, installation and uninstallation.
3. Generate a coverage report for TLK rows, audio files, unique ResRefs, ambiguous StrRefs and missing items.

## Tools

- **WeiDU** — Polish installer language, `STRING_SET`, resource backups and safe installation/uninstallation. [Official site](https://weidu.org/) and [documentation](https://weidu.org/WeiDU/README-WeiDU.html).
- **Near Infinity** — visual inspection of DLG/TLK/BIFF and audio resources.
- **VoxCPM2** — local Polish synthesis using each character's English reference. [Voice cloning research](research-voice-cloning.md) covers requirements, licenses and alternatives.
- **FFmpeg/FFprobe** — format, channel and sample-rate inspection and pilot conversion. Do not convert the whole package before confirming container support in PST:EE.
- **Python 3** — TLK/TRA parsing, manifests, coverage reports and batch TTS queuing.
- **Audacity or equivalent** — optional listening and manual sample review.

## Risks and unknowns

- The installer must select `pl_PL` TLK. Selecting `en_US` can modify the wrong table.
- The 21 repeated StrRefs with different audio names are resolved by the final TP2 write. A single StrRef still cannot play different voices in different dialogue contexts.
- The 80-file difference between declared lines and local WAV contents remains to be explained. Do not automatically create missing files before reviewing the manifest.
- `.WAV` files containing Vorbis are not ordinary PCM WAV. The in-game pilot must confirm that they load identically.
- Mod audio is a timbre reference created by the mod author, not the original Polish actor's voice. Before public distribution, review mod terms, rights to reference recordings and rules for publishing results.
- The number of distinct characters requiring manual sample selection remains unknown. Measure synthesis time and quality in a pilot with the same model and target format.

## Sources

- [Nexus Mods — mod description and requirements](https://www.nexusmods.com/planescapetormentenhancededition/mods/16?tab=description)
- [Nexus Mods — documentation and declared counts](https://www.nexusmods.com/planescapetormentenhancededition/mods/16?tab=docs)
- [Nexus Mods — voice generation process](https://www.nexusmods.com/planescapetormentenhancededition/articles/2)
- [WeiDU — official site](https://weidu.org/)
- [WeiDU — `STRING_SET`, installers and TLK documentation](https://weidu.org/WeiDU/README-WeiDU.html)
- [VoxCPM2 — official repository](https://github.com/OpenBMB/VoxCPM)
- [VoxCPM2 — reference audio usage guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
