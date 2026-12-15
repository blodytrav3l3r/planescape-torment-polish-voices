# Audio comparison by STRREF

Local file state on 2026-12-13. STRREF is the comparison key. RESREF is the file code in `.tra` and the WAV name in the mod directory.

## Summary

- Unique STRREFs in English `.tra` files: **14,303**.
- STRREFs with active Polish audio: **14,260 / 14,303**.
- STRREFs without active Polish audio: **43**. An English WAV exists for all these STRREFs.
- English RESREF codes: **14,324**; missing WAVs: **0**; orphan WAVs without a `.tra` entry: **0**.
- STRREFs repeated in English `.tra`: **101**; STRREFs with more than one RESREF: **21**.

## Missing Polish audio

Each STRREF below has an English entry and WAV in the mod, but no active Polish recording in `generated/audio`.

| STRREF | RESREF | Character | Group | English WAV |
|---:|---|---|---|---|
| 2289 | GI2289V | Gith | Minor NPCs | yes |
| 5188 | FO5188V | Forge | Minor NPCs | yes |
| 11122 | EB11122V | Ebb | Side NPCs | yes |
| 20289 | PU20289V | Puzskel | Minor NPCs | yes |
| 20332 | RI20332V | Ridskel | Minor NPCs | yes |
| 21716 | SO21716V | Soego | Side NPCs | yes |
| 21832 | SO21832V | Soego | Side NPCs | yes |
| 21958 | SO21958V | Soego | Side NPCs | yes |
| 21963 | SO21963V | Soego | Side NPCs | yes |
| 21969 | SO21969V | Soego | Side NPCs | yes |
| 27756 | CW27756V | Cwcafef | Minor NPCs | yes |
| 28020 | MA28020V | Malmanr | Minor NPCs | yes |
| 28346 | GR28346V | Fall-From-Grace | Companions | yes |
| 28394 | GR28394V | Fall-From-Grace | Companions | yes |
| 33060 | GH33060V | Ghysis | Side NPCs | yes |
| 33061 | GH33061V | Ghysis | Side NPCs | yes |
| 33062 | GH33062V | Ghysis | Side NPCs | yes |
| 33874 | AA33874V | Aalek | Minor NPCs | yes |
| 33923 | AN33923V | Anze | Minor NPCs | yes |
| 34306 | CI34306V | Cinder | Minor NPCs | yes |
| 35803 | DE35803V | Deran | Minor NPCs | yes |
| 38224 | EC38224V | Ecco | Minor NPCs | yes |
| 38225 | EC38225V | Ecco | Minor NPCs | yes |
| 38226 | EC38226V | Ecco | Minor NPCs | yes |
| 38227 | EC38227V | Ecco | Minor NPCs | yes |
| 38234 | EC38234V | Ecco | Minor NPCs | yes |
| 38235 | EC38235V | Ecco | Minor NPCs | yes |
| 38257 | EC38257V | Ecco | Minor NPCs | yes |
| 44189 | GO44189V | Goncal | Minor NPCs | yes |
| 44194 | GO44194V | Goncal | Minor NPCs | yes |
| 54582 | TR54582V | Trias | Key NPCs | yes |
| 55179 | NO55179V | Nordom | Companions | yes |
| 55180 | NO55180V | Nordom | Companions | yes |
| 55871 | MO55871V | Morte | Companions | yes |
| 56951 | BE56951V | Berrog | Minor NPCs | yes |
| 56952 | BE56952V | Berrog | Minor NPCs | yes |
| 59827 | MO59827V | Morte | Companions | yes |
| 62170 | GR62170V | Fall-From-Grace | Companions | yes |
| 62623 | GR62623V | Fall-From-Grace | Companions | yes |
| 65188 | SC65188V | Scoff | Minor NPCs | yes |
| 65219 | SC65219V | Scoff | Minor NPCs | yes |
| 65850 | TR65850V | Trans | Minor NPCs | yes |
| 66029 | TR66029V | Trans | Minor NPCs | yes |

## Files

- Full table (all 14,303 STRREFs): [`reports/audio-strref-comparison-2026-12-13.csv`](../audio-strref-comparison-2026-12-13.csv)
- Source of English codes: `EN/PST_AI_Voices/tra/en_US/*.tra`.
- Source of English WAVs: `EN/PST_AI_Voices/audio/**/*.WAV`.
- Source of Polish versions and active variants: `generated/audio/**/<id>.json` and files referenced by `audio_storage.active_file`.
- Each duplicate STRREF was counted through the canonical manifest entry (`canonical_for_package`); additional occurrences and variants remain counted in the CSV.
