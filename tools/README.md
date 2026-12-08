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

- VoxCPM2 2.0.3 — docelowy lokalny silnik do syntezy cross-lingual. Referencją dla każdej postaci ma być jej angielskie audio z moda, a tekstem wejściowym polska kwestia. Wagi (Apache-2.0) są pobrane lokalnie do cache `.tools/huggingface/`.
- PyTorch 2.11.0 + CUDA 12.8 — instalowany w `.venv-voices` dla RTX 4090. Wymaga kompatybilnego sterownika NVIDIA; nie trzeba instalować CUDA Toolkit systemowo.
- WeiDU 250.01 — pobrany z [oficjalnego wydania](https://github.com/The-Mod-Elephant/weidu/releases/tag/v250.01) do `.tools/weidu-v250/WeiDU-Windows/`; instalator jest lokalny i wymagany do zbudowania ZIP-a.
- FFmpeg/FFprobe — dostępne do kontroli i ręcznej konwersji audio; kompilator paczki korzysta z `soundfile` i `scipy`, które są już w `requirements-lock.txt`.
- Near Infinity 2.4-20260616 — przenośny pakiet Windows w `.tools/nearinfinity/package`; zawiera własne środowisko Java, więc nic nie trzeba instalować systemowo.

Pliki binarne `.tools/` są lokalne i ignorowane przez Git.

## Konfiguracja tej maszyny

Rzeczywiste ścieżki są w ignorowanym przez Git `config/local.toml`. Wzór do innych komputerów znajduje się w `config/project.example.toml`.
