# Audyt przypisania polskiego dubbingu z gry — 13.12.2026

## Zakres i wynik

Porównałem katalog nagrań z polskiej instalacji PST:EE (`voice.bif`, etykiety z `dialog.tlk`) z przypisaniami CRE/DLG, regułą wspólnego prefiksu kodu oraz kanonicznym ID postaci w plikach moda. Szczegółowa lista wszystkich klipów jest w [CSV](game-voice-assignment-audit-2026-12-13.csv).

- Katalog: **1,695** polskich plików audio.
- Postać została przypisana dla **1,407** klipów: **380** potwierdzonych bezpośrednio przez CRE/DLG i **1,027** prawdopodobnych, przypisanych po prefiksie. **288** klipów pozostało bez przypisania.
- **1,328** przypisań wskazuje ID postaci obecne w projekcie. Dalsze **79** mają rozpoznaną postać gry, ale nie mają odpowiadającego ID w obecnej obsadzie projektu.
- Porównanie z modem jest możliwe dla **112** wspólnych STRREF-ów. **112/112** zgadza się z kanonicznym ID postaci moda; nie wykryłem rozbieżności ani brakującego przypisania w tej wspólnej części.
- W stanie aplikacji jest **0** aktywnych profili typu `game_pl`. Biblioteka pokazuje więc kandydatów i automatyczne mapowanie, ale nie oznacza to, że te nagrania zostały ustawione przez użytkownika jako aktywny głos postaci.

## Jak czytać pewność

- **Potwierdzone (`cre`, `dlg`)** — kod nagrania pojawia się bezpośrednio w slotach głosu CRE lub stanie aktora w DLG. To najmocniejszy dowód przypisania.
- **Prawdopodobne (`prefix`)** — kod nie ma bezpośredniego linku, ale wspólny prefiks wskazuje na rodzinę nagrań przypisaną do tej samej postaci. Przed użyciem jako próbki wymaga odsłuchu.
- **Brak** — algorytm nie znalazł jednoznacznego przypisania. Nie należy automatycznie przypisywać tych nagrań.

`STRREF wspólny` jest jedynym kluczem użytym do porównania polskiego kodu audio z modem angielskim. Kody plików obu wersji należą do różnych przestrzeni nazw, więc ich bezpośrednie porównywanie byłoby błędne. Nagrania bez wspólnego STRREF są oznaczone jako nieweryfikowalne względem bieżącego moda, a nie jako błędne.

## Rekomendacja

Zachować w UI rozróżnienie między przypisaniem potwierdzonym i prawdopodobnym. Nie ustawiać automatycznie przypisań prefiksowych jako aktywnego głosu; przed użyciem klipu odsłuchać go. CSV zawiera kod, przypisaną postać, poziom pewności, długość, ocenę próbki i sprawdzenie STRREF.
