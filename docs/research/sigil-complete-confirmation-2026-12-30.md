# Potwierdzenie źródeł gry i katalogu Sigil

Data odczytu: 2026-12-30. Gra: Planescape: Torment Enhanced Edition 3.2.2.0.

## Zakres i metoda

- Odczytano ekran Dziennik w uruchomionej grze. Użyto przycisku `Sigil: eksport katalogu`; nie zmieniano zapisu gry ani nie uruchamiano generowania audio.
- Wczytano kompletny eksport runtime z logu PST Forever. Ostatni eksport ma znacznik czasu 17:43:24 i 24/24 części. Importer waliduje strukturę, powtórzone indeksy i zakres STRREF względem TLK tej instalacji.
- Ponownie uruchomiono `scripts/audit_sigil_sources.py` po imporcie runtime. Skan obejmuje TLK, KEY/BIFF, DLG, BCS, ITM, SPL i ARE oraz lokalne dane EN, EN2 i polskie audio.
- Wyniki bazowe zapisano w `manifests/generated/sigil-source-inventory.json` i `manifests/generated/sigil-catalog.json`; surowy eksport runtime znajduje się w `manifests/generated/sigil-runtime-catalog.json`.

## Potwierdzone z działającej gry

| Dane runtime | Potwierdzony wynik | Co oznacza |
| --- | ---: | --- |
| Rekordy zadań | 126 | Wpisy tabeli `quests` odczytane z runtime. |
| Wpisy zadań | 298 | STRREF-y treści wpisów z zachowaniem indeksów. |
| Unikalne STRREF-y zadań runtime | 423 | 298 wpisów oraz 125 unikalnych tytułów; jeden tytuł jest współdzielony. |
| Rekordy bestiariusza | 89 | Wpisy tabeli `bestiary`. |
| Warianty opisów bestiariusza | 93 | Pola `desc`/`descN`, w tym warianty zależne od zmiennej gry. |
| Referencje pomocy przy tworzeniu postaci | 78 wierszy | 10 wierszy ma STRREF 0; pozostałe to 68 unikalnych niezerowych referencji umiejętności. |

Ekran Dziennika był widoczny; w trakcie odczytu sprawdzono zakładki Zadań, Dziennika i Bestiariusza. Zrzut z zakładki Dziennika potwierdza wpisy bieżącego zapisu, ale widoczny ekran nie jest pełnym wykazem całej zawartości gry.

Eksport runtime nie zawiera listy `journalDisplay` bieżącego zapisu ani jawnej migawki stanu przypisania/ukończenia każdego zadania. `state_type` z tabeli zadań nie powinien być traktowany jako potwierdzenie stanu konkretnego zapisu.

## Potwierdzone z plików gry i modów

### Teksty i kategorie

- Angielski TLK: 106 854 wpisy. Polski TLK: 106 854 wpisy. 67 530 indeksów ma niepusty tekst w obu językach.
- Katalog zawiera 64 020 widocznych STRREF-ów z 106 953 rekordów źródłowych; pozostałe 99 to wpisy EN2 poza TLK gry.
- Liczniki kategorii Sigil: dialog NPC 15 505, odpowiedzi gracza 43 132, opisy przedmiotów 1 025, zaklęcia 205, dziennik 790, zadania 423, oględziny 323, biografie 8, bestiariusz 226, pomoc postaci 68, nieprzypisane 1 893.
- Przeskanowano 846 zasobów DLG: 16 193 powiązania kontekstów dialogowych, w tym 15 582 STRREF-y z kontekstem DLG oraz 45 031 kontekstów odpowiedzi gracza.
- Gra ma 1 089 rekordów CRE; 998 powiązano z dialogami, a dla 137 pozostają niejednoznaczne kandydatury. Są też 306 powiązań dialogów aktorów z ARE i 1 135 umieszczeń aktorów w ARE.
- Przeskanowano 2 222 skrypty BCS. Nie znaleziono w nich akcji `AddJournalEntry`; nie jest to dowód, że poza DLG/BCS nie ma żadnego dodatkowego źródła runtime.

### Klasyfikacja STRREF 68042 — poprawiona

Początkowo Sigil pokazywał 424 STRREF-y kategorii `quest`, mimo że runtime potwierdzał 423 unikalne referencje. Dodatkowy STRREF 68042 nie miał kontekstu `runtime_quests`, dziennika ani DLG; jego kategoria wynikała z identycznego tekstu. Wyłączono dziedziczenie kategorii `quest` przez dopasowanie tekstu. Po ponownym skanie Sigil pokazuje 423 STRREF-y zadań, a 68042 pozostaje `unclassified`.

Test `test_identical_text_does_not_confirm_a_runtime_quest_context` najpierw odtworzył błąd, a po poprawce przechodzi. Test sprawdza, że tekstowy duplikat nie dostaje kategorii `quest` ani kontekstu runtime.

### Audio

- EN: 14 324 pliki audio, wszystkie 14 324 oczekiwane ścieżki istnieją; nie wykryto plików bez dopasowanego źródła ani identycznych plików.
- EN2: 18 095 plików; wszystkie 15 971 ścieżek wymaganych przez manifest istnieją. Pozostałe 2 124 pliki nie mają dopasowania w tym manifeście; skan wykrył 275 grup identycznej zawartości (312 plików w nadmiarowych kopiach). Nie oznacza to automatycznie, że są błędne lub zbędne.
- Polskie audio projektu: 14 404 wiersze manifestu, 14 361 znalezionych aktywnych plików, 43 wiersze bez aktywnego audio, 0 błędnych metadanych i 0 brakujących plików wskazanych jako aktywne. Audio przypisano do 14 260 unikalnych STRREF-ów.
- Skan wykazuje 446 STRREF-ów z brakującym tekstem PL. `empty_strrefs = 0` oznacza wyłącznie brak pustych wartości według reguł skanera; nie potwierdza sensowności tekstu i nie wyklucza kropek, placeholderów ani zlepków znaków.

## Ograniczenia potwierdzenia

- Analiza potwierdza obecność plików i powiązania zasobów, nie jakość każdego nagrania odsłuchowo ani zgodność każdej próbki z tekstem po zmianach.
- 137 niejednoznacznych mapowań CRE/DLG wymaga rozstrzygnięcia kontekstem gry lub danymi zasobów. Automatyczny wybór mówcy dla nich byłby niepewny.
- Eksport runtime ma fingerprint `chitin.key`; dla tej instalacji `override/UI.MENU` nie istnieje jako luźny plik, więc `ui_menu_sha256` wynosi `null`. Katalog powinien fingerprintować efektywny zasób UI.MENU z archiwum, a także TLK, żeby wykrywać zmianę danych tekstowych i tabel UI.
- Serwer Sigil pod `127.0.0.1:8765` nie odpowiedział na `/` ani `/api/runtime` w próbach diagnostycznych (około 21 sekund każda). Próba uruchomienia drugiej instancji zgłosiła zajęty port, więc port jest zarezerwowany albo ma właściciela, ale nie potwierdzono odpowiedzi HTTP z tego środowiska. Pliki katalogu są aktualne; odczyt przez widok aplikacji pozostaje niepotwierdzony.

## Kolejne prace potrzebne do pełnego obrazu w programie

1. Uruchomić ponownie serwer i potwierdzić przez API oraz UI, że nowe liczniki runtime pojawiają się w katalogu. Zmierzyć osobno czas ładowania listy i podsumowania.
2. Rozdzielić w Sigil dane kanoniczne gry od migawki bieżącego zapisu. Dodać do eksportu runtime listę `journalDisplay` (STRREF, data, typ/kontekst) oraz jawny stan zadania, jeśli runtime udostępnia go w używanej wersji UI.
3. Pokazać osobny status dla mapowań mówcy: potwierdzone, wiele kandydatur, brak kandydata. Przejrzeć 137 niejednoznacznych CRE/DLG bez automatycznego zgadywania.
4. Zrobić kontrolę jakości tekstów PL (puste, interpunkcja, placeholdery, zlepki znaków) i nagrań (odsłuch próbek oraz hash tekstu użytego przy generowaniu). Same liczniki plików nie potwierdzają jakości.
5. Sklasyfikować 43 wiersze PL bez aktywnego audio i 2 124 pliki EN2 bez dopasowania do manifestu; raport nie powinien ich automatycznie usuwać.
6. Uzupełnić fingerprint runtime o hash efektywnego `UI.MENU` z KEY/BIFF i hash plików TLK. Wtedy eksport będzie wiązany z dokładną instalacją treści, a nie tylko z indeksem archiwów.

## Powtarzalne polecenia

```powershell
python scripts/import_sigil_runtime_catalog.py --input 'L:\GRY\steamapps\common\Project P\pst_forever\logs\pst_forever.log' --game-root 'L:\GRY\steamapps\common\Project P' --output manifests/generated/sigil-runtime-catalog.json
python scripts/audit_sigil_sources.py --output manifests/generated/sigil-source-inventory.json --catalog-output manifests/generated/sigil-catalog.json
```
