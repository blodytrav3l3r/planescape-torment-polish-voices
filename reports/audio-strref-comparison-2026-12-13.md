# Porównanie audio po STRREF

Stan lokalnych plików z 13.12.2026. STRREF jest kluczem porównania; RESREF jest kodem pliku w `.tra` i nazwą WAV w katalogu moda.

## Podsumowanie

- Unikalne STRREF-y w angielskich plikach `.tra`: **14,303**.
- STRREF-y z polskim aktywnym nagraniem: **14,260 / 14,303**.
- STRREF-y bez polskiego aktywnego nagrania: **43**. Angielski WAV istnieje dla wszystkich tych STRREF-ów.
- Angielskie kody RESREF: **14,324**; brakujące WAV: **0**; osierocone WAV bez wpisu w `.tra`: **0**.
- STRREF-y powtórzone w angielskich `.tra`: **101**; STRREF-y z więcej niż jednym kodem RESREF: **21**.

## Brak polskiego odpowiednika audio

Dla każdego poniższego STRREF-a istnieje wpis angielski i plik WAV w modzie, ale nie ma aktywnego polskiego nagrania w bibliotece `generated/audio`.

| STRREF | RESREF | Postać | Grupa | Angielski WAV |
|---:|---|---|---|---|
| 2289 | GI2289V | Gith | NPC pomniejsi | tak |
| 5188 | FO5188V | Forge | NPC pomniejsi | tak |
| 11122 | EB11122V | Ebb | NPC poboczni | tak |
| 20289 | PU20289V | Puzskel | NPC pomniejsi | tak |
| 20332 | RI20332V | Ridskel | NPC pomniejsi | tak |
| 21716 | SO21716V | Soego | NPC poboczni | tak |
| 21832 | SO21832V | Soego | NPC poboczni | tak |
| 21958 | SO21958V | Soego | NPC poboczni | tak |
| 21963 | SO21963V | Soego | NPC poboczni | tak |
| 21969 | SO21969V | Soego | NPC poboczni | tak |
| 27756 | CW27756V | Cwcafef | NPC pomniejsi | tak |
| 28020 | MA28020V | Malmanr | NPC pomniejsi | tak |
| 28346 | GR28346V | Fall-From-Grace | Towarzysze | tak |
| 28394 | GR28394V | Fall-From-Grace | Towarzysze | tak |
| 33060 | GH33060V | Ghysis | NPC poboczni | tak |
| 33061 | GH33061V | Ghysis | NPC poboczni | tak |
| 33062 | GH33062V | Ghysis | NPC poboczni | tak |
| 33874 | AA33874V | Aalek | NPC pomniejsi | tak |
| 33923 | AN33923V | Anze | NPC pomniejsi | tak |
| 34306 | CI34306V | Cinder | NPC pomniejsi | tak |
| 35803 | DE35803V | Deran | NPC pomniejsi | tak |
| 38224 | EC38224V | Ecco | NPC pomniejsi | tak |
| 38225 | EC38225V | Ecco | NPC pomniejsi | tak |
| 38226 | EC38226V | Ecco | NPC pomniejsi | tak |
| 38227 | EC38227V | Ecco | NPC pomniejsi | tak |
| 38234 | EC38234V | Ecco | NPC pomniejsi | tak |
| 38235 | EC38235V | Ecco | NPC pomniejsi | tak |
| 38257 | EC38257V | Ecco | NPC pomniejsi | tak |
| 44189 | GO44189V | Goncal | NPC pomniejsi | tak |
| 44194 | GO44194V | Goncal | NPC pomniejsi | tak |
| 54582 | TR54582V | Trias | Ważni NPC | tak |
| 55179 | NO55179V | Nordom | Towarzysze | tak |
| 55180 | NO55180V | Nordom | Towarzysze | tak |
| 55871 | MO55871V | Morte | Towarzysze | tak |
| 56951 | BE56951V | Berrog | NPC pomniejsi | tak |
| 56952 | BE56952V | Berrog | NPC pomniejsi | tak |
| 59827 | MO59827V | Morte | Towarzysze | tak |
| 62170 | GR62170V | Fall-From-Grace | Towarzysze | tak |
| 62623 | GR62623V | Fall-From-Grace | Towarzysze | tak |
| 65188 | SC65188V | Scoff | NPC pomniejsi | tak |
| 65219 | SC65219V | Scoff | NPC pomniejsi | tak |
| 65850 | TR65850V | Trans | NPC pomniejsi | tak |
| 66029 | TR66029V | Trans | NPC pomniejsi | tak |

## Pliki

- Pełna tabela (wszystkie 14,303 STRREF-y): [`reports/audio-strref-comparison-2026-12-13.csv`](../reports/audio-strref-comparison-2026-12-13.csv)
- Źródło angielskich kodów: `EN/PST_AI_Voices/tra/en_US/*.tra`.
- Źródło angielskich WAV: `EN/PST_AI_Voices/audio/**/*.WAV`.
- Źródło polskich wersji i aktywnych wariantów: `generated/audio/**/<id>.json` oraz pliki wskazane przez `audio_storage.active_file`.
- Każdy zduplikowany STRREF rozliczono przez wpis kanoniczny manifestu (`canonical_for_package`); dodatkowe wystąpienia i warianty pozostają policzone w CSV.
