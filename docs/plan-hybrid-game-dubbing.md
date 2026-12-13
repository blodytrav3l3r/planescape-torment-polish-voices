# Plan: zachowanie dubbingu z gry i uzupełnianie go głosem AI

**Status:** wdrożony lokalny przepływ pojedynczy i seryjny; wybór modeli nadal wymaga lokalnego benchmarku
**Cel:** dla kwestii z polskim dubbingiem zachować wypowiedziane już słowa, rozpoznać je automatycznie i dograć AI tylko brakujące fragmenty.
**Granica:** nie zmieniać modeli, wag ani dotychczasowego brzmienia standardowego generowania. Tryb mieszany będzie osobną, jawną ścieżką.

## Cel produktu

Użytkownik powinien móc włączyć dla kwestii tryb **„Zachowaj dubbing z gry i dograj brakujące słowa”**. Aplikacja rozpozna mowę w oryginalnym pliku, pokaże transkrypcję i jej dopasowanie do polskiego tekstu, a następnie złoży oryginalny fragment z wygenerowanymi fragmentami AI w prawidłowej kolejności.

Oryginalny plik pozostaje niezmieniony. Wynik mieszany jest nowym kandydatem audio, który można odsłuchać i zatwierdzić. Nie zatwierdza się go automatycznie.

## Obecny stan aplikacji

### Zrealizowane w pierwszym wdrożeniu

- Lokalny adapter Whisper large-v3-turbo przez Transformers, bez pobierania: wymaga kompletnego modelu `safetensors` wskazanego przez `paths.asr_model` (domyślnie `models/asr/whisper-large-v3-turbo`).
- Karta dubbingu ma transkrypcję do sprawdzenia, edytowalne fragmenty źródłowe, role narratora/postaci, czasy fragmentów z gry, postęp zadania, anulowanie, odsłuch kandydata, jawne przejęcie i usuwanie roboczego pliku.
- Transkrypcje są przechowywane oddzielnie od właściwego tekstu moda i próbek TTS. Dopiero jawne przejęcie tworzy wariant aktywnego audio; zwykła akceptacja nadal jest wymagana przed paczką.
- API odrzuca zmienione słowa, nieznane głosy, nieprawidłowe zakresy, nadmierne zadania i nieaktualny fingerprint tekstu/źródła/głosu. Dane zapisywane są atomowo.
- Osobna zakładka „Dubbing hybrydowy” ma filtry, wyszukiwanie, sortowanie, zaznaczenie do 250 kwestii, paginację, kontrolę gotowości przed kolejką i panel szczegółów. Karta kwestii prowadzi bezpośrednio do tej samej kwestii w nowym widoku.
- Trwała kolejka zapisuje postęp lokalnie, przetwarza jedną kwestię naraz, umożliwia przerwanie bieżącej kwestii albo całej kolejki oraz ponowienie błędnych/przerwanych pozycji. Po restarcie bieżąca kwestia jest uruchamiana ponownie od początku; ukończone transkrypcje i zatwierdzone podziały pozostają zachowane.
- Wymagany testowy model nie jest dołączony do repozytorium. Bez jego lokalnego umieszczenia transkrypcja nie ruszy; interfejs pokazuje ścieżkę konfiguracji.

### Pozostałe do następnych etapów

- Benchmark large-v3-turbo kontra Parakeet na lokalnym zestawie ręcznie opisanych nagrań.
- Porównanie i ewentualny wybór alignera oraz VAD; obecna pierwsza wersja bazuje na timestampach Whisper i wymaga ręcznej korekty.
- Raport zbiorczy trafności/pewności dopasowania i testy jakości odsłuchowej na kontrolnym zestawie polskich nagrań.

- `app/original_dubbing.py::original_sounds()` wiąże StrRef z oryginalnym ResRefem z polskiego `dialog.tlk`, a w razie zastąpionego wpisu moda odzyskuje identyfikator z plików lokalizacyjnych.
- `app/game_voices.py` potrafi znaleźć i zdekodować zasób WAVC/ACM do mono PCM WAV 22,05 kHz. `/api/game-voices/{resref}/audio` udostępnia odsłuch bez zapisywania rozpakowanego oryginału na dysku.
- `app/game_voice_mapping.py` ustala właściciela głosu na podstawie CRE/DLG. Nie rozpoznaje wypowiedzianych słów ani dokładnego fragmentu tekstu.
- `app/voice_segments.py` dzieli tekst na narrację i wypowiedzi postaci, ale nie dopasowuje tych fragmentów do oryginalnego nagrania z gry.
- Generowanie dialogu obecnie syntetyzuje segmenty AI i łączy je w jedno audio. Chroniony dubbing wyklucza kwestię z tego przepływu, dopóki użytkownik nie zezwoli na zastąpienie.
- W repozytorium nie ma obecnie usługi ASR/transkrypcji ani dopasowania słów do czasu nagrania.

## Docelowy przepływ

1. **Wybór źródła:** aplikacja używa istniejącego przypisania StrRef → ResRef i pobiera oryginał przez dotychczasowy dekoder.
2. **Transkrypcja lokalna:** ASR tworzy roboczy zapis słów po polsku, wraz ze znacznikami czasu i oceną pewności. `dialog.tlk` i tłumaczenie projektu mogą pomóc w dopasowaniu, ale nie mogą zastępować transkrypcji — nagranie może zawierać inną wersję tekstu albo tylko część kwestii.
3. **Dopasowanie do tekstu:** aplikacja porównuje słowa transkrypcji z polską kwestią i segmentami Narrator/Postać. Dopasowanie ma uwzględniać odmianę, interpunkcję, różnice tłumaczenia i powtórzenia. Wyniki niepewne trafiają do ręcznej korekty.
4. **Podział na źródła:** karta pokazuje kolejno fragmenty „Dubbing z gry” oraz „Do wygenerowania przez AI”, z podświetleniem odpowiadających im słów i pozycją na przebiegu audio.
5. **Korekta:** użytkownik może poprawić transkrypcję, granice fragmentu albo przypisanie do narratora/postaci. Aplikacja zawsze pozwala odsłuchać oryginał i zapowiedź złożonego wyniku.
6. **Generowanie uzupełnień:** obecny wybrany silnik syntetyzuje tylko tekst oznaczony jako brakujący, korzystając z dotychczasowych ustawień głosu. Nie zmieniamy logiki syntezy segmentu ani modeli.
7. **Składanie:** komponent audio układa zachowane fragmenty gry i nowe fragmenty AI w kolejności wynikającej z tekstu, dodając kontrolowane pauzy i krótkie przejścia bez obcinania początku ani końca mowy.
8. **Odsłuch i zatwierdzenie:** kandydat jest oznaczony jako mieszany, pokazuje źródło każdego fragmentu i wymaga zwykłego odsłuchu oraz jawnego zatwierdzenia.

## Co trzeba dodać

### 1. Lokalna usługa transkrypcji

- Dodać osobny adapter ASR, np. `app/game_dubbing_transcription.py`, niezależny od VoxCPM2/Reverb i ich parametrów.
- **Kandydat domyślny do benchmarku:** Whisper `large-v3-turbo` uruchamiany przez `faster-whisper`/CTranslate2, z językiem `pl`, zadaniem `transcribe` i FP16 na obsługiwanym GPU. `beam_size=5` jest wartością startową do pomiaru, nie gwarantowanym optimum.
- **Kandydat awaryjny/porównawczy:** Whisper `large-v3` dla fragmentów wskazanych przez użytkownika lub wybranych według jawnej reguły po benchmarku. Nie uruchamiać go automatycznie dla każdego niskiego wyniku pewności: większy model nie musi rozwiązać błędów powodowanych przez muzykę, efekty ani nazwy własne.
- **Kandydat benchmarkowy:** NVIDIA `Parakeet TDT 0.6B v3`, który deklaruje obsługę polskiego. Nie wybierać go do produkcji bez porównania jakości i szybkości na lokalnym zestawie. Jego karta wskazuje licencję CC-BY-4.0, więc przed dystrybucją wag trzeba sprawdzić obowiązki licencyjne i atrybucję.
- **Wyrównywanie czasu:** najpierw zmierzyć timestampy słów zwracane przez faster-whisper i Parakeet. Osobno porównać je z WhisperX po korekcie transkrypcji, używając polskiego modelu `jonatasgrosman/wav2vec2-large-xlsr-53-polish`. WhisperX wskazuje go jako domyślny aligner dla `pl`; nie oznacza to jeszcze potwierdzonej jakości dla dubbingu tej gry ani konieczności dodania go do finalnej aplikacji.
- Uruchamiać ASR jako osobne zadanie lokalne. GPU FP16 jest ustawieniem startowym do pomiaru, nie wymaganiem; serializować ASR, aligner i TTS tak, by nie konkurowały o pamięć. CPU pozostawić jako fallback lub tryb jawnie wybrany, po pomiarze czasu.
- VAD traktować jako opcjonalny etap do benchmarku: sprawdzić, czy pomaga w scenach z ciszą, muzyką i efektami oraz czy zachowuje offsety i nie ucina cichych początków/końcówek.
- Istniejący dekoder może dostarczać PCM 22,05 kHz; przygotować osobną, kontrolowaną konwersję do częstotliwości wymaganej przez dany model (Whisper używa wejścia 16 kHz). Przechowywać offsety i mapowanie czasu do oryginalnego audio; nigdy nie wycinać fragmentów z przeskalowanego pliku bez przeliczenia czasu.
- ASR ma podawać słowa i czasy, jeśli dany silnik je obsługuje. Przed cięciem używać metody timestampów wybranej w benchmarku (native timestamps lub forced alignment względem poprawionego tekstu) i umożliwić kontrolę granic. Nie dodawać osobnego alignera, jeśli natywne timestampy spełnią kryteria jakości.
- Zwracać transkrypcję jako **propozycję**, nie jako prawdę ani zatwierdzony tekst. Zachować wersję modelu, język, czas wykonania i poziom pewności.
- Benchmarkować co najmniej `large-v3-turbo` i Parakeet na tym samym zbiorze. Zmierzyć WER, pominięcia, nazwy własne, jakość czasów, czas wykonania, szczytową pamięć i wpływ na generowanie TTS. Dopiero wyniki rozstrzygają wybór; WhisperX alignment oceniać osobno od ASR.

#### Tryb lokalny i offline

- Model, tokenizer, konfigurację i pliki alignera instalować lub wskazywać z lokalnego katalogu; przypinać wersje/revision i sumy kontrolne. Nie pobierać wag automatycznie podczas uruchomienia ASR.
- Włączać tryb offline bibliotek i podawać lokalne ścieżki (`local_files_only`/odpowiednik). Testować start i transkrypcję przy zablokowanym dostępie do sieci; brak modelu ma dać czytelny błąd instalacji, a nie próbę połączenia z Hubem.
- Nie wysyłać audio, tekstu ani telemetrii z tego przepływu do zewnętrznych usług. Jeżeli wagi nie będą dołączone do aplikacji, instalator ma umożliwić ich uprzednie dostarczenie z lokalnego pakietu/katalogu; sposób dystrybucji zależy od licencji modelu.
- Unikać niekompletnych katalogów modeli: wszystkie pliki wymagane do inferencji i tokenizacji muszą być obecne lokalnie, aby biblioteka nie próbowała pobierać brakującego zasobu.

### 2. Dopasowanie transkrypcji do audio i tekstu

- Dodać warstwę normalizacji do porównania tekstów: wielkość liter, interpunkcja, spacje i bezpieczne warianty odmiany. Oryginalnych tekstów nie nadpisywać.
- Wykrywać ciągłe dopasowania i dziury w tekście; przypisywać im czas z ASR/alignera. Rozpoznać, czy oryginał zawiera narrację, wypowiedź postaci, czy obie.
- Nie zakładać, że cudzysłów wyznacza dokładną granicę nagrania. Dubbing może zawierać tylko część kwestii, inną wersję tłumaczenia albo dodatkowe oddechy i reakcje.
- Pokazywać ocenę pewności dopasowania wraz z powodem. Niska pewność, rozbieżna kolejność lub dopasowanie powtórzonych słów blokują automatyczne utworzenie finalnego kandydata, ale pozwalają poprawić segmenty ręcznie.

### 3. Osobny model danych dla transkrypcji i montażu

Nie używać transkrypcji dubbingu jako transkrypcji próbki referencyjnej głosu. Są to osobne pojęcia. Dodać lokalne rekordy powiązane ze StrRefem i ResRefem:

- transkrypcja: tekst, język, źródło `ASR`/ręczne, wersja modelu, znacznik czasu, pewność i status kontroli;
- dopasowanie: zakres słów, czas początku/końca, rola/mówca i status `gra`/`AI`/`do sprawdzenia`;
- plan montażu: uporządkowana lista fragmentów ze źródłem, tekstem i timingiem;
- kandydat audio: ścieżka do złożonego wyniku, suma kontrolna oryginału, wersja ustawień, manifest segmentów, status odsłuchu i zatwierdzenia.

Każda zmiana tekstu, transkrypcji, granic, przypisania głosu lub profilu użytego dla fragmentu AI unieważnia wyłącznie kandydata, który od tych danych zależy. Nie kasuje ani nie modyfikuje pliku gry.

### 4. Karta kwestii i filtry

- Dodać sekcję **„Oryginalny dubbing · transkrypcja i podział”** przy chronionym dubbingu.
- Pokazać ASR jako tekst do sprawdzenia, nie jako tłumaczenie ani tekst moda.
- Dodać przebieg audio z zaznaczonymi fragmentami gry i AI, odsłuch osobno oraz podgląd całości.
- Zaproponować tryb „Zachowaj oryginał i uzupełnij braki” osobno od obecnego „Zezwól AI na zastąpienie”. Domyślnie oryginalny dubbing pozostaje chroniony i zachowany.
- Dodać filtry: `Transkrypcja do sprawdzenia`, `Dopasowanie niepewne`, `Gotowe do złożenia`, `Kandydat mieszany do odsłuchu`, `Zatwierdzone nagranie mieszane`.
- Pokazać liczniki osobno dla transkrypcji, segmentacji, renderu i zatwierdzenia; raport błędów ma wskazywać konkretny StrRef/ResRef i etap.

### 5. API i zadania w tle

Proponowane operacje:

- rozpocznij transkrypcję wskazanej kwestii albo partii wybranych kwestii;
- pobierz status/procent i log transkrypcji;
- popraw lub zatwierdź transkrypcję oraz granice segmentów;
- utwórz/odtwórz kandydata mieszanego;
- zatwierdź, odrzuć lub wygeneruj ponownie wyłącznie fragmenty AI.

ASR ma własny typ zadania, postęp i anulowanie. Długie rozpoznawanie nie może blokować HTTP, list dialogowych ani silnika TTS. Kolejka powinna ograniczać jednoczesne użycie RAM/CPU i nie uruchamiać dwóch modeli ASR równocześnie.

### 6. Bezpieczeństwo i wydajność

- Ograniczyć wejścia do znanych StrRef/ResRef z lokalnego indeksu gry; nie przyjmować ścieżek plików od klienta.
- Trzymać rozpakowane PCM w pamięci, ograniczyć rozmiar i czas audio, używać timeoutu oraz kontrolować rozmiar wyniku dekodera.
- Cache transkrypcji według fingerprintu archiwum/klipu + wersji modelu + konfiguracji; nie przetwarzać ponownie niezmienionych nagrań.
- Nie współdzielić cache pomiędzy różnymi instalacjami gry. Nie zapisywać tekstu ani wyciągniętego audio do śledzonych plików projektu.
- Generować i składać kandydatów w katalogu roboczym kontrolowanym przez aplikację, używać atomowego zapisu oraz sprzątać pliki po anulowaniu/błędzie.
- Oryginalny dubbing zawsze pozostaje dostępny z archiwum i nie jest nadpisywany przez rezultat AI.

## Etapy wdrożenia

### Etap 0 — benchmark i reprezentatywna próbka

1. Zebrać lokalnie zestaw krótkich, długich, czystych, cichych, narracyjnych i mieszanych klipów.
2. Ręcznie przygotować prawidłową transkrypcję kontrolną dla zestawu; ocenić polskie nazwy, fleksję, syknięcia, śmiech i ciszę.
3. Porównać `large-v3-turbo` i Parakeet na identycznych próbkach; uruchomić `large-v3` tylko na trudnych fragmentach jako ręczny retry/fallback. Mierzyć WER, pominięcia, nazwy własne, jakość timestampów, czas, pamięć i wpływ na TTS.
4. Porównać timestampy słów obu ASR z polskim forced alignerem WhisperX na ręcznie sprawdzonych transkrypcjach. Wyrównanie nie jest testem prawdziwości tekstu: model potrafi dopasowywać błędny tekst i może nie przypisać czasu części słów. Użyć alignera w produkcji tylko wtedy, gdy benchmark pokaże mierzalną poprawę.
5. Zmierzyć VAD włączony/wyłączony na zestawie z ciszą, SFX, muzyką i cichą mową; odrzucić ustawienia, które gubią granice lub przesuwają czasy.
6. Wykonać test offline z zablokowaną siecią, po przygotowaniu lokalnych wag; potwierdzić, że nie ma pobierania zależności/modeli ani wywołań zewnętrznych.
7. Wybrać wersję modelu i ustalić progi, które tylko proponują automatyczne dopasowanie; nie akceptują audio.

### Etap 1 — transkrypcja i korekta

Dodać lokalne zadanie ASR oraz ekran z tekstem, timestampami, odtwarzaniem i korektą. Na tym etapie niczego nie składać ani nie zmieniać w paczce. Cel: szybko zmierzyć, czy transkrypcje są użyteczne.

### Etap 2 — dopasowanie do kwestii

Dodać segmentację oryginalnego nagrania na tekst obecny i brakujący, role narratora/postaci, pewność i edytor przebiegu audio. Niskie zaufanie wymaga ręcznej decyzji.

### Etap 3 — kandydat mieszany

Generować tylko brakujące fragmenty AI, składać je z niezmienionymi fragmentami gry, zachowywać manifest i udostępniać odsłuch. Nie podmieniać automatycznie aktywnego audio i nie zatwierdzać wyniku.

### Etap 4 — praca seryjna i paczka moda

Dodać transkrypcje partiami, filtry kolejki pracy, postęp, wznowienie po błędzie, raport gotowości oraz jawny wybór, które zatwierdzone wyniki mieszane trafią do paczki.

## Kryteria akceptacji

- ASR działa lokalnie i nie zmienia konfiguracji ani zachowania VoxCPM2/Reverb.
- Transkrypcja i wyrównywanie działają bez połączenia sieciowego po wskazaniu lokalnych wag; niekompletna instalacja zgłasza błąd bez próby pobierania modelu.
- Transkrypcja źródłowa jest oddzielona od polskiego TLK, tekstu roboczego i transkrypcji referencji TTS.
- Karta wskazuje, które słowa pochodzą z oryginału, które wygeneruje AI, oraz dlaczego dopasowanie jest niepewne.
- Przy wysokiej pewności aplikacja tworzy podgląd hybrydowy; przy niskiej pewności wymaga korekty.
- Montaż nie powtarza słów oryginału, nie gubi końcówek i zachowuje kolejność mówców.
- Każdy wynik jest nowym kandydatem; oryginalny dubbing i wcześniejsze audio pozostają dostępne.
- Wynik mieszany nie trafia do paczki bez jawnego zatwierdzenia.
- Przetwarzanie partii ma postęp, anulowanie, wznowienie/obsługę błędu i cache niezmienionych klipów.

## Zakres testów

- Jednostkowe: dekodowanie i normalizacja klipów, dopasowanie z różną interpunkcją/odmianą, powtórzone frazy, brak mowy, transcript z błędami i confidence thresholds.
- Integracyjne: STRREF → ResRef → PCM → ASR → dopasowanie → fragment AI → kompozycja WAV; weryfikacja formatu, długości, ciszy, kolejności i sum kontrolnych źródła.
- Kontrakt API: zadania ASR, status, anulowanie, błędy dekodera, nieznane ID, limity audio i zgodność między wersjami cache.
- UI: edycja transkrypcji i granic, widok niskiej pewności, filtry, wyświetlenie źródeł segmentów, odsłuch każdego fragmentu i całej kompozycji.
- Regresja: standardowe generowanie AI nadal wysyła te same segmenty i parametry; chronione kwestie nadal nie są zastępowane w trybie standardowym; zmiana trybu hybrydowego jest osobna i jawna.
- Odsłuch jakościowy na polskich imionach, kwestiach mieszanych, krótkich reakcjach, scenach z muzyką/SFX oraz nagraniach zawierających tylko część tłumaczenia.

## Główne ryzyka

- ASR może pomylić fantastyczne nazwy, syknięcia, efekty i mowę nakładającą się na muzykę. Confidence i tekst TLK nie zastąpią odsłuchu.
- Oryginalna kwestia może różnić się od aktualnego tłumaczenia albo obejmować tylko kilka słów. Automatyczne dopasowanie całych zdań byłoby niebezpieczne.
- Przejścia oryginał/AI mogą brzmieć nienaturalnie przez inne tempo, głośność, akustykę i barwę. Podgląd, korekta pauzy/gainu i odsłuch są częścią MVP.
- ASR może obciążać komputer lub konkurować z TTS o pamięć. Zadania muszą być ograniczone i nie mogą automatycznie inicjować generowania audio.
- Forced alignment może nadać wiarygodnie wyglądające czasy błędnej transkrypcji; dlatego działa dopiero po korekcie tekstu, a wynik cięcia wymaga walidacji odsłuchem.
- Zależności i wagi WhisperX/alignera oraz Parakeet mogą mieć inne wymagania licencyjne i instalacyjne niż sam kod aplikacji; przypiąć wersje, zweryfikować licencje i zmierzyć koszt pakietu przed dystrybucją.
- Zachowanie i dystrybucja głosów oraz dźwięków z gry wymaga lokalnej kontroli praw/licencji; plan dotyczy przetwarzania instalacji użytkownika, nie dystrybucji źródłowych plików.

## Proponowana decyzja produktowa

Domyślnie zachować chroniony dubbing z gry. Dla każdej kwestii dać osobną opcję **„Uzupełnij brakujący tekst przez AI, zachowując oryginał”**. Automatyczne rozpoznanie i dopasowanie ma oszczędzać ręcznej pracy, ale użytkownik widzi transkrypcję, podział źródeł i podgląd przed zatwierdzeniem.
