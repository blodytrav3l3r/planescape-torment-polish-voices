# Audyt audio źródłowego i identyfikatorów Sigil

## Wyniki skanowania lokalnych paczek

| Źródło | Wiersze / identyfikatory | Przypisane pliki audio | Wynik |
| --- | ---: | ---: | --- |
| EN / PST AI Voices | 14 404 wiersze, 14 303 unikalne STRREF-y, 101 STRREF-ów powtórzonych | 14 324 z 14 324 oczekiwanych | Brak brakujących plików i brak identycznych plików audio |
| EN2 / PST Revoiced | 15 971 wierszy i unikalnych STRREF-ów | 15 971 z 15 971 oczekiwanych | 2 124 dodatkowe pliki niepowiązane z wierszem TRA; wykryto 312 plików o powtórzonej zawartości w 275 grupach |
| PST Forever w „Inne mody” | własne klucze `@...`, nie STRREF-y gry | 91 WAV | To próbki/efekty wyboru głosu, inkantacji, pojemników i innych funkcji moda; brak przypisań tych plików do kwestii TLK/STRREF. Nie są podglądem dubbingu dialogu. |

## Zgodność STRREF i tekstu

- EN ma 14 404 wiersze mapujące się po tym samym STRREF-ie do projektu; tekst EN jest zgodny z oryginalnym angielskim TLK w 14 402 z nich. Dwa różniące się teksty należy zostawić oznaczone do sprawdzenia, zachowując STRREF gry.
- EN2 współdzieli 14 196 STRREF-ów z EN. Gdy oba źródła mają tę samą kwestię, EN jest wyświetlane i używane jako audio referencyjne, a EN2 jest pomijane.
- EN2 ma 99 identyfikatorów spoza oryginalnego TLK; te wpisy zachowują własne identyfikatory moda. Nie należy ich renumerować na podstawie podobnego tekstu bez potwierdzonego odpowiednika w grze.
- Audyt EN2 zawiera 35 kandydatów znalezionych po tekście, 114 różnic tekstu względem EN TLK oraz 1 740 pozycji bez linii polskiego projektu. Samo podobieństwo tekstu nie zmienia oryginalnego STRREF-u.
- Polski TLK i EN TLK mają po 106 854 pozycji. Dla każdej pozycji gry katalog trzyma wspólny numer STRREF, a osobne wpisy modów są oznaczane jako mod-only/EN2-only.

## Odtwarzanie i filtrowanie

Źródła EN mają po skanowaniu wszystkie oczekiwane pliki audio. EN2 również ma wszystkie pliki oczekiwane przez jego TRA; dodatkowe pliki bez wpisu TRA nie są automatycznie przypinane do tekstu. Podgląd wiersza korzysta z istniejącego bezpiecznego endpointu audio EN/EN2.

Dodany filtr **Audio angielskie** pozwala pokazać teksty z przypisanym audio EN/EN2 albo teksty bez takiego audio. W 64 038 wpisach widocznych w katalogu jest 14 303 STRREF-ów z audio EN, 1 716 z audio tylko EN2 po zastosowaniu priorytetu EN i 48 019 bez przypisanego audio EN/EN2. Liczy tylko audio powiązane wpisem źródłowym; luźne pliki dźwiękowe moda bez STRREF/TRA nie są uznawane za audio kwestii. Przy konflikcie źródeł filtr respektuje priorytet EN.

## Granice identyfikatorów

- TLK/StrRef gry jest nadrzędnym identyfikatorem dla tekstów obecnych w grze.
- EN i EN2 zachowują swój STRREF, gdy nie istnieje rekord gry.
- Modowe klucze typu `@voice.*` z PST Forever opisują ustawienia instalatora i nie są numerami dialog.tlk. Nie należy automatycznie przenosić ich do puli dubbingu.
- Pliki WAV PST Forever nie zawierają mapy StrRef → kwestia; bez jawnego mapowania w DLG/TRA nie przypisuje się ich do tekstu.
