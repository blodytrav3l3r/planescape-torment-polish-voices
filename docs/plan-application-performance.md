# Plan optymalizacji responsywności aplikacji

## Szybsze liczniki podsumowania przy zatwierdzonym audio

Podsumowanie używa teraz lżejszego indeksowania statusu dla już zatwierdzonych nagrań wybranego silnika. Nadal sprawdza obecność pliku i stan zatwierdzenia; pomija ponowne przygotowanie segmentów TTS oraz kontrolę aktualności tylko tam, gdzie wynik podsumowania i tak liczy zatwierdzone audio jako gotowe. Niezatwierdzone nagrania nadal przechodzą pełną kontrolę aktualności, a pozostałe widoki nadal używają pełnego indeksu statusu.

Na bieżącym manifeście 14 404 kwestii żądanie `/api/summary?include_model_counts=false` przez TestClient spadło z 9,46 s do 4,54 s. Odpowiedź nadal zawiera 14 404 kwestii, 14 361 wygenerowanych i zatwierdzonych oraz zgodne sumy dla 480 postaci. To pomiar samego podsumowania, nie całego startu interfejsu.

## Diagnostyka startowej obsady (2026-12-27)

Na bieżących danych pierwszy odczyt `/api/characters/roster` przez TestClient trwał 8,25 s, a drugi w tym samym procesie 5,48 s. Profilowanie pokazało, że 9,39 s z 11,19 s profilowanego przebiegu przypadało na indeks statusów audio; przygotowanie kontekstu i szukanie rekordów modelu zajmowały największą część tej pracy. To liczenie obejmuje statusy 14 361 kwestii, które zasilają dokładne liczniki obsady.

Skan rekordów modelu nie raportował postępu dla brakujących rekordów, przez co pasek mógł nie zmieniać się podczas długiego etapu przygotowania. Callback postępu raportuje teraz także pominięte rekordy i kończy skan pełnym licznikiem. Test regresyjny sprawdza aktualizacje pośrednie i stan końcowy. Ten pomiar opisuje lokalny TestClient, nie czas odświeżenia w przeglądarce.

Profilowanie bezpośredniego odczytu obsady wskazało, że 14 361 rekordów JSON modelowego audio było ponownie parsowanych przy każdym odświeżeniu. Cache przechowuje sparsowane rekordy według modelu, korzenia magazynu i rewizji aplikacyjnej; każdorazowo skrót SHA-256 bieżącej zawartości rozstrzyga, czy można ponownie użyć sparsowanego JSON-a, a lista plików audio jest odczytywana na nowo. Zapis rekordu unieważnia cache, a zmiana pliku poza aplikacją jest wykrywana również wtedy, gdy rozmiar i czas modyfikacji pozostały takie same. W świeżym procesie odczyt 480 postaci trwał 6,53 s, a powtórzenie w tym samym procesie 3,62 s (wcześniejszy pomiar bazowy: 3,78 s). Pierwszy odczyt pozostaje kosztem budowy indeksu. Test sprawdza ponowne użycie JSON-a bez ponownego parsowania, unieważnienie po zapisie oraz wykrycie zewnętrznej edycji o tej samej długości i przywróconym czasie modyfikacji.

## Najnowszy pomiar i wdrożone usprawnienia (2026-12-16)

Pomiary wykonano na lokalnym manifeście 14 404 kwestii i bieżących plikach audio, przez import modułu serwera oraz osobny start Uvicorna i Chrome. Dla odczytów wyczyszczono cache procesowe; nie czyszczono systemowego cache dysku. Nie uruchamiano modelu TTS ani nie zmieniano istniejących nagrań.

| Operacja | Przed optymalizacją | Po optymalizacji |
| --- | ---: | ---: |
| Zimne `/api/summary` bez katalogu wersji (bezpośrednie `_summary_data`) | 64,5 s | 0,19 s |
| Ciepłe `/api/summary` bez katalogu wersji | — | 0,13 s |
| Zimny indeks statusów audio dla VoxCPM2 (14 404 kwestie; 3 świeże procesy) | 26,8 s | 8,4 s mediana |
| Zimny indeks VoxCPM2 po optymalizacji odczytu JSON znaczników (14 404 kwestie; 3 sparowane przebiegi) | 8,272 s | 7,835 s mediana; wyniki identyczne |
| Czyszczenie polskiego i angielskiego tekstu TTS (28 808 wpisów; 5 sparowanych przebiegów) | 1,314 s | 1,189 s mediana; wyniki identyczne |
| Szybka ścieżka dla już oczyszczonych segmentów TTS (26 124 segmenty; 3 przebiegi) | 0,643 s | 0,466 s mediana; wynik identyczny (−27,5%) |
| Przygotowanie segmentów generowania dla 14 404 kwestii (pełny manifest; 3 przebiegi → jeden) | 4,797 s | 1,373 s; zaoszczędzono 3,424 s, wynik identyczny; plan zajmuje 18 MB |
| Analiza wskazówek aktorskich dla 14 404 kwestii (5 sparowanych przebiegów) | 0,507 s | 0,478 s mediana; wyniki identyczne |
| Wnioskowanie wskazówek dla 14 404 kwestii po pominięciu segmentacji bez kandydata (5 przebiegów) | 0,694 s | 0,527 s mediana; wyniki identyczne (−24%) |
| Zimny indeks VoxCPM2 po optymalizacji tekstu, wskazówek i cache markerów (14 404 kwestie; 3 sparowane przebiegi) | 8,362 s | 7,643 s mediana; statusy identyczne |
| Skan katalogu nagrań według modelu | 34,9 s | 4,4 s |
| Równoległe zimne ładowanie podsumowania i obsady | — | 10,4 s |
| Import `app.server` w świeżym procesie Pythona | 1,91 s | 1,04 s po odroczeniu SciPy (mediana z 5 procesów) |
| Start procesu Uvicorn → pierwsza odpowiedź `/api/summary` 200 | — | 2,36 s |
| Zimne `_characters_data` wraz z indeksem statusów | — | 10,7 s |
| Ciepłe `_characters_data` dla 480 postaci (cProfile) | 0,925 s | 0,427 s; 1,76 mln → 0,701 mln wywołań |
| Ciepły indeks statusów dla 14 254 kwestii (cProfile) | 0,126 s | 0,081 s; `Path.resolve` 237 → 83 |
| Zimne `_characters_roster_data` (lekka obsada, Drama 3 + pliki legacy VoxCPM2) | 7,5 s | 2,3 s |
| Ciepłe `_characters_roster_data` (lekka obsada) | — | 1,8 s |
| `_summary_data` bez katalogu wersji audio (3 świeże procesy) | — | 0,12 s mediana |
| Zimne podsumowanie z katalogiem wersji audio (3 świeże procesy) | — | 3,88 s mediana |
| Odpowiedź lekkiej obsady (480 postaci) | — | 264 KB |
| Odpowiedź pełnej obsady (480 postaci) | — | 954 KB |
| Zimne budowanie manifestu (14 404 kwestii) | — | 7,08 s |
| Ciepła walidacja cache manifestu | 7,08 s | 1,98 s |
| Fingerprint wejść manifestu A/B, 14 404 referencje audio, ciepły cache systemu plików | 1,976 s | 0,742 s mediana |
| Fingerprint manifestu po optymalizacji parsera TRA (480 plików; 5 przebiegów) | 0,619 s | 0,417 s mediana; identyczny hash (−33%) |
| Sama kontrola obecności 14 404 referencji audio | 1,688 s | 0,345 s mediana; wyniki identyczne |
| Skan katalogu modelowych wersji audio (syntetyczne 1 200 nagrań, 2 400 rekordów JSON) | 1,763 s | 0,443 s mediana; liczniki identyczne |
| Ciepły skan całego katalogu audio według modelu (14 404 kwestie; 5 przebiegów) | 1,391 s mediana | 0,825 s mediana; liczniki identyczne (−40,7%) |
| Dogrzanie cache 14 361 znaczników audio | 1,349 s mediana | 1,118 s mediana (−17,1%) |
| Indeks statusów VoxCPM2 po wydzieleniu usługi i odczycie znaczników bez kopii (14 404 kwestie; A/B, 3 przebiegi) | 4,561 s | 4,339 s mediana; 14 404 statusy identyczne (−4,9%) |
| Pierwszy skan biblioteki audio (14 404 kwestie) | — | 17,40 s |
| Zimne otwarcie biblioteki audio po indeksowaniu plików (14 404 kwestie) | 17,40 s | 5,13 s |
| Ciepłe filtrowanie biblioteki audio | 2,71 s | 0,19 s |
| Ciepłe zaznaczanie wyników biblioteki audio | wcześniej pełny skan dysku | 0,04 s |
| Ręczne odświeżenie cache biblioteki audio | — | 2,69 s |
| Zimne zbudowanie indeksu biblioteki po usunięciu powtórnych kontroli plików (14 361 nagrań) | 5,02 s | 3,62 s |
| Wymuszone odświeżenie indeksu w tym samym procesie (ciepły cache znaczników) | 2,90 s | 1,36 s |
| Katalog referencji narratora (14 404 kwestie) | 6,59 s | 0,48 s przed tą zmianą; 0,361 s pierwsze otwarcie / 0,146 s mediana kolejnych stron |
| Strona kwestii bez filtrów, 35 pozycji | 0,361 s przed tą zmianą | 0,148 s po zmianie; 24 → 4 odczyty rekordów audio |
| Ciepła trasa strony dialogów, 35 pozycji | 0,076 s | 0,039 s mediana po współdzieleniu stanu i walidacji katalogu modeli |
| Ciepłe HTTP `/api/dialogues` po optymalizacji zestawów identyfikatorów | — | 0,036 s w profilowanym żądaniu; kopia snapshotu pozostaje izolowana |
| Ciepłe żądanie HTTP `/api/dialogues`, 35 pozycji | — | 0,042 s mediana (5 żądań) |
| Ciepłe bezpośrednie `dialogues()` (6 pomiarów, pierwszy pominięty) | wszystkie: 48,5 → 31,2 ms; szukaj: 56,8 → 45,7 ms; brak tekstu: 26,9 → 11,3 ms; ochrona: 51,9 → 34,2 ms; postać: 52,0 → 37,0 ms |
| Pięć ciepłych wyszukiwań `Ty!` w profilowanym procesie | 0,355 s | 0,322 s; 562 846 → 452 323 wywołania |
| Dopasowanie wyszukiwania `Ty!` (ten sam proces, 30 pomiarów) | skan tekstów: 7,386 ms | indeks trigramów: 0,214 ms; 34,5× szybciej |
| Ciepła trasa wyszukiwania `Ty!` (A/B, mediana 10 żądań) | skan: 0,0409 s | indeks: 0,0375 s |
| Pierwsze i ciepłe HTTP `/api/dialogues?q=Ty!` (TestClient, 35 pozycji) | — | 0,069 s pierwsze; 0,038 s ciepłe |
| Pięć ciepłych wyszukiwań `Ty!` w profilowanym procesie po indeksie | 0,322 s | 0,274 s; 452 323 → 364 691 wywołań |
| Wyszukiwanie w katalogu referencji narratora „nature” (14 404 kwestii; indeks gotowy; 5 pomiarów) | pełne przejście: 0,168 s | indeks: 0,044 s mediana; wyniki identyczne (3,8× szybciej) |
| Chrome: wejście na stronę → DOMContentLoaded / gotowy interfejs | 1,865 s w pojedynczym pomiarze przed zmianą | mediana 0,177 s / 0,474 s z 3 świeżych procesów; zakres gotowości UI 0,471–1,329 s |
| Chrome: gotowość pełnej obsady po starcie interfejsu | blokowała gotowość UI | mediana 1,312 s; 80 widocznych kart z 480 postaci; 0 błędów JS w każdym przebiegu |
| Filtrowanie struktury głosów (14 404 kwestii) | 0,859 s bez cache | 0,091 s mediana przy ciepłym cache; zimny pierwszy filtr 0,918 s |

TestClient FastAPI (osobny proces i cache aplikacji dla każdego endpointu; cache dysku systemu Windows pozostał aktywny):

| Endpoint | Zimny / ciepły czas | Rozmiar JSON po dekompresji | Rozmiar odpowiedzi gzip |
| --- | ---: | ---: | ---: |
| `/api/summary?include_model_counts=false` | 0,206 / 0,138 s | 648 B | bez kompresji, poniżej progu |
| `/api/characters/roster` | 0,853 / 0,488 s | 251 917 B | 10 291 B (−95,9%) |
| `/api/dialogues?page=1&page_size=35` | 0,064 / 0,040 s po optymalizacji | 79 524 B | 9 427 B (−88,1%) |
| `/api/package/readiness` | 0,275 / 0,246 s | 621 B | bez kompresji, poniżej progu |

Osobny pomiar bezpośrednich funkcji tras, po wyczyszczeniu cache’y aplikacji przed pierwszym zapytaniem (6 wywołań, bez profilera): katalog narratora 0,361 s pierwszy raz i 0,146 s mediana kolejnych stron (zakres 0,143–0,180 s); strona 35 kwestii 0,082 s pierwszy raz i 0,076 s mediana (0,076–0,077 s). To pomiar wewnątrz procesu, nie pełne HTTP ani przeglądarka.

Po współdzieleniu snapshotu i danych audio ponowny pomiar strony 35 kwestii przez FastAPI TestClient (8 ciepłych żądań w jednym procesie) wyniósł 0,043 s mediany (0,040–0,046 s). Różnice względem pomiaru bezpośredniej funkcji wynikają z warstwy TestClient i serializacji; żaden z tych pomiarów nie obejmuje przeglądarki.

Zachowanie liczników zweryfikowano na lokalnych danych: katalog nadal raportuje 14 321 zapisów legacy VoxCPM2, a podsumowanie zwraca 39 zapisów audio dla aktualnie wybranego silnika w użytym stanie. Liczniki dotyczą różnych zakresów i nie należy ich dodawać.

Implementacja:

- Katalog modeli rozpoznaje poprawne kanoniczne rekordy podczas skanowania zamiast odpytywać każdy możliwy rekord osobno.
- Pliki znaczników audio są przekazywane parserowi JSON jako bajty, bez pośredniego dekodowania tekstu UTF-8. Na lokalnym, zimnym indeksie statusów VoxCPM2 mediana z 3 sparowanych przebiegów spadła z 8,272 s do 7,835 s, a wszystkie 14 404 statusy pozostały identyczne.
- Katalog referencji audio grupuje źródła według katalogów i odczytuje zawartość katalogu raz na grupę; zachowuje kontrolę ścieżki względem katalogu gry i odrzuca zewnętrzne dowiązania symboliczne.
- Listy postaci współdzielą kanonizowane katalogi moda, własnych próbek i biblioteki próbek głosu. Zwykły plik referencyjny jest sprawdzany bez dodatkowego `Path.resolve`; symlink nadal jest kanonizowany i odrzucany, jeśli wychodzi poza katalog. Nieprawidłowa ścieżka próbki jest odrzucana, a błąd katalogu moda nie blokuje listy.
- Katalog legacy audio budowany jest z listingu katalogów; pomija pliki oznaczone jako modelowe i nie liczy dwukrotnie kwestii z poprawnym rekordem modelu.
- Skan legacy audio sprawdza metadane znaczników bez tworzenia kopii słownika dla każdej z 14 404 kwestii. Publiczny odczyt znacznika nadal zwraca izolowaną kopię.
- Kanoniczne ścieżki audio korzystają z ograniczonego cache’u LRU o kluczu zawierającym katalog projektu, grupę, postać i identyfikator kwestii. Zmiana katalogu lub danych kwestii tworzy osobny wpis, a cache nie wymaga ręcznego unieważniania przy zmianie projektu. Skan katalogu modelowego audio spadł łącznie z 1,391 s do mediany 0,825 s; liczniki pozostały identyczne.
- Dogrzewanie cache znaczników używa do ośmiu wątków, ale pakuje po 128 plików w jedno zadanie. Dla inwentarza poniżej 256 znaczników odczyt pozostaje sekwencyjny. Dzięki temu 14 361 odczytów zajęło medianowo 1,118 s zamiast 1,349 s; wszystkie znaczniki pozostały dostępne w cache.
- Przy budowaniu statusów z dużego, już zweryfikowanego inwentarza audio aplikacja ufa temu inwentarzowi przy wyznaczaniu `saved` i nie wykonuje drugiego `is_file()` dla każdej kwestii. Wpis inwentarza musi odpowiadać wybranej ścieżce; domyślna ścieżka zwracana przy braku pliku nie jest traktowana jak audio. To migawka katalogu: zmiany plików wykonane w aplikacji unieważniają indeks, a zmiany zewnętrzne pojawią się po odświeżeniu statusu. Dla małych stron nadal korzysta z bezpośredniej kontroli pliku. Odczyt znaczników podczas budowania statusów używa współdzielonego obiektu tylko do odczytu, bez tworzenia kopii. A/B na 14 404 kwestiach: mediana spadła z 4,568 s do 4,213 s (−7,8%); wszystkie statusy były identyczne.
- Przy przygotowaniu indeksu efektywny tekst kwestii jest teraz wyliczany raz i przechowywany razem z segmentami mowy do późniejszej oceny aktualności. Usuwa to drugie wywołanie tej samej funkcji dla każdej kwestii; A/B nie wykazało stabilnej zmiany czasu całego indeksu, którego koszt dominuje skan audio i sprawdzanie podpisów.
- Zmiana nagrania, zatwierdzenie lub usunięcie wersji unieważnia status tylko danej kwestii. Pozostałe wpisy statusów zostają w cache, a inwentarz plików odświeża tylko katalogi dotkniętych kwestii. Pełne unieważnienie nadal jest używane przy zmianie globalnej. Każda zmiana zwiększa rewizję, więc skan rozpoczęty przed zmianą nie może zapisać nieaktualnego cache. Klucz statusu obejmuje też bieżące zatwierdzenia. Testy obejmują zmianę zatwierdzenia, aktualizację inwentarza i ochronę przed starym wynikiem równoległego skanu. Nie deklarujemy jeszcze pomiaru czasu po tej zmianie.
- Przygotowanie zadania generowania tworzy teraz segmenty TTS raz na kwestię i współdzieli je z liczeniem tokenów i syntezą. Na pełnym manifeście trzy przebiegi segmentacji zajęły 4,797 s, jeden 1,373 s; wyniki były identyczne. Przechowywanie planu dla 14 404 kwestii wymagało 18 MB pamięci w tej próbce pomiarowej.
- Strona dialogów odczytuje rekord wybranego silnika raz na kwestię i współdzieli go przy wyliczaniu statusu, zatwierdzenia oraz URL odtwarzacza. Na bieżącej stronie 4 kwestii liczba odczytów spadła z 24 do 4; profilowane zimne wywołanie spadło z 0,361 s do 0,148 s.
- Filtry ochrony dubbingu i karty strony współdzielą jeden indeks zastąpionych `StrRef` oraz jeden indeks wykluczeń. Nie przebudowują tych samych zbiorów dla każdej kwestii; test kontroluje liczbę iteracji nad stanem.
- Widok dialogów pomija kopiowanie 14 361 identyfikatorów zatwierdzeń starszego systemu, których nie używa. Domyślne ustawienia głosu korzystają z już pobranego stanu, zamiast wykonywać dodatkowe pełne migawki. Ciepły profil pięciu żądań wyszukiwania `Ty!` zmalał z 0,700 s do 0,367 s, a liczba wywołań profilu z 1,01 mln do 563 tys.; obejmuje to kilka optymalizacji, nie jedną izolowaną zmianę.
- Karta dialogu ponownie wykorzystuje wynik statusu audio zamiast drugi raz liczyć aktualność i obecność nagrania. Profil pięciu ciepłych żądań `Ty!` spadł z 0,388 s do 0,367 s; składanie 175 kart spadło z 0,132 s do 0,116 s, a liczba wywołań z 581 654 do 562 846. Odpowiedź API nadal zachowuje statusy, flagi do odsłuchu oraz informację o zatwierdzonym, nieaktualnym audio.
- Segmentacja mowy jest cache’owana po dokładnym tekście i mówcy. Cache przechowuje niemutowalne krotki, a każde wywołanie tworzy własne słowniki segmentów, więc edycja tekstu nie użyje starego podziału, a modyfikacja wyniku nie naruszy cache’u. Odczyt znacznika audio w karcie dialogu korzysta bezpośrednio z cache’u metadanych; publiczne odczyty nadal zwracają niezależną kopię. W tym samym profilowanym scenariuszu pięć wyszukiwań `Ty!` spadło z 0,355 s do 0,322 s, a liczba wywołań z 562 846 do 452 323.
- Wyszukiwanie tekstowe dla fraz od 3 znaków używa indeksu trigramów z dokładną końcową kontrolą dopasowania. Pierwsze żądanie korzysta ze starego skanu; budowanie indeksu jest uruchamiane po wysłaniu odpowiedzi i ma 0,5 s opóźnienia, żeby nie konkurować z obsługą tego żądania o GIL. Frazy krótsze niż 3 znaki nadal używają dotychczasowego skanu. Nadpisania polskiego tekstu są uwzględniane jako pole zastępujące tekst bazowy, a wyniki zachowują kolejność manifestu. Dla `Ty!` dopasowanie spadło z 7,386 ms do 0,214 ms; ciepła trasa A/B spadła z 40,9 ms do 37,5 ms. Pierwsze HTTP żądanie odpowiedziało w 69 ms, ciepłe w 38 ms. Indeks zawiera 16,4 MB postingów na bieżącym manifeście, plus narzut Pythona; samo budowanie trwa około 1,69 s.
- Klasyfikacja struktury mowy używa ograniczonego cache’u opartego na dokładnym tekście i mówcy. Zachowuje oczyszczanie segmentów TTS, więc zmiana tekstu automatycznie trafia pod nowy klucz; powtarzany filtr struktury mowy na pełnym manifeście spadł z 0,859 s do mediany 0,091 s (−89,5%).
- Trasa dialogów przekazuje już pobrany stan do normalizacji starych rekordów dubbingu zamiast wykonywać drugi `deepcopy`. Jednocześnie współdzieli odczyt znacznika audio dla każdej karty i rozwiązuje wspólny katalog modeli raz na stronę. Mediana ciepłego odczytu 35 kwestii spadła z 0,076 s do 0,039 s; test sprawdza pojedynczy odczyt znacznika i współdzielenie katalogu.
- Import SciPy do konwersji audio i obróbki referencji Drama 3 jest odroczony do pierwszego użycia tych funkcji. Zimny import serwera w świeżym procesie spadł z mediany 1,91 s do 1,04 s. Generowanie i podgląd z dostrajaniem nadal ładują SciPy przy pierwszym przetwarzaniu próbki.
- Katalog referencji pamięta indeks ścieżek źródłowych oraz klasyfikację jakości po identyfikatorze mówcy i tekście EN. Nadal skanuje odpowiednie katalogi i przed zwróceniem każdej strony ponownie waliduje ścieżkę audio, plik i dowiązania. Na 14 404 kwestiach kolejne strony narratora spadły z 0,48 s do mediany 0,146 s; pierwsze otwarcie zbudowało cache w 0,361 s.
- Wyszukiwanie w pełnym katalogu narratora zawęża wyniki indeksem trigramów dialogów, osobno zachowując dopasowania ResRef, a inwentarz plików tworzy tylko dla trafień. Pobiera też wyłącznie migawkę nadpisań polskiego tekstu zamiast kopiować cały stan. Przy gotowym indeksie mediana wyszukiwania `nature` spadła z 0,168 s do 0,044 s (3,8×); wynik i liczba 101 trafień były identyczne.
- Parser TRA przeskakuje do kolejnego separatora `~` zamiast obrabiać każdy znak osobno; reguły `~~`, tekst wielowierszowy, brak ResRef i błędy niedomkniętego tekstu pozostają zachowane. Odczyt 480 plików z 14 404 wpisami spadł z 0,423 s do 0,095 s, a fingerprint wejść launchera z 0,619 s do 0,417 s; wyjścia parsowania i hash fingerprintu były identyczne.
- Przy skanowaniu katalogu modeli kanonizowany katalog bazowy jest rozwiązywany raz i przekazywany do walidacji każdego rekordu oraz jego odczytu. Małe i duże wyszukiwanie nadal sprawdza kanoniczną ścieżkę pod katalogiem wag; brak katalogu modeli kończy się przed rozwiązywaniem ścieżki bazowej. Ciepły indeks statusów dla 14 254 kwestii spadł z 0,126 s do 0,081 s, a wywołania `Path.resolve` zmalały z 237 do 83.
- Operacje na archiwum audio silników są wydzielone do `app/model_audio_storage.py`: moduł przyjmuje jawny katalog i listę silników, a serwer zachowuje fasady dla API, cache’u oraz podmian w testach. Odczyt i archiwizacja odrzucają dowiązania rekordu przed rozwiązaniem ścieżki; format rekordu, nazwy plików i rewizje są walidowane. To poprawia lokalność zmian i bezpieczeństwo ścieżek, bez deklarowania zysku czasowego.
- Filtrowanie, wyszukiwanie i paginacja `/api/dialogues` są w `app/dialogue_query.py`; endpoint nadal dostarcza bieżące zależności serwera, stan, cache oraz składa odpowiedź. Moduł nie czyta globalnego stanu i jest testowany dla kolejności manifestu, kombinacji filtrów, polskich nadpisań, wyników indeksu trigramów oraz pustych stron. To poprawia separację logiki bez deklarowania zysku czasowego.
- Podpowiedź próbki jest cache’owana przez ograniczony LRU po mówcy, kolejności segmentów i dokładnym efektywnym tekście polskim; zmiana zapisanego tekstu daje nowy klucz. Kwalifikacja do paczki jest wyliczana raz, a jej identyfikatory są współdzielone przez liczniki i sumy postaci.
- Bezpośrednie pliki referencyjne WAV w bibliotece pomijają końcowe rozwiązywanie ścieżki; symlinki nadal przechodzą kanonizację i kontrolę zawarcia. Profilowany ciepły przebieg `_characters_data` dla 480 postaci wyniósł 0,427 s (701 tys. wywołań).
- Automatyczne wskazówki aktorskie ponownie używają ograniczonego cache’u regexu nazwy postaci (256 wpisów), zachowując reguły dopasowania. Indeks projektu wykorzystuje już zweryfikowane inventory plików audio i pomija drugie sprawdzenie tego samego pliku przy ocenie aktualności. Profilowane zimne budowanie statusów VoxCPM2 spadło z 18,36 s do 13,74 s; trzy świeże procesy bez profilera dały medianę 8,39 s. Ciepły przebieg zwrócił identyczne statusy w 1,41 s.
- Analiza wskazówek aktorskich najpierw sprawdza tanią, łączną regułę kandydata i nazwę postaci w pełnym tekście EN. Segmentuje tekst dopiero wtedy, gdy oba warunki mogą doprowadzić do wskazówki. Pomiar samej analizy na manifeście 14 404 kwestii skrócił medianę z 0,694 s do 0,527 s; wszystkie wyniki pozostały identyczne.
- Pełny indeks statusów odczytuje tylko istniejące rekordy modelu. Dla małych stron do 64 kwestii sprawdza konkretne ścieżki bez skanowania całego archiwum.
- Przy dużym indeksie metadane plików audio i znaczników są pobierane zbiorczo z listingów katalogów folderów postaci; obsługa znaczników nadal korzysta z istniejącego cache’u fingerprintów.
- Równoległe budowanie dużego indeksu jest serializowane w procesie, aby startupowe żądania summary i characters nie powielały zimnego skanu. Małe strony omijają tę blokadę.
- Odpowiedzi `/api/media/` wyłączono z kompresji gzip: skompresowany strumień psuł semantykę HTTP Range i wymuszał transfer całego WAV zamiast żądanego fragmentu.
- Zwykłe odświeżenia UI pomijają katalog wersji audio, który jest pobierany przy wejściu do kreatora moda. Na bieżących danych 14 404 kwestii koszt podsumowania spadł z mediany 3,88 s do 0,12 s (−96,8%). Po zakończeniu generowania, jeśli kreator jest otwarty, liczniki odświeżają się ponownie; starsze odpowiedzi endpointu są ignorowane, aby nie nadpisać świeżych danych.
- Pomiary wykonano poza aplikacją; nie dodano logowania tekstów dialogów, ścieżek prywatnych ani audio.

## Stan wdrożenia optymalizacji UI

Weryfikacja 2026-12-16: pełne `pytest -q -rs` zakończyło się wynikiem 541 zaliczonych i 8 pominiętych po zmianie celowanego unieważniania cache. Testy Playwright uruchomiono w lokalnym Chrome; pominięcia dotyczą testów dowiązań symbolicznych, których Windows Sandbox nie pozwala tworzyć.
Test `node --test tests/*.cjs` zaliczył 9 testów; workflow CI uruchamia teraz te testy JavaScript obok kontroli składni. Testy UI potwierdzają, że widok dialogów działa, gdy roster jest jeszcze wczytywany, oraz że gotowość paczki nie jest pobierana podczas startu widoku dialogów. Po otwarciu zakładki „Budowanie moda” endpoint zwraca HTTP 200. Weryfikacja w lokalnym Chrome nie wykazała błędów JavaScript.

Wdrożone w bieżącym zakresie:

- Odświeżenie dialogów nie czeka na zakończenie odtwarzania; zachowuje odtwarzacze o tym samym źródle i zatrzymuje odtwarzanie elementów opuszczających widok.
- Zapis tekstu, wykluczenie i zmiana ochrony dubbingu nie pobierają ponownie całej obsady. Liczniki projektu odświeżają się wspólnie po krótkim debounce.
- Zaznaczenie dialogów postaci wykorzystuje liczniki zwrócone przez API i nie pobiera ponownie pełnej listy postaci.
- Statusy audio są współdzielone w procesowym cache’u per kwestia. Kosztowny skan odbywa się poza blokadą cache’u; wpisy są zapisywane tylko wtedy, gdy rewizja nie zmieniła się podczas obliczeń.
- Znaczniki audio korzystają z cache’u uwzględniającego metadane pliku, a wyszukiwanie dialogów ponownie wykorzystuje znormalizowane pola manifestu.
- Snapshot stanu dialogów nadal kopiuje pozostałe wartości, ale identyfikatory zaznaczeń i zatwierdzeń udostępnia jako `frozenset`. Dzięki temu sprawdzanie członkostwa przy renderowaniu kart jest stałoczasowe, a nie liniowe; test potwierdza izolację stanu i brak mutacji. W syntetycznym przypadku z 14 361 identyfikatorami sama trasa (z pominięciem kosztu snapshotu) była o 17% szybsza; po uwzględnieniu rzeczywistej kopii snapshotu całkowita poprawa wyniosła 3,2% w jednym pomiarze.
- Fingerprint manifestu sprawdza obecność plików przez jeden `os.scandir()` na grupę audio zamiast `Path.is_file()` dla każdej z 14 404 kwestii. `DirEntry.is_file(follow_symlinks=True)` zachowuje obsługę plików i symlinków; brak katalogu daje brak plików, a błąd uprawnień uruchamia poprzedni test ścieżka-po-ścieżce. Testy sprawdzają duplikaty ResRef, reguły wielkości liter, brak pliku i fallback przy `PermissionError`.
- Katalog wersji audio modelu skanuje każdy folder raz: z jednego `os.scandir()` buduje listę metadanych i nazw istniejących plików audio, zamiast sprawdzać audio osobnym `Path.is_file()` dla każdego rekordu. Nie podąża za dowiązaniami symbolicznymi. Na syntetycznym zestawie 1 200 nagrań wynik `/api/audio/model-versions` był identyczny, a skan spadł z mediany 1,763 s do 0,443 s.
- Czyszczenie tekstu TTS ponownie używa skompilowanych wyrażeń regularnych i niezmiennego zestawu dozwolonej interpunkcji. Przetworzenie 28 808 polskich i angielskich wpisów manifestu spadło z mediany 1,314 s do 1,189 s; wynik tekstowy pozostał identyczny.
- Czyszczenie tekstu TTS od razu zwraca tekst, który już spełnia ścisłe warunki kanonicznego zapisu. Szybka ścieżka sprawdza NFC, pojedyncze spacje i dozwoloną interpunkcję; pozostałe teksty nadal przechodzą pełne czyszczenie. Na 26 124 segmentach wynik był identyczny, a czas spadł z mediany 0,643 s do 0,466 s (−27,5%). Różnicowe sprawdzenie objęło manifest i 50 000 losowych ciągów; testy obejmują łączone znaki diakrytyczne, białe znaki Unicode i powtarzaną interpunkcję.
- Analiza wskazówek aktorskich pomija segmentowanie angielskiego tekstu, gdy polskie segmenty mają jedną rolę. W całym manifeście 7 546 z 14 404 kwestii ma jedną rolę; czas analizy spadł z mediany 0,507 s do 0,478 s, przy identycznych wskazówkach.
- Przy zimnym cache markerów indeks statusów odczytuje pliki JSON w ograniczonej puli ośmiu wątków. Sygnatura ścieżek i metadanych rozpoznaje wcześniej dogrzany inwentarz; zbiory poniżej 64 markerów pozostają sekwencyjne. A/B całego indeksu VoxCPM2 z wyłączonymi optymalizacjami: 8,362 s → 7,643 s mediana (−8,6%); wszystkie 14 404 statusy były identyczne.
- Postęp startowych modułów obsady, podsumowania i gotowości paczki obejmuje teraz skan statusów audio; paski nie pozostają na 0% podczas tej pracy.
- Biblioteka 14 404 nagrań nie jest już pobierana podczas startu widoku dialogów. Jej pełny skan rozpoczyna się dopiero po wejściu do zakładki audio; etap i licznik startowy nie czekają na tę nieużywaną listę.
- Kontrola gotowości paczki jest odroczona do zakładki „Budowanie moda”. Nie obciąża początkowego widoku dialogów, a przy otwarciu kreatora dane są pobierane i wyświetlane normalnie.
- Pobieranie pełnej obsady jest odroczone do chwili, gdy podstawowy interfejs jest gotowy. Lista pokazuje stan ładowania zamiast fałszywego zera, a po odpowiedzi zachowuje filtrowanie i selekcję; błąd można ponowić. W trzech świeżych procesach serwera mediana gotowości UI wyniosła 0,474 s (zakres 0,471–1,329 s), a mediana pełnej obsady 1,312 s. Poprzedni pomiar 1,865 s był pojedynczym przebiegiem, więc traktuj porównanie jako orientacyjne.
- Biblioteka audio i jej masowe zaznaczanie używają wspólnego indeksu plików i znaczników, budowanego raz na rewizję danych projektu. Budowanie indeksu jest serializowane, żeby równoległe wyszukania go nie dublowały. Kolejne wyszukania i filtrowania używają indeksu; zapis lub usunięcie nagrania unieważnia go razem z cache statusów.
- Podczas budowania indeksu nie sprawdzamy ponownie każdego pliku przez `stat()`: listing katalogu już potwierdza zwykły plik lub wewnętrzny dowiązany plik. Karta przed zwróceniem strony ponownie waliduje ścieżkę, typ pliku i fallback, a test blokuje powtórny skan przy budowaniu indeksu. Na bieżących danych z 14 361 nagraniami zimne zbudowanie indeksu spadło z 5,02 s do 3,62 s; wymuszone odświeżenie z ciepłym cache znaczników z 2,90 s do 1,36 s.
- Ręczne odświeżenie biblioteki audio unieważnia cache, aby pobrać zmiany dokonane poza aplikacją. Przy 14 404 kwestiach zimne zbudowanie indeksu trwało 5,13 s, a ciepłe filtrowanie 0,19 s.
- Obsada renderuje pierwsze 80 postaci, a przycisk „Pokaż kolejne” dołącza następną porcję. Wyszukiwanie i filtrowanie nadal obejmują całą obsadę. W aktualnym widoku było 964 wpisów; pierwsze renderowanie tworzy teraz do 80 kart, czyli o 91,7% mniej elementów obsady. Test UI sprawdza porcjowanie, doładowanie i znalezienie postaci poza pierwszą porcją.
- Pomiar w Chromium na syntetycznej obsadzie 964 wpisów (mediana z 7 renderowań, w tym samym widoku): render 80 kart trwał 11,1 ms, a render wszystkich 964 kart 122,2 ms. To około 91% krócej dla pierwszego renderowania; pomiar obejmuje render JS i DOM, ale nie pełny czas odpowiedzi HTTP ani start całej aplikacji.
- Odpowiedzi HTTP z kompresowalnym typem treści są kompresowane przez GZipMiddleware od 1 KiB; obejmuje to JSON oraz tekstowe zasoby interfejsu. Starlette 1.10.0 pomija audio, SSE i odpowiedzi `206`, więc odtwarzanie oraz zakresy bajtów zachowują oryginalne bajty. Lokalny FastAPI TestClient potwierdził 95,9% mniejszą odpowiedź obsady i 88,1% mniejszą stronę dialogów; nagłówki `Vary: Accept-Encoding` pozwalają cache’om rozróżniać skompresowaną i nieskompresowaną odpowiedź.

Start używa teraz lekkiego kontraktu obsady; szczegóły pojedynczego profilu są pobierane z `/api/voices/{speaker_id}` dopiero w ustawieniach głosu, a pełna lista profili i próbek ładuje się po wejściu do biblioteki głosów. Starsze `/api/characters` pozostaje bez zmian dla zgodności. Nie zmieniono silników, modeli, ustawień inferencji ani kodu generowania audio.

Startowe i cykliczne podsumowania wywołują `/api/summary/progress?include_model_counts=false`, dzięki czemu nie skanują wariantów audio. Katalog i liczniki pobierane są przy wejściu do budowania moda oraz po zakończeniu generowania, gdy ta zakładka jest otwarta. Identyfikator żądania sprawia, że odpowiedź starszego, wolniejszego odczytu nie może zastąpić nowszych liczników.

Wykonano również pomiar przez działający Uvicorn i Chrome dla pierwszego widoku; wynik nie obejmuje etapów launchera poprzedzających Uvicorn (konfiguracja, migracja cache modeli, walidacja manifestu) ani zmian widoku po przełączeniu zakładek. Te ścieżki oraz pełny pomiar interakcji przy dłuższej sesji wymagają osobnego pomiaru.

## Cel nadrzędny

Interfejs ma uruchamiać się i reagować sprawnie przy pełnym manifeście 14 404 kwestii i setkach postaci, a liczniki, statusy oraz gotowość paczki muszą nadal zgadzać się z plikami audio i stanem użytkownika.

## Zakres i niezmienniki

- Plan dotyczy ładowania, odczytów API, liczenia statusów, wyszukiwania i renderowania interfejsu.
- Nie zmieniamy generatora audio: silników, modeli, ustawień inferencji, funkcji syntezy, kolejki generowania ani formatu i jakości wygenerowanych plików.
- Istniejące pliki audio, próbki, zatwierdzenia, teksty, wykluczenia, manifest lokalny i bieżące zadania generowania pozostają zachowane.
- Cache może przyspieszać odczyty, ale nie może utrwalać błędnego stanu po zmianie tekstu, próbki głosu, zatwierdzenia, pliku audio ani konfiguracji.
- Okno startowe pozostaje widoczne do załadowania danych potrzebnych do pierwszego użycia interfejsu. Ciężkie dane dotyczące niewybranych postaci i nieotwartych narzędzi mogą być doładowywane później.

## Faza 0 — pomiar i kontrakt poprawności

**Jak służy celowi:** ustala, które operacje naprawdę spowalniają aplikację, zanim zostanie zmieniony ich sposób działania.

### Zakres

- Zmierzyć zimny start launchera, czas do gotowego interfejsu, czas odpowiedzi endpointów i czas renderowania widoków.
- Osobno zmierzyć `GET /api/dialogues`, `/api/summary`, `/api/characters`, `/api/package/readiness` oraz katalog referencji audio przy bieżącym manifeście i typowej liczbie nagrań.
- Zapisywać czasy i liczbę analizowanych rekordów; nie zapisywać tekstów dialogów, ścieżek prywatnych ani zawartości audio w logach pomiarowych.
- Ustalić wyniki odniesienia dla liczników: wygenerowane, aktualne, nieaktualne, do odsłuchu, zatwierdzone, brakujące i gotowość paczki.

### Źródła i wzorce

- Start równoległych żądań: `web/app.js`, `startupTasks` około linii 2205.
- Pomiar aktualności nagrania: `app/server.py`, `generation_signature()` i `generated_audio_is_current()` około linii 1070–1096.
- Liczniki i audyt postaci: `app/server.py`, `counts_for_lines()` około linii 1202 oraz `characters()` około linii 1700.
- API odczytowe: `app/server.py`, endpointy `/api/summary`, `/api/package/readiness`, `/api/characters` i `/api/dialogues` około linii 1600–1778.
- Istniejące testy API i paczki: `tests/test_translation_package_api.py`.

### Weryfikacja

- Zmierzyć endpointy oraz widoki przed zmianami i zachować wyniki jako punkt odniesienia.
- Potwierdzić, że instrumentacja nie zmienia odpowiedzi endpointów i nie ujawnia danych lokalnych.

### Ochrona zakresu

- Nie dodawać pomiarów do pętli inferencji ani kodu `tracked_generate()`/`run_generation()`.
- Nie ładować ani nie zwalniać modelu w celu wykonania pomiaru.

## Faza 1 — wspólny indeks statusów audio

**Jak służy celowi:** usuwa powtarzane odczyty plików i wyliczenia statusu, zachowując istniejące znaczenie statusów.

### Zakres

- Dodać procesowy indeks odczytowy, który dla każdej kwestii wylicza raz: obecność audio, obecność znacznika, zgodność istniejącego podpisu, zatwierdzenie i gotowość do paczki.
- Wykorzystać ten sam indeks przy podsumowaniu, licznikach postaci, filtrowaniu kwestii i gotowości paczki.
- Zapamiętać podpisy profili głosowych w obrębie odświeżenia i ograniczyć sprawdzanie ich plików referencyjnych do zmian metadanych lub profilu.
- Dodać rewizję/inwalidację indeksu dla zmian tekstu, próbki/profilu, zatwierdzeń, wykluczeń, zakończonych plików audio oraz przeładowania stanu.
- Przy starcie wykonać pojedynczy przegląd plików audio; w trakcie pracy aktualizować tylko zmienione rekordy.
- Pozostawić obecną semantykę `generated_audio_is_current()` i podpisu generowania; optymalizacja ma używać jej jako źródła prawdy, a nie zmieniać.

### Źródła i wzorce

- Atomowy zapis stanu i centralna aktualizacja: `app/server.py`, `update_state()` i `save_state()` około linii 400–440.
- Zmiana tekstu i unieważnienie zatwierdzeń: `app/server.py`, `update_translation()` około linii 1779+.
- Zakończenie zapisu pliku i znacznika: `app/server.py`, obsługa zakończonej kwestii około linii 3150–3180. To miejsce może jedynie powiadomić indeks o nowym pliku; syntezy nie zmieniać.
- Statusy, które trzeba zachować: `line_status()`, `audio_ready_for_package()` oraz istniejące testy w `tests/test_translation_package_api.py` i `tests/test_generation_signature_compat.py`.

### Weryfikacja

- Porównać odpowiedzi i liczniki nowego indeksu z bezpośrednim wyliczeniem na fixtures testowych dla: brakującego audio, aktualnego audio, nieaktualnego audio, ręcznego zatwierdzenia, ciszy i wykluczonej kwestii.
- Sprawdzić unieważnianie po zmianie tekstu, profilu, zatwierdzenia i wymianie pliku.
- Zmierzyć, że powtarzane odczyty summary/characters/readiness nie wykonują ponownie sprawdzenia wszystkich znaczników.

### Ochrona zakresu

- Nie modyfikować `generation_signature()` formatu, parametrów silnika, podziału tekstu, generowania próbek, `run_generation()` ani `tracked_generate()`.
- Indeks ma zmieniać wyłącznie odczyt i agregację statusów; błędny lub brakujący wpis cache musi dać się bezpiecznie przeliczyć ze źródeł.

## Faza 2 — szybki start i lekkie listy postaci

### Zrealizowany pierwszy etap

- Dodano `/api/characters/roster` i strumieniowy `/api/characters/roster/progress`, które zwracają liczniki i krótki status referencji bez transkrypcji, profilu, próbek i sugestii tekstu.
- UI pobiera lekki roster na starcie; szczegół jednego profilu ładuje po otwarciu ustawień, a pełną listę próbek i wzorców po otwarciu biblioteki.
- `/api/characters` oraz `/api/characters/progress` nadal zwracają poprzedni format.
- Test porównuje liczniki oraz status każdego z 480 profili ze starym kontraktem. Test przeglądarkowy potwierdza brak żądań pełnego rosteru i profilu narratora przy zwykłym odświeżeniu.
- W jednym lokalnym przebiegu nowa odpowiedź miała 264 KB, a stara 954 KB (spadek o 72%). Zimny lekki roster trwał 7,5 s, ciepły 1,8 s; zatem skan statusów audio nadal dominuje zimne żądanie.
- Profil wskazał, że przy aktywnym Drama 3 stary pipeline czytał znaczniki i szukał plików legacy VoxCPM2, mimo że nie mogły one zostać użyte jako audio wybranego silnika. Gdy `legacy_audio_engine` różni się od wybranego silnika, indeks pomija odczyt tych znaczników i katalogu. Zimny roster w tym stanie spadł do 2,3 s. Gdy silniki są zgodne, istniejące sprawdzanie legacy pozostaje włączone.

Pełne stronicowanie próbek i wzorców po stronie API nie jest jeszcze częścią tego etapu.

**Jak służy celowi:** pokazuje użyteczny interfejs szybciej i nie liczy szczegółowego audytu wszystkich 480 postaci przy każdym odświeżeniu.

### Zakres

- Rozdzielić lekką listę postaci (nazwy, kategorie, liczniki, status próbki) od szczegółów wybranej postaci (pełny audyt próbki, warianty głosu, sugerowany tekst).
- Przenieść do endpointu szczegółów wybranej postaci obliczenia `reference_audit()`, `samples_for_character()` i `suggested_sample_text()`.
- Wyrenderować listę postaci z cache i debounce wyszukiwania; rozważyć wirtualizację listy, jeśli pomiar pokaże koszt DOM.
- Utrzymać blokujące okno startowe do czasu załadowania głównych elementów potrzebnych do pracy. Szczegóły głosu nieaktywnej postaci mogą ładować się po jej wybraniu.
- Doładowywać gotowość instalatora dopiero, gdy użytkownik otworzy sekcję paczki albo rozpocznie kompilację.

### Źródła i wzorce

- Obecny pełny payload wszystkich postaci: `app/server.py`, `characters()` około linii 1700–1730.
- Obecne wyszukiwanie/renderowanie listy: `web/app.js`, `refreshCharacters()` i `renderCharacters()` około linii 511–570.
- Sekcje startowe i blokada okna ładowania: `web/app.js`, `startupTasks` i `hideInterfaceLoading()` około linii 2180–2235.
- Kontrakt endpointów opisany w `docs/api-reference.md`.

### Weryfikacja

- Sprawdzić wyświetlanie wszystkich kategorii, statusów kafelków, wyboru postaci i próbek.
- Potwierdzić, że widok głosów nadal pokazuje pełny audyt po wybraniu postaci.
- Porównać czas do gotowości interfejsu oraz rozmiar odpowiedzi `/api/characters`.

### Ochrona zakresu

- Nie usuwać danych ani funkcji z listy postaci; rozdzielić jedynie dane ogólne i szczegółowe.
- Nie pokazywać gotowego ekranu, zanim nie będą dostępne dane wymagane do pierwszej pracy.

## Faza 3 — indeksy wyszukiwania i filtrowania dialogów

**Jak służy celowi:** przyspiesza wpisywanie zapytań i zmianę filtrów bez pełnego skanowania manifestu dla każdej interakcji.

### Zakres

- Utrzymywać indeksy rekordów po postaci, grupie, brakującym tekście, długości ResRef oraz statusie audio.
- Przechowywać znormalizowane warianty tekstu angielskiego/polskiego i StrRef do wyszukiwania; teksty robocze unieważniają tylko dotyczący ich wpis.
- Indeksować nagrania referencyjne po mówcy, ResRef i jakości, aby stronicowanie katalogu nie wymagało ponownego audytu wszystkich plików. Wyniki długości/jakości wiązać z fingerprintem pliku i unieważniać po podmianie.
- Używać przecięć zbiorów identyfikatorów i sortowania stabilnego dla filtrów, zamiast budować całą listę `filtered` od nowa.
- Zachować stronicowanie po 35 kwestii i limit API 100; renderować tylko bieżącą stronę.
- Wirtualizację kart dialogowych rozważać tylko wtedy, gdy benchmark pokaże, że renderowanie bieżącej strony jest kosztowne.

### Źródła i wzorce

- Obecne skanowanie i filtrowanie całej listy: `app/server.py`, `dialogues()` około linii 1732–1778.
- Obecna strona 35 kwestii: `web/app.js`, `refreshDialogues()` około linii 1409–1423.
- Katalog referencji z filtrami i paginacją: `app/server.py`, `reference_audio_catalog()` około linii 956 i endpointy `/api/voices/{speaker_id}/reference-options` około linii 1967–1992. Obecny przepływ wylicza kandydatów/ocenę jakości przed zwróceniem strony.
- Testy katalogu i paginacji: `tests/test_translation_package_api.py`, przypadki około linii 506–531 oraz 579–606.
- Zmiany tekstu i wykluczeń: `app/server.py`, `update_translation()`.
- Endpointy/API są pokryte w `tests/test_translation_package_api.py`.

### Weryfikacja

- Dla zestawu zapytań i kombinacji filtrów porównać identyfikatory, kolejność, sumę wyników i strony z zachowaniem przed optymalizacją.
- Sprawdzić poprawność po edycji polskiego tekstu, zaznaczeniu/wykluczeniu i zmianie statusu audio.
- Sprawdzić katalog referencji na różnych mówcach, zapytaniach i offsetach oraz po wymianie pliku źródłowego.
- Zmierzyć czasy zapytań przy pustym filtrze, wyszukiwaniu tekstu, filtrze statusu i wyborze postaci.

### Ochrona zakresu

- Nie zmieniać kryteriów kwalifikacji do generowania ani do paczki; optymalizować tylko wybór rekordów do wyświetlenia.

## Faza 4 — cache manifestu i start launchera (wdrożone)

**Jak służy celowi:** ogranicza czas oczekiwania przed uruchomieniem serwera, gdy źródła gry i moda pozostały niezmienione.

### Zakres

- Zmierzyć osobno czas `build_dialogue_manifest.py` oraz importu serwera.
- Dodać lokalny fingerprint źródeł: język i ścieżki konfiguracji, TLK, KEY/BIFF używane do odczytu DLG, TP2 i pliki TRA.
- Jeśli fingerprint i wersja schematu manifestu się zgadzają, użyć istniejącego manifestu; w przeciwnym razie przebudować go atomowo.
- Dodać jawny tryb wymuszenia przebudowy dla diagnostyki i modyfikacji plików o zachowanym rozmiarze/czasie.
- Nie przenosić manifestu ani danych użytkownika do publicznych katalogów.

### Źródła i wzorce

- Launcher uruchamia teraz walidację cache i przebudowę tylko przy zmianie wejść: `scripts/run_voice_studio.ps1`.
- Manifest wczytywany oraz tworzony: `scripts/build_dialogue_manifest.py`; `--force` wymusza pełne przeliczenie.
- Cache, manifest i raport pozostają w ignorowanym katalogu `manifests/generated/`.
- Odciski treści obejmują config, TLK, KEY, TP2 i TRA; BIFF-y są sprawdzane po rozmiarze i czasie modyfikacji, a obecność plików audio źródłowego po oczekiwanych ścieżkach. Jeśli BIFF zmieniono z zachowaniem obu metadanych, użyj `--force`.

### Weryfikacja

- Z niezmienionymi źródłami cache musi zwrócić manifest/report z poprawnymi sumami SHA-256 bez ich przebudowy.
- Zmiana każdego źródła, ścieżki, języka lub wersji buildera ma wymusić przebudowę.
- Każdy plik wynikowy jest podmieniany atomowo, a cache trafia na dysk dopiero po zapisaniu manifestu i raportu; po przerwanej podmianie brak lub niezgodność sum cache wymusi przebudowę przy następnym starcie.
- Porównać zimny i ciepły start launchera.

### Ochrona zakresu

- Cache obejmuje wyłącznie manifest tekstów i mapowań gry/moda; nie obejmuje ani nie zmienia audio TTS.
- Zachować `Cache-Control: no-store` dla strumieni plików audio; optymalizacja dotyczy indeksów metadanych i odczytów, nie buforowania odtwarzanych nagrań w przeglądarce.

## Faza 5 — weryfikacja wydajności i regresji

**Jak służy celowi:** potwierdza krótszy czas pracy przy zachowaniu poprawnych danych i pełnej kontroli nad istniejącymi plikami audio.

### Zakres

- Powtórzyć pomiary z Fazy 0 na tym samym manifeście i analogicznym stanie plików.
- Ustalić docelowe progi na podstawie baseline: czas do gotowego interfejsu, p95 endpointów, liczba skanów plików i rozmiar payloadu postaci.
- Dodać testy semantyczne indeksu/cache i regresji filtrowania; zachować istniejące testy podpisów, API i paczki.
- Przejrzeć diff i potwierdzić, że zmiany nie weszły w generator audio, modele ani pipeline TTS.

### Weryfikacja

- Porównać liczby oraz rekordy przed i po optymalizacji dla istniejącego lokalnego stanu.
- Sprawdzić zimny start, ciepły start, filtrowanie, wybór postaci, zatwierdzanie i gotowość paczki.
- Uruchomić testy backendowe i kontrolę składni frontendu dopiero podczas wdrażania planu; w tej fazie planowania nie uruchomiono testów ani serwera.
- Zmiany wdrażać małymi krokami: najpierw indeks statusów, później listy i manifest cache; porównać pomiary po każdej fazie.

### Ochrona zakresu

- Testy mają sprawdzać stan i responsywność aplikacji, nie jakość, wydajność ani parametry syntezy audio.

## Jawne wyłączenia

- Zmiana architektury TTS, silnika, wag, CUDA lub inferencji.
- Równoleglenie generowania, zmiana batching/chunkingu, pipeline wersji lub kolejki audio.
- Ponowne generowanie, usuwanie, konwertowanie lub przepisywanie plików audio użytkownika.
- Przebudowa UI gry, paczki WeiDU albo logiki przypisywania mówców.
