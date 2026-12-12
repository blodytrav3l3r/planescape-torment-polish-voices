# Plan: zmiana lokalizacji gry z interfejsu

## Cel główny

Użytkownik może bezpośrednio w pracowni wskazać inny katalog instalacji Planescape: Torment EE, sprawdzić go i bezpiecznie zastosować zmianę po zakończeniu bieżących zadań. Aktywna generacja, zatwierdzone audio, stan głosów i bieżący manifest pozostają nienaruszone.

## Stan obecny

- Ścieżka gry jest zapisywana w prywatnym, ignorowanym przez Git `config/local.toml`, w polu `[game].root`.
- `scripts/setup_local_config.ps1` przy uruchomieniu sprawdza `lang/<language>/dialog.tlk`; `scripts/run_voice_studio.ps1` następnie przebudowuje manifest i uruchamia serwer.
- `app/server.py` wczytuje konfigurację, manifest oraz indeksy dialogów przy starcie procesu. Zmiana pliku konfiguracyjnego nie przeładowuje działającego serwera.
- Budowanie manifestu korzysta z polskiego TLK oraz indeksów KEY/BIFF/DLG. Builder przyjmuje `config_path` i `output_path`, więc kandydat może być sprawdzony do plików tymczasowych bez nadpisania aktywnego manifestu.
- Aplikacja śledzi aktywne generowanie i zadania budowania paczki. Tych zadań nie wolno przerywać ani restartować z powodu zmiany ścieżki.

## Dozwolone wzorce projektu

- Walidacja ścieżek i znacznika TLK: `scripts/setup_local_config.ps1` (`Resolve-ConfiguredPath`, `Read-ValidPath`).
- Odczyt konfiguracji i rozwiązywanie ścieżek: `scripts/build_dialogue_manifest.py` (`load_config`, `configured_path`).
- Budowanie kandydującego manifestu: `scripts/build_dialogue_manifest.py` (`build_manifest(config_path, output_path)`). Zawsze podać tymczasowy `output_path` podczas walidacji.
- Ochrona zadań: `app/server.py` (`ACTIVE_GENERATION_STATES`, `JOBS`, `PACKAGE_JOBS`, `GENERATION_LOCK`) oraz istniejące endpointy generowania i pakowania.
- Integracja widoku i tłumaczenia interfejsu: `web/index.html`, `web/app.js` i obecny mechanizm PL/EN.
- Prywatność: `config/local.toml` jest wykluczony z Git przez `.gitignore`; nie ujawniać ścieżki gry w logach, publicznym raporcie ani telemetrii.

## Fazy wdrożenia

### Faza 0 — kontrakt i niezmienniki bezpieczeństwa

**Jak służy celowi:** ustala granice zmiany, zanim interfejs będzie mógł zapisać lokalną konfigurację.

- Potwierdzić przy implementacji dokładne stany generowania i kompilacji paczki oraz format konfiguracji; nie zakładać, że istniejący endpoint obsługuje ustawienia projektu — obecnie takiego endpointu nie ma.
- Ustalić niezmienniki: zero restartów automatycznych, zero przebudów aktywnego manifestu, zero zmian w `generated/audio`, `studio-state.json`, profilach głosów, próbkach i danych gry.
- Wszystkie operacje na ścieżce pozostają lokalne. API jest dostępne wyłącznie przez loopback zgodnie z obecnym modelem aplikacji.

### Faza 1 — ekran ustawień lokalizacji

**Jak służy celowi:** pozwala użytkownikowi zmienić katalog gry z pracowni bez ręcznej edycji TOML.

- Dodać sekcję „Lokalizacja gry” do ustawień aplikacji z aktualną ścieżką, polem edycji, przyciskami „Sprawdź” i „Zastosuj po zakończeniu zadań” oraz „Anuluj”.
- Pokazywać, jakiego pliku oczekuje walidator, np. `lang/pl_PL/dialog.tlk`, i stan sprawdzenia. Wartość ścieżki wyświetlać lokalnie; nie doklejać jej do logów.
- Dodać teksty dla języka polskiego i angielskiego w istniejącym systemie i18n.
- Przyjąć w pierwszej wersji wklejaną lub wpisywaną pełną ścieżkę. Nie opierać działania na przeglądarkowym pickerze folderów, który ze względów bezpieczeństwa nie udostępnia aplikacji lokalnej ścieżki katalogu.

### Faza 2 — bezpieczna walidacja kandydata

**Jak służy celowi:** wykrywa zły katalog przed zapisaniem go jako konfiguracji, dzięki czemu kolejny start nie kończy się błędem.

- Dodać lokalny endpoint odczytu bieżącej ścieżki oraz endpoint walidacji nowej ścieżki. Walidator przyjmuje tylko tekstową ścieżkę, normalizuje ją i jawnie odrzuca brak katalogu, TLK albo niezbędnych zasobów gry.
- Najpierw sprawdzić strukturę gry i odczyt TLK/KEY. Następnie zbudować manifest próbny do lokalnego katalogu tymczasowego z kopią konfiguracji, w której zmieniono wyłącznie `game.root`.
- Pokazać podsumowanie próby: liczbę kwestii i postaci, dostępność indeksu zasobów oraz konkretne błędy. Nie zmieniać głównego `config/local.toml` ani manifestu w tej fazie.
- Ograniczyć endpoint do istniejącej lokalnej granicy zaufania; nie pozwalać na zmianę innych pól TOML ani zwracanie zawartości dowolnych plików.

### Faza 3 — odroczone zastosowanie i ochrona pracy

**Jak służy celowi:** zmiana nie ingeruje w audio ani w zadania, które korzystają z aktualnie wczytanych danych.

- Podczas aktywnego generowania albo budowania paczki zezwolić na edycję formularza, ale zablokować walidację kosztowną I/O i zapis. Wyświetlić, że zmianę można zastosować po zakończeniu wszystkich zadań.
- Po zakończeniu zadań ponownie sprawdzić kandydata, wymagać jawnego potwierdzenia, zachować kopię dotychczasowego `local.toml` i zapisać nowy plik atomowo.
- Nie przeładowywać `MOD_ROOT`, `MANIFEST`, indeksów dialogów ani modelu w działającym procesie. Poinformować, że nowa ścieżka zacznie obowiązywać dopiero po ręcznym restarcie pracowni.
- Przy restarcie przebudować manifest standardowym launcherem. Przed podmianą istniejącego manifestu zachować kopię i podać czytelny błąd/wycofanie zmiany, jeśli budowanie się nie powiedzie.
- Nie przenosić i nie usuwać wygenerowanych plików audio, stanu zatwierdzeń, tłumaczeń, referencji ani modeli. Jeśli nowa gra daje inną liczbę lub zestaw StrRefów, pokazać ostrzeżenie o możliwej niezgodności przed zastosowaniem.

### Faza 4 — testy i bezpieczne wdrożenie

**Jak służy celowi:** potwierdza, że ustawienie działa na poprawnych i błędnych ścieżkach, bez utraty dotychczasowych danych.

- Testy backendu: odczyt obecnej lokalizacji, poprawny katalog, brak katalogu/TLK/KEY, ścieżka ze spacjami i znakami diakrytycznymi, błąd zapisu oraz zachowanie starej konfiguracji po błędzie.
- Testy bezpieczeństwa zadań: walidacja/zapis nie mogą restartować ani zatrzymać generowania lub kompilacji; zastosowanie jest niedostępne do czasu ich zakończenia.
- Test integracyjny buildera: manifest próbny trafia wyłącznie do temp; plik aktywny i audio nie zmieniają się. Test restartu potwierdza użycie nowej ścieżki i możliwość odtworzenia poprzedniej konfiguracji.
- Ręczna weryfikacja UI w obu językach, w tym komunikatów „oczekuje na zakończenie” i „wymaga restartu”. Dopiero po zakończeniu bieżącej generacji wykonać testy i wdrożyć zmianę.

## Ryzyka i zabezpieczenia

| Ryzyko | Zabezpieczenie |
| --- | --- |
| Nieprawidłowa lub niepełna instalacja gry | Walidacja TLK i zasobów oraz próbny manifest do pliku tymczasowego przed zapisem. |
| Nowa instalacja ma inne dane dialogowe | Pokazać różnicę w podsumowaniu; zachować kopię starego manifestu i wymagać potwierdzenia. |
| Zmiana podczas długiej generacji | Nie restartować, nie przeładowywać i nie zapisywać ustawienia aż generowanie oraz kompilacja będą bezczynne. |
| Utrata lokalnych nagrań lub zatwierdzeń | Zmiana dotyczy wyłącznie `game.root`; nie dotyka katalogów audio/stanu. |
| Ujawnienie prywatnej ścieżki | Pozostawić ją w ignorowanym `config/local.toml`; nie wysyłać do publicznych logów/raportów. |

## Poza zakresem tej zmiany

- Automatyczne wykrywanie instalacji Steam/GOG.
- Wybór języka gry lub źródła moda z tego samego formularza.
- Dynamiczne przełączanie gry bez restartu.
- Przenoszenie wygenerowanych audio, modeli, próbek lub stanu do nowej instalacji.
- Realizacja planu teraz: ten dokument zapisuje plan; kod, konfiguracja lokalna, manifest, serwer i pliki audio nie są zmieniane.
