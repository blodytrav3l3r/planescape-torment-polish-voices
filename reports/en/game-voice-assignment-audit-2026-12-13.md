# Polish game voice assignment audit — 2026-12-13

## Scope and result

I compared the PST:EE Polish installation's audio catalog (`voice.bif`, labels from `dialog.tlk`) with CRE/DLG assignments, the shared code-prefix rule, and canonical character IDs in the mod files. The [CSV](../game-voice-assignment-audit-2026-12-13.csv) lists every clip.

- Catalog: **1,695** Polish audio files.
- A character was assigned to **1,407** clips: **380** confirmed directly by CRE/DLG and **1,027** probable assignments based on prefixes. **288** clips remain unassigned.
- **1,328** assignments point to character IDs in the project. Another **79** identify a game character without a matching ID in the current project cast.
- Comparison with the mod is possible for **112** shared STRREFs. **112/112** match the mod's canonical character ID; no mismatch or missing assignment was found in that shared subset.
- There are **0** active `game_pl` profiles in application state. The library therefore shows candidates and automatic mapping, which does not mean the user has selected those recordings as active character voices.

## Confidence levels

- **Confirmed (`cre`, `dlg`)** — the recording code occurs directly in CRE voice slots or a DLG actor state. This is the strongest assignment evidence.
- **Probable (`prefix`)** — there is no direct link, but a shared prefix identifies a family of recordings assigned to the same character. Listen before using the clip as a sample.
- **Missing** — the algorithm found no unambiguous assignment. Do not assign these recordings automatically.

Shared STRREF is the only key used to compare Polish audio codes with the English mod. The two versions use different filename namespaces, so direct code comparison would be incorrect. Recordings without a shared STRREF are marked as unverifiable against the current mod, not incorrect.

## Recommendation

Retain the distinction between confirmed and probable assignments in the UI. Do not automatically activate prefix-based assignments. Listen to the clip first. The CSV contains the code, assigned character, confidence level, duration, sample assessment and STRREF check.
