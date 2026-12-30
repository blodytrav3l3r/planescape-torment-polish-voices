# Porównanie podziału tekstów bez kwestii Bezimiennego

## Zakres i metoda

Porównanie korzysta z lokalnego katalogu `manifests/generated/sigil-catalog.json`, plików audio/TRA moda `EN2/PST_Revoiced`, opisu `EN2/PST_Revoiced-README.txt` i katalogu opcji PST Forever w `vendor/pst-ee-forever/src/core/options_catalog.cpp`.

Liczby oznaczają unikalne STRREF-y w kategorii, a nie unikatowe brzmienia tekstu. Odpowiedzi gracza (`player_response`, kwestie Bezimiennego) są pominięte. STRREF-y mogą być użyte w więcej niż jednej kategorii, więc suma kolumn kategorii może być większa od liczby unikalnych STRREF-ów.

## Kategorie i liczby

| Kategoria | Nasz katalog: STRREF-y | Z polskim tekstem | Z audio EN2 przypisanym do kategorii |
| --- | ---: | ---: | ---: |
| Dialogi NPC | 15 505 | 15 478 | 15 419 VV |
| Opisy przedmiotów | 1 025 | 1 020 | 904 VT + 1 VV |
| Opisy zaklęć | 205 | 205 | 98 VT |
| Dziennik | 797 | 796 | 788 VT |
| Zadania | 90 | 90 | 26 VT |
| Teksty oględzin | 323 | 323 | 318 VV |
| Biografie | 8 | 8 | 8 VT |
| Bestiariusz | 179 | 179 | 140 VT + 4 VV |
| Pomoc postaci / umiejętności | 0 | 0 | 0 |

Łącznie te kategorie obejmują **18 131 unikalnych STRREF-ów**, z których **18 098** ma polski tekst w katalogu. Jest jeden STRREF wspólny dla dwóch kategorii. To liczby katalogu projektu, a nie dowód, że każda pozycja jest faktycznie wyświetlana w grze.

EN2 zawiera około 18 tys. linii według własnego README. Lokalnie `voices.tra` ma 15 971 unikalnych STRREF-ów VV; są 15 972 pliki `VV*.WAV` (jeden plik nie ma wpisu TRA) oraz 2 123 pliki `VT*.WAV`. Są to zasoby angielskiego audio, nie polskie tłumaczenia.

## Czy podział jest taki sam?

Nazwy głównych kategorii tekstowych są zgodne z zakresem odczytu PST Forever: oględziny, dziennik, zadania, biografie, bestiariusz, opisy przedmiotów i opisy zaklęć. PST Forever opisuje te możliwości w `options_catalog.cpp`, a README EN2 potwierdza, że jego audio dostarcza materiał dla tych funkcji.

Nie wszystkie kafelki ze zrzutu są kategoriami tekstów. „Ucinanie starych kwestii” oraz „Panel czytania” określają zachowanie odtwarzania i nie zwiększają liczby tekstów.

PST Forever nie zawiera osobnego korpusu polskich tekstów gry. Lokalny `lang/pl_PL/strings.tra` tłumaczy etykiety narzędzia konfiguracji; teksty gry pochodzą z `dialog.tlk` i danych runtime. EN2 README dodatkowo ostrzega, że mod nie jest przeznaczony do nieangielskiej instalacji i może zastąpić teksty zmodyfikowanych linii angielskimi. Wobec tego nie ma równej listy „polskich tekstów PST Forever”, z którą można porównać liczby jeden do jednego. Uczciwe porównanie to polskie STRREF-y w naszym katalogu kontra zasoby audio EN2.

## Ograniczenia potwierdzenia

Manifest ma `runtime_catalog_imported=false`. Nie zawiera bieżącego eksportu list zadań, bestiariusza ani pomocy postaci z PST Forever. Dlatego:

- 90 wpisów kategorii „zadania” jest klasyfikacją katalogu; bez eksportu runtime nie można potwierdzić, że odpowiadają 90 aktywnym wpisom zadań.
- 179 wpisów bestiariusza ma polski tekst, ale **140** ma pasujący istniejący EN2 `VT` i jest potwierdzone przez zgodność tekstu EN; pozostałych 39 nie należy uznawać za potwierdzone wpisy runtime.
- 0 wpisów pomocy postaci wynika z braku eksportu runtime, a nie z dowodu, że gra nie ma takich opisów.

## Źródła lokalne

- `manifests/generated/sigil-catalog.json` — liczby STRREF-ów, polskie teksty, mapowania kategorii i indeks audio.
- `EN2/PST_Revoiced-README.txt` — deklarowany zakres i ograniczenie językowe EN2.
- `EN2/PST_Revoiced/tra/voices.tra` oraz `EN2/PST_Revoiced/audio/VV*.WAV`, `VT*.WAV` — indeks EN2 i pliki źródłowe audio.
- `vendor/pst-ee-forever/src/core/options_catalog.cpp` — opcje voice/read-aloud i ich opisy.
- `.tools/pst-ee-forever/sigil-voice-runtime/pst_forever/lang/pl_PL/strings.tra` — polskie etykiety UI PST Forever.
- `app/catalog_inventory.py` i `app/sigil_runtime_catalog.py` — sposób klasyfikacji źródeł oraz format runtime export.
