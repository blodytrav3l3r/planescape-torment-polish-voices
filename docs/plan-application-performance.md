# Plan optymalizacji responsywności aplikacji

## Stan wdrożenia optymalizacji UI

Wdrożone w bieżącym zakresie:

- Odświeżenie dialogów nie czeka na zakończenie odtwarzania; zachowuje odtwarzacze o tym samym źródle i zatrzymuje odtwarzanie elementów opuszczających widok.
- Zapis tekstu, wykluczenie i zmiana ochrony dubbingu nie pobierają ponownie całej obsady. Liczniki projektu odświeżają się wspólnie po krótkim debounce.
- Zaznaczenie dialogów postaci wykorzystuje liczniki zwrócone przez API i nie pobiera ponownie pełnej listy postaci.
- Statusy audio są współdzielone w procesowym cache’u per kwestia. Kosztowny skan odbywa się poza blokadą cache’u; wpisy są zapisywane tylko wtedy, gdy rewizja nie zmieniła się podczas obliczeń.
- Znaczniki audio korzystają z cache’u uwzględniającego metadane pliku, a wyszukiwanie dialogów ponownie wykorzystuje znormalizowane pola manifestu.
- Postęp startowych modułów obsady, podsumowania i gotowości paczki obejmuje teraz skan statusów audio; paski nie pozostają na 0% podczas tej pracy.
- Ręczne odświeżenie biblioteki audio unieważnia cache statusów, aby pobrać zmiany dokonane poza aplikacją.

Pełne wczytanie przy starcie pozostaje bez zmian. Nie zmieniono silników, modeli, ustawień inferencji ani kodu generowania audio.

Pozostałe punkty planu wymagają osobnego pomiaru lub wdrożenia: baseline czasów endpointów na działającym serwerze, odchudzenie payloadu obsady przy starcie, cache manifestu launchera oraz indeksowanie katalogu referencji. Nie należy uznawać ich za zakończone na podstawie zmian powyżej.

## Cel nadrzędny

Interfejs ma uruchamiać się i reagować sprawnie przy pełnym manifeście 14 404 kwestii i setkach postaci, a liczniki, statusy oraz gotowość paczki muszą nadal zgadzać się z plikami audio i stanem użytkownika.

## Zakres i niezmienniki

- Plan dotyczy ładowania, odczytów API, liczenia statusów, wyszukiwania i renderowania interfejsu.
- Nie zmieniamy generatora audio: silników, modeli, ustawień inferencji, funkcji syntezy, kolejki generowania ani formatu i jakości wygenerowanych plików.
- Istniejące pliki audio, próbki, zatwierdzenia, teksty, wykluczenia, manifest lokalny i bieżące zadania generowania pozostają zachowane.
- Cache może przyspieszać odczyty, ale nie może utrwalać błędnego stanu po zmianie tekstu, próbki głosu, zatwierdzenia, pliku audio ani konfiguracji.
- Okno startowe pozostaje widoczne do załadowania danych potrzebnych do pierwszego użycia interfejsu. Ciężkie dane dotyczące niewybranych postaci i nieotwartych narzędzi mogą być doładowywane później.

## Faza 0 — pomiar i kontrakt poprawności

**Jak służy celowi:** ustala, które operacje naprawdę spowalniają aplikację, zanim zostanie zmieniony ich sposób działania.

### Zakres

- Zmierzyć zimny start launchera, czas do gotowego interfejsu, czas odpowiedzi endpointów i czas renderowania widoków.
- Osobno zmierzyć `GET /api/dialogues`, `/api/summary`, `/api/characters`, `/api/package/readiness` oraz katalog referencji audio przy bieżącym manifeście i typowej liczbie nagrań.
- Zapisywać czasy i liczbę analizowanych rekordów; nie zapisywać tekstów dialogów, ścieżek prywatnych ani zawartości audio w logach pomiarowych.
- Ustalić wyniki odniesienia dla liczników: wygenerowane, aktualne, nieaktualne, do odsłuchu, zatwierdzone, brakujące i gotowość paczki.

### Źródła i wzorce

- Start równoległych żądań: `web/app.js`, `startupTasks` około linii 2205.
- Pomiar aktualności nagrania: `app/server.py`, `generation_signature()` i `generated_audio_is_current()` około linii 1070–1096.
- Liczniki i audyt postaci: `app/server.py`, `counts_for_lines()` około linii 1202 oraz `characters()` około linii 1700.
- API odczytowe: `app/server.py`, endpointy `/api/summary`, `/api/package/readiness`, `/api/characters` i `/api/dialogues` około linii 1600–1778.
- Istniejące testy API i paczki: `tests/test_translation_package_api.py`.

### Weryfikacja

- Zmierzyć endpointy oraz widoki przed zmianami i zachować wyniki jako punkt odniesienia.
- Potwierdzić, że instrumentacja nie zmienia odpowiedzi endpointów i nie ujawnia danych lokalnych.

### Ochrona zakresu

- Nie dodawać pomiarów do pętli inferencji ani kodu `tracked_generate()`/`run_generation()`.
- Nie ładować ani nie zwalniać modelu w celu wykonania pomiaru.

## Faza 1 — wspólny indeks statusów audio

**Jak służy celowi:** usuwa powtarzane odczyty plików i wyliczenia statusu, zachowując istniejące znaczenie statusów.

### Zakres

- Dodać procesowy indeks odczytowy, który dla każdej kwestii wylicza raz: obecność audio, obecność znacznika, zgodność istniejącego podpisu, zatwierdzenie i gotowość do paczki.
- Wykorzystać ten sam indeks przy podsumowaniu, licznikach postaci, filtrowaniu kwestii i gotowości paczki.
- Zapamiętać podpisy profili głosowych w obrębie odświeżenia i ograniczyć sprawdzanie ich plików referencyjnych do zmian metadanych lub profilu.
- Dodać rewizję/inwalidację indeksu dla zmian tekstu, próbki/profilu, zatwierdzeń, wykluczeń, zakończonych plików audio oraz przeładowania stanu.
- Przy starcie wykonać pojedynczy przegląd plików audio; w trakcie pracy aktualizować tylko zmienione rekordy.
- Pozostawić obecną semantykę `generated_audio_is_current()` i podpisu generowania; optymalizacja ma używać jej jako źródła prawdy, a nie zmieniać.

### Źródła i wzorce

- Atomowy zapis stanu i centralna aktualizacja: `app/server.py`, `update_state()` i `save_state()` około linii 400–440.
- Zmiana tekstu i unieważnienie zatwierdzeń: `app/server.py`, `update_translation()` około linii 1779+.
- Zakończenie zapisu pliku i znacznika: `app/server.py`, obsługa zakończonej kwestii około linii 3150–3180. To miejsce może jedynie powiadomić indeks o nowym pliku; syntezy nie zmieniać.
- Statusy, które trzeba zachować: `line_status()`, `audio_ready_for_package()` oraz istniejące testy w `tests/test_translation_package_api.py` i `tests/test_generation_signature_compat.py`.

### Weryfikacja

- Porównać odpowiedzi i liczniki nowego indeksu z bezpośrednim wyliczeniem na fixtures testowych dla: brakującego audio, aktualnego audio, nieaktualnego audio, ręcznego zatwierdzenia, ciszy i wykluczonej kwestii.
- Sprawdzić unieważnianie po zmianie tekstu, profilu, zatwierdzenia i wymianie pliku.
- Zmierzyć, że powtarzane odczyty summary/characters/readiness nie wykonują ponownie sprawdzenia wszystkich znaczników.

### Ochrona zakresu

- Nie modyfikować `generation_signature()` formatu, parametrów silnika, podziału tekstu, generowania próbek, `run_generation()` ani `tracked_generate()`.
- Indeks ma zmieniać wyłącznie odczyt i agregację statusów; błędny lub brakujący wpis cache musi dać się bezpiecznie przeliczyć ze źródeł.

## Faza 2 — szybki start i lekkie listy postaci

**Jak służy celowi:** pokazuje użyteczny interfejs szybciej i nie liczy szczegółowego audytu wszystkich 480 postaci przy każdym odświeżeniu.

### Zakres

- Rozdzielić lekką listę postaci (nazwy, kategorie, liczniki, status próbki) od szczegółów wybranej postaci (pełny audyt próbki, warianty głosu, sugerowany tekst).
- Przenieść do endpointu szczegółów wybranej postaci obliczenia `reference_audit()`, `samples_for_character()` i `suggested_sample_text()`.
- Wyrenderować listę postaci z cache i debounce wyszukiwania; rozważyć wirtualizację listy, jeśli pomiar pokaże koszt DOM.
- Utrzymać blokujące okno startowe do czasu załadowania głównych elementów potrzebnych do pracy. Szczegóły głosu nieaktywnej postaci mogą ładować się po jej wybraniu.
- Doładowywać gotowość instalatora dopiero, gdy użytkownik otworzy sekcję paczki albo rozpocznie kompilację.

### Źródła i wzorce

- Obecny pełny payload wszystkich postaci: `app/server.py`, `characters()` około linii 1700–1730.
- Obecne wyszukiwanie/renderowanie listy: `web/app.js`, `refreshCharacters()` i `renderCharacters()` około linii 511–570.
- Sekcje startowe i blokada okna ładowania: `web/app.js`, `startupTasks` i `hideInterfaceLoading()` około linii 2180–2235.
- Kontrakt endpointów opisany w `docs/api-reference.md`.

### Weryfikacja

- Sprawdzić wyświetlanie wszystkich kategorii, statusów kafelków, wyboru postaci i próbek.
- Potwierdzić, że widok głosów nadal pokazuje pełny audyt po wybraniu postaci.
- Porównać czas do gotowości interfejsu oraz rozmiar odpowiedzi `/api/characters`.

### Ochrona zakresu

- Nie usuwać danych ani funkcji z listy postaci; rozdzielić jedynie dane ogólne i szczegółowe.
- Nie pokazywać gotowego ekranu, zanim nie będą dostępne dane wymagane do pierwszej pracy.

## Faza 3 — indeksy wyszukiwania i filtrowania dialogów

**Jak służy celowi:** przyspiesza wpisywanie zapytań i zmianę filtrów bez pełnego skanowania manifestu dla każdej interakcji.

### Zakres

- Utrzymywać indeksy rekordów po postaci, grupie, brakującym tekście, długości ResRef oraz statusie audio.
- Przechowywać znormalizowane warianty tekstu angielskiego/polskiego i StrRef do wyszukiwania; teksty robocze unieważniają tylko dotyczący ich wpis.
- Indeksować nagrania referencyjne po mówcy, ResRef i jakości, aby stronicowanie katalogu nie wymagało ponownego audytu wszystkich plików. Wyniki długości/jakości wiązać z fingerprintem pliku i unieważniać po podmianie.
- Używać przecięć zbiorów identyfikatorów i sortowania stabilnego dla filtrów, zamiast budować całą listę `filtered` od nowa.
- Zachować stronicowanie po 35 kwestii i limit API 100; renderować tylko bieżącą stronę.
- Wirtualizację kart dialogowych rozważać tylko wtedy, gdy benchmark pokaże, że renderowanie bieżącej strony jest kosztowne.

### Źródła i wzorce

- Obecne skanowanie i filtrowanie całej listy: `app/server.py`, `dialogues()` około linii 1732–1778.
- Obecna strona 35 kwestii: `web/app.js`, `refreshDialogues()` około linii 1409–1423.
- Katalog referencji z filtrami i paginacją: `app/server.py`, `reference_audio_catalog()` około linii 956 i endpointy `/api/voices/{speaker_id}/reference-options` około linii 1967–1992. Obecny przepływ wylicza kandydatów/ocenę jakości przed zwróceniem strony.
- Testy katalogu i paginacji: `tests/test_translation_package_api.py`, przypadki około linii 506–531 oraz 579–606.
- Zmiany tekstu i wykluczeń: `app/server.py`, `update_translation()`.
- Endpointy/API są pokryte w `tests/test_translation_package_api.py`.

### Weryfikacja

- Dla zestawu zapytań i kombinacji filtrów porównać identyfikatory, kolejność, sumę wyników i strony z zachowaniem przed optymalizacją.
- Sprawdzić poprawność po edycji polskiego tekstu, zaznaczeniu/wykluczeniu i zmianie statusu audio.
- Sprawdzić katalog referencji na różnych mówcach, zapytaniach i offsetach oraz po wymianie pliku źródłowego.
- Zmierzyć czasy zapytań przy pustym filtrze, wyszukiwaniu tekstu, filtrze statusu i wyborze postaci.

### Ochrona zakresu

- Nie zmieniać kryteriów kwalifikacji do generowania ani do paczki; optymalizować tylko wybór rekordów do wyświetlenia.

## Faza 4 — cache manifestu i start launchera

**Jak służy celowi:** ogranicza czas oczekiwania przed uruchomieniem serwera, gdy źródła gry i moda pozostały niezmienione.

### Zakres

- Zmierzyć osobno czas `build_dialogue_manifest.py` oraz importu serwera.
- Dodać lokalny fingerprint źródeł: język i ścieżki konfiguracji, TLK, KEY/BIFF używane do odczytu DLG, TP2 i pliki TRA.
- Jeśli fingerprint i wersja schematu manifestu się zgadzają, użyć istniejącego manifestu; w przeciwnym razie przebudować go atomowo.
- Dodać jawny tryb wymuszenia przebudowy dla diagnostyki i modyfikacji plików o zachowanym rozmiarze/czasie.
- Nie przenosić manifestu ani danych użytkownika do publicznych katalogów.

### Źródła i wzorce

- Launcher obecnie zawsze uruchamia budowanie manifestu: `scripts/run_voice_studio.ps1`, okolice linii 49–54.
- Manifest wczytywany oraz tworzony: `scripts/build_dialogue_manifest.py`, `build_manifest()` około linii 258–415.
- Lokalny manifest i raport pozostają w ignorowanym katalogu `manifests/generated/`.

### Weryfikacja

- Z niezmienionymi źródłami cache musi zwrócić manifest/report identyczny z wynikiem przebudowy.
- Zmiana każdego źródła, ścieżki, języka lub wersji buildera ma wymusić przebudowę.
- Przerwana przebudowa nie może nadpisać ostatniego poprawnego manifestu.
- Porównać zimny i ciepły start launchera.

### Ochrona zakresu

- Cache obejmuje wyłącznie manifest tekstów i mapowań gry/moda; nie obejmuje ani nie zmienia audio TTS.
- Zachować `Cache-Control: no-store` dla strumieni plików audio; optymalizacja dotyczy indeksów metadanych i odczytów, nie buforowania odtwarzanych nagrań w przeglądarce.

## Faza 5 — weryfikacja wydajności i regresji

**Jak służy celowi:** potwierdza krótszy czas pracy przy zachowaniu poprawnych danych i pełnej kontroli nad istniejącymi plikami audio.

### Zakres

- Powtórzyć pomiary z Fazy 0 na tym samym manifeście i analogicznym stanie plików.
- Ustalić docelowe progi na podstawie baseline: czas do gotowego interfejsu, p95 endpointów, liczba skanów plików i rozmiar payloadu postaci.
- Dodać testy semantyczne indeksu/cache i regresji filtrowania; zachować istniejące testy podpisów, API i paczki.
- Przejrzeć diff i potwierdzić, że zmiany nie weszły w generator audio, modele ani pipeline TTS.

### Weryfikacja

- Porównać liczby oraz rekordy przed i po optymalizacji dla istniejącego lokalnego stanu.
- Sprawdzić zimny start, ciepły start, filtrowanie, wybór postaci, zatwierdzanie i gotowość paczki.
- Uruchomić testy backendowe i kontrolę składni frontendu dopiero podczas wdrażania planu; w tej fazie planowania nie uruchomiono testów ani serwera.
- Zmiany wdrażać małymi krokami: najpierw indeks statusów, później listy i manifest cache; porównać pomiary po każdej fazie.

### Ochrona zakresu

- Testy mają sprawdzać stan i responsywność aplikacji, nie jakość, wydajność ani parametry syntezy audio.

## Jawne wyłączenia

- Zmiana architektury TTS, silnika, wag, CUDA lub inferencji.
- Równoleglenie generowania, zmiana batching/chunkingu, pipeline wersji lub kolejki audio.
- Ponowne generowanie, usuwanie, konwertowanie lub przepisywanie plików audio użytkownika.
- Przebudowa UI gry, paczki WeiDU albo logiki przypisywania mówców.
