# Plan wdrożenia: projektowanie i zarządzanie głosami

**Status:** wdrożone w bieżącym drzewie roboczym; niezatwierdzone commitem.
**Stan aplikacji przejrzany:** 12 grudnia 2026 r.
**Zakres:** projektowanie kandydackich próbek głosu z opisu oraz zarządzanie nimi w istniejących widokach Biblioteki głosów. Dokument nie zmienia zachowania syntezy dialogów.

## 1. Cel i decyzje produktu

Użytkownik ma móc opisać nowy głos, wygenerować kilka kandydackich próbek WAV, odsłuchać je, porównać, a następnie jawnie aktywować próbkę dla wybranej postaci lub Narratora. Kandydaci mają być widoczni także w globalnej bibliotece i możliwi do przypisania innej postaci.

**Dialogi generujemy z aktywnego pliku WAV.** Opis służy wyłącznie do wygenerowania i zapisania próbki głosu. Nie wprowadzamy generowania dialogów bezpośrednio z opisu. Kandydat sam z siebie nie zmienia aktywnego profilu, istniejących nagrań ani zatwierdzeń.

Voice Design bez referencji jest dostępny wyłącznie dla VoxCPM2. Reverb-TTS nadal wymaga aktywnego WAV oraz dokładnej transkrypcji. Jeżeli wygenerowany kandydat będzie później używany przez Reverb, transkrypcję próbki trzeba pokazać użytkownikowi i pozwolić mu ją poprawić.

## Realizacja

- Dodano osobny endpoint projektowania próbki, który przekazuje angielski opis jako prefiks VoxCPM2 oraz polski tekst próbki, bez `reference_wav_path`. Używa ustawień jakości zapisanych dla wybranej postaci, ale ich nie zapisuje ani nie zmienia.
- Przy wybranym Reverb aplikacja tymczasowo ładuje VoxCPM2, pokazuje etapy oczekiwania, zwalniania, ładowania, generowania i przywracania, a następnie odtwarza poprzedni stan silnika. Wybrany silnik dialogów pozostaje bez zmian.
- Kandydat WAV z opisem, wersją VoxCPM2 2.0.3 i snapshotem jakości trafia do istniejących list próbek postaci i całego projektu. Nie aktywuje się automatycznie.
- Karta Voice Design pozwala odsłuchać próbkę, poprawić tekst transkrypcji i jawnie go potwierdzić. Aktywacja lub przypisanie przy Reverb jest blokowane do czasu potwierdzenia. Potwierdzenie aktualizuje również profile już korzystające z próbki.
- Zachowano zgodność ze starszymi rekordami próbek. Weryfikacja obejmuje pięć testów API; test przeglądarkowy jest opcjonalny i został pominięty w tym środowisku. Nie wykonywano odsłuchu próbki wygenerowanej na docelowym CUDA.

Pozostał ręczny odbiór audio na docelowej karcie CUDA: wygenerować próbkę, odsłuchać ją, potwierdzić transkrypcję, aktywować i sprawdzić dialog z aktywnego WAV.

## 2. Stan aplikacji przed wdrożeniem

| Obszar | Status obecny | Co pozostaje do zrobienia |
|---|---|---|
| Aktywne wzorce postaci | Jest: wyszukiwanie, filtr grupy/źródła, stronicowanie i ręczny skok do strony. | Zachować ten panel; nie używać go jako magazynu kandydatów. |
| Próbki per postać i globalne | Są: import, istniejące generowanie próbek z aktywnego WAV, odsłuch, aktywacja, przypisywanie i usuwanie z ochroną używanych plików. | Dodać pochodzenie Voice Design, opis i metadane do obecnych kart. |
| Projekt głosu bez WAV | Brak; formularz próbki wymaga aktywnej referencji. | Dodać tylko dla VoxCPM2, po sprawdzeniu wersji 2.0.3. |
| Głosy z polskiej wersji gry | Są dostępne w osobnym panelu biblioteki. | Pozostawić istniejący przepływ bez zmian. |
| Profile syntezy i WAV referencyjny | Są: profil aktywny zasila generowanie dialogów, a jego podpis jest używany do wykrywania różnic. | Zachować WAV jako wymagane wejście dla każdej kwestii. |
| Starsze zaakceptowane audio | Jest zachowywane jako zatwierdzone także przy różnicy podpisu; status zgodności jest odrębną informacją. | Nie cofać ani nie usuwać go automatycznie przy Voice Design lub aktywacji nowego WAV. |
| Lokalizacja UI | Jest mechanizm polski/angielski. | Dodać etykiety, stany i komunikaty Voice Design w obu językach. |

### Interfejs Biblioteki głosów

`#voiceLibraryView` w `web/index.html` jest już nadrzędnym widokiem z kilkoma panelami:

1. **Aktywne wzorce postaci** — przegląd aktualnie używanych referencji, wyszukiwanie, filtr grupy i źródła, stronicowanie oraz ręczne przejście do numeru strony.
2. **Polski dubbing z gry** — oddzielna lista źródłowych polskich nagrań.
3. **Wspólne próbki projektu** — globalny przegląd próbek z wyszukiwaniem i możliwością przypisania wybranej próbki do postaci.
4. **Próbki wybranej postaci** — aktywny głos, generowanie/import próbki, odsłuch, lista próbek i akcje zarządzania.

Właściwym miejscem na opis i projektowanie głosu jest panel **Próbki wybranej postaci**, w sekcji tworzenia próbki. Kandydaci trafiają do istniejącej listy tej postaci i automatycznie stają się widoczni w bibliotece globalnej. Nie tworzymy piątej zakładki, nowego katalogu logicznego ani drugiego systemu profili.

Przy wejściu do projektowania bez referencji panel powinien nadal działać dla postaci bez aktywnego głosu. W takim przypadku ukrywa lub zastępuje odtwarzacz aktywnej próbki komunikatem „brak aktywnego głosu”; nie blokuje formularza Voice Design. Pozostałe akcje wymagające aktywnego WAV pozostają odpowiednio zablokowane.

### Backend i dane

- `app/server.py` ma istniejące endpointy próbek: generowanie/podgląd, import, odczyt audio, aktywację, przypisanie i usuwanie.
- `profile_reference()` rozstrzyga plik aktywnego profilu. Zwykła synteza korzysta z tej referencji.
- `generation_options()` i `engine_generation_options()` wymagają pliku referencyjnego. Endpoint generowania próbki również obecnie wymaga profilu z audio.
- Próbki mają już wspólną bibliotekę danych `voice_samples`; przypisanie między postaciami korzysta z identyfikatora próbki bez kopiowania jej WAV.
- Profil i podpis generowania zależą od aktywnej referencji. Zmiana aktywnego WAV pozwala rozpoznać, że nowe ustawienia różnią się od tych użytych do poprzedniego generowania.
- Kształt utrwalonego stanu jest ściśle walidowany. `origin` próbki dopuszcza obecnie `external` i `active-reference`; nowe metadane wymagają walidacji zgodnej wstecz.
- `requirements-lock.txt` przypina `voxcpm==2.0.3`. API trybu bez referencji trzeba potwierdzić na tej konkretnej wersji przed wdrożeniem.

W kodzie i UI istnieją już zwykłe generowanie próbek z WAV, import audio, globalna i per-postaciowa lista, przypisywanie oraz aktywacja. Planowana praca dodaje **Voice Design i czytelne zarządzanie jego metadanymi**, nie odtwarza tych funkcji od nowa.

## 3. Docelowy przepływ użytkownika

1. Użytkownik wybiera postać lub Narratora i otwiera **Próbki wybranej postaci**.
2. W sekcji **Zaprojektuj nowy głos** wpisuje opis głosu, tekst próbki oraz wybiera ustawienia projektu, jeśli model je obsługuje. Opis jest osobny od istniejących ustawień barwy/stylu aktywnego profilu.
3. Aplikacja wyjaśnia, że Voice Design działa w VoxCPM2, generuje WAV bez referencji i nie zmienia obecnego głosu.
4. Użytkownik generuje pojedynczego kandydata. Po zakończeniu WAV pojawia się na liście postaci z opisem, tekstem, silnikiem, datą i ustawieniami; stan aktywny pozostaje bez zmian.
5. Użytkownik odsłuchuje kandydatów w istniejącej liście. Może utworzyć kolejny wariant i przełączyć się między kartami, aby je porównać.
6. Po wybraniu kandydata może go jawnie aktywować dla tej postaci. Z biblioteki globalnej może przypisać tę samą próbkę innemu profilowi bez ponownego importowania WAV.
7. Kolejne kwestie używają WAV aktywowanego profilu. Reverb wymaga sprawdzonej transkrypcji. Istniejące pliki audio pozostają dostępne; Voice Design nie uruchamia ich automatycznej regeneracji.

## 4. Zakres planowanych prac

### A. Techniczny prototyp VoxCPM2 bez referencji

Przed właściwą implementacją wykonać mały, odizolowany prototyp na przypiętej wersji `voxcpm==2.0.3` i docelowym środowisku CUDA. Potwierdzić nazwę oraz format pola opisu, wymagane i opcjonalne parametry, format wyjściowego audio, obsługę seed/zmienności, długość/limity tekstu oraz zachowanie błędów.

Nie zakładać, że dokumentacja najnowszej wersji jest zgodna z przypiętym API. Jeżeli wersja 2.0.3 nie obsługuje stabilnie tego trybu, zatrzymać wdrożenie funkcji i podjąć osobną decyzję o aktualizacji zależności.

### B. Oddzielna ścieżka generowania Voice Design

- Dodać jawny, walidowany tryb Voice Design dla generowania próbki.
- Wymagać VoxCPM2 i odrzucać próbę generowania bez referencji w Reverb-TTS.
- Pozostawić `reference_wav_path` wymagane dla zwykłej syntezy dialogów. Nie zmieniać ogólnego adaptera w sposób, który pozwala dialogom uruchamiać się bez WAV.
- Korzystać z istniejącego cyklu życia modelu, blokad GPU/generowania, raportowania postępu oraz obsługi wyłączania silnika. Projektowanie wariantów odbywa się pojedynczo, sekwencyjnie.
- Walidować opis i tekst na serwerze: typ, długość, puste wartości, dozwolone parametry i ewentualny seed. Limit opisu ustalić po potwierdzeniu API modelu.
- Zapisywać plik WAV atomowo, a po niepowodzeniu zapisu metadanych sprzątać osierocony plik. Projektowanie nie zapisuje referencji jako aktywnego profilu.

### C. Rekord próbki i zgodność istniejących danych

Rozszerzyć istniejący rekord próbki tylko o potrzebne, walidowane pola, przykładowo:

- źródło: import, kopia aktywnego referencyjnego WAV albo Voice Design;
- opis Voice Design oraz wersja/silnik modelu;
- tekst wypowiedziany przez próbkę, język i transkrypcja do ewentualnego użycia w Reverb;
- ustawienia projektu i seed, jeśli model rzeczywiście je obsługuje;
- metadane utworzenia i stan kandydata.

Nazwy i schemat pól ustalić dopiero po prototypie. Zachować rekordy historyczne bez nowych pól. Nie wykorzystywać `VOICE_QUALITY_VERSION` jako wersji schematu próbek; istniejące migracje jakości są odrębnym mechanizmem.

### D. Dopasowanie UI do obecnej biblioteki

- Dodać opis i akcję projektowania do obecnej sekcji tworzenia próbki per postać. Oddzielić ją wizualnie i tekstowo od akcji „wygeneruj z aktywnego WAV” oraz od „wgraj próbkę”.
- Zachować obecną hierarchię czterech paneli. Wzorce postaci, polskie audio gry, próbki globalne i próbki postaci pozostają oddzielnymi, zrozumiałymi obszarami.
- W kartach próbki pokazywać pochodzenie, opis, tekst próbki, silnik/wariant, datę, odsłuch i status aktywności. Nie powielać tych samych pól w kolejnych widokach.
- Odróżniać kandydata nieaktywnego, aktywną referencję oraz próbkę przypisaną z innej postaci. Przy przypisaniu jasno podać cel i właściciela pliku.
- Nie zmieniać aktywnego głosu po samym wygenerowaniu lub imporcie. Aktywacja pozostaje jawna i korzysta z obecnego endpointu/flow.
- Użyć istniejącego PL/EN i18n; zapewnić spójne stany: oczekiwanie, generowanie, gotowe, błąd, brak aktywnego WAV, brak obsługi silnika i transkrypcja wymagająca sprawdzenia.
- Zarządzanie wariantami powinno korzystać z istniejącego usuwania i ochrony próbek używanych przez profil. Dodać akcję „ustaw aktywną” zgodnie z obecnym wzorcem.

### E. Aktywacja, udostępnianie i zachowanie istniejącego audio

- Użyć istniejących `activate_voice_sample()` i `assign_voice_sample()`. Nie tworzyć osobnego modelu aktywnego głosu.
- Aktywacja ma zmienić referencję używaną przez przyszłe generowanie. Nie uruchamia regeneracji kwestii.
- Zachować istniejące zatwierdzone pliki audio. W projekcie starsze pliki mogą być celowo uznane przez użytkownika za poprawne mimo innej sygnatury. Samo zaprojektowanie ani aktywacja nowego WAV nie może ich usuwać ani po cichu cofać zatwierdzeń.
- Status „zgodny/niezgodny z bieżącym podpisem” należy traktować jako informację o zgodności z aktualnym profilem, oddzielną od decyzji użytkownika o zatwierdzeniu jakości odsłuchu. Jeżeli zmiana profilu wpływa na raporty paczki, UI ma wyjaśniać oba statusy zamiast utożsamiać stary podpis z błędnym audio.
- Przed aktywacją/zmianą profilu podczas trwającej generacji ustalić zachowanie. Zadanie ma używać jednego, jawnie ustalonego snapshotu referencji; nie może po cichu przełączyć WAV w połowie partii. Preferowany jest komunikat/odłożenie zmiany albo wyraźne pokazanie, że bieżące zadanie dokończy się na poprzednim profilu.
- Zachować ochronę przed usunięciem WAV używanego przez aktywny lub współdzielony profil.

## 5. Kwestie UX do rozstrzygnięcia przed implementacją

1. **Zakres opisu:** czy opis ma być jedynie tekstową instrukcją modelu, czy UI ma udostępniać osobne zaawansowane pola modelu? Najpierw zbadać przypięte API; nie projektować kontrolek bez potwierdzonego parametru.
2. **Język tekstu próbki:** bieżący generator próbek jest zorientowany na polski tekst. Kandydat do polskich dialogów powinien domyślnie używać polskiego tekstu, ale opis może być w języku zaakceptowanym przez model. Rozdzielić te pola i etykiety.
3. **Transkrypcja:** jeżeli Reverb ma korzystać z próbki Voice Design, wymaga potwierdzonej transkrypcji. Domyślny tekst wysłany do VoxCPM2 może ją zasugerować, ale nie powinien być prezentowany jako zweryfikowany zapis audio.
4. **Liczba wariantów:** nie generować automatycznej serii równoległej. Użytkownik tworzy kolejne warianty na żądanie; limity przechowywania lub masowe czyszczenie rozważyć dopiero na podstawie rzeczywistego użycia.
5. **Powtarzalność:** pokazać, czy model przyjmuje seed. Nie obiecywać identycznego wyniku, jeśli przypięty silnik tego nie gwarantuje.

## 6. Ryzyka i zabezpieczenia

| Ryzyko | Zabezpieczenie |
|---|---|
| Pinned VoxCPM2 nie obsługuje planowanego trybu albo używa innego API niż najnowsze docs | Prototyp i decyzja „go/no-go” na wersji `2.0.3` przed zmianą backendu |
| Przypadkowe uruchomienie dialogów bez WAV | Oddzielna ścieżka i typ wejścia dla Voice Design; ogólna synteza dialogów zachowuje wymagany `reference_wav_path` |
| Reverb otrzymuje niezweryfikowaną transkrypcję | Nie umożliwiać generowania Reverb bez transkrypcji; prosić o odsłuch i potwierdzenie tekstu |
| Kandydat nie zapisuje się po restarcie albo zostaje osierocony WAV | Opcjonalne pola stanu, atomowy zapis audio, rollback/cleanup przy błędzie stanu |
| Zmiana próbki interpretuje istniejące zatwierdzone nagrania jako wadliwe | Rozdzielić podpis pipeline'u od zatwierdzenia użytkownika; zachować i prezentować starsze zatwierdzone audio |
| Przypisanie lub aktywacja zmienia próbkę używaną przez trwające zadanie | Snapshot referencji i jawna polityka zmiany profilu podczas generowania |
| Opis projektu nadpisuje ustawienia aktywnego głosu | Oddzielne pola/sekcje i osobne przechowywanie metadanych projektu |
| Kilka równoległych prób obciąża GPU lub powoduje niespójny stan modelu | Współdzielona blokada generowania, kolejność i jeden wariant na żądanie |
| Globalna lista staje się nieczytelna po dodaniu wielu kandydatów | Wykorzystać istniejące wyszukiwanie i filtrowanie; dodać filtry po pochodzeniu/silniku tylko gdy skala tego wymaga |

## 7. Etapy i kryteria akceptacji

| Etap | Zakres | Kryteria akceptacji | Trudność |
|---|---|---|---:|
| 0. Spike silnika i kontrakt produktu | Zweryfikować API Voice Design w przypiętym VoxCPM2 2.0.3, parametry, limity, wyjście WAV i zachowanie seed. Uzgodnić prezentację statusu starego zatwierdzonego audio. | Działający prototyp bez referencji na docelowym środowisku albo udokumentowana blokada/konieczność aktualizacji silnika. | 5/10 |
| 1. Oddzielna ścieżka backendu | Dodać jawny tryb tylko dla generowania próbki VoxCPM2, z istniejącą blokadą i lifecycle modelu; nie osłabić dialogów/Reverb. | Kandydat powstaje bez profilu referencyjnego; zwykły dialog nadal wymaga aktywnego WAV; Reverb odrzuca Voice Design. | 6/10 |
| 2. Trwały kandydat | Walidować opcjonalne metadane i nowe pochodzenie próbki; atomowo zapisać WAV i stan; zapewnić kompatybilność starych danych. | Kandydat i metadane przeżywają restart; stare rekordy nadal się wczytują; błąd nie zostawia uszkodzonej widocznej próbki. | 4/10 |
| 3. UI w istniejących panelach | Dodać opis/projektowanie w próbce wybranej postaci, kartę kandydata w listach per-postaciowej i globalnej oraz PL/EN. | Nowy użytkownik widzi różnicę między projektem próbki, zwykłym TTS z referencją, importem oraz aktywnym wzorcem. | 4/10 |
| 4. Odsłuch, porównanie i aktywacja | Umożliwić sekwencyjne tworzenie wariantów, odsłuch, aktywację i przypisanie istniejącymi ścieżkami. | Kandydat nie aktywuje się sam; aktywacja wpływa na przyszłe generowanie i nie usuwa/poprawia automatycznie starych nagrań. | 3/10 |
| 5. Spójność z generacją i paczką | Obsłużyć snapshot aktywnego WAV, zatwierdzenia starszych nagrań i komunikaty UI przy zmianie profilu. | Trwające zadanie używa jednego WAV; stare zaakceptowane audio zachowuje swoją akceptację i jest osobno oznaczone względem aktualnej sygnatury. | 5/10 |
| 6. Testy i wydanie | Dodać testy z atrapami silnika oraz regresje UI/API/stanu; odsłuchać próbki i dialogi na CUDA. | CI nie wymaga GPU; ręczny odbiór potwierdza pełny przepływ od opisu do dialogu wygenerowanego z aktywnego WAV. | 4/10 |

**Priorytet wdrożenia:** 0 → 1 → 2 → 3 → 4 → 5 → 6. Etap 5 wymaga zachowania wcześniejszej decyzji użytkownika: zaakceptowane stare nagranie pozostaje uznane za poprawne, dopóki użytkownik sam go nie zmieni lub nie odrzuci.

## 8. Miejsca integracji

- **Silnik:** `app/tts_engines.py` — adapter VoxCPM2 i wersjonowany kontrakt Voice Design. Reverb pozostaje w dotychczasowym przepływie z referencją.
- **Opcje syntezy:** `generation_options()` / `engine_generation_options()` w `app/server.py` — nie robić referencji opcjonalnej w ogólnej syntezie dialogu; dodać osobną ścieżkę próbkową.
- **Endpoint próbki:** `generate_voice_sample()` i istniejące import/activate/assign/delete w `app/server.py` — wykorzystać bibliotekę i zabezpieczenia, rozszerzyć o tryb projektowania.
- **Stan:** `valid_persisted_state_shape()`, odczyt/migracja `voice_samples` oraz zapisy plików — pola opcjonalne i jawnie walidowane; nie łączyć wersjonowania schematu z wersją jakości audio.
- **Aktywny wzorzec:** `profile_reference()`, `voice_profile_signature()`, `generation_signature()` i snapshot stanu generowania — aktywnym wejściem dialogu pozostaje ścieżka WAV.
- **UI:** `#voiceLibraryView` oraz panele `#voicePatternLibrary`, `#voiceSampleLibrary`, `#voiceSamplesGlobalLibrary` w `web/index.html`; renderowanie i akcje w `web/app.js`; istniejące tłumaczenia PL/EN.
- **Testy:** testy API głosów i sygnatur, walidacja trwałego stanu, testy UI; nowe testy nie mogą wymagać pobierania modelu ani GPU w CI.

## 9. Minimalna weryfikacja przed wydaniem

- Pinned VoxCPM2 generuje WAV projektu bez `reference_wav_path`.
- Projektowanie nie wymaga aktywnego WAV; zwykła synteza dialogów nadal go wymaga.
- Reverb nie udostępnia Voice Design i nadal wymaga WAV oraz poprawnej transkrypcji.
- Nowy kandydat nie zmienia aktywnego profilu, zaakceptowanych ID, wygenerowanych kwestii ani ustawień głosu.
- Kandydat, opis, źródło, tekst i ustawienia przeżywają restart; stary format stanu nadal się wczytuje.
- Wygenerowanie kolejnych wariantów nie uruchamia równoległych operacji modelu.
- Kandydat jest odsłuchiwalny w bibliotece postaci i globalnej; przypisanie do innej postaci nie kopiuje niepotrzebnie WAV.
- Aktywacja wpływa na następne generowanie, a nie zmienia już wygenerowanych nagrań.
- Starsze zaakceptowane pliki pozostają zaakceptowane, nawet jeśli ich podpis generowania różni się od bieżącego profilu.
- Nie można usunąć próbki nadal używanej przez aktywny lub współdzielony profil.
- Aktywacja podczas generowania zachowuje jawnie ustaloną politykę snapshotu i nie powoduje niejednoznacznego źródła.
- Test integracyjny potwierdza, że dialog korzysta z aktywowanego WAV, nie z opisu projektu.

## 10. Poza zakresem

- Generowanie dialogów bezpośrednio z opisu głosu.
- Zastępowanie istniejącego systemu profili, aktywnych wzorców, list próbek, audio z gry albo współdzielenia próbek.
- Automatyczna aktywacja nowego kandydata.
- Automatyczna regeneracja, usuwanie lub cofanie zatwierdzeń istniejących nagrań po aktywacji nowego WAV.
- Równoległe masowe generowanie wariantów.
- Zmiana silnika Reverb-TTS lub jego wymagań transkrypcji.

## Źródła techniczne

- [VoxCPM 2 Usage Guide — Voice Design, audio referencyjne i próbki](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
- [VoxCPM 2 model guide](https://voxcpm.readthedocs.io/en/latest/models/voxcpm2.html)
- [VoxCPM — wydania](https://github.com/OpenBMB/VoxCPM/releases)
