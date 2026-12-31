# Dokumentacja aplikacji Voice Studio

Planescape: Torment Polish Voice Studio to lokalna aplikacja do przygotowywania polskich nagrań TTS dla gry Planescape: Torment Enhanced Edition. Łączy teksty z polskiego pliku TLK z kwestiami, postaciami i nagraniami źródłowymi moda WeiDU, pozwala generować i zatwierdzać polskie audio oraz buduje instalator moda.

## Spis treści

- [Zakres i architektura](#zakres-i-architektura)
- [Wymagania](#wymagania)
- [Konfiguracja](#konfiguracja)
- [Instalacja i uruchomienie](#instalacja-i-uruchomienie)
- [Modele lokalne i adaptery](#modele-lokalne-i-adaptery)
- [Dane i ich trwałość](#dane-i-ich-trwałość)
- [Praca w interfejsie](#praca-w-interfejsie)
- [Generowanie i kontrola audio](#generowanie-i-kontrola-audio)
- [Kompilowanie paczki WeiDU](#kompilowanie-paczki-weidu)
- [API](#api)
- [Zgłaszanie błędów dubbingu](#zgłaszanie-błędów-dubbingu)
- [Bezpieczeństwo i prywatność](#bezpieczeństwo-i-prywatność)
- [Testy i CI](#testy-i-ci)
- [Rozwiązywanie problemów](#rozwiązywanie-problemów)
- [Dokumenty uzupełniające](#dokumenty-uzupełniające)

## Zakres i architektura

Aplikacja działa na jednym komputerze i nie wymaga zewnętrznej usługi webowej. Przeglądarka pobiera statyczne pliki z `web/`, a lokalny serwer FastAPI obsługuje dane projektu, pliki audio, modele TTS, kolejkę generowania i eksport WeiDU.

```text
Lokalne pliki gry i moda
          │
          ▼
scripts/build_dialogue_manifest.py ──► manifest + raport
            │
            └──► opcjonalny parser Rust (KEY / BIFF / TLK / DLG)
                                          │
                                          ▼
PowerShell launcher ──► FastAPI / Uvicorn (127.0.0.1)
                                          │
                        ┌─────────────────┼─────────────────┐
                        ▼                 ▼                 ▼
                   web/ UI          modele TTS       audio / stan
                        │                 │                 │
                        └──── generowanie i przegląd ──────┘
                                          │
                                          ▼
                                  ZIP instalatora WeiDU
```

Manifest jest indeksem, który łączy StrRefy z moda EN, tekst źródłowy `pl_PL/dialog.tlk`, postać, grupę, ResRef oraz ścieżkę audio. Builder analizuje pliki TRA/TP2 moda i indeksy KEY/BIFF/DLG gry. Pliki źródłowe pozostają lokalne; nie są częścią manifestu publikowanego w repozytorium.

Główne komponenty:

| Ścieżka | Rola |
| --- | --- |
| `app/server.py` | Punkt składania aplikacji oraz tymczasowa warstwa zgodności dla istniejących wywołań; pozostałe domeny są nadal przenoszone etapami. |
| `app/api/routers/` | Routery dialogów, selekcji, edycji dubbingu, review, ustawień, referencji głosu, próbek, lokalizacji, audio modeli i Sigil. Routery zachowują dotychczasowe ścieżki HTTP. |
| `app/audio_review.py` | Reguły zbiorczego zatwierdzania audio oraz kolejka zadań review. |
| `app/dialogue_selection.py` | Walidacja filtrów selekcji i filtrowanie dialogów do zmian ochrony dubbingu. |
| `app/api/routers/nameless.py` | Trasy odczytu i filtrowania odpowiedzi Bezimiennego oraz ich wersji audio. |
| `app/api/routers/drama_settings.py` | Trasy ustawień referencji Drama3 oraz zasobów W4A8. |
| `app/speech_text.py`, `app/state_validation.py` | Oczyszczanie i przygotowanie tekstu TTS, wskazówki aktorskie, reguły wymowy oraz walidacja trwałego stanu. |
| `app/reference_audio_files.py` | Indeksuje pliki źródłowych nagrań referencyjnych i sprawdza ich położenie względem katalogu moda. |
| `app/game_resources.py`, `rust/pst_game_resources/` | Opcjonalne natywne parsowanie zasobów gry; aplikacja używa implementacji Python, gdy binarka Rust nie jest dostępna. |
| `app/location_config.py`, `app/api/routers/locations.py` | Walidacja i zapis lokalizacji gry oraz modeli; ścieżki pozostają w lokalnym `config/local.toml`. |
| `app/api/routers/pronunciation.py` | Reguły wymowy, słownik i podgląd tekstu TTS. |
| `app/api/routers/model_audio.py` | Strumieniowanie nagrań, lista wersji modelu i ich ocena/usuwanie. |

Parser można zbudować lokalnie przez `scripts/build_pst_game_resources.ps1`. Workflow `application-ci.yml` kompiluje go na Windows x64, Linux x64, macOS ARM64 i macOS x64 oraz zapisuje artefakty CI. Po opublikowaniu wydania workflow `release-game-resource-parser.yml` dołącza te binarki i pliki SHA-256 do wydania. Dla pakietu aplikacji binarkę należy umieścić w `rust/pst_game_resources/bin/<platform>/pst-game-resources[.exe]`; adapter wybiera ten plik przed lokalnym buildem, a bez niego nadal używa Pythona.
| `app/tts_engines.py` | Adaptery silników VoxCPM2 i Reverb-TTS. |
| `app/local_models.py` | Katalog modeli lokalnych i bezpieczne operacje zarządzania cache Hugging Face oraz lokalnymi wagami. |
| `app/drama3_runtime.py`, `app/drama3_w4a8_runtime.py` | Osobne runtime Drama 3 GGUF/audio.cpp oraz W4A8/ComfyUI/PyTorch. |
| `app/player_responses.py` | Odczyt wyborów gracza z DLG/TLK, kwalifikacja odpowiedzi i zapis ich wersji audio. |
| `app/omnivoice_worker.py` | Osobny proces OmniVoice uruchamiany we własnym środowisku Pythona; ładuje też wybrany adapter LoRA. |
| `app/voice_segments.py` | Podział wypowiedzi na role i fragmenty syntezy. |
| `web/` | Interfejs statyczny HTML/CSS/JavaScript. |
| `scripts/build_dialogue_manifest.py` | Czyta źródła gry/moda i buduje manifest oraz raport. |
| `scripts/run_voice_studio.ps1` | Sprawdza port, ustawia lokalne cache, odświeża manifest i uruchamia Uvicorn. |
| `translations/pl_PL/dialogue-overrides.json` | Śledzone, ręczne polskie poprawki tekstu, wykluczenia i oznaczenia ciszy. |
| `config/project.example.toml` | Przykładowa konfiguracja bez lokalnych ścieżek użytkownika. |

## Wymagania

- Windows z PowerShell.
- Python 3.11.
- Git do pobrania kodu. Git LFS jest opcjonalny; FFmpeg przydaje się do ręcznej kontroli lub konwersji audio, ale nie jest potrzebny do zwykłego uruchomienia aplikacji.
- Lokalna instalacja Planescape: Torment Enhanced Edition z polskim `dialog.tlk`.
- Lokalna kopia źródeł angielskiego moda WeiDU, zawierająca TRA/TP2 i audio.
- NVIDIA GPU z kompatybilnym sterownikiem CUDA dla konfiguracji PyTorch z `requirements-lock.txt`. Pierwsze ładowanie modelu może pobrać wagi i skompilować elementy VoxCPM2.
- Lokalny plik wykonywalny WeiDU w `.tools/weidu-v250/WeiDU-Windows/weidu.exe`, jeśli chcesz zbudować instalator.

Wersje zależności TTS są przypięte w `requirements-lock.txt`. Testowe zależności są osobno w `requirements-test.txt` i nie wymagają instalowania wag modeli.

## Konfiguracja

Konfiguracja lokalna znajduje się w ignorowanym przez Git `config/local.toml`. Przy pierwszym uruchomieniu `scripts/run_voice_studio.ps1` launcher otworzy okno wyboru katalogu gry i poprosi o źródłowy katalog angielskiego moda. Sprawdzi pliki gry `lang/pl_PL/dialog.tlk` i `chitin.key` oraz obecność `setup-PST_AI_Voices.tp2` i `PST_AI_Voices/tra/en_US` w katalogu moda. Przy każdym starcie sprawdza zapisaną lokalizację gry; jeśli katalog jest niedostępny albo brakuje TLK, otworzy okno, by wskazać prawidłowy folder. Można ją też zmienić w oknie „Lokalizacja gry” podczas pracy aplikacji; po zapisie należy zakończyć bieżące zadania i uruchomić pracownię ponownie, aby launcher przebudował manifest. Ścieżki są przechowywane lokalnie i nie trafiają do szablonu ani do Gita.

Możesz też utworzyć konfigurację ręcznie z szablonu:

```powershell
Copy-Item config/project.example.toml config/local.toml
```

Edytuj `config/local.toml` i ustaw rzeczywistą ścieżkę do instalacji gry oraz katalog główny angielskiego moda. Pole `game.root` musi wskazywać katalog zawierający `lang/pl_PL/dialog.tlk`. Przykład:

```toml
[game]
root = "D:/Games/Planescape Torment Enhanced Edition"
language = "pl_PL"

[source_mod]
english_root = "D:/ModSources/EN"

[paths]
models = "../models"
generated_audio = "../generated/audio"
manifest = "../manifests/generated/dialogues.json"
```

Ścieżki względne są rozwiązywane względem katalogu pliku konfiguracyjnego. `paths.models` wskazuje wspólny katalog modeli; można podać ścieżkę bezwzględną, np. na osobnym dysku. W tym katalogu VoxCPM2 i Reverb zachowują własny układ cache Hugging Face w `cache/huggingface`, a OmniVoice i Whisper mają swoje podkatalogi. Osobne środowisko Pythona OmniVoice pozostaje w `.tools/venvs/omnivoice/`. Konfiguracja obsługuje też lokalizację gry, źródeł moda, manifestu, wygenerowanego audio i lokalnego modelu transkrypcji. Stan pracowni, importowane referencje oraz próbki pozostają domyślnie pod katalogami projektu wskazanymi w tabeli danych. Nie dodawaj `config/local.toml` do Git.

Lokalizację wspólnego katalogu można zmienić w zakładce **Modele lokalne** przyciskiem **Zmień lokalizację**. Aplikacja sprawdza, czy wskazany istniejący folder jest zapisywalny, zapisuje go w `config/local.toml` i wymaga ponownego uruchomienia przez launcher. Stary katalog pozostaje nienaruszony. Launcher kopiuje znane zasoby z domyślnych katalogów projektu, jeśli są dostępne; inne niestandardowe lokalizacje trzeba skopiować ręcznie lub pobrać ponownie. Runtime i wagi Drama 3 W4A8 pozostają w `.tools/drama3-pytorch-bench/ComfyUI` i nie są przenoszone przez tę opcję.

## Instalacja i uruchomienie

1. Utwórz i aktywuj środowisko projektu. Przy instalacji w tym repozytorium użyj `.venv-voices`:

   ```powershell
   python -m venv .venv-voices
   .\.venv-voices\Scripts\python.exe -m pip install --upgrade pip
   ```

2. Zainstaluj PyTorch z wariantem CUDA zgodnym z projektem oraz przypięte zależności:

   ```powershell
   .\.venv-voices\Scripts\python.exe -m pip install torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu128
   .\.venv-voices\Scripts\python.exe -m pip install -r requirements-lock.txt
   ```

   Szczegóły cache Hugging Face i Triton znajdują się w głównym [README](../README.md#środowisko-tts).

3. Przy pierwszym uruchomieniu launcher poprosi o katalog gry i utworzy `config/local.toml`; alternatywnie utwórz i uzupełnij ten plik ręcznie.

4. Uruchom pracownię:

   ```powershell
   .\scripts\run_voice_studio.ps1
   ```

   Opcjonalnie wskaż port początkowy, np. `-Port 8765`. Launcher sprawdza wskazany port i kolejne 99 numerów; użyje pierwszego wolnego. Weryfikuje cache manifestu i przebudowuje go tylko po zmianie źródeł lub wykryciu uszkodzonych wyników. Ręczne odświeżenie wykonasz poleceniem `python scripts/build_dialogue_manifest.py --force`. Launcher wyświetla faktyczny adres lokalny.

5. Otwórz adres wypisany przez launcher, domyślnie `http://127.0.0.1:8765`.

Wersję katalogową otwórz w zakładce **Kwestie** przez przycisk **Katalog Sigil V2**. Pierwsze otwarcie korzysta z istniejącego lokalnego indeksu; przycisk „Zbuduj lub odśwież katalog” ponownie odczytuje pliki gry, konteksty DLG oraz źródła EN, EN2 i polskiego audio projektu. Po aktualizacji kodu serwera uruchom launcher ponownie, aby załadować nowe trasy API.

Zatrzymanie serwera: `Ctrl+C` w oknie PowerShell. Jeśli korzystasz z pliku `Start Voice Studio.bat`, uruchomienie przekazuje sterowanie do tego samego lokalnego launchera.

### Pierwsze ładowanie modelu

Wybór modelu i ładowanie GPU odbywają się w panelu stanu silnika. Można rozpocząć pracę z interfejsem, zanim model zostanie załadowany; generowanie załaduje wybrany silnik automatycznie. Przy pierwszym ładowaniu pobierane są wagi, a VoxCPM2 może kompilować optymalizacje. Wagi są zarządzane w katalogu `paths.models` z `config/local.toml`. Przy pierwszym uruchomieniu po aktualizacji launcher kopiuje znane repozytoria TTS do `models/cache/huggingface`, Whisper do `models/asr/whisper-large-v3-turbo`, a istniejące OmniVoice, adaptery i pliki głosów do odpowiadających im podkatalogów. Kopię sprawdza przez porównanie SHA-256 plików; źródła pozostają bez zmian. Jeśli katalog docelowy jest kompletny, aplikacja go zachowuje. Jeśli jest niekompletny, a stara kopia kompletna, niekompletny wariant pozostaje w `models/cache/huggingface/hub/` pod nazwą `.models--…incomplete-backup-…`, a poprawna kopia staje się aktywna. Po potwierdzeniu działania modelu można ręcznie usunąć taki katalog awaryjny. Inne konflikty docelowe nie są automatycznie nadpisywane. Cache kompilacji Triton pozostaje w `.tools/`.

W danej chwili aplikacja używa jednego wybranego silnika TTS: VoxCPM2, Reverb-TTS, OmniVoice, Drama 3 Q3_K_S, Drama 3 Q4_K_S albo Drama 3 W4A8. Q3/Q4 korzystają z lokalnego `audio.cpp`; W4A8 uruchamia przypięte ComfyUI/PyTorch w osobnym środowisku. Whisper jest osobnym silnikiem ASR. Przy zmianie silnika aplikacja zwalnia poprzedni model TTS. Jeśli próbce głosu brakuje transkrypcji, Whisper działa przed syntezą. Ponieważ współdzieli GPU, załadowany TTS jest najpierw zwalniany, a po transkrypcji może zostać ponownie wczytany.

## Modele lokalne i adaptery

Zakładka „Modele lokalne” zbiera statusy, ścieżki i operacje modeli VoxCPM2, Reverb-TTS, OmniVoice, wariantów Drama 3 oraz Whisper. Samo otwarcie widoku nie ładuje wag. Szczegóły cyklu życia pozostają specyficzne dla silnika; modele TTS korzystają z jednego aktywnego silnika, a Whisper z panelu rozpoznawania.

Wagi VoxCPM2 i Reverb znajdują się we współdzielonym cache Hugging Face pod `models/cache/huggingface/hub/`. Usuwanie korzysta z rejestru rewizji biblioteki i zachowuje bloby używane przez inne modele. Wagi Whisper są w zarządzanym katalogu `models/asr/whisper-large-v3-turbo`. Wagi OmniVoice i adaptery LoRA znajdują się odpowiednio w `models/tts/omnivoice/` oraz `models/tts/omnivoice-adapters/`; jego osobne środowisko Pythona pozostaje w `.tools/venvs/omnivoice/`.

Drama 3 Q3_K_S i Q4_K_S korzystają z GGUF oraz lokalnego serwera `audio.cpp`. Drama 3 W4A8 używa wag i kodeka w osobnym środowisku ComfyUI/PyTorch; te pliki nie są częścią wspólnego katalogu modeli. Ich wymagania, ścieżki i przenoszenie między dyskami opisuje [instrukcja W4A8](drama3-w4a8.md). Przeniesienie wag W4A8 nie przenosi środowiska runtime.

Usuwanie wymaga potwierdzenia ścieżki oraz bezczynnego modelu. Usunięcie OmniVoice kasuje również jego adaptery i wybór aktywnego adaptera, ale zachowuje środowisko Pythona, próbki głosu i wygenerowane audio. Usunięcie Whisper jest dostępne tylko wtedy, gdy jest skonfigurowany dokładnie zarządzany katalog aplikacji.

Adapter LoRA importuje się jako ZIP do 128 MB, zawierający `adapter_config.json` i `adapter_model.safetensors` dla `k2-fsa/OmniVoice`. Można wskazać jeden aktywny adapter globalny albo wybrać model bazowy. Przed zmianą lub usunięciem adaptera OmniVoice musi być wyładowany; wybór zacznie działać po kolejnym wczytaniu modelu. Adapter nakłada się w osobnym procesie OmniVoice i nie zmienia wag bazowych na dysku.

## Dane i ich trwałość

| Dane | Lokalizacja domyślna | Śledzone w Git? |
| --- | --- | --- |
| Konfiguracja z lokalnymi ścieżkami | `config/local.toml` | Nie |
| Manifest i raport dialogów | `manifests/generated/` | Nie |
| Zaznaczenia, statusy odsłuchu, profile i ustawienia | `manifests/generated/studio-state.json` | Nie |
| Statystyki czasu i zadań modelu | `manifests/generated/runtime-stats.json` | Nie |
| Własne referencje głosu | `models/voices/` | Nie |
| Importowane i wygenerowane próbki głosu | `generated/voice-samples/` | Nie |
| Audio dialogów TTS | `generated/audio/` | Nie |
| Gotowe paczki WeiDU | `generated/packages/` | Nie |
| Źródła moda EN i gry | `EN/`, lokalna instalacja gry | Nie |
| Ręczne poprawki tłumaczeń i jawne wykluczenia | `translations/pl_PL/dialogue-overrides.json` | Tak |

Stan po stronie przeglądarki obejmuje m.in. bieżącą zakładkę, filtry i identyfikator aktywnego zadania. Pełny stan roboczy zapisuje serwer w `studio-state.json`. Aktywna kolejka i rejestr zadań są w pamięci procesu: odświeżenie przeglądarki odtwarza widok postępu działającego zadania, ale restart lub awaria serwera przerywa zadanie i usuwa jego bieżący status. Ukończone pliki audio pozostają na dysku.

Kopie `config/local.toml`, `manifests/generated/`, `models/voices/`, `generated/` i lokalnych źródeł przechowuj prywatnie, poza Git. Pliki są ignorowane przez Git, więc nie są automatycznie backupowane przez repozytorium.

## Praca w interfejsie

Interfejs ma siedem głównych widoków:

1. **Kwestie** — przełącznik zakresu pracy pokazuje dialogi projektu albo teksty EN2. Dialogi mają wspólną obsadę, filtry, zaznaczanie, generowanie, odsłuch i zatwierdzanie. Zakres EN2 zachowuje filtry grup (dialogi, dziennik, zadania, opisy i inne), kontrolę zgodności z TLK oraz kolejkę generowania korzystającą ze wspólnych profili i biblioteki próbek głosu.
2. **Ustawienia głosu** — referencja dla postaci lub Narratora, regulacja wymowy i stylu, generowanie próbnych wypowiedzi oraz wycinanie fragmentów audio.
3. **Biblioteka głosów** — importowane i wygenerowane warianty przypisane do postaci; można je odsłuchać i ustawić aktywną referencją.
4. **Pliki audio** — stronicowane biblioteki wygenerowanych kwestii NPC/Narratora i odpowiedzi Bezimiennego, z filtrami i odtwarzaczami. Próbki referencyjne i źródła EN2 pozostają w oddzielnych widokach, do których prowadzą skróty z tego modułu.
5. **Modele lokalne** — instalacja, status, ścieżki, walidacja i usuwanie wag oraz zarządzanie adapterami.
6. **Dubbing hybrydowy** — osobna biblioteka kwestii z polskim dubbingiem gry, lokalne rozpoznawanie, filtry statusu i postaci, kontrola gotowości, seryjna kolejka i ręczny przegląd podziału na oryginał oraz fragmenty AI.
7. **Budowanie moda** — wybór źródła lub wersji audio, gotowość, metadane wydania, lokalna kompilacja oraz historia artefaktów.

Widok odpowiedzi gracza **Bezimienny** otwiera się przyciskiem w panelu **Kwestie**; nie jest osobną główną zakładką. Pokazuje wybory z plików DLG gry, tekst PL/EN, rozmówcę i kontekst, próbki głosu Bezimiennego, filtry i liczniki aktywnego silnika. Można generować pojedynczą odpowiedź albo zaznaczony zakres, anulować kolejkę, odsłuchiwać i zatwierdzać konkretne wersje oraz usuwać wygenerowane pliki. Niepewne przypisania rozmówcy, tekst współdzielony z NPC i teksty ze zmiennymi są wyłączone z generowania i eksportu do czasu ręcznej kontroli. Jeśli próbce brakuje transkrypcji, aplikacja rozpoznaje ją lokalnym Whisperem i zapisuje wynik przed syntezą; transkrypcja jest dostępna do ręcznej edycji.

Zakres EN2 używa osobnej listy i selektora profilu, ale tych samych profili, aktywnych referencji i biblioteki próbek co reszta pracowni. Wybrany profil działa dla kolejki EN2; pojedynczy wpis może też użyć nagrania EN2 jako aktywnej próbki tego profilu. Przy każdym STRREF-ie widoczna jest również aktywna polska wersja z biblioteki projektu, niezależnie od tego, który profil ją wygenerował. W pełnym wydaniu zatwierdzone wpisy z zgodnym tekstem TLK i bez kolizji STRREF trafiają do moda: dialogi do komponentu dialogów, a ręcznie sklasyfikowane dzienniki, zadania, examine, biografie, bestiariusz, przedmioty i czary do osobnego komponentu odczytu. Ten komponent używa dołączonego runtime PST:EE Forever i plików `VT<dziesiętny STRREF>.WAV`; osobna instalacja Forever nie jest potrzebna. Runtime jest przeznaczony dla PST:EE 3.2.2.0 x64. Launcher instaluje go bez odczytu ani haszowania `Torment.exe`, zapisuje kopię plików loadera i ustawień, a przy odinstalowaniu je przywraca. Paczka dołącza licencję GPL-2.0-or-later oraz skompresowane pełne źródło przypiętego commita upstream.

W Dubbingu hybrydowym wybierz kwestie, sprawdź raport przed kolejką i obserwuj jej postęp. Kolejka obsługuje maksymalnie 250 kwestii naraz, działa sekwencyjnie i zapisuje stan lokalnie. Po restarcie serwera bieżąca kwestia jest ponawiana od początku. Transkrypcja i podział wymagają ręcznego potwierdzenia; kandydat audio trzeba odsłuchać i jawnie aktywować, a następnie zatwierdzić zwykłą kontrolą audio.

Przycisk `EN` / `PL` w prawym górnym rogu przełącza język interfejsu. Wybór jest zapamiętywany lokalnie w przeglądarce. Teksty dialogów, nazwy postaci, transkrypcje, logi i dane wpisane przez użytkownika pozostają bez zmian.

### Wybór dialogów

- Z listy postaci wybierz postać lub jedną z grup: Towarzysze, Ważni NPC, NPC poboczni, NPC pomniejsi.
- Wyszukiwarka przyjmuje polski tekst, tekst angielski, nazwę postaci albo StrRef.
- Filtry zawężają wyniki do brakującego polskiego tekstu, długich ResRefów, audio bez nagrania, nagrań oczekujących na odsłuch albo zatwierdzonych.
- `Zaznacz stronę` obejmuje tylko widoczne wyniki bieżącej strony. `Zaznacz całą postać` obejmuje wszystkie kanoniczne kwestie tej postaci kwalifikujące się do paczki, także poza bieżącą stroną i filtrem. `Odznacz całość` czyści cały wybór.
- Zaznaczenie do generowania jest odrębne od zatwierdzenia audio. Wykluczone kwestie oraz wpisy z oznaczoną ciszą nie trafiają do TTS.

### Brakujący tekst polski

Tekst źródłowy pochodzi z polskiego TLK. Jeśli źródło jest puste lub zawiera wartość zastępczą, pole robocze można uzupełnić w karcie dialogu. Zapis dotyczy StrRefu i wszystkich kwestii, które go współdzielą. Zmiana tekstu unieważnia zatwierdzenie istniejącego audio; audio trzeba wygenerować i odsłuchać ponownie. Alternatywnie można wykluczyć wpis z paczki. Wykluczenia i poprawki lokalne zapisują się w stanie, a ręczne poprawki projektu mogą być przechowywane w śledzonym pliku `translations/pl_PL/dialogue-overrides.json`.

Reguły wymowy pozwalają podać zapis słowa dla syntezy globalnie lub dla wybranej postaci. Podgląd tekstu TTS pokazuje wynik bez zmiany tłumaczenia w grze. Reguły można również odczytywać, dodawać i usuwać przez API.

### Statusy audio i zatwierdzanie

- **Brak audio** — brak pliku dla kwestii.
- **Gotowe / do odsłuchu** — istnieje zapisane i aktualne audio, które nie ma zatwierdzenia.
- **Zatwierdzone** — aktualny plik audio został ręcznie zaakceptowany.
- **Generowanie / oczekuje** — kwestia należy do aktywnego zadania.

Zmiana tekstu, próbki referencyjnej, ustawień głosu lub silnika sprawia, że wynik może być nieaktualny i wymaga regeneracji. Pojedyncze i grupowe zatwierdzanie pomija kwestie bez aktualnego, zapisanego audio oraz te, które są właśnie generowane. Zatwierdzenie można cofnąć.

### Profile i biblioteka głosów

Każda postać oraz Narrator mają własną aktywną referencję. Źródłem może być nagranie z moda, plik użytkownika albo próbka z biblioteki. Pliki WAV, OGG i FLAC nie większe niż 50 MB są obsługiwane; długość pliku nie może przekraczać 10 minut, zakres próbkowania to 8–96 kHz i 1–2 kanały. Import do biblioteki normalizuje audio do lokalnego PCM WAV; przypisanie pliku bezpośrednio jako referencji zachowuje jego format źródłowy.

Biblioteka pokazuje próbki wybranej postaci oraz wspólną listę próbek wszystkich postaci i Narratora. Próbkę z listy globalnej można odsłuchać i przypisać wybranej postaci bez ponownego wgrywania audio. Wspólne przypisanie wskazuje na istniejący plik źródłowy, więc nie tworzy jego kopii i zachowuje ustawienia profilu postaci docelowej.

Po dodaniu próbki należy jej odsłuchać, a następnie użyć akcji aktywacji, aby zmienić referencję generatora. Sam import nie podmienia automatycznie aktywnego głosu. Aktywnych próbek nie można usunąć; próbka używana przez inne profile pozostaje chroniona do czasu zmiany przypisania.

Klasyfikacja „czysty dialog”, „mieszany” lub „niepewny” jest heurystyką opartą na tekście i metadanych. Nie rozpoznaje akustycznie aktora ani tego, czy w nagraniu słychać jedną osobę. Odsłuchaj próbkę przed przypisaniem.

### Konwersja i jakość plików audio

Widok `Pliki audio` konwertuje ukończone nagrania bez ponownego uruchamiania TTS. Biblioteka dialogów NPC/Narratora jest filtrowana po postaci, grupie, STRREF, tekście i formacie. Biblioteka Bezimiennego w tej samej zakładce pokazuje osobno każdą wersję WAV i OGG, jej rozmiar, aktywny silnik, aktualność oraz status zatwierdzenia. Można odsłuchać oba formaty, zatwierdzać pojedyncze lub zaznaczone aktualne wersje, usuwać wersje wraz z plikami pobocznymi oraz konwertować zaznaczone WAV-y do OGG. Wybór plików utrzymuje się podczas zmiany stron; filtrowanie obejmuje nagrania z OGG i bez OGG, a operacje zbiorcze pokazują postęp. Budowa moda używa aktualnego OGG, jeśli istnieje, w przeciwnym razie źródłowego WAV. Próbki głosów, oryginalne audio gry i materiały EN2 mają osobne katalogi oraz skróty z modułu.

- `WAV` zapisuje PCM bezstratnie; `FLAC` zmniejsza rozmiar bez utraty jakości; `OGG Vorbis` zapisuje stratnie i może dać wyraźnie mniejsze pliki.
- Jakość OGG dobiera kompromis rozmiaru do wierności. W FLAC ustawienie reguluje wyłącznie wysiłek kompresji, bo FLAC pozostaje bezstratny. Można zachować oryginalną częstotliwość albo wybrać 48, 32, 24 lub 22,05 kHz.
- `Zapisz ustawienia` ustawia format, jakość i próbkowanie dla nowych oraz ponownie generowanych nagrań. Ustawienia zapisu nie zmieniają parametrów ani przebiegu syntezy TTS i nie unieważniają podpisu generowania.
- Przycisk `Profil zbliżony do oryginału` ustawia OGG Vorbis, oszczędną jakość i 22,05 kHz. Liczba kanałów przyszłych nagrań TTS pozostaje mono; bitrate Vorbis jest zmienny i zależy od treści. Po wybraniu profilu trzeba zapisać ustawienia.
- Konwersja może aktywować nową wersję albo podmienić aktywny plik. W obu trybach wcześniejsze nagrania pozostają w bibliotece wariantów. Można odsłuchać wariant i ponownie ustawić go jako aktywny.
- Panel `Wersje nagrań` pozwala zaznaczać i odznaczać pojedyncze warianty, zaznaczać wszystkie nieaktywne warianty na stronie albo skanować i zaznaczyć nieaktywne wersje w całym projekcie oraz usuwać je pojedynczo albo grupowo. Zaznaczenie pozostaje podczas przechodzenia między stronami, a po odświeżeniu interfejsu aplikacja przywraca postęp trwającego skanu lub usuwania.
- Aktywny plik jest chroniony. Aby go usunąć, najpierw ustaw inny wariant jako aktywny. Usuwanie wymaga potwierdzenia z liczbą plików i szacowanym rozmiarem, a następnie pokazuje postęp, odzyskane miejsce i błędy. Nie można go uruchomić równolegle z generowaniem, konwersją ani kompilacją paczki.
- Jedno wejściowe nagranie może mieć do 32 MB i do 5 minut. Większe pliki są pomijane z opisanym błędem, aby ograniczyć zużycie pamięci.
- Podczas konwersji pojawia się postęp, liczba pominiętych i błędnych plików oraz łączny rozmiar wejścia i wyjścia. Operację można przerwać między plikami. Konwersja, generowanie i kompilowanie paczki nie działają jednocześnie.

Kompilator paczki wybiera aktualny OGG, jeżeli istnieje jako wariant aktywnego nagrania lub jego świeższy plik poboczny; w przeciwnym razie używa aktywnego WAV/FLAC i konwertuje go porcjami do zasobu gry. OGG musi mieć poprawny nagłówek i nie może być starszy od źródła. Nie uruchamiaj wielokrotnie konwersji projektu z opcją tworzenia wersji, jeśli nie chcesz zachowywać kolejnych kopii audio.

### Wycinanie referencji

Wybierz nagranie źródłowe lub aktywną próbkę, ustaw początek i koniec, odsłuchaj wycinek i zapisz go jako nową próbkę referencyjną. Zakres musi mieć od 1 do 30 sekund. Oryginał pozostaje bez zmian; edytowany jest nowy plik WAV. Pole transkrypcji jest opcjonalne dla VoxCPM2, ale dla Reverb-TTS wymagany jest dokładny tekst referencji oraz jej język.

## Generowanie i kontrola audio

1. Wybierz postać lub grupę dialogów i zaznacz kwestie.
2. Wybierz silnik TTS w panelu silnika. Dostępne są VoxCPM2, Reverb-TTS, OmniVoice i warianty Drama 3. Wczytanie modelu może nastąpić automatycznie przy generowaniu.
3. Sprawdź aktywną referencję głosu dla każdej postaci użytej w zaznaczonych kwestiach. Dla silników wymagających transkrypcji uzupełnij dokładny tekst i język referencji.
4. Wybierz ustawienia głosu. Globalne kroki jakości można ustawić w „Ustawieniach głosu”; profile postaci mogą mieć własną barwę, wysokość, akcent, CFG i parametry silnika.
5. Naciśnij `Generuj zaznaczone`. Panel pokazuje kolejkę, liczbę ukończonych kwestii, tokeny, upływ czasu, szacowany czas do końca, bieżące tempo oraz ostatnie logi generowania.
6. Możesz przejść do innych widoków lub odświeżyć kartę; klient ponownie pobiera status aktywnego zadania. Nie restartuj procesu serwera, jeśli zadanie ma być kontynuowane.
7. Odsłuchaj zapisane wyniki i zatwierdź pojedyncze kwestie albo bieżący wybór/grupę. Błędy pozostają widoczne w panelu zadania i logach.

Po wygenerowaniu możesz wybrać **Sprawdź wymowę i jakość** w karcie kwestii. Aplikacja użyje lokalnego Whispera do porównania rozpoznanej wypowiedzi z tekstem oraz pokaże podstawowe problemy sygnału. Pierwsza kontrola może poczekać na wczytanie Whispera. To tylko pomoc do odsłuchu: Whisper może się mylić, a raport nie zatwierdza ani nie podmienia nagrania. Szczegóły: [lokalna kontrola jakości polskiego audio](plan-polish-audio-quality.md).

Generator może automatycznie pominąć notatki techniczne, tagi i oznaczenia tymczasowego tekstu, które nie powinny być czytane. Tekst widoczny i zapisywany jako tłumaczenie pozostaje bez zmian. Długie kwestie dzielone są na krótsze fragmenty, a następnie łączone w jedno audio.

Przycisk `Przerwij generowanie` zatrzymuje zadanie. Aktualnie niedokończona kwestia jest odrzucana; plik końcowy zapisuje się dopiero po ukończeniu całej kwestii. Poprzednie, już ukończone pliki pozostają zapisane.

### Monitorowanie i logi

Statystyki silnika pokazują dostępne informacje o urządzeniu, pamięci GPU, czasie pracy, obliczeniach TTS, plikach i błędach. Część wartości jest liczona od uruchomienia serwera, a część od uruchomienia aktualnego modelu; opis pod panelem wyjaśnia zakres licznika.

Rozwijane `Logi generowania` pokazują ostatnie wpisy z lokalnego bufora serwera. Bufor jest w pamięci i przechowuje ograniczoną liczbę wpisów. Aplikacja ujmuje w nim wybrane komunikaty generowania i postęp tqdm; nie jest to pełny strumień wszystkich komunikatów systemowych okna CMD. Po restarcie serwera bufor się czyści.

Wskaźnik ładowania interfejsu pokazuje animowany postęp etapów pobierania danych. Procent jest wizualnym oszacowaniem postępu etapów, a nie pomiarem liczby bajtów ani dokładnym czasem pozostałym.

## Kompilowanie paczki WeiDU

W sekcji budowania wybierz źródło audio: aktywne nagrania, ostatnie nagrania wybranego modelu albo konkretną wersję generowania. Liczniki pokazują zapisane i zatwierdzone nagrania według modelu. Gotowość paczki jest sprawdzana dla wybranego źródła. Zatwierdzona wersja musi odpowiadać bieżącemu tekstowi. Eksport korzysta ze wskazanego źródła audio.

Zakładka `Budowanie moda` pokazuje liczbę kwestii uwzględnionych, wykluczonych, bez polskiego tekstu i bez aktualnego audio. Przycisk budowania staje się dostępny, kiedy wszystkie uwzględnione StrRefy mają tekst i audio wymagane przez pakiet, nie ma konfliktów ResRefów, a lokalny WeiDU jest dostępny.

Kompilator sprawdza m.in.:

- brakujące polskie teksty i brakujące lub nieaktualne audio;
- różne teksty przypisane do tego samego ResRef;
- kolizje po skróceniu nazwy ResRef;
- nieobsługiwane długie ResRef bez jawnego mapowania;
- obecność lokalnego pliku wykonywalnego WeiDU i zbudowanego launchera, jeśli wybrano paczkę z instalatorem.

Kompilacja tworzy ZIP w `generated/packages/` zawierający moduł WeiDU, polskie TRA, dopasowane zasoby dźwiękowe i `README.txt` z formularzem błędów. Domyślnie paczka zawiera także `PST_Voices_Launcher.exe` — graficzny instalator z backendem Rust/Tauri i interfejsem HTML/CSS/JavaScript, oraz `launcher-manifest.json` z zakresem, wersją i listą komponentów. Launcher zawiera silnik WeiDU, sprawdza `chitin.key`, polski `dialog.tlk` i pliki moda, a podczas instalacji zapisuje `setup-<mod>.exe` i uruchamia WeiDU z wybranymi komponentami. Binarkę builduje się lokalnie skryptem `scripts/build_mod_launcher.ps1` do `.tools/mod-launcher/PST_Voices_Launcher.exe`; wymaga WebView2 Runtime, Rust przez rustup, Node.js oraz WeiDU w `.tools/weidu-v250/WeiDU-Windows/weidu.exe`. Odznacz **Dołącz graficzny instalator moda**, aby utworzyć wariant bez pliku wykonywalnego. Jego README zawiera kroki instalacji oraz link do oficjalnej strony [WeiDU](https://weidu.org/) i repozytorium [WeiDUorg/weidu](https://github.com/WeiDUorg/weidu). Audio wejściowe PCM WAV jest konwertowane porcjami na mono Ogg Vorbis 22,05 kHz pod wymaganym rozszerzeniem `.WAV`; kompilator nie musi wczytywać całego zdekodowanego pliku do pamięci naraz. Przed budową można nadać wersję semver i opisać zmiany. Komponent **Odpowiedzi Bezimiennego** odtwarza wybrane nagranie przez wrapper `UI.MENU` po przekazaniu kliknięcia do silnika. Mapa `M_PNCLK.lua` dobiera je po dokładnym STRREF-ie; opcjonalny przycisk `>` korzysta z tej samej mapy do odsłuchu przed wyborem. Odpowiedzi gracza nie dostają przypisania dźwięku TLK, a kwestie NPC zachowują natywne przypisania TLK. Osobna opcja **Przełącznik STRREF w menu dialogu NPC i Bezimiennego** dodaje przyciski `STRREF +` i `STRREF −`, które wywołują `C:StrrefOn()`/`C:StrrefOff()`, natychmiast przełączając podgląd w działającej sesji; `SetPrivateProfileString` zachowuje ustawienie na następny start silnika. Komponent można dołączyć do każdego zakresu paczki; pokazuje numery NPC i odpowiedzi Bezimiennego w trakcie dialogu. Wymaga zgodnego `UI.MENU` i testu w kopii PST:EE. Historia wydań pokazuje, czy ZIP istnieje, czy da się odczytać manifest oraz czy zadeklarowane pliki są w archiwum i mają zapisane rozmiary. Nie rozpakowuje audio ani nie przelicza sum każdego elementu podczas wyświetlania. Przyciskiem **Usuń wydanie** można po potwierdzeniu usunąć wpis i powiązany ZIP.

W polu **Zakres moda** wybierz jeden z trzech wariantów: **Postacie + Bezimienny**, **Same postacie** lub **Sam Bezimienny**. Każdy ma osobną automatyczną numerację; numer możesz też wpisać ręcznie, a pełne wydania i aktualizacje muszą pozostać w tym samym zakresie. Warianty postaci otrzymują oddzielne identyfikatory WeiDU (`PST_PL_Voices` i `PST_PL_Characters`), a Bezimienny własny (`PST_Nameless`). Wariant **Sam Bezimienny** zawiera wyłącznie aktualne, zatwierdzone odpowiedzi Bezimiennego dla wskazanego źródła. Komponent odpowiedzi Bezimiennego zawsze patchuje kliknięcie odpowiedzi w `UI.MENU` i mapuje STRREF odpowiedzi bezpośrednio na ResRef `PN` + sześciocyfrowy zapis szesnastkowy; opcja **Dodaj głośniczki przy odpowiedziach Bezimiennego** dodaje eksperymentalny przycisk `>` odsłuchu przed wyborem. Osobna opcja **Przełącznik STRREF w menu dialogu NPC i Bezimiennego** dodaje przyciski `STRREF +`/`STRREF −` do okna dialogu we wszystkich zakresach; wywołuje `C:StrrefOn()`/`C:StrrefOff()`. Obie modyfikacje wymagają zgodnego `UI.MENU` i testu w kopii PST:EE.

Wydanie typu `Aktualizacja` również zawiera pełny, samodzielny instalator, ale zapisuje wybraną wersję bazową jako informację o ścieżce wydania. TP2 zachowuje tę samą nazwę i kolejność czterech głównych komponentów, by WeiDU rozpoznawało istniejącą instalację i jej aktualizację; opcjonalne narzędzia dialogu są dopisywane na końcu. Nie jest to delta; użytkownik może przejść bezpośrednio do wybranej wersji bez pobierania wcześniejszych aktualizacji. Launcher wykrywa istniejącą instalację w `weidu.log`, przy ponownej instalacji usuwa starą wersję moda i instaluje wybrane komponenty od nowa. Aplikacja jedynie tworzy archiwum do pobrania i nie uruchamia instalatora ani nie modyfikuje katalogu gry. W trakcie budowy panel pokazuje etap, aktualny StrRef i ostatnie wpisy dziennika; historia zadania trzyma maksymalnie 80 zdarzeń. Porównywane są snapshoty tekstów, wykluczeń oraz plików źródłowych audio; zmiana danych przerywa wydanie zamiast zapisać niespójny ZIP. Instalator należy przetestować na kopii gry i używać zgodnie z prawami do materiałów źródłowych.

## API

Interfejs i lokalne narzędzia korzystają z REST API opisanego w osobnym [katalogu API](api-reference.md). Serwer wyłącza wbudowane strony Swagger UI i ReDoc; dostępne są tylko udokumentowane endpointy aplikacji i statyczny interfejs.

Przykład odczytu stanu:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/runtime
```

Modyfikujące metody HTTP wymagają lokalnego nagłówka `Origin` z tym samym hostem i portem. Zapytania spoza loopback są odrzucane.

## Zgłaszanie błędów dubbingu

Użytkownicy moda zgłaszają błędy przez publiczny [formularz GitHub Issues](https://github.com/blodytrav3l3r/planescape-torment-polish-voices/issues/new?template=audio-bug.yml). Nie wymaga to instalacji Voice Studio ani dodatkowych narzędzi. Wybór rodzaju problemu i krótki opis wystarczą; STRREF, wersje gry/moda i zrzut są opcjonalne. Zobacz [instrukcję zgłaszania błędów](reporting-audio-issues.md).

## Bezpieczeństwo i prywatność

- Serwer startuje na `127.0.0.1`; aplikacja nie ma logowania ani systemu użytkowników. Traktuj ją jako narzędzie dla lokalnej sesji komputera.
- Nie zmieniaj bind address na `0.0.0.0`, nie twórz publicznego tunelu i nie przekierowuj portu na routerze. Origin-check jest dodatkową ochroną przed żądaniami cross-origin, ale nie zastępuje uwierzytelniania.
- Nie commituj lokalnego `config/local.toml`, plików źródłowych gry/moda, wygenerowanego audio, profili głosu ani zawartości `manifests/generated/` i `models/`.
- Nie udostępniaj publicznie zrzutów logów, które mogą zawierać nazwy postaci, StrRefy, treści dialogów lub szczegóły lokalnego środowiska.
- Kopie zapasowe stanu, konfiguracji i referencji rób w prywatnym, szyfrowanym miejscu. Repozytorium nie obejmuje danych ignorowanych przez Git.

## Testy i CI

Testy backendu/API:

```powershell
py -3.11 -m venv .venv-tests
.\.venv-tests\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv-tests\Scripts\python.exe -m pytest --quiet --tb=short
```

Używaj tego samego interpretera do instalowania zależności i uruchamiania testów. Testy wymagają `python-multipart`, które jest już przypięte w `requirements-test.txt`; osobne środowisko zapobiega pomyleniu systemowego Pythona ze środowiskiem projektu.

Kontrola składni JavaScript:

```powershell
node --check web/app.js
```

Testy są w `tests/`: sprawdzają API i logikę paczki, optymalizację ładowania VoxCPM2 oraz czyszczenie tekstu dla TTS. Nie uruchamiają modeli ani nie wymagają GPU. Workflow aplikacji w GitHub Actions uruchamia pytest i kontrolę składni frontendu; osobny workflow publikuje wyłącznie statyczną stronę z `promo-site/`.

Do lokalnych prób dźwięku gry w Windows użyj [narzędzi przechwytywania audio](game-audio-test-tools.md). Rejestrator zapisuje wyjście WASAPI loopback, a raport wskazuje aktywne przedziały sygnału.

## Rozwiązywanie problemów

| Objaw | Co sprawdzić |
| --- | --- |
| Launcher informuje o braku `.venv-voices` | Utwórz środowisko Python i zainstaluj zależności według [instrukcji instalacji](#instalacja-i-uruchomienie). |
| Nie można zbudować manifestu | Zweryfikuj `config/local.toml`, lokalną instalację gry, polski TLK i katalog źródeł moda EN. Uruchom `python scripts/build_dialogue_manifest.py`, aby zobaczyć błąd buildera. |
| Panel nie otwiera się pod portem 8765 | Launcher próbuje portu początkowego i do 99 kolejnych. Użyj adresu wypisanego w konsoli i sprawdź, czy proces serwera nadal działa. |
| API `/api/generation/active` albo `/api/server/logs` zwraca 404 | Uruchom serwer z aktualnego katalogu repozytorium. Starszy proces mógł nadal obsługiwać stronę albo otwarta karta może mieć starszy JavaScript; zatrzymaj poprzedni proces i odśwież aplikację. |
| Model nie ładuje się albo brak CUDA | Sprawdź sterownik NVIDIA, wersję PyTorch z CUDA, logi terminala i status modelu w panelu. Pierwsze pobranie wag/kompilacja trwa dłużej; nie zamykaj procesu w trakcie. |
| Reverb odmawia generowania | Wpisz dokładną transkrypcję aktywnej próbki referencyjnej i wybierz właściwy język źródła. |
| Nie można wczytać referencji audio | Użyj poprawnego WAV, OGG albo FLAC do 50 MB; długość do 10 minut, próbkowanie 8–96 kHz i 1–2 kanały. |
| Zatwierdzanie pomija część zaznaczonych dialogów | Zatwierdzane są tylko kwestie z aktualnym, zapisanym plikiem audio. Wygeneruj brakujące wyniki i ponów odsłuch. |
| Kompilator blokuje paczkę | Otwórz raport gotowości. Uzupełnij teksty, wygeneruj brakujące audio, rozwiąż konflikt/długie ResRefy albo wyklucz daną kwestię. Sprawdź także instalację WeiDU. |
| Stan aplikacji zgłasza nieprawidłowy JSON | Nie usuwaj pliku automatycznie. Zachowaj kopię diagnostyczną i przywróć ostatni prywatny backup `studio-state.json`; plik może zawierać ustawienia i statusy pracy. |

## Dokumenty uzupełniające

- [Instrukcja pracowni i szczegóły workflow](voice-studio.md)
- [Referencja endpointów API](api-reference.md)
- [Przechwytywanie audio gry do testów](game-audio-test-tools.md)
- [Badanie klonowania głosu](research-voice-cloning.md)
- [Ustawienia i kontrola wymowy VoxCPM](research-voxcpm-voice-controls.md)
- [Audyt mapowania i budowania WeiDU](research-weidu-audio-packaging.md)
- [Publikowanie statycznej strony promocyjnej](promo-site.md)
