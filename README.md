# Polskie audio do Planescape: Torment EE

Projekt przygotowuje polskie nagrania TTS dla polskiej wersji Planescape: Torment Enhanced Edition i pakuje je jako odwracalny mod WeiDU.

## Stan

- Wymagana jest lokalna instalacja gry Planescape: Torment Enhanced Edition.
- Angielska paczka referencyjna jest lokalnie w `EN/` i celowo wykluczona z Gita. Nie publikujemy jej tekstów, instalatora ani nagrań.
- Wymagane narzędzia to Python 3.11 i Git. Git LFS jest opcjonalny; FFmpeg przydaje się do ręcznej kontroli lub konwersji audio.
- VoxCPM2 2.0.3 oraz Reverb-TTS 1.0.1 są lokalnymi silnikami TTS do wyboru. Oba generują polski tekst z próbek referencyjnych postaci; Reverb obsługuje referencję angielską i polski tekst docelowy. WeiDU i Near Infinity służą do przygotowania oraz kontroli paczki.
- W repozytorium śledzimy kod, konfigurację przykładową i dokumentację. Gry, modeli głosów, manifestów z dialogami ani wygenerowanych nagrań nie dodajemy do Git.

## Układ projektu

- `docs/` — raporty badawcze i decyzje techniczne.
- `scripts/` — skrypty pomocnicze projektu.
- `tools/` — instrukcje i lokalne narzędzia (pliki binarne są ignorowane przez Git).
- `models/` — lokalne modele głosów (ignorowane przez Git).
- `generated/` — wygenerowane audio (ignorowane przez Git).
- `EN/` — lokalna paczka referencyjna (ignorowana przez Git).

## Wersjonowanie

Wersja projektu znajduje się w `VERSION`; hook `pre-commit` automatycznie zwiększa numer patch przy każdym commicie i dodaje plik wersji do tego samego commita. Zainstaluj hooki raz w każdym klonie:

```powershell
.\scripts\install_git_hooks.ps1
```

Hook jest przechowywany w `.githooks/`; konfiguracja Git wskazuje na ten katalog lokalnie i nie jest częścią repozytorium. Aktualizację wykonuje hook `pre-commit`, zanim Git zapisze zawartość commita.

## Testy i CI

GitHub Actions uruchamia testy backendu/API oraz kontrolę składni JavaScriptu przy każdym pushu i pull requeście. Workflow publikacji strony promocyjnej pozostaje osobnym zadaniem.

Do lokalnych testów użyj osobnego środowiska Python 3.11. Instalacja i uruchomienie muszą wskazywać ten sam interpreter; zapobiega to błędom wynikającym z użycia systemowego Pythona bez wymaganych pakietów, takich jak `python-multipart`.

```powershell
py -3.11 -m venv .venv-tests
.\.venv-tests\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv-tests\Scripts\python.exe -m pytest --quiet --tb=short
node --check web/app.js
```

Zależności testowe są oddzielone od ciężkich zależności silników TTS i CUDA, więc testy nie wymagają pobierania modeli ani GPU.

## Pracownia tekstów i nagrań

Lokalny panel przegląda wszystkie polskie kwestie sparowane z angielskim modem, pozwala filtrować je według postaci i grupy, odsłuchiwać źródłowe oraz polskie audio, zaznaczać linie do generowania, zmieniać próbkę głosu postaci i śledzić postęp/zatwierdzenia. Instrukcja: [docs/voice-studio.md](docs/voice-studio.md).

Pełna dokumentacja instalacji, architektury, danych i obsługi API: [docs/application.md](docs/application.md). Referencja endpointów: [docs/api-reference.md](docs/api-reference.md).

Uruchom w PowerShell:

```powershell
.\scripts\run_voice_studio.ps1
```

Panel jest dostępny pod `http://127.0.0.1:8765`. Przy starcie odświeża prywatny manifest w `manifests/generated/`. W panelu stanu silnika można wybrać VoxCPM2 albo Reverb-TTS; aplikacja ładuje jeden model naraz na CUDA. Reverb używa wariantu wag FP16 safetensors i jawnie ustawia inferencję modelu na FP16. Wszystkie wagi trafiają do katalogu `models` wskazanego w `config/local.toml`; cache Hugging Face znajduje się w `models/cache/huggingface`. Przy pierwszym uruchomieniu po aktualizacji launcher kopiuje modele i pliki głosów do nowego katalogu, sprawdza SHA-256 kopii i zachowuje stare pliki jako zabezpieczenie. Dla Reverb trzeba podać dokładną transkrypcję oraz język nagrania referencyjnego; najlepsze wyniki wymagają czystej próbki jednej osoby o długości około 3–10 sekund. Parametry samplera są osobne dla każdego profilu. VoxCPM2 zachowuje własne ustawienia CFG, kroków i ponowień. W panelu można wygenerować i odsłuchać kandydacką polską próbkę, a potem ustawić ją jako referencję postaci. Własne pliki referencyjne, ustawienia, próbki, wybór silnika i akceptacja linii oraz nagrania pozostają w katalogach wykluczonych przez Git.

Przy pierwszym uruchomieniu launcher otworzy okno wyboru katalogu gry oraz poprosi o katalog źródłowy angielskiego moda. Sprawdzi `lang/pl_PL/dialog.tlk`, `chitin.key` oraz pliki moda `setup-PST_AI_Voices.tp2` i `PST_AI_Voices/tra/en_US`. Zapisze obie ścieżki lokalnie w ignorowanym przez Git `config/local.toml`. Przy kolejnych uruchomieniach sprawdza zapisaną ścieżkę; jeśli katalog gry jest niedostępny lub nie zawiera wymaganych plików, ponownie otworzy okno wyboru. Ścieżkę można też zmienić w oknie „Lokalizacja gry” w interfejsie; nowa lokalizacja zacznie działać po restarcie i przebudowaniu manifestu.

W interfejsie można też poprawić brakujące polskie teksty oraz wykluczyć wpisy zastępcze, a po uzupełnieniu tekstów i wygenerowaniu wszystkich audio zbudować ZIP z instalatorem WeiDU. Szczegóły mapowania StrRefów i warunków budowania są w [audycie i analizie WeiDU](docs/research-weidu-audio-packaging.md).

## Środowisko TTS

Wymagany jest Python 3.11 oraz PyTorch z CUDA dla NVIDIA. Zależności instalujemy w osobnym środowisku `.venv-voices`; wagi modeli są zarządzane w katalogu `models`:

```powershell
python -m venv .venv-voices
.\.venv-voices\Scripts\python.exe -m pip install --upgrade pip
.\.venv-voices\Scripts\python.exe -m pip install torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu128
.\.venv-voices\Scripts\python.exe -m pip install -r requirements-lock.txt
```

Na Windowsie VoxCPM2 korzysta z Triton Windows 3.6, zgodnego z PyTorch 2.11, aby włączyć `torch.compile` przy ładowaniu modelu. Pierwsze uruchomienie może dłużej kompilować model; kolejne uruchomienia używają pamięci podręcznej w `.tools\`.

Przed syntezą aplikacja usuwa z wejścia TTS techniczne notatki gry (`^NNOTE`), tagi zasobów, edytorskie dopiski, znaczniki formatowania, wielokropki i powtórzoną interpunkcję. Oczyszczony jest wyłącznie tekst przekazywany do głosu; polski tekst widoczny w interfejsie i zapisywany w paczce pozostaje oryginalny.

VoxCPM2 używa angielskiego audio jako referencji barwy, a docelowym tekstem jest kwestia z polskiego TLK. Nie podstawiamy gotowych polskich głosów Piper. Wagi VoxCPM2 są pobrane do ignorowanego `.tools/huggingface/`; nie dodajemy ich do Gita. Zobacz [badanie klonowania głosu](docs/research-voice-cloning.md) przed użyciem modelu.

Reverb-TTS może być używany lokalnie jako alternatywa. Kod pakietu jest Apache-2.0, ale wagi modelu Reverb mają licencję **CC BY-NC 4.0** i wymagają przypisania autorstwa; sprawdź tę licencję przed jakimkolwiek komercyjnym użyciem lub dystrybucją wygenerowanych plików. Szczegóły i oficjalne parametry: [Reverb-TTS](https://github.com/software-mansion-labs/Reverb-TTS), [model card](https://huggingface.co/software-mansion/Reverb-TTS).

## Bezpieczeństwo danych

Nie commituj plików instalacji gry, pełnych eksportów TLK/TRA, archiwów gry, instalatora lub nagrań moda z Nexusa, modeli TTS ani wygenerowanego audio. Jeśli kiedyś będziemy dystrybuować paczkę audio, najpierw sprawdzimy prawa do tekstów gry, modelu i wygenerowanych plików.

## Dokumentacja

Zobacz [analizę i plan techniczny](docs/research-planescape-torment-ai-voices.md) oraz [notatki o narzędziach](tools/README.md).
