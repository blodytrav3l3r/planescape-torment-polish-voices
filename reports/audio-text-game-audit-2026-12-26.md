# Audyt mapowania audio i tekstów gry — 26.12.2026

## Zakres

Porównano aktualny manifest dialogów projektu, aktywne nagrania projektu, angielski `dialog.tlk`, polski `dialog.tlk`, katalog odpowiedzi Bezimiennego oraz teksty PST Revoiced EN2. Teksty porównywano po normalizacji wielkości liter, interpunkcji i odstępów. Sprawdzenie plików oznacza ich obecność i powiązanie w katalogu; nie jest to pełna transkrypcja akustyczna wszystkich WAV/OGG.

## Dialogi postaci

- 14 404 wpisy w manifeście.
- 14 403 wpisy mają niepusty tekst EN w grze; 14 402 zgadzają się z tekstem EN manifestu.
- 14 326 wpisów mają polski tekst w TLK; wszystkie 14 326 zgadzają się z tekstem PL manifestu.
- 78 wpisów PL ma placeholder `.` zamiast tekstu.
- 14 361 aktywnych nagrań; wszystkie wskazane pliki istnieją.
- 14 325 nagrań mają teksty EN i PL zgodne z TLK pod tym samym STRREF.
- 35 nagrań przypada na STRREF-y, gdzie polski TLK ma tylko `.`; manifest projektu ma dla wszystkich 35 polski tekst. Generator paczki zapisuje tekst do `.tra` i używa `STRING_SET`, więc paczka może uzupełnić te wpisy TLK razem z audio.
- 43 STRREF-y mają `.` w polskim TLK i nie mają aktywnego nagrania.
- 101 STRREF-ów ma więcej niż jeden aktywny wpis audio w manifeście; należy zachować rozróżnienie postaci i wariantów.

### Różnice wymagające uwagi

- `STRREF 39300` — audio istnieje; polski tekst zgadza się. Angielski tekst manifestu ma „tell a tell”, a angielski TLK „tell a tale”. To różnica w angielskim źródle, nie dowód złego polskiego nagrania.
- `STRREF 62170` — angielski TLK jest pusty, polski TLK zawiera `.`; brak aktywnego audio.
- 35 nagrań z placeholderem w polskim TLK: `2632, 2637, 2640, 2643, 2675, 2703, 2706, 2710, 2711, 2786, 2844, 2850, 3186, 3190, 3192, 3341, 3343, 24210, 24231, 24234, 28685, 39061, 42286, 42878, 42880, 42885, 42886, 46618, 46620, 49156, 50014, 50365, 54301, 54302, 54304`.
- 43 placeholdery bez aktywnego nagrania: `2289, 5188, 11122, 20289, 20332, 21716, 21832, 21958, 21963, 21969, 27756, 28020, 28346, 28394, 33060, 33061, 33062, 33874, 33923, 34306, 35803, 38224, 38225, 38226, 38227, 38234, 38235, 38257, 44189, 44194, 54582, 55179, 55180, 55871, 56951, 56952, 59827, 62170, 62623, 65188, 65219, 65850, 66029`.

## Odpowiedzi Bezimiennego

- 43 166 odpowiedzi znalezionych w przejściach DLG.
- 43 057 mają zatwierdzoną wersję audio.
- Wszystkie 43 057 mają istniejący WAV i aktualny OGG.
- Zapisany tekst wersji audio zgadza się z polskim tekstem TLK dla wszystkich 43 057.
- Pozostałe 109 odpowiedzi nie ma zatwierdzonej wersji audio.
- 10 odpowiedzi jest współdzielonych z kwestiami NPC; ich przypisania wymagają osobnego rozstrzygnięcia kontekstu DLG.

## PST Revoiced EN2

- 15 971 wpisów EN2.
- 15 817 ma jednocześnie tekst EN i PL możliwy do porównania.
- 14 182 wpisy mają przynajmniej jedno aktywne nagranie projektu z dokładnie zgodną parą tekstów EN+PL.
- 1 635 wpisów z oboma tekstami nie ma aktywnego nagrania projektu z taką samą parą tekstów.
- 154 wpisy nie mają obu tekstów potrzebnych do porównania.
- 12 687 dopasowań występuje tylko pod tym samym STRREF; 26 tylko pod innym STRREF; 1 469 ma dopasowania zarówno pod tym samym, jak i innymi STRREF-ami.
- 1 555 wpisów dopasowanych tekstem ma więcej niż jeden kandydat audio; maksymalnie 23. Zgodność tekstu nie potwierdza sama w sobie właściwego mówcy.

### Przykład STRREF 427

Para tekstów EN+PL z EN2 znajduje dwa zatwierdzone pliki OGG:

- `STRREF 427`, ResRef `DU0427V`, mówca Dust.
- `STRREF 1206`, ResRef `DU1206V`, mówca Dustfem.

Teksty obu wpisów są zgodne po normalizacji. Pierwszy zgadza się również numerem STRREF; drugi jest kandydatem znalezionym po tekstach i powinien pozostać oznaczony jako dopasowanie tekstowe, dopóki mówca nie zostanie zweryfikowany.

## Wniosek

Mapowanie dialogów postaci i odpowiedzi Bezimiennego jest w większości zgodne z lokalnymi TLK i plikami audio. Główne ryzyka to brak polskiego tekstu TLK przy 35 nagranych kwestiach, różnica EN przy STRREF 39300 oraz niejednoznaczne dopasowania EN2 po powtarzających się tekstach. Audyt nie stwierdza, czy każda wypowiedź w pliku audio jest poprawnie wymówiona; do tego potrzebna byłaby transkrypcja ASR albo odsłuch.
