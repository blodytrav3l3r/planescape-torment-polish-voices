# Lokalny cross-lingual voice cloning

**Stan źródeł: 8 grudnia 2026 r.** Cel: syntezować polski tekst z lokalnych wag, używając angielskich nagrań postaci jako referencji głosu. „Wsparcie języka” w dokumentacji nie gwarantuje jakości konkretnego głosu ani poprawnej polskiej wymowy; wynik trzeba ocenić na dialogach docelowych.

## Wnioski

- **Najlepszy kandydat do pilota przy potrzebie elastycznej licencji: VoxCPM2.** Oficjalne materiały podają 30 języków, w tym angielski i polski, klonowanie z krótkiej referencji, ścieżkę klonowania niezależną od transkryptu oraz obsługę cross-lingual w opisie technicznym. Kod i wagi są Apache-2.0. Model ma 2 mld parametrów; autorzy szacują ok. 8 GB VRAM, choć dokumentacja wymienia też CPU/MPS. **Brak publicznego wyniku dla konkretnej pary angielski → polski** w sprawdzonych materiałach, więc warto go porównać na próbkach z XTTS-v2.
- **XTTS-v2 to dobrze udokumentowana ścieżka dla zastosowania niekomercyjnego.** Obsługuje PL i EN, jawnie deklaruje klonowanie cross-language, przyjmuje `speaker_wav` oraz język celu `pl`. Model jest jednak objęty CPML: licencja ogranicza użycie modelu i jego wyników do celów niekomercyjnych. Kod Coqui TTS ma odrębną licencję MPL-2.0.
- **Chatterbox Multilingual V3** również obsługuje oba języki, audio referencyjne i lokalne uruchomienie. Kod i repozytorium modelu oznaczono MIT, ale projekt od sierpnia 2026 r. jest archiwalnym, nieutrzymywanym research; dokumentacja ostrzega, że niezgodność języka referencji i celu może przenieść akcent źródłowy. To opcja do porównania, nie bezwarunkowo lepszy zamiennik.
- **VoiceCraft-X** ma PL i EN w deklarowanej obsłudze, ale repozytorium samo wymienia inferencję TTS i poprawę wydajności w TODO, a licencja jest CC BY-NC 4.0. Nie wygląda na prostszy ani bardziej permissive wybór.

## XTTS-v2 / Coqui TTS

Aktualna karta modelu XTTS-v2 wymienia 17 języków, w tym `pl` i `en`, reklamuje klonowanie cross-language oraz mówi o około 6 sekundach audio referencyjnego. Przykład API podaje `speaker_wav` i `language="en"`; przykład CLI używa audio referencyjnego i kodu języka celu. Dla tego projektu byłoby to `language="pl"`. Interfejs obsługuje jeden lub kilka plików referencyjnych. [Karta XTTS-v2](https://huggingface.co/coqui/XTTS-v2), [dokumentacja XTTS](https://docs.coqui.ai/en/stable/models/xtts.html), [przykłady CLI w źródłach TTS](https://github.com/coqui-ai/TTS/blob/dev/docs/source/models/xtts.md)

Dokumentacja zawiera niespójne skróty długości referencji: karta modelu mówi o 6 sekundach, a starsza strona Coqui o 3 sekundach. Jako bezpieczny punkt startu warto użyć czystego fragmentu ok. 6 sekund lub dłuższego; limit referencji w konfiguracji XTTS-v2 wynosi 30 sekund. [Karta modelu](https://huggingface.co/coqui/XTTS-v2), [konfiguracja XTTS-v2](https://huggingface.co/coqui/XTTS-v2/blob/main/config.json)

Licencje trzeba rozdzielić: kod repozytorium TTS jest MPL-2.0, ale wagi XTTS-v2 mają **Coqui Public Model License 1.0.0 (CPML)**. Tekst CPML ogranicza użycie modelu i jego wyników do celów niekomercyjnych; wyjątki obejmują prywatne/hobbystyczne użycie, testowanie oraz niekomercyjne badania. Osobna licencja modelu nie zmienia licencji biblioteki. [Licencja kodu TTS](https://github.com/coqui-ai/TTS/blob/dev/LICENSE.txt), [licencja wag XTTS-v2](https://huggingface.co/coqui/XTTS-v2/blob/main/LICENSE.txt), [wyjaśnienie maintainerów o rozdzieleniu licencji](https://github.com/idiap/coqui-ai-TTS/discussions/216)

## Alternatywy

### VoxCPM2

OpenBMB deklaruje 30 języków, w tym angielski i polski, oraz opisuje osobną ścieżkę „controllable cloning”: referencyjne WAV służy do klonowania barwy i nie wymaga transkryptu. Dokładny transkrypt jest wymagany dla oddzielnego trybu kontynuacji audio („ultimate cloning”), który ma zachowywać więcej niuansów. Referencję dla tego modelu podaje się jako 16 kHz; materiały zalecają czysty fragment co najmniej 5 sekund. Repozytorium deklaruje CPU, MPS i CUDA, szacuje 8 GB VRAM dla wariantu 2B i wskazuje licencję Apache-2.0 dla kodu i wag. [Repozytorium VoxCPM](https://github.com/OpenBMB/VoxCPM), [przewodnik użycia](https://voxcpm.readthedocs.io/en/latest/usage_guide.html), [poradnik referencji](https://voxcpm.readthedocs.io/en/latest/cookbook.html), [raport techniczny VoxCPM2](https://arxiv.org/abs/2606.06928)

Raport techniczny opisuje model jako obsługujący wielojęzyczną i cross-lingual syntezę, voice design, klonowanie sterowane referencją oraz kontynuację z transkryptem. Języki i możliwości są więc zgodne z zadaniem, ale nie znalazłem opublikowanego, konkretnego wyniku dla pary angielski → polski. Wynik należy ocenić odsłuchem i kontrolą polskiej wymowy, a nie wyprowadzać go wyłącznie z listy języków. [Raport techniczny VoxCPM2](https://arxiv.org/abs/2606.06928)

### Chatterbox Multilingual V3

Repozytorium ResembleAI podaje 23 języki, w tym angielski (`en`) i polski (`pl`), metodę `generate(..., language_id="pl", audio_prompt_path=...)`, możliwość pracy na CPU/CUDA/MPS w przykładach oraz wagę 500M. Implementacja pobiera pojedynczą ścieżkę audio, resampluje ją i używa do klonowania; w kodzie referencja jest obcinana do 10 sekund dla jednego warunku, a do 6 sekund dla tokenów warunku. [README i przykłady](https://github.com/resemble-ai/chatterbox/blob/master/README.md), [implementacja modelu wielojęzycznego](https://github.com/resemble-ai/chatterbox/blob/master/src/chatterbox/mtl_tts.py)

README zaznacza, że model może odziedziczyć akcent języka referencji, gdy tag języka nie odpowiada językowi audio, i sugeruje zmniejszenie `cfg_weight` do `0` jako sposób ograniczenia tego efektu. Ponieważ tu angielskie audio ma sterować polskim tekstem, jest to istotna niewiadoma do odsłuchu. Od sierpnia 2026 r. Chatterbox jest oznaczony jako archiwalny research, bez utrzymania i wsparcia; README podaje MIT dla kodu, a repozytorium wag Hugging Face oznacza MIT. [wskazówki dot. akcentu i status projektu](https://github.com/resemble-ai/chatterbox/blob/master/README.md), [licencja repozytorium wag](https://huggingface.co/ResembleAI/chatterbox)

### VoiceCraft-X

Autorzy wymieniają 11 języków, w tym PL i EN, oraz zero-shot TTS. W README przewidziano checkpoint wielojęzyczny i notebook `speech_synthesize.ipynb`, lecz sekcja TODO nadal wymienia implementację inferencji TTS, wydajność i wygodniejsze formy uruchomienia jako niedokończone. Repozytorium udostępnia pracę pod CC BY-NC 4.0 i odsyła do kontaktu z autorami w sprawie komercyjnego użycia. [Repozytorium VoiceCraft-X](https://github.com/zszheng147/VoiceCraft-X), [karta wag](https://huggingface.co/zhisheng01/VoiceCraft-X)

## Sugerowany eksperyment

1. Porównać **VoxCPM2** i **XTTS-v2** (jeśli projekt pozostaje niekomercyjny); Chatterbox V3 dodać jako próbę trzecią, jeśli obecny status archiwalny i zachowanie akcentu są akceptowalne.
2. Dla tej samej postaci przygotować wyraźny, pojedynczy angielski fragment referencyjny, bez muzyki i nakładających się głosów. Nie używać mieszanki postaci w jednym klipie. VoxCPM2 powinien otrzymać referencję 16 kHz, min. ok. 5 s; XTTS-v2: zacząć od ok. 6 s; Chatterbox: kod efektywnie wykorzystuje maksymalnie ok. 10 s.
3. W każdym silniku syntezować te same krótkie polskie kwestie. Porównać podobieństwo barwy, polską wymowę, stabilność między wypowiedziami, prosodię oraz zachowanie akcentu angielskiej referencji. Dla XTTS ustawić język celu `pl`; dla Chatterbox `language_id="pl"`; VoxCPM2 przyjmuje polski tekst bez tagu języka.
4. Przed wykorzystaniem nagrań w paczce moda sprawdzić uprawnienia do oryginalnych nagrań, głosu wykonawcy i dystrybucji wygenerowanego audio. Licencja modelu sama nie rozstrzyga praw do użytej referencji ani postaci.

Ten przegląd jest porównaniem funkcji i licencji z dokumentacji, nie testem odsłuchowym ani opinią prawną.
