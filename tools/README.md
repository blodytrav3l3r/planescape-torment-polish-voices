# Narzędzia lokalne

## Dostępne na komputerze

| Narzędzie | Stan | Zastosowanie |
|---|---|---|
| Python 3.11.9 | dostępny | skrypty i środowisko TTS |
| Git 2.56.1 | dostępny | historia projektu |
| Git LFS 3.8.1 | dostępny | opcjonalne duże pliki; nie używamy go do surowych zasobów gry/moda |
| FFmpeg/FFprobe 8.1.1 | dostępny | kontrola i konwersja audio |
| FFplay | dostępny | szybki odsłuch próbek |

## Instalowane lokalnie

- `piper-tts==1.9.0` w `.venv` — zainstalowany lokalny silnik TTS.
- `pl_PL-gosia-medium` i `pl_PL-darkman-medium` w `models/piper/` — pobrane lokalne głosy do porównania. Zachowano `MODEL_CARD`; oba wskazują CC0 dla zbioru danych i podają wymagane źródło bazowe.
- WeiDU 250.01 — pobrany z [oficjalnego wydania](https://github.com/The-Mod-Elephant/weidu/releases/tag/v250.01) do `.tools/weidu/`.
- Near Infinity 2.4-20260616 — przenośny pakiet Windows w `.tools/nearinfinity/package`; zawiera własne środowisko Java, więc nic nie trzeba instalować systemowo.

Pliki binarne `.tools/` są lokalne i ignorowane przez Git.

## Konfiguracja tej maszyny

Rzeczywiste ścieżki są w ignorowanym przez Git `config/local.toml`. Wzór do innych komputerów znajduje się w `config/project.example.toml`.
