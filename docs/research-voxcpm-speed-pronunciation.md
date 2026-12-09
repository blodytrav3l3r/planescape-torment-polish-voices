# VoxCPM2: szybkość generowania i polska wymowa

Stan dokumentacji i pomiarów: 9 grudnia 2026 r. To analiza lokalnej integracji projektu z oficjalnym VoxCPM oraz publicznego repozytorium VoiceStudio, uzupełniona testami optymalizacji na RTX 4090.

## Ustalenia w lokalnym projekcie

- Projekt przypina `voxcpm==2.0.3` w `requirements.txt` i `requirements-lock.txt`.
- `app/server.py::load_voxcpm()` wymusza CUDA i przekazuje `optimize=True` do `VoxCPM.from_pretrained()`. W oficjalnym API ta opcja włącza optymalizację przez `torch.compile`; dokumentacja opisuje jej wyłączenie jako tryb debugowania.
- Domyślne ustawienia profilu mają `inference_steps=30`, `cfg_value=2.0`, `normalize=False`, ponawianie podejrzanych długości włączone, maksymalnie 3 ponowienia. Pełne generowanie przekazuje te ustawienia do `model.generate()`. Szybki podgląd używa tylko 6 kroków.
- Tryb domyślny `controlled` przekazuje referencyjne audio oraz tekst instrukcji jako prefiks `(...)`; nie przekazuje angielskiej transkrypcji próbki. Tryb `faithful` przekazuje także angielski `prompt_text`, więc nie powinien być używany do polskiego klonowania, gdy priorytetem jest polska wymowa.
- Zapisane statystyki runtime: 5909,7 s obliczeń / 575,68 s audio, czyli RTF ok. 10,26. Wartość jest historyczną agregacją, nie pomiarem kontrolowanego testu na aktualnie działającym serwerze. Sam projekt weryfikuje CUDA, ale nie wystarczy to, by stwierdzić, że optymalizacja kompilatorem działa.

## Pomiar po zmianie

- Środowisko testowe: Windows, RTX 4090, PyTorch 2.11.0+cu128, VoxCPM 2.0.3, Triton Windows 3.6.0.post26, VoxCPM2, 30 kroków, CFG 2.0, ta sama referencja i polski tekst wejściowy.
- Bez optymalizacji: ładowanie 12,68 s; synteza 24,69 s; audio 4,48 s; RTF 5,512.
- Z optymalizacją: pierwsze ładowanie wraz z kompilacją i warm-upem 132,82 s; synteza 4,88 s; audio 4,80 s; RTF 1,018. RTF poprawił się około 5,4 raza. Pierwsze uruchomienie kosztuje ok. 2 minuty kompilacji, a cache zapisuje się w `.tools\`.
- Powtórzenie przy istniejącym cache: ładowanie 23,98 s; synteza 4,79 s; audio 4,80 s; RTF 0,998. To pokazuje, że koszt kompilacji nie powtarza się w całości przy kolejnym starcie.
- Osobny test `torch.compile` na GPU zakończył się z maksymalnym błędem numerycznym 0 dla prostego działania tensorowego; potwierdza działanie kompilatora, nie tożsamość każdego wyniku TTS.
- Czas audio i wynik syntezy mogą się różnić przy stałym seedzie; tych dwóch WAV-ów nie oceniono odsłuchem porównawczym ani przez ASR. Nie można zatem wnioskować, że sama kompilacja poprawia lub pogarsza wymowę.

## Co mówi dokumentacja OpenBMB

- Oficjalne `from_pretrained()` opisuje `optimize=True` jako ustawienie domyślne i optymalizację przez `torch.compile`. Podczas ładowania wykonywany jest krótki warm-up. Projekt teraz włącza tę opcję i przypina zgodny Triton Windows dla PyTorch 2.11. [Oficjalny kod `core.py`](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py#L1016-L1056) · [inicjalizacja i warm-up](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py#L1151-L1172)
- Oficjalny README podaje dla zwykłej implementacji PyTorch RTF około 0,30 na RTX 4090, a dla Nano-vLLM około 0,13; są to deklarowane wyniki na konkretnym GPU i nie gwarantują takiej szybkości na komputerze użytkownika. README rekomenduje 4–30 kroków, a przykład podstawowego API używa 10; 30 jest górnym końcem rekomendowanego przedziału, nie wymaganiem poprawnej syntezy. [README: API i kroki](https://github.com/OpenBMB/VoxCPM#python-api) · [README: wydajność i deployment](https://github.com/OpenBMB/VoxCPM#production-serving-nano-vllm)
- Włączenie `optimize=True` ma koszt kompilacji/warm-up przy starcie lub pierwszym generowaniu. Model powinien pozostać załadowany, a kolejne syntezy wykonywać w tym samym procesie; restart przy każdej kwestii niweluje korzyść z warm-up. API udostępnia też streaming, który może skrócić czas oczekiwania na początek odsłuchu, ale niekoniecznie całkowity czas wygenerowania wszystkich danych. [Oficjalny API streaming](https://github.com/OpenBMB/VoxCPM#streaming-api)
- Oficjalna instrukcja tekstowa zaleca zwykły tekst dla większości przypadków, normalizację dla liczb/dat/skrótów, interpunkcję jako wskazówkę prozodyczną i krótsze zdania, gdy trzeba uzyskać mocniejsze pauzy. Krótkie, jedno- lub dwuwyrazowe kwestie są mniej stabilne, bo model był trenowany przy minimalnej długości audio około sekundy. Ręczne wejście fonemiczne jest opisane na przykładach pinyin dla chińskiego oraz CMUDict dla angielskiego; dokumentacja nie potwierdza polskiego standardu fonemicznego. [Oficjalny Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
- OpenBMB wymienia polski jako jeden z 30 języków. Własny benchmark raportuje dla polskiego WER 1,90%, ale to wynik wewnętrznego benchmarku producenta; nie dowodzi bezbłędnej wymowy konkretnych nazw, bardzo krótkich kwestii ani referencji angielsko-polskich. [README: języki i ASR benchmark](https://github.com/OpenBMB/VoxCPM#performance)
- Zgłoszenie do OpenBMB opisuje przypadki halucynowania dodatkowych sylab/słów dla pojedynczych polskich wypowiedzi (`Tak`, `Nie`, `Ja`). Jest to zgłoszenie użytkownika, a nie gwarantowany błąd każdej syntezy, ale uzasadnia osobne testy krótkich kwestii. [Issue #357](https://github.com/OpenBMB/VoxCPM/issues/357)
- OpenBMB wyjaśnia, że tryb continuation/„ultimate cloning” może kopiować z referencji akcent, prozodię i nawyki wymowy; zwykłe kontrolowane klonowanie pozwala mocniej oprzeć wymowę na tekście docelowym. [Issue #321](https://github.com/OpenBMB/VoxCPM/issues/321)

## Co można zaczerpnąć z VoiceStudio

- VoiceStudio opisuje przygotowanie referencji przed syntezą: obcięcie ciszy na krawędziach i ograniczenie referencji do pierwszych 30 sekund. To może poprawić kondycjonowanie głosu, jeśli źródłowy plik zawiera długie cisze; nie jest to optymalizacja liczby kroków. [VoiceStudio: engine VoxCPM2](https://github.com/debpalash/VoiceStudio/blob/main/docs/engines/voxcpm2.md#behaviour-notes)
- VoiceStudio używa instrukcji VoxCPM2 w formacie `(instruction)text`, a dokumentacja zaznacza, że instrukcje są wskazówkami, których skuteczność zależy od głosu i języka. Lokalny projekt ma już taki format oraz tryb kontrolowanego klonowania. [VoiceStudio: expressive speech](https://github.com/debpalash/VoiceStudio/blob/main/docs/expressive-speech.md#voxcpm2-opt-in)
- Użytecznym wzorcem jest słownik wymowy: termin → respelling, z dopasowaniem całych słów i podglądem przekształconego tekstu przed wywołaniem modelu. VoiceStudio dokumentuje dla IPA/CMU ścieżkę zależną od możliwości konkretnego silnika; nie należy zakładać, że polskie IPA/CMU zadziała w VoxCPM2. [VoiceStudio: spec słownika wymowy](https://github.com/debpalash/VoiceStudio/blob/main/docs/specs/01-expressive-tts.md#33-pronunciation-dictionary-settings--voice--pronunciation)
- Warto przejąć ideę lokalnego słownika respellingów dla nazw własnych, obcych imion i terminów fantasy, a nie kopiować cały VoiceStudio ani dodawać niesprawdzone symbole fonetyczne. Zmiana tekstu do TTS nie powinna modyfikować polskiego tekstu wyświetlanego ani tekstu zapisywanego do paczki gry.

## Zalecany plan poprawy

1. **Zmierzono już optymalizację przy 30 krokach**: RTX 4090 osiągnął około 5,4 raza niższy RTF w pojedynczej próbie. Warto potwierdzić to medianą z kilku nagrań, bo wykonano po jednej próbie A/B.
2. **Nie obniżać 30 kroków jako domyślnego ustawienia jakości**. Najpierw sprawdzić, czy 30 kroków faktycznie są stosowane dla wszystkich segmentów i czy logowany czas dotyczy syntezy czy inicjalizacji. Zostawić przełącznik szybszego podglądu (już działa na 6 krokach), a finalne nagrania robić przy 30.
3. **Zwiększyć poprawność tekstu wejściowego**: testowo włączyć `normalize=True` dla liczb, dat i skrótów; zbudować listę wyjątków/respellingów dla nazw z gry. Nie stosować globalnie, dopóki próbka A/B nie pokaże, że polski tekst i nazwy czyta lepiej.
4. **Dla kwestii mieszanych i bardzo krótkich**: generować osobno narratora i wypowiedź postaci (projekt już segmentuje role), zachować interpunkcję, nie dodawać angielskiego `prompt_text` w kontrolowanym klonowaniu, a krótkie jednowyrazowe linie testować z sąsiednim kontekstem/akustyczną pauzą zamiast bezkrytycznie akceptować wynik. Każdy segment nadal wymaga odsłuchu.
5. **Dodać pomiar wymowy**: porównać ASR polskie audio ↔ polski tekst źródłowy i oznaczać rozbieżności jako podejrzane do odsłuchu. ASR ma być filtrem kontroli, nie automatycznym zatwierdzeniem, bo sam może pomylić nazwy fantastyczne.
6. **Rozważyć szybszy serwer tylko po benchmarku lokalnym**. Nano-vLLM ma oficjalnie deklarowany lepszy throughput; vLLM-Omni również ma zoptymalizowany serwer i batching. Oba wymagają osobnej instalacji/integracji i większej zmiany operacyjnej. To nie jest pierwsza poprawka do prostego, jednozadaniowego lokalnego pipeline'u.

## Granice wniosków

Wyniki benchmarków i wskazówki modeli nie gwarantują jakości konkretnego audio. Dodana instrukcja nakazuje zachować pełny tekst i stosować polską fonetykę, ale nie przeprowadzono porównania wymowy odsłuchem ani ASR; to promptowe wskazanie, a nie potwierdzona redukcja błędów. Obecne lokalne statystyki są agregatem i nie rozdzielają czasu kompilacji, generowania narratora/postaci ani ponowień. Przed zmianą domyślnej normalizacji lub dodaniem słownika wymowy trzeba wykonać kontrolowany test na nazwach własnych, krótkich kwestiach i liczbach.
