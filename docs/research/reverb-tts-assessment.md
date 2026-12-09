# Ocena Reverb-TTS jako alternatywnego silnika

**Data sprawdzenia:** 2026-12-09  
**Zakres:** dokumentacja i kod źródłowy projektu Reverb-TTS oraz integracja z lokalnym Planescape Voice Studio. Nie instalowano modelu ani nie wykonywano odsłuchu porównawczego.

## Wniosek

Reverb-TTS jest dobrym kandydatem na **opcjonalny lokalny silnik** obok VoxCPM2. Obsługuje polski, klonuje głos z krótkiej próbki i pozwala użyć angielskiego audio jako referencji dla polskiego tekstu. Wyniki opublikowane przez autorów są obiecujące, ale nie dowodzą, że polski dubbing postaci z angielskimi próbkami będzie brzmieć bez obcego akcentu. Najpierw należy przeprowadzić porównawczy odsłuch na tych samych kwestiach z gry.

## Ustalenia z dokumentacji

- Model obsługuje siedem języków, w tym polski. Wprost pokazane jest generowanie polskiego tekstu głosem klonowanym albo presetem; głos może mówić w innym języku niż język próbki, choć najbardziej naturalnie brzmi w swoim języku. To czyni angielską próbkę postaci i polski tekst technicznie obsługiwanym scenariuszem, ale nie gwarantuje braku akcentu. ([README](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/README.md), [model card](https://huggingface.co/software-mansion/Reverb-TTS))
- Referencja powinna zawierać około **3–10 sekund czystej mowy jednej osoby** wraz z dokładną transkrypcją. Dokumentacja ostrzega, że próbki dłuższe niż 15 sekund pogarszają wyniki. Mieszane dialogi narratora i postaci, efekty dźwiękowe lub niedokładna transkrypcja będą szczególnie ryzykowne. ([sekcja użycia](https://huggingface.co/software-mansion/Reverb-TTS#usage))
- W snapshotcie Open TTS Leaderboard z 21 listopada 2026 autorzy podają dla polskiego WER **4,10% z presetem** oraz **4,73% przy klonowaniu** (drugie miejsce dla każdego wariantu w ich tabeli). Wynik klonowania jest bardziej adekwatny do tego projektu. To wynik benchmarku autorów, a nie niezależny test na dialogach Planescape. ([tabela wyników](https://huggingface.co/software-mansion/Reverb-TTS#open-tts-leaderboard))
- Model ma 297 mln parametrów, z dodatkowymi 22 mln w dekoderze kodeka. Autorzy podają bardzo wysoką szybkość, ale najbardziej imponujące wyniki są z H200/RTX 5090 i batcha 32. Nie znalazłem wyniku dla RTX 4090 przy generowaniu pojedynczych kwestii, więc nie należy przeliczać tych liczb bez pomiaru u nas. ([README i metodologia](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/README.md#benchmarks))
- Python API wybiera domyślnie CUDA, Apple MPS albo CPU. Aplikacja powinna jawnie wymagać CUDA dla przetwarzania tym silnikiem, aby przypadkowo nie uruchomić wielokrotnie wolniejszego CPU. Model ma warianty `fp32`, `fp16`, `int8` i `int4`; `int8` jest domyślny i ma około 307 MB wag według model cardu. ([API modelu](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/reverb_tts/tts.py), [warianty](https://huggingface.co/software-mansion/Reverb-TTS#safetensors))
- Pakiet wymaga Python 3.10+, PyTorch i torchaudio 2.4+, Transformers 5.3–5.x, Hugging Face Hub 1.0+, SoundFile, NumPy oraz Verbalis. Projekt deklaruje klasyfikator „OS Independent”, ale samo to nie potwierdza pełnego testowania instalacji na Windows. Aktualne środowisko projektu ma PyTorch 2.11 i Transformers 5.27, które mieszczą się w zadeklarowanych zakresach. Zależności i pobieranie dekodera trzeba mimo to sprawdzić w odizolowanym środowisku Windows. ([pyproject.toml](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/pyproject.toml))
- Licencja kodu pakietu to Apache 2.0, natomiast **wagi modelu mają CC BY-NC 4.0**: użycie wag jest ograniczone do celów niekomercyjnych z przypisaniem autorstwa. Te licencje trzeba traktować osobno. Warunki dotyczące dystrybucji gotowego fanowskiego audio/moda oraz status prawny materiałów gry wymagają osobnej oceny; nie należy zakładać, że licencja kodu automatycznie rozstrzyga te kwestie. ([licencja projektu](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/LICENSE), [licencja wag i informacja w model card](https://huggingface.co/software-mansion/Reverb-TTS#license-and-acknowledgments))

## Co wynika z kodu aplikacji

Obecna integracja nie jest jeszcze ogólnym interfejsem TTS:

- `app/server.py::load_voxcpm()` ładuje wyłącznie `openbmb/VoxCPM2`, wymusza CUDA i `local_files_only=True`.
- `generation_options()` buduje parametry specyficzne dla VoxCPM2 (`inference_timesteps`, `cfg_value`, `retry_badcase` i ścieżki `reference_wav_path` / `prompt_text`). Reverb ma inne API: najpierw tworzy obiekt głosu z pliku i transkrypcji (`tts.voice(..., language=...)`), a potem generuje tekst z językiem docelowym.
- `tracked_generate()` oraz zapis WAV pobierają sample rate z `model.tts_model.sample_rate`; Reverb udostępnia `tts.sample_rate` i zwraca próbki audio przez własne API.
- Generowanie dzieli kwestię na głos narratora i postaci. To można zachować, ale dla każdego fragmentu Reverb musi otrzymać odpowiedni, czysty głos i prawidłowy język/transkrypcję referencji.

Dlatego dodanie wyboru wymaga adaptera silników obejmującego ładowanie/zwalnianie, referencje głosu, generowanie, sample rate, urządzenie i ustawienia właściwe dla danego modelu. Przełączanie silnika powinno zwalniać poprzedni model z GPU, a interfejs nie powinien przypisywać suwakom VoxCPM2 pozornego znaczenia dla Reverb.

## Proponowany test przed integracją

1. Zainstalować Reverb w osobnym środowisku projektu albo utworzyć przypięty zestaw zależności, bez zmieniania istniejącego środowiska VoxCPM2.
2. Przygotować dla 2–3 postaci krótkie angielskie wycinki 3–10 s; odsłuchać ich czystość i poprawić transkrypcję słowo w słowo.
3. Wygenerować tym samym modelem i tymi samymi polskimi tekstami zestaw referencyjny: osobno fragment narrator, dialog postaci, trudne polskie głoski, liczby i interpunkcja.
4. Porównać odsłuchowo wymowę, akcent, barwę, emocje, czas generowania na RTX 4090 i pamięć GPU z aktualnym VoxCPM2.
5. Jeśli wynik głosu postaci jest dobry, zaimplementować wybór silnika i modelowe ustawienia jako pilot. Zachować możliwość cofnięcia się do VoxCPM2.

**Rekomendacja:** warto zrobić powyższy pilot. Największy potencjalny zysk to mniejszy i znacznie szybszy silnik z polskim wsparciem oraz cross-language voice cloning. Ostateczny wybór do dubbingu powinien zależeć od odsłuchu angielska referencja → polska wypowiedź, bo benchmark WER mierzy błędy transkrypcji, nie sam brak angielskiego akcentu ani trafność aktorską postaci.

## Integracja w Planescape Voice Studio

Kod aplikacji obsługuje teraz wybór Reverb-TTS obok VoxCPM2:

- Silnik wybiera się w panelu stanu. Zmiana wyboru bezpiecznie zwalnia załadowany model przed przełączeniem; aplikacja utrzymuje najwyżej jeden model w GPU.
- Reverb jest ładowany w wariancie FP16 safetensors i z jawnym `dtype=torch.float16` na CUDA, z przypiętą rewizją wag `v1.0.0`; pierwszy start pobiera wagi i dekoder do lokalnego cache Hugging Face.
- Profile głosu przechowują język referencji. Dla źródła z angielskiego moda ustawiane jest `en`, a dla wygenerowanej próbki polskiej `pl`. Dla własnego uploadu język można wybrać w profilu.
- Reverb używa ustawień samplera `steps`, `speed` i `remasking`. Kontrolki CFG, instrukcje barwy/stylu oraz retry VoxCPM2 są ukrywane, bo Reverb nie obsługuje ich przez publiczne API.
- Dla Reverb wymagamy transkrypcji przed rozpoczęciem generowania. Zakodowane referencje są buforowane w pamięci na czas załadowania modelu i kluczowane ścieżką, metadanymi pliku, transkrypcją oraz językiem.
- Format plików WAV, nazwy ResRefów i kompilowanie WeiDU pozostają wspólne dla obu silników.

Zależności `reverb-tts==1.0.1` i `verbalis==0.1.1` są dodane do plików wymagań i zainstalowane w `.venv-voices`. Kontrola importu pakietu, składni i zależności przeszła. Wagi modelu nie zostały jeszcze pobrane ani uruchomione. Pierwsze załadowanie wymaga dostępu do Hugging Face; generowanie i odsłuch porównawczy trzeba jeszcze zweryfikować lokalnie.
