# Planescape: Torment EE — polskie audio

Analiza źródeł publicznych i lokalnych plików. Stan sprawdzenia: 2026-12-08. Nie uruchamiano instalatora moda, nie zmieniano plików gry i nie generowano audio.

## Zakres lokalnego sprawdzenia

Analizę wykonano na lokalnej instalacji gry i lokalnej kopii angielskiego moda. Ścieżki tych zasobów pominięto.

Gra zawiera `lang\pl_PL\dialog.tlk` (8,750,065 B) i `lang\pl_PL\data\voice.bif` (69,560,969 B). Angielski `lang\en_US\dialog.tlk` także jest obecny. Obie tabele TLK mają po 106,854 wpisy. W katalogu głównym gry nie znaleziono `PST_AI_Voices`, `weidu.log` ani `override`; istnieje natomiast `lang\pl_PL\override` z zasobami lokalizacji. Nie przesądza to o modach zainstalowanych do innych lokalizacji użytkownika.

Katalog moda zawiera `README.txt`, `setup-PST_AI_Voices.tp2`, instalator WeiDU i katalog `PST_AI_Voices`. Mod ma cztery katalogi grup audio oraz 481 plików `.tra`.

## Co rzeczywiście robi angielski mod

Plik TP2 ma tylko `LANGUAGE ~English~ ~en_US~` i wyłącznie angielskie pliki TRA. Każdy z czterech komponentów kopiuje swoją grupę plików audio do `override`, a następnie wykonuje operacje `STRING_SET` na wpisach TLK. Nie znalazłem zmian plików DLG w TP2. Przykładowy wpis TRA ma postać `@986 = ~angielski tekst~ [MO0986V]`: indeks wskazuje tekst w TLK, a nawias zawiera nazwę zasobu dźwiękowego. WeiDU dokumentuje `STRING_SET` jako podmianę wpisu TLK, a jego instalator śledzi zmiany komponentów i obsługuje odinstalowanie.

To dobry szkielet portu: zachować indeksy tekstów, grupę postaci i nazwy zasobów audio, a teksty TRA zastąpić polskimi treściami z lokalnego TLK. Angielskiego instalatora nie należy uruchamiać bezpośrednio dla polskiej gry: sam w sobie nie ma języka `pl_PL` ani polskiego TRA. Należy dodać wariant językowy PL, a test instalacji prowadzić na kopii gry z upewnieniem się, że WeiDU wybiera właściwy `lang\pl_PL\dialog.tlk`.

## Inwentaryzacja plików moda

| Grupa | WAV-y w katalogu | README deklaruje |
|---|---:|---:|
| Towarzysze | 2,401 | 2,401 |
| Ważni NPC | 749 | 749 |
| NPC poboczni | 1,284 | 1,284 |
| NPC pomniejsi | 9,890 | 9,970 |
| **Razem** | **14,324** | **14,404** |

TP2 zawiera 14,404 operacje `STRING_SET`; TRA mają 14,408 definicji, z czego 14,402 zawierają ResRef audio. Każdy z tych ResRefów ma odpowiadający mu plik audio. Zasoby mają 14,322 unikalne nazwy, a dwa pliki WAV nie są wskazywane przez TRA. Wartości w README, publicznym opisie moda i samym pakiecie różnią się: Nexus podaje 14,372 linie i 477 postaci; lokalny README podaje 14,404 linie i 480 postaci. Przy planowaniu trzeba traktować faktyczną zawartość katalogu jako źródło prawdy i zachować raport różnic.

Pliki mają rozszerzenie `.WAV`, ale wszystkie 14,324 zaczynają się nagłówkiem `OggS`; FFprobe rozpoznaje próbkę jako Vorbis, mono, 22,050 Hz. Łączny rozmiar to ok. 1.25 GB. To istotny format zgodności: generator może dawać inny WAV, więc przed konwersją całej paczki trzeba odtworzyć sposób zapisu kontenera/rozszerzenia z moda i sprawdzić wynik w grze.

W TRA 101 indeksów StrRef występuje wielokrotnie, a 21 indeksów ma przypisane różne ResRefy w różnych plikach postaci. Ponieważ `STRING_SET` zapisuje dźwięk przy wpisie TLK, jeden wpis nie może wskazywać wielu nagrań. Analiza kolejności instrukcji TP2 wykazała, że wszystkie 21 kolizji występuje w komponencie `BEGIN @4`; do polskiej paczki wybrano ostatni `STRING_SET` dla każdego StrRefu i przypisano go do postaci oraz zasobów DLG. Szczegóły mapowania i granice tej decyzji opisuje [osobny audyt](research-weidu-audio-packaging.md).

## Dopasowanie do polskiej wersji

Obie lokalne tabele TLK (EN i PL) mają taki sam rozmiar słownika: 106,854 wpisy. Mapowanie po StrRef jest właściwe dla tej instalacji. Pełny audyt lokalnego pliku polskiego wykazał jednak 78 kanonicznych StrRefów z wpisami zastępczymi (69 kropek, siedem `[no text]`, jeden `NULL NODE`, jeden `(.)`); w aplikacji trzeba dostarczyć tłumaczenie lub jawnie wykluczyć wpis.

Angielskie audio ma służyć jako referencja barwy dla tej samej postaci — nie jako gotowe polskie kwestie. Mod opisuje wszystkie głosy jako wygenerowane TTS i przypisuje postaciom różne profile; lokalna paczka zawiera gotowe kwestie, ale nie profile. Dla każdej postaci trzeba wybrać czysty fragment z jej angielskich plików i syntezować polski tekst z TLK tym głosem. VoxCPM2 jest obecnym kandydatem: obsługuje polski i angielski, klonowanie barwy z referencji i lokalne uruchomienie. Szczegóły oraz alternatywy opisano w [badaniu klonowania głosu](research-voice-cloning.md). Jakość pary angielski → polski pozostaje do odsłuchowej oceny na pilocie.

## Plan realizacji

### Etap 1 — zamrożenie bazy i manifest

1. Zachować kopię czystej instalacji gry i nie instalować jeszcze angielskiego moda.
2. Wyeksportować z PL TLK tekst dla wszystkich StrRefów wymienionych w TRA.
3. Zbudować manifest CSV/JSON: `StrRef`, polski tekst, plik TRA/postać, ResRef, grupa, status podziału narracja/mowa, status audio.
4. Raportować brakujące i powtórzone StrRefy, ResRefy, WAV-y bez odwołań oraz różnice 14,404 vs 14,324.
5. Zachować rozstrzygnięcia 21 StrRefów oparte na ostatnim przypisaniu `STRING_SET` w TP2 moda i raportować konteksty DLG, które wskazują wspólny StrRef.

### Etap 2 — lokalny pilot TTS

1. Użyć lokalnego VoxCPM2; dla każdego głosu przygotować jedną lub kilka angielskich referencji postaci, a polski tekst brać z TLK. Nie mieszać nagrań różnych postaci w jednej referencji.
2. Przygotować próbkę 50–100 linii: Morte, Annah, narrator oraz kilka NPC-ów; objąć polskie znaki, dłuższe wypowiedzi, cytaty i tekst z narracją wtrąconą w dialog. Najpierw porównać barwę z angielską referencją, polską wymowę, rytm i stabilność.
3. Utrzymać mapowanie `postać → referencja audio` w manifeście. Główne postaci i narrator wymagają ręcznej selekcji próbek; dla drugoplanowych wstępnie wybrać reprezentatywne pliki, potem odsłuchać próbkę.
4. Wygenerować próbki, sprawdzić wymowę, tempo, pauzy, głośność i zrozumiałość. Zmierzyć przepustowość lokalnego sprzętu przed estymacją czasu dla 14 tys. kwestii.

### Etap 3 — audio i paczka WeiDU

1. Generować polski tekst według manifestu, utrzymując przypisaną postać/narratora i dokładnie powiązany ResRef.
2. Konwertować do formatu zgodnego z istniejącą paczką: mono, Vorbis, 22,050 Hz i zasoby `.WAV` z kontenerem akceptowanym przez silnik. Potwierdzić to na pilocie w grze, nie opierać się wyłącznie na FFprobe.
3. Dodać `pl_PL` jako język instalatora i polskie TRA, pozostawiając osobny angielski komponent nietknięty. Użyć `STRING_SET` dla właściwej polskiej tabeli TLK i kopiować audio do zasobów moda.
4. Zachować cztery grupy instalacyjne i mechanizm odinstalowania WeiDU. Wykonać instalację na kopii gry, sprawdzić log WeiDU i sumy kontrolne TLK przed/po.

### Etap 4 — QA

1. W grze ustawić polski język i sprawdzić po jednej krótkiej i długiej kwestii w każdej grupie oraz kwestie z narracją.
2. Sprawdzić przechodzenie dialogów, wielokrotne odtworzenie, zapisy/odczyty gry, brakujące pliki i powtórne instalowanie/odinstalowanie.
3. Wygenerować raport pokrycia: liczba wierszy TLK, plików audio, unikalnych ResRefów, niejednoznacznych StrRefów i braków.

## Narzędzia

- **WeiDU** — język PL instalatora, `STRING_SET`, kopia zasobów, bezpieczna instalacja/odinstalowanie. [Oficjalna strona](https://weidu.org/) i [dokumentacja](https://weidu.org/WeiDU/README-WeiDU.html).
- **Near Infinity** — wizualne sprawdzenie zasobów DLG/TLK/BIFF i zasobów audio w instalacji.
- **VoxCPM2** — lokalny model do syntezy polskiego tekstu z angielską referencją danej postaci; wymagania, licencje i alternatywy opisano w [badaniu klonowania głosu](research-voice-cloning.md).
- **FFmpeg/FFprobe** — kontrola formatu, kanałów, częstotliwości i konwersja do formatu pilota. Nie konwertować całej paczki przed potwierdzeniem obsługi kontenera w PST:EE.
- **Python 3** — parsowanie TLK/TRA, manifest, raporty kompletności i kolejkowanie wsadowego TTS.
- **Audacity lub równoważny edytor** — opcjonalny odsłuch i ręczna kontrola próbek.

## Ryzyka i niewiadome

- Ustawienia instalatora muszą wskazać TLK `pl_PL`. Przypadkowe użycie `en_US` może modyfikować złą tabelę.
- 21 powtórzonych StrRefów z różnymi nazwami audio przypisano zgodnie z końcowym zapisem TP2; pojedynczy StrRef wciąż nie może odtwarzać różnych głosów w różnych kontekstach dialogu.
- Do wyjaśnienia pozostaje różnica 80 plików między deklarowaną liczbą kwestii a lokalną zawartością WAV; nie należy automatycznie tworzyć brakujących plików, zanim nie przejdzie się przez manifest.
- `.WAV` zawierające Vorbis nie jest zwykłym PCM WAV. Pilot w grze musi potwierdzić, że lokalne pliki są ładowane identycznie.
- Audio moda jest referencją barwy stworzoną przez autora moda, a nie oryginalnym głosem polskiego aktora. Przed publiczną dystrybucją trzeba sprawdzić warunki moda, prawa do jego nagrań referencyjnych oraz zasady publikacji wyników.
- Nie znam jeszcze oczekiwanej liczby odrębnych postaci, które muszą mieć ręcznie wybrane próbki. Czas i jakość syntezy trzeba zmierzyć na pilocie z tym samym modelem i docelowym formatem.

## Źródła

- [Nexus Mods — opis moda i wymagań](https://www.nexusmods.com/planescapetormentenhancededition/mods/16?tab=description)
- [Nexus Mods — dokumentacja i liczby deklarowane dla moda](https://www.nexusmods.com/planescapetormentenhancededition/mods/16?tab=docs)
- [Nexus Mods — opis procesu generowania głosów](https://www.nexusmods.com/planescapetormentenhancededition/articles/2)
- [WeiDU — oficjalna strona i najnowsza wersja](https://weidu.org/)
- [WeiDU — dokumentacja `STRING_SET`, instalatorów i plików TLK](https://weidu.org/WeiDU/README-WeiDU.html)
- [VoxCPM2 — oficjalne repozytorium i opis klonowania](https://github.com/OpenBMB/VoxCPM)
- [VoxCPM2 — przewodnik użycia referencji audio](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
