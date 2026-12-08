# Sterowanie głosem w VoxCPM2

Sprawdzone 8 grudnia 2026 r. na oficjalnym repozytorium OpenBMB oraz zainstalowanym lokalnie `voxcpm==2.0.3`.

## Możliwości modelu

- VoxCPM2 wymienia polski wśród 30 obsługiwanych języków. Dokumentacja rozróżnia „controllable cloning” z próbką referencyjną i sterowaniem stylem od „ultimate cloning”, które podaje też transkrypcję i odtwarza niuanse głosu. [Oficjalny README](https://github.com/OpenBMB/VoxCPM/blob/main/README.md#voxcpm2-tokenizer-free-tts-for-multilingual-speech-generation-creative-voice-design-and-true-to-life-cloning)
- API `generate()` przyjmuje `reference_wav_path` dla VoxCPM2. Może używać samej próbki referencyjnej albo referencji razem z `prompt_wav_path` i odpowiadającym jej `prompt_text`. [API w `core.py`](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py)
- Oficjalne demo buduje instrukcję sterującą jako prefiks `(<instrukcja>)<tekst>`. W przykładach instrukcja określa m.in. ciepły, łagodny głos, a podsumowanie repozytorium wymienia ton, emocję, tempo i ekspresję. [Oficjalne demo `app.py`](https://github.com/OpenBMB/VoxCPM/blob/main/app.py)
- W kodzie CLI `--control` można połączyć z samą próbką referencyjną (tryb klonowania kontrolowanego), ale CLI odrzuca połączenie `--control` z `--prompt-text`. Tryb z audio i transkrypcją jest przeznaczony do wierniejszego kontynuowania cech referencji. [Walidacja i składanie tekstu w CLI](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/cli.py)

## Akcent, barwa i ton

VoxCPM2 nie udostępnia osobnego przełącznika „usuń angielski akcent” ani numerycznego suwaka tonu/barwy. Styl można opisać słownie, np. „naturalna, standardowa polska wymowa; bez angielskiego akcentu; lekko niższy ton; zachowaj rozpoznawalną barwę postaci”. To jest wskazówka generacyjna, a nie gwarantowana korekta akcentu. Wynik należy odsłuchać.

Tryb „ultimate cloning” przekazuje angielskie audio i tekst źródłowy, więc jego celem jest zachowanie szczegółów oryginalnego wykonania; może tym samym utrwalać także akcent. Aby spróbować uzyskać polską wymowę, użyj samego `reference_wav_path` oraz polskiej instrukcji stylu, bez angielskiej transkrypcji referencji. Najlepszą bazą pozostaje czysta próbka głosu mówiącego po polsku.

Dokumentacja opisuje generowanie audio 48 kHz. W zainstalowanej wersji `2.0.3` lokalny `core.py` ma obsługę `reference_wav_path`; CLI używa prefiksu `(instrukcja)` i odrzuca jednoczesne przekazanie `--control` oraz `--prompt-text`. Warto utrzymać te tryby rozdzielone w interfejsie, aby użytkownik wiedział, czy priorytetem jest wierne zachowanie angielskiego wykonania, czy próba zmiany wymowy.
