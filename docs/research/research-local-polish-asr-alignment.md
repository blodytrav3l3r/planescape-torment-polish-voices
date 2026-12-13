# Lokalny ASR i wyrównywanie polskiego dubbingu — weryfikacja propozycji

Sprawdzone 13 grudnia 2026 r. na kartach modeli i oficjalnym kodzie projektów. Celem jest wybrać komponenty do transkrypcji polskich nagrań z gry i dopasowania tekstu do czasu, bez usług zewnętrznych w czasie pracy aplikacji.

## Ustalenia źródłowe

- **Whisper large-v3-turbo** to wielojęzyczny model Whisper, 809 mln parametrów, z 4 warstwami dekodera zamiast 32 w large-v3. Karta modelu opisuje go jako szybszy z niewielkim spadkiem jakości względem bazowego large-v3; karta podaje licencję MIT i 99 języków. To dobry kandydat do pierwszego lokalnego benchmarku, ale jakość dla dubbingu Planescape trzeba zmierzyć na własnych danych. [Karta modelu](https://huggingface.co/openai/whisper-large-v3-turbo)
- **faster-whisper** obsługuje uruchomienie CUDA z `compute_type="float16"`, `int8_float16` i CPU INT8. Ma parametr `local_files_only`; prawdziwa praca bez sieci wymaga dostarczenia pełnych wag i plików tokenizer/config lokalnie oraz konfiguracji trybu offline. `word_timestamps=True` zwraca przybliżone znaczniki czasu słów, więc WhisperX nie jest jedyną ścieżką do timestampów. [README: urządzenia, precyzja i znaczniki słów](https://github.com/SYSTRAN/faster-whisper/blob/master/README.md), [kod inicjalizacji i local_files_only](https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/transcribe.py)
- **WhisperX** w aktualnym kodzie wskazuje dla języka `pl` domyślny aligner `jonatasgrosman/wav2vec2-large-xlsr-53-polish`. Potwierdza to dostępność polskiej ścieżki forced alignment w WhisperX, ale sam wybór modelu w kodzie nie dowodzi jakości na nagraniach gry. [Kod WhisperX](https://github.com/m-bain/whisperX/blob/main/whisperx/alignment.py)
- **Parakeet TDT 0.6B v3** oficjalnie obsługuje polski, deklaruje znaczniki słów i segmentów oraz licencję CC-BY-4.0. Jest więc wartościowym kandydatem porównawczym i może dostarczyć timestampy bez osobnego alignera. Oficjalna karta opisuje uruchomienie przez NeMo/Transformers, co trzeba zważyć z rozmiarem zależności i złożonością instalacji w tej aplikacji. [Karta modelu NVIDIA](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3)

## Korekty do propozycji

1. Nie przyjmować z góry WhisperX jako obowiązkowego wyrównywacza. Porównać: timestampy słów z faster-whisper, timestampy Parakeet oraz forced alignment WhisperX po korekcie tekstu. Wybrać najpewniejszy wariant dla faktycznych klipów.
2. Nie traktować `large-v3` jako automatycznego fallbacku wyłącznie na podstawie niskiego „confidence”. Wartość pewności może być słaba przy szumie, muzyce, nazwach własnych i efektach, a większy model nie zawsze rozwiąże problem. Używać go jako jawnego, ograniczonego ponownego rozpoznania dla oznaczonych fragmentów; wciąż wymaga odsłuchu.
3. VAD pozostawić opcjonalnym benchmarkowanym krokiem. Sprawdzić zachowanie offsetów względem oryginalnego klipu, by przy usuwaniu ciszy nie przesunąć granic segmentów. VAD nie powinien usuwać oddechów ani cichych początków/końcówek, które są potrzebne do montażu.
4. Przy RTX 4090 rozpocząć benchmark od CUDA FP16 zgodnie z przykładem faster-whisper. Nie zakładać, że to ustawienie najszybsze lub najlepsze dla wszystkich ścieżek; mierzyć pamięć GPU, czas i jakość. RTX 4090 i 24 GB VRAM wymagają potwierdzenia na komputerze docelowym.
5. Forced alignment dopasowuje podany tekst do sygnału; nie weryfikuje semantycznie, czy transkrypcja jest prawdziwa. Nie wolno używać udanego alignu jako samodzielnej zgody na zachowanie albo wycięcie fragmentu.
6. Parakeet ma bardziej restrykcyjną licencję dystrybucyjną niż MIT: przy dystrybucji wag lub produktu uwzględnić obowiązek atrybucji CC-BY-4.0. Dla dowolnego wybranego modelu spiąć dokładną rewizję/hash oraz licencję razem z aplikacją.

## Zalecenie do planu

Ustawić `faster-whisper + Whisper large-v3-turbo` jako **pierwszego kandydata**, nie jako zatwierdzony wybór produkcyjny. Porównać go na identycznym lokalnym zestawie z Parakeet TDT 0.6B v3. Dla timestampów zmierzyć native word timestamps obu silników i WhisperX Polish forced alignment na poprawionym tekście. `large-v3` pozostawić opcją ręcznego ponownego rozpoznania trudnych klipów.

Wybór zatwierdzić dopiero po porównaniu WER, pominięć, nazw własnych, jakości początku/końca słów, fałszywych słów w ciszy, czasu, pamięci i wpływu na generowanie TTS. Praca offline powinna być testowana przy zablokowanym dostępie sieciowym, z modelami obecnymi w lokalnym katalogu. Nie pobierać modeli automatycznie po kliknięciu transkrypcji.
