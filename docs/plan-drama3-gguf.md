# Plan pilotażu i integracji Drama 3 GGUF

## Uruchomienie pilotażu w aplikacji

1. Na Windows przygotuj Git, CMake, narzędzia C++ Visual Studio i CUDA Toolkit zgodne z wymaganiami [audio.cpp](https://github.com/JarodMica/audio.cpp). Uruchom `powershell -File scripts/build_drama3_runtime.ps1` w katalogu projektu. Skrypt buduje przypięty `audiocpp_server` w `.tools/audio-cpp`.
2. W zakładce **Modele lokalne** wybierz Drama 3 Q3 lub Q4 i pobierz wagi. Pobieranie pokazuje postęp i sprawdza SHA-256. Wagi zajmują około 19 lub 23 GiB, bez plików kompilacji.
3. Wybierz silnik Drama 3, ustaw potwierdzoną próbkę głosu i jej transkrypcję. Przy kwestii wybierz **Porównaj warianty audio**. Odsłuchaj wyniki, opcjonalnie sprawdź je lokalnym Whisperem. Zatwierdzenie istniejącego audio pozostaje bez zmian do jawnego wyboru kandydata.
4. Generowanie uruchamia własny serwer audio.cpp przy pierwszej potrzebie. Wagi są ładowane raz i pozostają w VRAM między kolejnymi kwestiami; każda kwestia trafia do istniejącego serwera jako osobne żądanie. Po 5 minutach bezczynności serwer zwalnia VRAM. Zmiana modelu lub ustawień, anulowanie i zamknięcie aplikacji również zwalniają wyłącznie proces uruchomiony przez aplikację.

## Weryfikacja lokalna

17 grudnia 2026 wykonano techniczny smoke test Q4_K_S na RTX 4090, na krótkiej kwestii „Ty, cóż cię tutaj sprowadza?” i referencji Hi‑Fi STRREF 706. Serwer załadował model w 17,64 s. Dwa żądania syntezy wykonały się w 3,89 s i 2,07 s dla audio trwającego 2,79 s; PID serwera pozostał ten sam. Szczyt zajętości GPU podczas pomiaru wyniósł 23 293 z 24 564 MiB, a szczytowy working set procesu Windows 25 289 MiB. To potwierdza ponowne użycie procesu na tej maszynie, ale zostawia około 1,2 GiB zapasu VRAM i nie stanowi oceny jakości mowy. Test timerem potwierdził wyładowanie po pięciu minutach bezczynności; plik testowy pozostał poza projektem.

Kompilacja i inferencja CUDA wymagają weryfikacji na docelowym komputerze. Testy API nie potwierdzają jakości wymowy ani zużycia pamięci. Raportowanie szczytowej pamięci i ślepa ocena całego zestawu pozostają etapami pilotażu opisanymi poniżej.

## Cel i granice

Sprawdzić, czy Q3_K_S i Q4_K_S poprawiają polską wymowę, aktorstwo i podobieństwo głosu względem zatwierdzonego VoxCPM2. Synteza i analiza działają lokalnie. Dotychczasowe audio, tekst TLK i oryginalny dubbing pozostają bez zmian. Drama 3 trafia najpierw do pilotażu, potem do opcjonalnego silnika po odsłuchu.

## Ustalenia z dokumentacji

- [Karta GGUF](https://huggingface.co/Jmica/Drama-3-GGUF) podaje 18,93 GiB dla Q3_K_S i 22,91 GiB dla Q4_K_S. Kwantyzowane są banki ekspertów, pozostałe macierze backbone są Q8_0, a kodek FP16. V2 to domyślna rewizja z checkpointem 78e5ab7. Nazwy plików V1 i V2 są identyczne, więc przypinamy pełną rewizję repozytorium i sumę SHA-256 pliku.
- [Dokumentacja audio.cpp](https://github.com/0xShug0/audio.cpp/blob/main/docs/models/fish_drama3.md) opisuje eksperymentalny backend fish_drama3, referencje z transkrypcją, znaczniki zdarzeń i ustawienia próbkowania. Wymaga kompilacji odpowiedniej gałęzi z obsługą Drama 3. Zwykły loader GGUF nie wystarczy. Testy autora na Windows używały GPU 96 GB. Nie wykazano jakości polskiej wymowy ani pełnej zgodności percepcyjnej.
- [Licencja Fish Audio](https://huggingface.co/fishaudio/drama-3/blob/main/LICENSE) dopuszcza użytek osobisty na określonych warunkach i zawiera dodatkowe warunki komercyjne oraz ograniczenia usług hostingowych. Przed publikacją paczki sprawdzić obowiązki i prawa do głosów oraz materiałów gry. Nie dołączać wag do repozytorium aplikacji.

## 1. Inwentaryzacja i referencje

1. Z manifestu kwestii pobrać STRREF, postać, tekst polski, tekst EN i przypisany ResRef. Polskie audio gry odczytać istniejącym dekoderem. Tekst EN służy wyłącznie jako kontekst narracyjny.
2. Rozpoznać polski dubbing lokalnym Whisperem. Zapisać propozycję transkrypcji i czasów osobno od tekstu gry. Sprawdzić zgodność słów, właściciela, szum, muzykę i obecność narratora. W nagraniach mieszanych wycinać wyłącznie potwierdzony głos postaci.
3. Dla każdej postaci wybrać czystą polską próbkę z dokładną transkrypcją. Preferować naturalne, pełne zdania bez muzyki, zróżnicowane fonetycznie. Dla narratora utrzymywać osobny wzorzec. Angielską próbkę dopuścić jako wariant eksperymentalny, oznaczyć ryzyko akcentu.
4. Oddzielić barwę od wykonania. Zachować identyfikator próbki Hi-Fi, transkrypcję, źródło, czasy i potwierdzenie. Wynik Whispera jest propozycją do sprawdzenia.

## 2. Integracja lokalna

- Adapter Drama 3 za wspólnym interfejsem syntezy. Osobny proces audio.cpp, komunikacja wyłącznie po loopback. Bez pobierania podczas generowania. Przypięta wersja backendu, plików i konfiguracji.
- Katalog models/tts/drama3-gguf z osobnymi podkatalogami rewizji i kwantyzacji. W zakładce Modele lokalne pokazać ścieżki, stan, rozmiar, pobieranie z postępem i anulowaniem, kontrolę sum i usuwanie po potwierdzeniu. Nie usuwać aktywnego modelu.
- Uruchamiać jedną sesję TTS naraz. Przed przełączeniem zwolnić poprzednią sesję i pamięć GPU. Zmierzyć rzeczywisty szczyt VRAM/RAM oraz czas ładowania i generowania. Q4 może wymagać przeniesienia części ekspertów do RAM. Q3 także wymaga zapasu na kontekst, kodek i bufory. Nie zakładać, że plik 22,91 GiB zmieści się w 24 GB VRAM.
- Sprawdzić zdrowie procesu, limity czasu, anulowanie, błędy i sprzątanie po awarii. Nie przyjmować ścieżek plików od klienta. Referencje udostępniać procesowi w kontrolowanym katalogu roboczym.
- Zacząć od pojedynczego głosu i krótkich zdań. Użyć dokładnego tekstu polskiego oraz reference_text wraz z audio. Zachować diakrytyki. Istniejący słownik wymowy stosować tylko przez zweryfikowane reguły tekstowe; nie zakładać obsługi IPA przez Drama 3.

## 3. Wykonanie i emocje

- Wykorzystać istniejące segmenty narracja/postać i wskazówki z app/acting_cues.py. Uwzględniać wyłącznie jednoznaczne przypisanie emocji do mówiącego. Przy braku wskazówek stosować neutralne wykonanie.
- Wprowadzić mapę możliwości silnika. Udokumentowane przykłady to [sighs] i [laughs]. Syk, szept, gniew i tempo wymagają osobnych prób obsługi. Nie przekazywać wprost polskich znaczników ani instrukcji VoxCPM2. Sprawdzać, czy znacznik nie został wypowiedziany i czy nie wypiera tekstu.
- Porównać neutralne wykonanie z wykonaniem z jednym zdarzeniem. W razie pominięcia słów zachować neutralny kandydat i oznaczyć problem. Nie dokładać śmiechu lub syku bez uzasadnienia w źródle.
- Zachować naturalną interpunkcję, odmianę i polskie liczebniki. Przetwarzać trudne nazwy według jawnego słownika. Zmiany tylko w tekście syntezy. Dzielić dłuższe kwestie na zdania i role, z zachowaniem pauz.

## 4. Pilotaż porównawczy

1. Zacząć od STRREF 706. Użyć dokładnie tej samej kwestii i zweryfikowanej referencji Deion. Zachować najlepsze audio VoxCPM2 z generated/voxcpm2-qa/STRREF-706-v8/STRREF-706-polish_accent_hifi.wav jako punkt odniesienia. Ocenić osobno „Ty!” i resztę zdania.
2. Rozszerzyć zestaw do co najmniej 40 kwestii różnych postaci, długości, narracji, syków, szeptów, nazw własnych i emocji. Uwzględnić polskie próbki gry i kwestie bez dubbingu. Oddzielić zbiór strojenia od końcowej oceny.
3. Porównać Q3 i Q4 z tą samą rewizją, referencją, tekstem i seedami. Zacząć od temperature=1, top_p=0.9, top_k=4097, text_chunk_mode=tag_aware, text_chunk_size=128. Dobrać limit ramek do długości i zapasu kontekstu. Zmieniać jeden parametr naraz. Dla trudnych kwestii wykonać ograniczoną liczbę prób i zachować wszystkie wyniki.
4. Zapisać wersję backendu, sumy modeli i referencji, ustawienia, seed, czasy, zużycie pamięci i wyniki. Zmiany offloadu lub backendu mogą zmienić wynik nawet przy tym samym seedzie.
5. Odsłuch ślepy A/B z wyrównaną głośnością. Ocenić wymowę, akcent, barwę, emocje, płynność, zgodność słów i artefakty w skali 1–5. Porównać wyniki parami. Wybrać wariant na podstawie odsłuchu i kosztu, zachować możliwość wyboru Q4 dla trudnych kwestii.

## 5. Kontrola jakości i dubbing hybrydowy

- Lokalny Whisper oraz istniejące porównanie WER/CER wskazują pominięcia, powtórzenia i zamiany. Zachować polskie znaki. Wynik ASR nie mierzy akcentu ani emocji. Dodać kontrolę ciszy, przesterowania, uciętych końcówek i nadmiernej długości.
- Dla dubbingu hybrydowego zachować oryginalne fragmenty po potwierdzeniu czasów i słów. Generować wyłącznie brakujące segmenty. Dopasować głośność i krótkie przejścia bez nakładania słów. Sprawdzić granice odsłuchem. Oryginał pozostaje nienaruszony.
- Raport i kandydat mają fingerprint tekstu, źródła, głosu, modelu i ustawień. Po zmianie oznaczyć jako nieaktualny. Żaden wynik nie staje się automatycznie zatwierdzonym audio. Odsłuch i jawne przejęcie są wymagane.

## 6. Interfejs i testy

- W istniejących panelach dodać wybór Drama 3 Q3/Q4, referencji, ustawień i liczby prób. Pokazać status procesu, postęp, pamięć, przycisk anulowania i porównanie kandydatów. Zachować styl aplikacji oraz dostępność klawiaturową.
- Testy jednostkowe i API obejmują walidację ustawień, mapowanie znaczników, integralność plików, ścieżki, anulowanie, awarie procesu, zwalnianie pamięci, niezmienność zatwierdzonego audio i fingerprinty. Testy UI obejmują wybór, postęp, błędy i odsłuch. Testy sprzętowe są osobnym, ręcznie uruchamianym zestawem.
- Kolejność wdrożenia obejmuje prototyp CLI, benchmark, adapter procesu, integrację UI, kontrolę jakości i dopiero potem kolejkę wsadową. Wstrzymać wdrożenie produkcyjne, jeśli pilot nie poprawia jakości lub pamięć i czas są nieakceptowalne.

## Kryteria decyzji

- Dla każdego wariantu zebrać co najmniej trzy seedy na trudnych kwestiach i jeden na pozostałych. Oceniający nie widzi nazwy silnika. Uwzględnić kontrasty ś/si, ć/ci, sz/ż, cz/dż, samogłoski nosowe, liczby i krótkie okrzyki.
- W pilotażu ustalić progi ostrzeżeń na ręcznie ocenionych przykładach. Każde pominięcie słowa, wypowiedziany znacznik, wyraźny obcy akcent lub niezamierzona zmiana postaci wymaga odsłuchu i poprawy. ASR może przeoczyć te problemy.
- Wdrożenie wsadowe uruchomić po potwierdzeniu stabilności i akceptowalnego czasu na RTX 4090. Dla każdej kwestii zachować wybrany wariant, historię prób i decyzję o zatwierdzeniu. W razie braku poprawy pozostawić dotychczasowe audio.

## Audyt zgodności z aktualnym projektem

Poniższe punkty doprecyzowują warunki wdrożenia. To zadania do realizacji i weryfikacji, nie funkcje już dostępne dla Drama 3.

### Dane i referencje

- Zachować rozdział aktywnej barwy, próbki Hi‑Fi i transkrypcji. Obecny VoxCPM2 przekazuje osobno reference_wav_path i prompt_wav_path. Dokumentacja Drama 3 opisuje referencję audio z tekstem, lecz nie gwarantuje takiego samego rozdziału barwy i wymowy. Nie przenosić automatycznie tych dwóch pól. Porównać aktywną polską referencję z wybraną próbką Hi‑Fi i odsłuchać zgodność barwy. Jeśli brak odpowiedniego głosu, oznaczyć brak gotowości.
- Dla Deion sprawdzić próbkę f97c648411f844c28321a63f049ea176 z biblioteki i jej transkrypcję. W manifeście v8 oznaczono ją jako użytą w teście, lecz jako niepotwierdzoną w bibliotece. Nie omijać walidacji. Obecny aktywny głos Deion to osobny wybór, DEN002. Potwierdzić odsłuchem, który plik rzeczywiście podawać jako barwę i który jako referencję wymowy.
- Dodać do raportu pilotażu dokładne ścieżki i sumy audio, transkrypcje, tryb referencji, ustawienia oraz stan słownika. Manifest v8 nie zapisuje wszystkich parametrów ani seeda, więc pełnej odtwarzalności tego testu nie można zagwarantować.
- Zmiana lub usunięcie próbki, zmiana transkrypcji, źródła gry albo profilu musi unieważniać odpowiedni raport. Sprawdzić również profile z domyślną referencją, narratora i próbki współdzielone.

### Zgodność generowania i historii

- Wspólny przepływ obejmuje zwykłą generację, próbki głosu, podglądy, kandydatów, dubbing hybrydowy i kolejki. Każda ścieżka musi jawnie obsługiwać możliwości silnika. Obecnie część obsługi Hi‑Fi jest wspólna, a znaczniki wykonania są ograniczone do VoxCPM2. Dla Drama 3 dodać mapowanie i walidację, z czytelnym ostrzeżeniem dla nieobsługiwanych znaczników.
- Zachować przełącznik słownika dla postaci i reguły projektu. Słownik IPA służy do podglądu wymowy, a reguły TTS podmieniają tekst. Nie zakładać, że model interpretuje IPA. Przetestować osobno zapis naturalny i podmiany, w szczególności „Ty!” i „Cóż”. Nie stosować transkrypcji fonetycznej automatycznie do wszystkich słów.
- Obecny generation_signature nie uwzględnia wprost silnika, rewizji, wybranego LoRA ani profilu zapisu audio. Dodać wersjonowany podpis zawierający te dane, ustawienia Drama 3, seed i sumy referencji. Zaprojektować zgodność ze starymi znacznikami bez masowego unieważniania zatwierdzonych plików. Zmiana ustawień ma oznaczać nieaktualność względem nowego wyboru, zachowując możliwość odsłuchu i eksportu zatwierdzonej wersji.
- Utrwalić stan na początku zadania. Zmiany profilu, słownika lub modelu w trakcie nie mogą zmieniać kolejnych segmentów tej samej wersji. Przed aktywacją kandydata sprawdzić zgodność ze stanem i zachować historię wersji.
- Zachować formaty WAV/FLAC/OGG i ustawienia częstotliwości. Zweryfikować 44,1 kHz wyjścia backendu, resampling, głośność, pauzy między rolami i eksport do paczki gry. Sprawdzić rzeczywiste parametry dekodera oraz limity czasu i wielkości plików.

### Eksploatacja i kryteria odbioru

- Zmierzyć dostępne RAM, VRAM, miejsce na dysku i czas na RTX 4090. Przetestować pełne GPU oraz częściowy offload ekspertów osobno dla Q3 i Q4. Dla każdej konfiguracji zapisać ustawienia i szczyty pamięci. Przerwać przy braku zasobów z czytelnym komunikatem. Zwalniać proces i pamięć przed przełączeniem silnika.
- Przypiąć sprawdzony commit audio.cpp, zależności i rewizję GGUF. Sprawdzić natywny Windows/CUDA na tej maszynie. Używać wyłącznie kontrolowanego loopback i ograniczonych ścieżek. Weryfikować integralność pobierania, obsłużyć niepełne pliki i anulowanie. Backend może nie przerwać trwającej inferencji, więc przetestować także zakończenie własnego procesu po przekroczeniu limitu.
- Testy regresji objąć istniejące profile, LoRA innych silników, podpisy, stare zatwierdzenia, chroniony dubbing, wybór wersji, anulowanie, restart i eksport. Testy API i UI wykonać bez GPU na atrapie procesu, a test sprzętowy uruchomić osobno na obu kwantyzacjach.
- Przed integracją wsadową przeprowadzić odsłuch na reprezentatywnych kwestiach z oceną rodzimego użytkownika polskiego. Raportować pominięcia, akcent, barwę i emocje osobno. Przy braku poprawy pozostawić VoxCPM2 jako domyślny silnik.
