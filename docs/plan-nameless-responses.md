# Plan wdrożenia odpowiedzi Bezimiennego

> **Dokument planistyczny — historyczny.** Plan powstał przed wdrożeniem widoku odpowiedzi Bezimiennego. Aktualny opis zachowania aplikacji, ograniczeń i użycia znajduje się w [przewodniku odpowiedzi Bezimiennego](nameless-responses.md). Poniższe sekcje 1–6 zachowują pierwotny zakres i kolejność prac; nie należy traktować ich jako listy funkcji, których aplikacja nadal nie ma.

## Cel i zakres

W panelu Postacie dodać specjalną sekcję **Bezimienny**. Użytkownik przegląda wybory gracza, słucha oryginalnych próbek głosu, wybiera głos i model, generuje odpowiedzi, zatwierdza konkretne wersje i eksportuje osobny komponent moda. Przy odpowiedzi z audio dostępny jest przycisk 🔊 do odsłuchu w aplikacji. Opcjonalny odsłuch w samej grze wymaga osobnego sprawdzenia zachowania silnika PST:EE.

## Stan wyjściowy

- `scripts/audit_player_responses.py` czyta przejścia DLG i teksty PL/EN z TLK. Eksport `generated/player-responses/player-responses.csv` zawiera 43 203 unikalne odwołania i 45 126 wystąpień. Zawiera też testowy dialog ROBTEST oraz opisy przedmiotów. Liczby rzeczywistych wypowiedzi jeszcze nie ustalono.
- Własne sloty Bezimiennego w CRE `CHARBASE` prowadzą do 11 zasobów audio. Odsłuchane technicznie pliki WAV i indeks są w `generated/player-responses/nameless-voice-samples/`. To krótkie okrzyki i reakcje, nie dubbing wszystkich odpowiedzi. Szczególnie warto odsłuchać NAM035, NAM036, NAM038 i NAM040. Jakość barwy i język należy potwierdzić odsłuchem.
- Obecny eksport WeiDU używa `STRING_SET` z tekstem i ResRef audio oraz konwersji do formatu gry. Wybory gracza wymagają osobnej klasyfikacji, ponieważ sam StrRef może być używany także przez NPC lub inne zasoby.

## 1. Katalog odpowiedzi

1. Wydzielić czytnik do modułu `app/player_responses.py` i współdzielić go z audytem. Czytać wyłącznie przejścia z flagą tekstu odpowiedzi, walidować granice tabel i odróżniać stany NPC od odpowiedzi gracza.
2. Zachować StrRef, tekst PL/EN, DLG, numer stanu i przejścia, kolejność wyboru, warunki i cel przejścia. Związek z rozmówcą ustalać z CRE i grafu DLG, oznaczać niepewne przypisania. Nie interpretować nazwy DLG jako dowodu tożsamości mówiącego.
3. Wykluczyć zasoby testowe i teksty przedmiotów na podstawie sprawdzalnych reguł. Zachować rekordy niejednoznaczne w osobnym widoku do kontroli. Wykryć StrRef używane również przez NPC, różne warianty płci, znaczniki `<...>` i puste teksty. Raportować liczniki na każdym etapie.
4. Indeksować raz na zmianę zasobów gry, z wersją schematu i identyfikatorem instalacji. Stronicować po stronie serwera. Zachować wiele kontekstów jednego StrRef i nie scalać różnych StrRef tylko dlatego, że tekst jest identyczny.

## 2. Głos Bezimiennego

1. Dodać specjalną postać `nameless` niezależną od Narratora i NPC `noname`. W bibliotece pokazać 11 potwierdzonych slotów CHARBASE wraz z kodem, kategorią, długością i odtwarzaczem.
2. Użytkownik wybiera próbkę, odsłuchuje, zatwierdza dokładną transkrypcję i ustawia ją jako aktywną. Zapisać źródło, język, transkrypcję i ustawienia postaci. Brak tekstu próbki uruchamia lokalny Whisper przed syntezą. Krótkie reakcje niewerbalne oznaczać i nie wymyślać transkrypcji.
3. Umożliwić wybór próbki Hi‑Fi oraz ustawień wymowy. Wygenerować próbne odpowiedzi o różnej długości i emocji, porównać silniki. Zatwierdzony głos pozostaje przypisany po zmianie silnika.

## 3. Interfejs

- W panelu Postacie osobny przycisk **Bezimienny** podobny do Narratora. Otwiera widok odpowiedzi z liczbą tekstów, wygenerowanych i zatwierdzonych dla wybranego modelu oraz skrótem do ustawień głosu.
- Filtry tekstu, rozmówcy, DLG, statusu, modelu, przypadków niejednoznacznych i zmiennych tekstowych. Przycisk **Wyczyść filtry** w tym widoku. Stronicowanie i zaznaczanie strony lub całego wyniku filtra z wyraźnym licznikiem.
- Każdy zwarty wiersz pokazuje pełny tekst PL, rozwijany EN i kontekst rozmowy, StrRef, status oraz przycisk 🔊 z dostępną nazwą „Odsłuchaj odpowiedź …”. Bez pliku przycisk jest wyłączony z wyjaśnieniem. Po kliknięciu odtwarzacz pozwala zatrzymać i przewinąć audio. Odtwarzanie kolejnego nagrania zatrzymuje poprzednie.
- Akcje generowania, anulowania, odsłuchu, zatwierdzenia, cofnięcia zatwierdzenia i wyboru wersji mają działać tak jak w istniejących Kwestiach. Nie nadpisywać zatwierdzonych plików. Stosować wspólne style, focus, responsywność i odstępy projektu.

## 4. Generowanie i zapis

1. Dodać API listy i szczegółów odpowiedzi, wyboru głosu, kolejki generowania, wersji audio, odtwarzania i recenzji. Walidować identyfikatory i ograniczać ścieżki do katalogów projektu. Oddzielić indeks odpowiedzi od manifestu NPC.
2. Wykorzystać istniejące adaptery TTS, normalizację polskiej wymowy i kolejkę. Przed syntezą uzupełnić brakującą transkrypcję lokalnie. Pominąć niebezpieczne do rozwinięcia znaczniki do czasu ręcznej decyzji. Przy kontekście emocjonalnym pozwolić ustawić kierunek wykonania i nadpisać go dla odpowiedzi.
3. Zapisywać wersje według StrRef, silnika, wersji ustawień i sygnatury tekstu/próbki. Przy zmianie tekstu lub głosu oznaczać wynik jako nieaktualny. Zatwierdzenie dotyczy konkretnego pliku i wersji. Awaria lub anulowanie nie może uszkodzić poprzedniego audio.
4. Dla identycznego StrRef używanego w różnych kontekstach stosować jedno nagranie tylko po potwierdzeniu zgodności. Konflikty wymagające rozdzielenia StrRef blokują eksport do czasu rozwiązania.

## 5. Mod i odsłuch w grze

1. Najpierw przygotować mały test 2–3 rzeczywistych wyborów w odizolowanej kopii instalacji. Sprawdzić przypisanie audio do TLK i zachowanie gry po kliknięciu odpowiedzi oraz przy samym wyświetleniu wyborów. Samo przypisanie dźwięku nie gwarantuje automatycznego odtwarzania odpowiedzi gracza.
2. Dodać osobny opcjonalny komponent WeiDU **Odpowiedzi Bezimiennego**. Eksportować wyłącznie zatwierdzone wersje wybranego silnika, stosować unikalne nazwy zasobów do 8 znaków i kontrolę kolizji z NPC. Konwertować do formatu sprawdzonego w grze. Zachować istniejące teksty i warianty płci, podstawiać wyłącznie właściwy dźwięk.
3. Gdy silnik nie odtwarza dźwięku odpowiedzi, zbadać możliwość bezpiecznej modyfikacji DLG po wyborze. Nie podmieniać głosu NPC ani nie zmieniać warunków, akcji i kolejności odpowiedzi. Jeśli natywny głośniczek w grze okaże się niewykonalny, pozostawić odsłuch w aplikacji i udokumentować ograniczenie. Dodanie przycisku do UI gry wymaga odrębnego pilotażu i testów zgodności.
4. Raport gotowości pokazuje zakres eksportu, braki, konflikty i niezatwierdzone wersje. Umożliwić eksport częściowy jawnie wybranego zakresu. Instalacja i deinstalacja WeiDU muszą przywracać poprzedni stan. Zweryfikować współpracę z istniejącym komponentem NPC i innymi modami.

## 6. Testy i kolejność prac

1. Testy parsera na małych sztucznych DLG/TLK, w tym testowe zasoby, powtórzenia, nieprawidłowe offsety i współdzielone StrRef. Porównać wynik z audytem lokalnej instalacji.
2. Testy API katalogu, zapisu głosu i wersji, braku transkrypcji, anulowania, zatwierdzania i izolacji od NPC. Testy UI dla filtrowania, odsłuchu, błędów i wąskiego ekranu.
3. Testy pakowania i instalacji WeiDU w kopii gry, sprawdzenie plików, wpisów TLK, deinstalacji i kolizji. Ręczny test w grze potwierdza faktyczne odtwarzanie.
4. Pilot jakości na reprezentatywnych odpowiedziach, następnie partie z kontrolą odsłuchową. Rozszerzenie pełnej biblioteki dopiero po potwierdzeniu klasyfikacji i zachowania gry.

## Źródła

- [Dokumentacja WeiDU](https://weidu.org/WeiDU/README-WeiDU.html) opisuje odpowiedzi `REPLY` i przypisywanie zasobów dźwięku do tekstu.
- [Format D](https://gibberlings3.github.io/iesdp/file_formats/misc_formats/d.htm) opisuje stany i odpowiedzi dialogowe.

## Stan wdrożenia

Widok **Bezimienny** otwiera się z panelu **Kwestie**; nie jest osobną zakładką nawigacji. Dostępne są katalog odpowiedzi, kontekst DLG, wybór próbki z gry lub własnego pliku, transkrypcja i ustawienia wykonania. Po wybraniu silnika można generować pojedyncze odpowiedzi lub zaznaczoną stronę, przerwać kolejkę, odsłuchać i zatwierdzić konkretną wersję. Liczniki dotyczą wybranego silnika. Aktualną instrukcję obsługi zawiera [przewodnik](nameless-responses.md), a publiczne endpointy opisuje [referencja API](api-reference.md).

Eksport tworzy opcjonalny komponent WeiDU w paczce projektu lub osobny ZIP. Uwzględnia wyłącznie zatwierdzone wersje z aktualnym głosem, tekstem i kierunkiem wykonania. Teksty współdzielone z NPC, zawierające zmienne lub bez ustalonego rozmówcy są blokowane. Katalog obejmuje również przejścia bez powiązania z CRE, oznaczone jako niepewne.

Komponent odpowiedzi Bezimiennego nie przypisuje dźwięku do wpisów TLK odpowiedzi; `STRING_SET` zmienia tylko tekst i usuwa przypisanie dźwięku, aby uniknąć automatycznego odtwarzania odpowiedzi przez silnik i przerywania głosu NPC. Zamiast tego komponent patchuje `UI.MENU` i po kliknięciu odpowiedzi odtwarza dźwięk dopasowany po tekście wiersza (`dialogTable`/`dialogResponses`) do ResRef-u `PN` + sześciocyfrowy zapis szesnastkowy STRREF-u przez `Infinity_PlaySound` na kanale GUI. Przy identycznym tekście wybierany jest deterministycznie pierwszy wybrany STRREF. Składnia TP2 została sprawdzona przez WeiDU; instalacja w odizolowanej kopii oraz faktyczne odtwarzanie i zgodność czasowa w silniku gry pozostają do potwierdzenia. Głośniczek w aplikacji działa dla zapisanych wersji.

W kreatorze wydania można włączyć eksperymentalny komponent głośniczków w grze. WeiDU sprawdza układ listy odpowiedzi w UI.MENU i wymaga komponentu odpowiedzi Bezimiennego (komponent nr 4 w pełnej paczce, nr 0 w osobnej). Przycisk jest renderowany jako `>` w stylu przycisku gry i odtwarza odpowiedź przed wyborem, korzystając z tej samej mapy tekst → ResRef. Osobny komponent menu może włączać i wyłączać numery STRREF dla dialogów NPC oraz Bezimiennego przez `C:StrrefOn()` i `C:StrrefOff()`. Zmiany innych modów w UI.MENU mogą uniemożliwić instalację. Składnia paczki jest walidowana przez WeiDU, ale instalacja i działanie przycisków w PST:EE nadal wymagają testu na kopii gry.
