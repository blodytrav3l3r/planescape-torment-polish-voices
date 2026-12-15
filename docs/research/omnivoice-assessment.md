# Ocena OmniVoice

**Sprawdzenie:** 2026-12-13

**Zakres:** oficjalne repozytorium `k2-fsa/OmniVoice` i karta oraz pliki modelu na Hugging Face. Repozytorium Hangry Labs OmniVoiceTTS uwzględniono wyłącznie jako źródło informacji o jego własnej nakładce. Modelu nie instalowano ani nie uruchamiano podczas tego badania.

## Podsumowanie

OmniVoice jest kandydatem do klonowania polskich głosów. Lista języków podaje polski (`pl`, `pol`) i 911,68 godziny danych, a Python API obsługuje klonowanie z referencji audio. Deklaracja języka nie potwierdza jakości wymowy w dialogach Planescape. Pakiet wymaga Pythona 3.10+, a konfiguracja CUDA uwzględnia Windows (`win32`); nie znaleziono jednak deklaracji pełnego wsparcia ani macierzy testów Windows 11. Karta modelu podaje **CC-BY-NC** bez numeru wersji licencji. Wagi należy traktować jako niekomercyjne do czasu wyjaśnienia warunków z właścicielem.

## Ustalenia

- **Polski:** lista języków podaje `pl` / `pol`, 911,68 godziny treningu. API `generate()` przyjmuje `language`, a generowanie wsadowe `language_id`. Brakuje wyników jakościowych dla polskiego. [Lista języków](https://github.com/k2-fsa/OmniVoice/blob/master/docs/languages.md), [API](https://github.com/k2-fsa/OmniVoice).
- **Generowanie i klonowanie:** po `OmniVoice.from_pretrained(...)` wywołuje się `model.generate(text=..., ref_audio=..., ref_text=...)`. Wynikiem jest lista tablic NumPy o częstotliwości 24 kHz. Można pominąć `ref_text` i użyć opcjonalnej transkrypcji Whisper. `create_voice_clone_prompt()` przygotowuje wielokrotnie używany prompt. `generate(instruct=...)` projektuje głos, a bez promptu głos jest dobierany automatycznie. Projektowanie trenowano na chińskim i angielskim, więc dla polskiego ma słabsze podstawy niż klonowanie. API obsługuje też czas trwania, szybkość, normalizację i wsady. [README](https://github.com/k2-fsa/OmniVoice), [kod](https://github.com/k2-fsa/OmniVoice/blob/master/omnivoice/models/omnivoice.py).
- **Windows i CUDA:** metadane wymagają Python >=3.10, PyTorch i torchaudio >=2.4 oraz Transformers >=5.3.0. Konfiguracja `uv` wybiera koła CUDA 12.8 dla Linux i win32, a README pokazuje `device_map="cuda:0"`. Klasyfikator systemowo niezależny nie potwierdza działania każdego scenariusza na Windows 11. Nie podano dokładnej wersji sterownika. [Metadane](https://github.com/k2-fsa/OmniVoice/blob/master/pyproject.toml).
- **Pliki i pamięć:** repozytorium modelu ma według Hugging Face 3,27 GB, plik `model.safetensors` 2,45 GB Xet, a karta podaje 0,6 mld parametrów. Kod może pobierać osobny tokenizer `bosonai/higgs-audio-v2-tokenizer`, jeśli nie ma go w katalogu modelu. Whisper jest ładowany przy automatycznej transkrypcji referencji lub jawnym włączeniu. Brak minimalnych wymagań RAM/VRAM; rozmiar repozytorium nie określa zużycia pamięci. [Pliki](https://huggingface.co/k2-fsa/OmniVoice/tree/main), [karta](https://huggingface.co/k2-fsa/OmniVoice).
- **Licencje:** kod jest na Apache 2.0, a karta wag podaje CC-BY-NC ze względu na dane treningowe, w tym Emilia. Licencja kodu nie przyznaje komercyjnych praw do wag. [Licencja kodu](https://github.com/k2-fsa/OmniVoice/blob/master/LICENSE).
- **Nakładka:** Hangry Labs opisuje własny interfejs i HTTP API w Dockerze z akceleracją NVIDIA. Obraz deweloperski wymaga Python >=3.13, <3.14 na python:3.13-slim. Repozytorium nie deklaruje natywnego wsparcia Windows 11. Nakładka powtarza informację o CC-BY-NC bez numeru wersji. [README nakładki](https://github.com/hangry-labs/OmniVoiceTTS).

## Co sprawdzić w pilotażu

1. Wygenerować reprezentatywne polskie kwestie z rzeczywistymi referencjami. Odsłuchać wymowę, przenoszenie akcentu, podobieństwo głosu i stabilność.
2. Zweryfikować instalację i syntezę na docelowym Windows 11, Pythonie i CUDA.
3. Zmierzyć szczytowe RAM/VRAM i miejsce na dysku przy pierwszym uruchomieniu, uwzględniając tokenizer i opcjonalny ASR.
4. Przed zastosowaniem komercyjnym wyjaśnić warunki wag z właścicielem modelu.
