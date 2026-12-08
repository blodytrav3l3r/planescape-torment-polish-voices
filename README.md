# Polskie audio do Planescape: Torment EE

Projekt przygotowuje polskie nagrania TTS dla polskiej wersji Planescape: Torment Enhanced Edition i pakuje je jako odwracalny mod WeiDU.

## Stan

- Lokalna instalacja gry: `L:\GRY\steamapps\common\Project P`
- Angielska paczka referencyjna jest lokalnie w `EN/` i celowo wykluczona z Gita. Nie publikujemy jej tekstów, instalatora ani nagrań.
- Python 3.11, Git, Git LFS i FFmpeg są dostępne na tym komputerze.
- Piper 1.9.0, dwa polskie głosy do oceny, WeiDU 250.01 i Near Infinity 2.4-20260616 są przygotowane w katalogu projektu.
- W repozytorium śledzimy kod, konfigurację przykładową i dokumentację. Gry, modeli głosów, manifestów z dialogami ani wygenerowanych nagrań nie dodajemy do Git.

## Układ projektu

- `docs/` — raporty badawcze i decyzje techniczne.
- `scripts/` — skrypty pomocnicze projektu.
- `tools/` — instrukcje i lokalne narzędzia (pliki binarne są ignorowane przez Git).
- `models/` — lokalne modele głosów (ignorowane przez Git).
- `generated/` — wygenerowane audio (ignorowane przez Git).
- `EN/` — lokalna paczka referencyjna (ignorowana przez Git).

## Środowisko TTS

Wymagany jest Python 3.11+. Zależności instalujemy w `.venv`, bez zmian w systemowym Pythonie:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Piper jest lokalnym silnikiem bazowym do pilota. Modele polskich głosów pobieramy do `models/` i weryfikujemy ich `MODEL_CARD`; modeli ani nagrań nie commitujemy.

## Bezpieczeństwo danych

Nie commituj plików z `L:\GRY\steamapps\common\Project P`, pełnych eksportów TLK/TRA, archiwów gry, instalatora lub nagrań moda z Nexusa, modeli TTS ani wygenerowanego audio. Repozytorium ma być prywatne. Jeśli kiedyś będziemy dystrybuować paczkę audio, najpierw sprawdzimy prawa do tekstów gry, modelu i wygenerowanych plików.

## Dokumentacja

Zobacz [analizę i plan techniczny](docs/research-planescape-torment-ai-voices.md) oraz [notatki o narzędziach](tools/README.md).
