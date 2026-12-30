# Audyt przypisań kategorii Dziennik w Sigil V2

## Wynik

Lista „Dziennik” zawierała fałszywe przypisania odpowiedzi dialogowych. Parser odczytuje STRREF odpowiedzi gracza z pola `Transition.text` pod offsetem `+0x04`, a następnie zapisuje tę wartość jako tekst dziennika. Specyfikacja DLG określa właściwe pole wpisu dziennika pod offsetem `+0x08`, gdy ustawiony jest bit 4.

Odtworzenie poprawionego `dialogueJournalContexts` na lokalnej konfiguracji gry znalazło 1 458 kontekstów `journal_text` z pola `+0x08` oraz jeden kontekst akcji `AddJournalEntry`. Razem daje to **1 459 kontekstów dla 779 unikalnych STRREF-ów**. Z samych przejść z bitem 4 jest 778 unikalnych STRREF-ów; osobny, unikalny wpis dodawany akcją to STRREF 106724 w `DPREGAL`, przejście 53, typ `QUEST_DONE`.

W kontrolnym, surowym odczycie 1 458 przejść z bitem 4, pole `+0x04` zawiera 1 420 unikalnych STRREF-ów odpowiedzi gracza, a pole `+0x08` — 778 unikalnych STRREF-ów tekstu dziennika. Zbiory nie mają wspólnych STRREF-ów. To wyjaśnia błędne przypisania odpowiedzi do Dziennika. Poprawne wpisy DLG były w manifeście `unclassified`, bo parser wcześniej czytał tekst odpowiedzi zamiast journal STRREF-u.

Przykład z gry:

- `DDUSTFB`, przejście 6, flags `0x13`.
- `+0x04` = STRREF 2317: “Do you know someone named Pharod?” — odpowiedź gracza.
- `+0x08` = STRREF 66588: tekst o wskazówce, by szukać Emorika w Gathering Dust Bar — treść wpisu dziennika.
- Oba teksty są obecne w angielskim i polskim TLK.

Właściwe przypisanie dla tego przypadku: STRREF 2317 pozostaje odpowiedzią Bezimiennego; STRREF 66588 trafia do kategorii Dziennik. Nie należy usuwać z dziennika STRREF 66588 dlatego, że leży w tym samym rekordzie przejścia DLG: gra jawnie wskazuje go jako osobny tekst dziennika.

## Pola DLG potwierdzone w specyfikacji

IESDP opisuje rekord `DLG V1 Transition` następująco:

| Offset | Znaczenie |
| --- | --- |
| `+0x00` | flagi; bit 4 oznacza wpis dziennika |
| `+0x04` | STRREF tekstu przypisanego do przejścia, czyli odpowiedzi gracza, gdy ustawiony jest bit 0 |
| `+0x08` | STRREF tekstu zapisywanego w dzienniku, gdy ustawiony jest bit 4 |
| `+0x0C` | indeks triggera, gdy ustawiony jest bit 1 |
| `+0x10` | indeks akcji, gdy ustawiony jest bit 2 |
| `+0x14` | ResRef następnego DLG, gdy przejście nie kończy dialogu |
| `+0x1C` | indeks następnego stanu w DLG wskazanym pod `+0x14` |

Źródło: [IESDP — DLG V1 format](https://argent77.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm), tabela „DLG V1 Transition table”, pola 0x0000–0x001C.

W repozytorium pola są obsługiwane w `app/sigil_sources.py`, funkcji `dialogueJournalContexts`. Odczyt akcji pod `+0x10` jest zgodny ze specyfikacją; błąd dotyczy odczytu journal STRREF-u z `+0x04` zamiast `+0x08`.

## Zalecana korekta

1. Dla przejść z ustawionym bitem 4 odczytywać wartość z `+0x08` i przypisać ją do `journal_entries`.
2. Nie przypisywać tej wartości automatycznie do `player_response`; to osobne pole `+0x04`.
3. Zachować parsowanie akcji `AddJournalEntry` z `+0x10`; ten offset jest indeksem akcji zgodnie ze specyfikacją. Ścieżka akcji wnosi w tej instalacji jeden dodatkowy, unikalny wpis (STRREF 106724).
4. Odtworzyć katalog z plików gry i zaktualizować liczniki. Samo odświeżenie UI bez ponownego zbudowania katalogu pozostawi stare konteksty.
5. Dodać test syntetycznego DLG z różnymi STRREF-ami odpowiedzi i dziennika oraz akcją `AddJournalEntry`, aby wykryć tę pomyłkę.

## Zakres i ograniczenia

Audyt odczytał źródłowe rekordy DLG z aktualnej konfiguracji gry i porównał je z wygenerowanym manifestem. Nie klasyfikował tekstów na podstawie podobieństwa treści. Po poprawce należy osobno sprawdzić konteksty `AddJournalEntry` w DLG oraz wpisy z BCS; to odrębne ścieżki zapisu do dziennika.
