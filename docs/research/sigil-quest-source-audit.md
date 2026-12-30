# Audyt źródeł dziennika i zadań w instalacji PST:EE

## Wynik

Instalacja gry ma 2 222 zasoby BCS (`KEY` resource type `0x03EF`). Zasoby przechodzą parser BCS vendored PST:EE: 2 222/2 222, bez błędów. Parser referencyjny znalazł 39 354 akcji; skaner katalogu znalazł tę samą liczbę i identyczny rozkład opcode'ów dla każdego skryptu. W żadnym nie występuje opcode 173 `AddJournalEntry`. Zasób `ACTION.IDS` tej instalacji przypisuje opcode 173 do `AddJournalEntry(I:Entry*,I:Type*JourType)`. Dlatego skrypty BCS nie dodają w tej instalacji kolejnych wpisów dziennika.

W indeksie KEY jest 146 zasobów typu `0x03F4`; ich sygnatury i treść wskazują na tabele 2DA. Przeszukanie nazw oraz tekstu tych tabel nie znalazło zasobu nazwanego ani opisanego jako quest/journal.

Katalog gry indeksuje wpisy dziennika z flag przejść DLG oraz akcji `AddJournalEntry` z DLG. Dodatkowo parser katalogu skanuje BCS i rozpoznaje wpisy przyszłych instalacji przez opcode oraz wartości `JOURTYPE.IDS`. BCS z bieżącej instalacji nie dodają rekordów. Klasyfikowanie pozostałych tekstów TLK jako zadań na podstawie podobieństwa treści byłoby niepotwierdzone.

Po podłączeniu skanera BCS ponowne `python scripts/audit_sigil_sources.py` odtworzyło katalog z liczbami: `journal_strrefs = 1 421`, `quest_strrefs = 1`, `examine_strrefs = 322`. W wygenerowanym katalogu jest 738 kontekstów examine. Skan zawiera także 15 582 dialogowe STRREF-y NPC, 43 199 odpowiedzi Bezimiennego i 106 953 rekordy katalogu.

## Metoda i źródła

- Gra: `L:\GRY\steamapps\common\Project P`, odczyt tylko do audytu.
- Resource types i sygnatury sprawdzono w `chitin.key` oraz wskazanych archiwach BIFF.
- Każdy zasób BCS z KEY odczytano i przekazano do dekompilatora z `vendor/pst-ee-forever/tools/bcs.py`, z `vendor/pst-ee-forever/tools/ieres.py` skonfigurowanym w pamięci na katalog gry. Dla wszystkich 2 222 zasobów dekompilacja zakończyła się bez błędu; policzono akcje przez ID odczytane z `ACTION.IDS`.
- Rozkład opcode'ów zwrócony przez `app.sigil_sources._bcsActions` porównano per skrypt z listą akcji z `bcs.py`: 39 354 vs 39 354, 0 rozbieżności, 0 opcode 173 w obu wynikach.
- Do przeszukania 2DA użyto nazw z KEY i surowej treści zasobów typu `0x03F4`.
- Katalog można odtworzyć z lokalnej konfiguracji przez `python scripts/audit_sigil_sources.py`; polecenie skanuje TLK, KEY/BIFF, DLG, BCS, ITM, SPL i ARE oraz dopasowania EN/EN2/audio.
- Dokumentacja IESDP potwierdza, że `AddJournalEntry` dodaje przekazany STRREF do dziennika, a typ pochodzi z `jourtype.ids`; przykład `AddJournalEntry(34726,QUEST)` pokazuje wpis zadania. [IESDP: PSTEE Script Actions](https://iesdp.bgforge.net/scripting/actions/psteeactions#173-addjournalentry)
- Implementacja kontekstów gry: `app/sigil_sources.py`; składanie katalogu: `app/catalog_inventory.py`.

## Sprawdzone mody lokalne

- `EN/PST_AI_Voices` zawiera 481 plików `.tra` z manifestami kwestii/mówców i 14 324 pliki WAV. Nie ma w nim plików DLG, BCS, BAF, TLK ani 2DA. To źródło dopasowań głosów i audio EN, nie osobny katalog zadań, biografii ani bestiariusza.
- `EN2/PST_Revoiced` zawiera jeden `voices.tra` i 18 095 plików WAV, bez DLG, BCS, BAF, TLK ani 2DA. Teksty mogą zawierać słowa takie jak „quest” lub „journal” w dialogach; nie stanowią przez to danych wpisów dziennika. Dla wspólnych STRREF-ów nadal obowiązuje pierwszeństwo EN, zgodnie z wymaganiem projektu.
- W `Inne mody` dostępny jest `Planescape Torment EE Forever Overhaul (Windows)`: 11 plików lokalizacyjnych `.tra`, dwa pliki `.2da` oraz pliki audio/zasoby wizualne; nie ma tam DLG/BCS/BAF/TLK. Pliki `.tra` opisują m.in. ustawienia czytania zadań, dziennika, biografii i bestiariusza, ale nie dostarczają treści tych wpisów ani powiązań STRREF.
- W przejrzanych katalogach nie ma dodatkowego źródła, które bezpiecznie uzupełni brakujące STRREF-y zadań lub bestiariusza. Biografie mają osobny, potwierdzony kontekst ekranu postaci opisany niżej.

## Ograniczenia

Brak akcji w BCS nie dowodzi, że nie istnieją inne autorytatywne dane zadań poza BCS, DLG i tabelami 2DA. W tej instalacji nie znaleziono takiej tabeli ani innego potwierdzonego źródła. Ręczna klasyfikacja w Sigil pozostaje dostępna i nie powinna automatycznie przypisywać nieznanych wpisów do zadań.

## Zweryfikowane źródło biografii

Ekran `CHARACTER_BIOGRAPHY` w `override/UI.MENU` pobiera tekst z `characters[currentID].biography`. Osiem referencji używanych przez PST:EE to `38787` (Nameless One) oraz `39423`–`39429` (Morte, Annah, Dak'kon, Fall-From-Grace, Nordom, Vhailor, Ignus). Wszystkie osiem indeksów ma niepuste wpisy w zainstalowanych angielskim i polskim pliku TLK. Katalog wiąże te referencje z kontekstem `characters[].biography`; odtworzony endpoint `/api/sigil/catalog?category=biography` zwraca 8 rekordów. Źródła te są niezależne od indeksu linii dialogowych.
