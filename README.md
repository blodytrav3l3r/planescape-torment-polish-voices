# Polskie audio do Planescape: Torment EE

Projekt przygotowuje polskie nagrania TTS dla polskiej wersji Planescape: Torment Enhanced Edition i pakuje je jako odwracalny mod WeiDU.

## Stan

- Lokalna instalacja gry: `L:\GRY\steamapps\common\Project P`
- Angielska paczka referencyjna jest lokalnie w `EN/` i celowo wykluczona z Gita. Nie publikujemy jej tekstów, instalatora ani nagrań.
- Python 3.11, Git, Git LFS i FFmpeg są dostępne na tym komputerze.
- VoxCPM2 2.0.3 jest silnikiem docelowym: ma syntezować polski tekst z angielskich nagrań referencyjnych danej postaci. Komputer ma RTX 4090 24 GB VRAM. WeiDU 250.01 i Near Infinity 2.4-20260616 są przygotowane w katalogu projektu.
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

## Pracownia tekstów i nagrań

Lokalny panel przegląda wszystkie polskie kwestie sparowane z angielskim modem, pozwala filtrować je według postaci i grupy, odsłuchiwać źródłowe oraz polskie audio, zaznaczać linie do generowania, zmieniać próbkę głosu postaci i śledzić postęp/zatwierdzenia. Instrukcja: [docs/voice-studio.md](docs/voice-studio.md).

Uruchom w PowerShell:

```powershell
.\scripts\run_voice_studio.ps1
```

Panel jest dostępny pod `http://127.0.0.1:8765`. Przy starcie odświeża prywatny manifest w `manifests/generated/`. Generowanie uruchamia lokalny VoxCPM2 na CUDA. Domyślny tryb używa audio referencyjnego bez angielskiej transkrypcji i dodaje instrukcję naturalnej polskiej wymowy; pozwala też opisać ton, barwę i styl głosu. W panelu można najpierw wygenerować i odsłuchać kandydacką polską próbkę, a dopiero potem ustawić ją jako referencję postaci. Instrukcje głosowe są wskazówkami modelu i nie gwarantują całkowitego usunięcia akcentu. Własne pliki referencyjne, ustawienia, próbki, wybór i akceptacja linii oraz nagrania pozostają w katalogach wykluczonych przez Git.

W interfejsie można też poprawić brakujące polskie teksty oraz wykluczyć wpisy zastępcze, a po uzupełnieniu tekstów i wygenerowaniu wszystkich audio zbudować ZIP z instalatorem WeiDU. Szczegóły mapowania StrRefów i warunków budowania są w [audycie i analizie WeiDU](docs/research-weidu-audio-packaging.md).

## Środowisko TTS

Wymagany jest Python 3.11 oraz PyTorch z CUDA dla NVIDIA. Zależności instalujemy w osobnym środowisku `.venv-voices`; cache modelu trafia do ignorowanego `.tools/`:

```powershell
python -m venv .venv-voices
.\.venv-voices\Scripts\python.exe -m pip install --upgrade pip
.\.venv-voices\Scripts\python.exe -m pip install torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu128
.\.venv-voices\Scripts\python.exe -m pip install -r requirements-lock.txt
$env:HF_HOME = (Join-Path $PWD '.tools\huggingface')
```

Na Windowsie VoxCPM2 korzysta z Triton Windows 3.6, zgodnego z PyTorch 2.11, aby włączyć `torch.compile` przy ładowaniu modelu. Pierwsze uruchomienie może dłużej kompilować model; kolejne uruchomienia używają pamięci podręcznej w `.tools\`.

Przed syntezą aplikacja usuwa z wejścia TTS techniczne notatki gry (`^NNOTE`), tagi zasobów, edytorskie dopiski, znaczniki formatowania, wielokropki i powtórzoną interpunkcję. Oczyszczony jest wyłącznie tekst przekazywany do głosu; polski tekst widoczny w interfejsie i zapisywany w paczce pozostaje oryginalny.

VoxCPM2 używa angielskiego audio jako referencji barwy, a docelowym tekstem jest kwestia z polskiego TLK. Nie podstawiamy gotowych polskich głosów Piper. Wagi VoxCPM2 są pobrane do ignorowanego `.tools/huggingface/`; nie dodajemy ich do Gita. Zobacz [badanie klonowania głosu](docs/research-voice-cloning.md) przed użyciem modelu.

## Bezpieczeństwo danych

Nie commituj plików z `L:\GRY\steamapps\common\Project P`, pełnych eksportów TLK/TRA, archiwów gry, instalatora lub nagrań moda z Nexusa, modeli TTS ani wygenerowanego audio. Repozytorium ma być prywatne. Jeśli kiedyś będziemy dystrybuować paczkę audio, najpierw sprawdzimy prawa do tekstów gry, modelu i wygenerowanych plików.

## Dokumentacja

Zobacz [analizę i plan techniczny](docs/research-planescape-torment-ai-voices.md) oraz [notatki o narzędziach](tools/README.md).
