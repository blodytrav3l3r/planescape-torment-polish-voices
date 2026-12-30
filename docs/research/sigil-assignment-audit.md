# Audyt przypisania STRREF-ów do kategorii i postaci

## Zakres

Katalog został zbudowany z oryginalnego `dialog.tlk` EN i polskiego `dialog.tlk`, zasobów gry indeksowanych przez `chitin.key` i archiwa BIF, plików dialogów DLG, CRE, ARE, ITM, SPL, tabel 2DA/IDS i skryptów BCS. Zestawiono też wpisy oraz audio EN i EN2 i polskie linie projektu. Przy wspólnym wpisie EN/EN2 za tekst referencyjny uznaje się EN, zgodnie z regułą projektu.

Nie uruchamiano gry. W lokalnym katalogu nie ma zaimportowanego eksportu runtime (`runtime_catalog_imported=false`), więc nie można potwierdzić danych zależnych od bieżącego zapisu gry, dynamicznych wpisów bestiariusza i części indeksu zadań.

## Jakie dane rozstrzygają przypisanie

- **StrRef → tekst:** indeks w TLK. Sam numer identyfikuje tekst, ale nie mówi, kto go wypowiada ani w jakim panelu jest użyty.
- **Dialog → mówca / gracz:** DLG wskazuje StrRef-y wypowiedzi, przejścia i wpisy dziennika. Pliki CRE dostarczają nazwy postaci oraz bazowego DLG.
- **Postać w lokacji → DLG:** rekord aktora ARE wskazuje CRE oraz może nadpisać DLG dla danego obszaru. Dodany odczyt ARE daje katalogowi kontekst obszaru, aktora, CRE i DLG.
- **Przedmioty:** pola nazwy i opisu w ITM wskazują osobne StrRef-y; opisy czarów biorą dane z SPL oraz tabeli SPELDESC 2DA.
- **Zadania i dziennik:** przejścia DLG i akcje `AddJournalEntry` w BCS łączą StrRef z typem wpisu przez `JOURTYPE.IDS`. Część wpisów rozpoznano dodatkowo po jednoznacznej formie celu lub wyniku zadania.
- **Teksty interfejsu i pomocy:** odwołania z UI.MENU oraz wybranych tabel 2DA są oznaczane jako UI/pomoc i nie trafiają do zwykłej puli dialogów.
- **Niepewne wpisy:** dokładne dopasowanie tekstu może przenieść wpis, jeśli wskazuje jedną kategorię. Reguły tekstowe klasyfikują tylko czytelne kształty: opis przedmiotu, bestiariusz, cel zadania, nazwa albo etykieta UI. Pozostałe pozostają „Pozostałe teksty / do klasyfikacji”.

## Wynik aktualnego katalogu

Kategorie mogą się nakładać, dlatego liczby nie sumują się do całkowitej liczby wpisów.

| Kategoria / miara | Liczba |
| --- | ---: |
| Wpisy widoczne w katalogu | 64 038 |
| Dialogi NPC z odwołaniem DLG | 15 615 |
| STRREF-y dialogów z kandydatem właściciela z CRE/ARE | 12 910 |
| Odpowiedzi Bezimiennego | 43 195 |
| Opisy przedmiotów rozpoznane po ITM lub treści | 1 024 |
| Dziennik | 803 |
| Zadania | 85 |
| Bestiariusz | 179 |
| Bez polskiego tekstu / placeholder w TLK PL | 467 |
| Pozostałe, bez wystarczającego przypisania | 2 100 |
| Aktorzy ARE z nadpisanym DLG | 306 |
| Wystąpienia aktorów CRE na obszarach ARE | 1 135 |

Przykłady po korekcie: STRREF 137 i 144 są opisami przedmiotów na podstawie ITM; 3510 i 3513 rozpoznano jako opisy obiektów/przedmiotów po treści; 3647 jako opis Bestiariusza; 3811, 3813, 3815 i 3838 jako cele lub opisy zadania. STRREF 30 pozostaje nazwą przedmiotu, a 253 i 254 nazwami, nie kwestiami do nagrania.

## Co nadal pozostaje niepewne

2 100 wpisów ma tekst w grze, ale nie ma jednoznacznego odwołania DLG/ITM/ARE/BCS/UI ani bezpiecznego dopasowania po treści. Ta grupa zawiera krótkie wypowiedzi, okrzyki i opisy, które mogą być dialogiem, tekstem zdarzenia albo wpisem pomocniczym. Nie przypisuję ich arbitralnie do postaci. 336 wpisów oznaczonych jako brak polskiego tekstu trzeba odróżniać od tekstu dialogu: brak tekstu PL nie jest dowodem, że wpis ma być czytany przez NPC.

## Zmiany w katalogu

- Dodano indeks aktorów ARE i pokazanie źródła ARE/CRE/DLG w szczegółach wiersza.
- Uzupełniono kandydatów właściciela dialogu na podstawie DLG nadpisanego w ARE.
- Dodano ostrożne reguły rozpoznawania opisów, wpisów bestiariusza i zadań po tekście.
- Zachowano brakujące tłumaczenia jako nakładkową kategorię „Brak polskiego tekstu”, równolegle z kategorią treści (np. Dialog NPC).
- Zaktualizowano lokalny `manifests/generated/sigil-catalog.json`; serwer odświeża go po zmianie czasu pliku.

## Źródła formatów

- [IESDP: ARE](https://iesdp.bgforge.net/file_formats/ie_formats/are_v9.1)
- [IESDP: TLK](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm)
- [IESDP: KEY](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/key_v1.htm)
- [IESDP: DLG](https://argent77.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm)
- [IESDP: ITM](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/itm_v1.1.htm)
- [IESDP: PSTEE akcje skryptów](https://iesdp.bgforge.net/scripting/actions/psteeactions)
