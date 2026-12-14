# Lokalna kontrola jakości polskiego audio TTS — research

## Wniosek

Nie należy dodawać drugiego modelu ASR ani nowego toru audio. Aplikacja ma już lokalny Whisper `openai/whisper-large-v3-turbo` uruchamiany przez Transformers, loader w `app/hybrid_dubbing.py` z `local_files_only=True` i osobny lifecycle w `app/asr_runtime.py`. Ma też `soundfile` do odczytu i zapisu WAV oraz istniejące testy polskich kwestii. Najmniejsza zmiana to wykorzystać ten ASR jako opcjonalny etap kontroli wygenerowanego kandydata, a kontrolę przedstawić użytkownikowi jako ostrzeżenia i porównanie, nigdy jako automatyczne zatwierdzenie audio.

## Zweryfikowane źródła i ograniczenia

- [Whisper — repozytorium i README](https://github.com/openai/whisper) opisuje rozpoznawanie wielojęzyczne. Autorzy wskazują kod i wagi Whisper jako MIT. [Karta używanego modelu](https://huggingface.co/openai/whisper-large-v3-turbo) oznacza model MIT i podaje obsługę 99 języków. Whisper może transkrybować polski, ale ta informacja nie gwarantuje prawidłowej transkrypcji konkretnej kwestii ani dobrego WER dla głosów syntetycznych.
- [Transformers — tryb offline](https://github.com/huggingface/transformers/blob/main/docs/source/en/installation.md) wymaga wcześniejszego pobrania plików; `local_files_only=True` ładuje wyłącznie lokalny katalog/cache. Istniejący runtime już pobiera model świadomie, a inferencja ma działać offline. Nie wolno wprowadzać ukrytego pobierania w ścieżce generowania.
- [JiWER](https://github.com/jitsi/jiwer) udostępnia WER, CER i wyrównanie edycji tekstu; repo deklaruje Apache-2.0. Obecne upstream API ma m.in. `process_words` i `process_characters`; projektowa zależność opiera się na RapidFuzz. To opcjonalny, lekki moduł metryk — można też policzyć te wartości własnym, testowanym algorytmem, jeżeli nie chcemy kolejnej zależności.
- [num2words](https://github.com/savoirfairelinux/num2words) obsługuje `pl`, co jest przydatne do wariantów zapisu liczb. Jego [COPYING](https://raw.githubusercontent.com/savoirfairelinux/num2words/master/COPYING) jest LGPL-2.1. Nie należy kopiować/portować jego implementacji do aplikacji bez analizy licencyjnej. Zależność może być użyta jako osobny pakiet z zachowaniem obowiązków LGPL, lecz nie jest potrzebna do MVP kontroli ASR.
- [SoundFile](https://github.com/bastibe/python-soundfile) ma licencję BSD-3-Clause; korzysta z libsndfile, którą paczki binarne mogą dołączać na LGPL. Aplikacja już używa SoundFile. Przy dystrybucji należy zachować wymagane noty/licencje dołączonych bibliotek.
- [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) jest MIT, ale dodawanie go osobno jest zbędne, jeśli aplikacja doda JiWER, bo JiWER ma go w zależnościach. Nie należy wprowadzać obu bez konkretnego wymagania.

## Zalecany zakres implementacji

1. Po wygenerowaniu WAV kandydata (VoxCPM2/Reverb/OmniVoice) uruchamiać QC jako odrębny, opcjonalny krok, wykorzystujący już załadowany lokalny Whisper. Nie zmieniać parametrów ani przebiegu syntezy.
2. Przekazywać ASR wyłącznie lokalny plik kandydata, język `pl`, zadanie transkrypcji oraz jawnie ustalone ustawienia dekodera. Żadne dane audio/tekst nie są wysyłane do sieci.
3. Porównywać tekst mówiony z oczyszczonym tekstem wejściowym. Normalizacja powinna być zachowawcza i jawna: Unicode NFC, wielkość liter, interpunkcja i białe znaki. Liczby, skróty, odmianę nazw własnych i zapisy fonetyczne pokazywać osobno; nie normalizować tak, aby realny błąd wymowy znikał.
4. Pokazać hipotezę ASR, WER/CER, brakujące/dodane/powtórzone słowa oraz diagnostykę sygnału (peak/clipping, cisza początkowa/końcowa, pusty/cichy plik). WER/CER nie jest miarą naturalności, emocji, barwy ani podobieństwa głosu.
5. Jeśli ASR jest niezaładowany lub niedostępny, QC ma stan „niedostępna” i nie blokuje odsłuchu ani standardowej akceptacji. Użytkownik może uruchomić ją później; bez automatycznych prób syntezy.
6. Wynik QC przypisać do fingerprintu tekstu, silnika, ustawień i audio. Po zmianie któregokolwiek elementu wynik staje się nieaktualny. Nigdy nie zastępować ani nie zatwierdzać pliku automatycznie.
7. Interfejs: wynik obok odsłuchu kandydata z jasnym statusem „zgodne”, „sprawdź” lub „niedostępne”; pokaż porównanie tekstów oraz konkretne różnice. Wynik ma być wskazówką do odsłuchu, nie werdyktem jakości.

## Kryteria i ryzyka

- WER potrafi przekroczyć 100% przy wielu wstawkach; małe błędy interpunkcji nie powinny zawyżać metryki, ale polskich znaków i słów nie wolno po cichu usuwać.
- Whisper może pomylić słowa, zwłaszcza przy muzyce, sybilantach, szeptach, krótkich kwestiach, nazwach własnych i emocjonalnej artykulacji. Dlatego nie wolno automatycznie odrzucać lub ponawiać syntezy na podstawie samego progu.
- Pomiar clippingu/silence jest diagnostyką sygnału, nie oceną aktorską. Wartości progowe należy oprzeć na istniejącym zestawie prawidłowych i wadliwych przykładów z projektu, a nie arbitralnych progach z propozycji.
- Nie przyjmować „5 prób” ani adaptacyjnego retry jako domyślnego zachowania: zwiększa czas, zużycie GPU i ryzyko nieprzewidywalnych podmian. Ewentualne retry powinno być jawne, ograniczone i zachowywać wszystkie warianty.
- Zanim dodamy zależności, sprawdzić je w lockfile. Minimalny MVP może nie wymagać nowych pakietów: istniejący ASR + własna normalizacja konserwatywna + istniejące SoundFile. Jeżeli potrzebne jest wyświetlanie edycji/WER, dodać przypięte JiWER dopiero po weryfikacji zgodności z aktualnym Pythonem/lockfile.

## Źródła projektu

- `app/asr_runtime.py` — pobieranie, stan i wczytywanie przypiętego modelu ASR.
- `app/hybrid_dubbing.py` — lokalna transkrypcja przez Transformers i `local_files_only=True`.
- `docs/hybrid-game-dubbing.md` — ścieżka modelu, tryb offline, lifecycle i ograniczenia lokalnego ASR.
- `app/audio_storage.py` — istniejące użycie SoundFile.
