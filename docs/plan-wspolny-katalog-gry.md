# Jedna pracownia nagrań oparta na tekstach gry

**Propozycja zmian.** Analiza obejmuje lokalną wersję roboczą na bazie `15c3fb5`, w tym lokalne zmiany w toku. Opisane dalej ekrany i reguły docelowe są projektem. [Arkusz kontekstów gry](../reports/katalog-gry-konteksty-en-pl.csv) · [Słownik](../GLOSSARY.md) · [Wcześniejszy plan](plan-usprawnienia-pracy.md)

## 1. Decyzja

Zostawić jeden ekran **Kwestie** i wzorować go na obecnej liście dialogów postaci. Usunąć konieczność wyboru między „Dialogi i kwestie postaci” a „Teksty EN2 do nagrania”. Bezimienny, zadania i opisy mają używać tej samej karty, wyszukiwarki, operacji na zaznaczeniu i historii wersji. Różnice wynikają z tego, gdzie gra używa tekstu i jak uruchamia nagranie.

Punktem wyjścia będzie angielski `en_US/dialog.tlk` z tej samej wersji gry co język docelowy, obecnie `pl_PL/dialog.tlk`. Gra wskazuje kontekst. Mody EN i EN2 mogą uzupełnić głosy, przypisania i porównania. Projekt zachowuje poprawki, wybory użytkownika i gotowe nagrania. Po odłączeniu obu modów nadal ma się dać przeglądać teksty gry i odsłuchiwać własne pliki.

**Pierwszy rezultat dla użytkownika** to jeden widok do wyszukiwania i odsłuchu wszystkich źródeł. Przed przełączeniem generowania i eksportu należy porównać wyniki ze starymi ścieżkami. Samo przeniesienie przycisków zostawiłoby rozbieżności w licznikach, głosach i paczkach.

## 2. Co jest faktycznie w projekcie

Odczytano lokalne TLK, indeks KEY i archiwa gry, manifest, stan projektu, źródła modów i nazwy plików. W logu WeiDU są ślady odinstalowania wersji 0.1.2. Brak aktywnego wpisu instalacji nie potwierdza czystości plików. Dane poniżej to stan tej instalacji. Nie przeprowadzano transkrypcji ani sprawdzenia zachowania w uruchomionej grze.

| Co policzono | Wynik | Znaczenie |
|---|---:|---|
| Tabele języków | 11 × 106 854 wiersze | Zgodna długość pozwala porównać indeksy. Zgodność treści i wersji trzeba sprawdzać osobno. |
| Numery z parą EN i PL | 67 541 | Po odrzuceniu pustych i typowych tekstów zastępczych regułą projektu. Zawierają też interfejs, nazwy i wpisy techniczne. |
| Numery tylko z rozpoznanym EN / tylko z PL | 524 / 7 | Pozostawić w raporcie braków, z rozróżnieniem kierunku. |
| Manifest postaci | 14 404 wiersze, 480 profili postaci, 14 303 STRREF | 101 numerów ma więcej niż jeden wiersz. Dla 21 różnych numerów wybór spośród wielu ResRef wynika z kolejności w angielskim TP2. |
| Zatwierdzenia postaci w stanie projektu | 14 361 identyfikatorów, 14 260 STRREF | Zatwierdzenia dotyczą wariantów. Licznik wydania obejmuje też 43 planowe cisze. |
| Odpowiedzi gracza | 43 166 STRREF, 45 088 kontekstów | 43 057 numerów z zatwierdzoną wersją. Wśród nich 2894, który ma pozostać wyłącznie u NPC. 10 numerów współdzielonych z aktorami według reguł katalogu gracza. |
| EN2 w `voices.tra` | 15 971 STRREF | 14 196 wspólnych z manifestem postaci, 1 775 dodatkowych, 107 tylko w manifeście postaci. |
| EN2 na dysku | 15 972 pliki VV i 2 123 pliki VT | VV62170 jest poza TRA. Żaden numer VT nie występuje w tym TRA. 2 121 numerów VT ma parę tekstów EN i PL. |
| Suma różnych numerów postaci, odpowiedzi i TRA EN2 | 59 241 | 58 939 z parą EN i PL. Z 8 602 pozostałych par nie należy robić automatycznej kolejki. |

Reguła porównania użyła [filtra pustych treści](../scripts/build_dialogue_manifest.py) dla obu języków. Rozpoznaje m.in. kropkę, ciągi kropek i niektóre oznaczenia techniczne. Na etapie importu zachować także odrzucone wartości i rozróżnić ciszę, brak przekładu i tekst techniczny. Wśród 78 braków w manifeście postaci są [35 tłumaczeń projektowych i 43 cisze](../translations/pl_PL/dialogue-overrides.json). Odświeżenie TLK nie może ich wymazać.

### Co pomija obecny ekran EN2

Porównywarka zaczyna od `voices.tra` i dopisuje numery postaci. Zasoby gry wskazują dodatkowe miejsca użycia. Poniższe zbiory zawierają unikalne numery w obrębie każdego wiersza. Kolumna VT oznacza obecność angielskiego pliku o takiej nazwie. Nie potwierdza zgodności nagrania ani istnienia wersji polskiej.

| Źródło lokalne | STRREF | Para EN i PL | Plik VT w EN2 |
|---|---:|---:|---:|
| Opisy przedmiotów, oba stany identyfikacji, 730 ITM | 991 | 991 | 904 |
| Opisy czarów, 168 SPL | 98 | 98 | 98 |
| Wpisy dziennika wskazane przez przejścia DLG | 778 | 777 | 777 |
| Treści etapów 125 zadań w BGEE.LUA | 298 | 298 | 298 |
| Opisy bestiariusza z wariantami w BGEE.LUA | 86 | 86 | 86 |
| Punkty do zbadania w 208 obszarach ARE | 322 | 322 | 0 |

**2 187 dodatkowych numerów** ma jednocześnie teksty EN i PL, wskazanie w tych sześciu grupach i brak w trzech dotychczasowych katalogach. Kolejnych **25** ma parę tekstów i angielski VT poza tymi grupami i katalogami. Daje to **2 212 kandydatów do weryfikacji**, w tym możliwe biografie. Nie jest to liczba nagrań koniecznych do wygenerowania. Przykładowo mogą wystąpić niewidoczne przedmioty techniczne, wersje testowe i teksty już udźwiękowione przez grę. Pozostałe 6 390 par zostają do rozpoznania poza domyślną listą produkcyjną.

- 65 numerów występuje w dzienniku i etapach zadań. STRREF 51017 „Lodowy nóż” jest opisem przedmiotu i czaru. Ten sam docelowy VT liczyć raz, pokazywać w obu filtrach.
- W zapisanych kategoriach EN2 jest 320 wpisów „zbadaj”, 102 przywrócone dialogi i 89 innych. Brak zapisanych kategorii dziennika, przedmiotów czy czarów. Dla 318 wpisów „zbadaj” znalazłem punkt ARE. Dwa pozostałe numery 106974 i 106976 wykraczają poza lokalne TLK. ARE wskazują jeszcze 17503, 17511, 34103 i 37259.
- Zasoby VT obejmują 61617 z polską kropką oraz 106894 spoza lokalnego TLK. Dla 52823 jest flaga dźwięku w polskim TLK. Sprawdzić dostępność rzeczywistego zasobu i ochronę oryginału.
- 551 STRREF stanów występuje w więcej niż jednym pliku DLG. Kod DLG jest dobrym filtrem rozmów, a przypisanie rozmówcy wymaga dodatkowego sprawdzenia.

**Jak odtworzyć zestawienie.** W [CSV](../reports/katalog-gry-konteksty-en-pl.csv) jest 2 535 różnych STRREF z sześciu grup, VT i zapisanej kategorii „zbadaj”. Separator to średnik. Przefiltrować kolumnę „Nowy numer z parą EN PL” na „tak”. To wykaz kontekstów, bez kopiowania tekstów i audio. Zbiory powstały z dodatnich referencji ITM 0x50/0x54, SPL 0x50, DLG z flagą 0x10 i polem 0x08, ARE typu 1 z tekstem 0x64 bez flagi braku tekstu oraz statycznych pól `descN` i drugiego argumentu `createEntry` w BGEE.LUA. Identyfikatory tytułów z `createQuest` służą do grupowania. Wykryte powiązania nie dowodzą osiągalności w grze. Opis pól w dokumentacji [DLG](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm), [SPL](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/spl_v1.htm) i [ARE](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/are_v1.htm).

## 3. Audyt aplikacji i układ nawigacji

W [interfejsie](../web/index.html) jest siedem głównych zakładek. Do tego dochodzą odrębne widoki Bezimiennego i EN2. W katalogu `app/` jest 36 plików Python łącznie z `__init__.py`. [Serwer](../app/server.py) ma 14 363 wiersze i 191 deklaracji tras HTTP, [główny skrypt UI](../web/app.js) ma 8 912 wierszy. Problemem przy zmianie zasad jest wielokrotna implementacja tej samej decyzji.

| Dzisiaj | Problem | Docelowe miejsce i zadanie |
|---|---|---|
| Start, podsumowanie, silnik, logi | Liczniki dotyczą różnych zakresów. Szczegóły GPU wypychają listę w dół | Niski pasek projektu z językiem, modelem, kolejką i błędami. Diagnostyka po rozwinięciu |
| Kwestie postaci | [Manifest](../scripts/build_dialogue_manifest.py) wymaga źródeł EN. Tekst angielski i identyfikator wiersza zależą od TRA | **Kwestie** z tekstami TLK. Zachować listę NPC, cztery grupy, filtry i odsłuch |
| Bezimienny | [Osobny katalog](../app/player_responses.py), filtry, generator, wersje i zatwierdzenia. Pomija część braków językowych | **Kwestie → Odpowiedzi gracza**. Rozmówca i warunki wyboru w kontekście. Profil Bezimiennego w Głosach |
| Porównanie EN2 | [Raport](../app/revoiced_coverage.py) zależy od TRA. Brak plików VT w wynikach. Dopasowanie po tekście może udawać własne audio | **Kwestie → Źródła i zgodność** na karcie. Tabela rozbieżności w diagnostyce projektu |
| Ustawienia głosów + Biblioteka głosów | Źródło, próbkę i aktywny głos trudno odróżnić. Zmiana profilu wpływa na wiele kwestii | **Głosy** z widokami „Profile”, „Próbki projektu”, „Źródła gry i modów”. Pokaż właściciela, język i zasięg zmiany |
| Pliki audio | Indeks `audio_library_audio_index` bazuje na LINES. Gracz ma odrębną listę, wynik EN2 jest zapisany jako próbka | **Nagrania** ze wspólnym odsłuchem, akceptacją, wersjami, formatami, konwersją i kontrolą jakości |
| Dubbing hybrydowy | [Osobny proces](../app/hybrid_dubbing.py) wymaga porównania z oryginałem i decyzji użytkownika | **Nagrania → Dubbing hybrydowy**. Zachować narzędzia montażu i odsłuch A/B. Zatwierdzony wynik staje się wersją kwestii |
| Modele lokalne | Instalacja, limity pamięci i ASR konkurują z codziennymi zadaniami | **Ustawienia → Modele i sprzęt**. W pasku pracy tylko wybór zgodnego silnika i link do rozwiązania problemu |
| Budowanie moda | Trzy reguły wyboru audio. Trudno przewidzieć, czego zabraknie | **Wydanie** z jednym wykazem plików, kontrolą kolizji, logiem i historią. Zamiast obsady po lewej zakres wydania |
| Konfiguracja gry, tłumaczenia, wymowa | Polski zaszyty w wielu miejscach | **Ustawienia → Gra i języki / Wymowa / Diagnostyka**. Język projektu widoczny stale |
| Launcher i zgłoszenia błędów | Język menu instalatora niezależny od wymuszonego pl_PL. Przy powtarzanych tekstach nie wystarczy treść zgłoszenia | Wydanie określa język gry, komponenty i nazwy plików. W zgłoszeniu wersja, język, STRREF, ekran, opcjonalnie ResRef i kontekst |

**Nawigacja główna** — Kwestie · Głosy · Nagrania · Wydanie · Ustawienia. Kolejka stale dostępna na pasku. Ukrycie diagnostyki nie zatrzymuje pracy. Zachować bezpośrednie przejścia ze starych zakładek do właściwego filtra lub panelu.

### Widok roboczy na ekranie ze zrzutu

```text
Projekt PST:EE     Angielski → Polski ▾     Drama 3 W4A8 ▾      Kolejka
Kwestie     Głosy     Nagrania     Wydanie     Ustawienia

TREŚĆ                 Szukaj tekstu, STRREF, ResRef lub DLG…   Filtry
Wszystkie             Bez nagrania   Do odsłuchu   Konflikty   Więcej
Dialogi NPC           Zakres wyników · zaznaczone · poza filtrem
Odpowiedzi gracza
Dziennik i zadania    STRREF 427    Dust · DDUST            Zatwierdzone
Przedmioty            Tekst do nagrania w języku projektu
Czary                 ▶ Odsłuch     Głos i podział     Wersje     Edytuj
Bestiariusz           ▸ Oryginał EN, tekst gry PL, źródła i kontekst
Biografie
Badanie otoczenia     STRREF 5045   Kostnica · AR0202       Do nagrania
Do sprawdzenia        Wygląda jakby ktoś był w trakcie przeprowadzania…
                      Narrator       Podgląd wymowy          Generuj
```

Makieta pokazuje układ. Statusy są przykładowe. Zachować obecne ciemne powierzchnie, złoty akcent, typografię, odstępy 8/16/24 px i pola o wysokości co najmniej 36 px.

1. **Po lewej** użytkownik wybiera treść. Dla NPC pojawia się wyszukiwarka obsady i grupy. Dla odpowiedzi pojawia się rozmówca, dla zadań tytuł i etap, dla przedmiotów stan rozpoznania, dla otoczenia obszar. Narrator jest filtrem głosu dla każdej kategorii. Zmiana kategorii czyści niepasujące ograniczenia i pokazuje nadal aktywne filtry.
2. **Na karcie** zawsze widać STRREF, kontekst, tekst do nagrania, głosy, status i właściwe audio. Gdy jest kilka wariantów, pokazać aktywny oraz „Wersje”. Widok porównania pokazuje obok siebie EN gry i język docelowy, poniżej korektę projektu. Oddzielnie dostępne oryginalne audio gry, EN, VV, VT i podobne nagrania z innych numerów. Podpis przy każdym odtwarzaczu wskazuje język i pochodzenie. Dostępne „Wytnij próbkę” i wybór profilu docelowego.
3. **Przy zaznaczeniu** pojawia się pasek z liczbą pozycji, wyborem strony, wszystkich wyników, wyłącznie brakujących, przypisaniem głosu, generowaniem i akceptacją. Masowy wybór domyślnie zastępuje wcześniejszy. „Dodaj do wyboru” robi to jawnie. Zmiana strony i pojedyncze generowanie zachowują zaznaczenie. Przy zmianie filtrów wskazać ukryte zaznaczenia i pozwolić działać tylko na widocznych wynikach. Przed startem pokazać ile pozycji gotowych, pomijanych i dlaczego.
4. **Jeden filtr** zasila liczniki, strony, zaznaczenie, kolejkę i eksport z listy. Wyszukiwanie `STRREF 5`, `5` i `#5` jest dokładne. Obsłużyć też DLG, ResRef, treść oryginalną, docelową i poprawioną. Filtry dodatkowe obejmują budowę wypowiedzi, mówcę, język, model, ochronę oryginału, niezgodność, brak tekstu i format. „Bez nagrania projektu” nie znika przez samą obecność angielskiej referencji albo podobnej kwestii. Osobno „Bez żadnego audio w tym języku” i „Brak wersji dla modelu”.
5. **Powrót do pracy** zachowuje filtry, numer strony, pozycję przewijania i niezapisane zmiany. Strona ma pole „Idź do” i Enter. Dla wąskich ekranów panel treści otwiera się przyciskiem, karta przechodzi w jedną kolumnę, a odtwarzacze i działania zajmują osobne wiersze. Obsługa klawiaturą i etykiety tekstowe pozostają dostępne. Sprawdzić makietę na 1256, 1024, 760 i 390 px przed podmianą UI.

### Przykładowa praca

- **GFSUPE** — jedno wyszukanie pokazuje 38 numerów stanów rozmówcy i 131 różnych odpowiedzi gracza w tym DLG. Użytkownik może przełączyć „Rozmowa” na „Tylko rozmówca”, wybrać głos dla wypowiedzi w cudzysłowie i odsłuchać próbę. Nie przypisywać tej postaci do odpowiedzi gracza ani całej narracji.
- **Znajdź Faroda** — tytuł 37696 grupuje teksty 39732 i 39733. Każdy etap ma własny odtwarzacz i status. Tytuł pozostaje etykietą, dopóki gra nie oferuje dla niego odczytu.
- **STRREF 427** — główny odsłuch to Dust, DU0427V. Dustfem z numerem 1206 ma podobną treść i trafia do porównania. Zachować osobne przypisania.
- **STRREF 2844** — pokazać angielski tekst gry, polską kropkę, tłumaczenie projektu i nagranie Dak’kona. Nie uruchamiać ponownej syntezy przy imporcie.
- **STRREF 2894** — pokazać kontekst DHBDYGRD oraz odwołanie z DMATTER. Obowiązuje decyzja użytkownika „Tylko NPC, Hbdygrd”. Wersja gracza pozostaje w historii, wyłączona z kolejki i wydania.

## 4. Jak połączyć dane bez utraty przypisań

| Poziom | Co identyfikuje | Reguła |
|---|---|---|
| Wydanie gry i zestaw źródeł | Wersję instalacji, bazę oraz dodatki | Zachować odcisk plików i pochodzenie. Rozpoznać różnice między bazą a zmodyfikowaną instalacją |
| Tekst gry | Zestaw źródeł, STRREF i język | Zachować surowe brzmienie, flagi i oryginalny ResRef. Zestawić EN i język docelowy po STRREF w obrębie zgodnej bazy |
| Kontekst użycia | Typ zasobu, kod, pole, stan lub przejście, STRREF | Jeden numer może należeć do wielu ekranów i rozmów. Zachować warunki i warianty |
| Kwestia do nagrania | Stały identyfikator projektu, język docelowy i zgodne użycia | Pozwala udostępnić jedno nagranie kilku użyciom albo zachować różne wykonania. Nie wyliczać ID z edytowalnego tekstu czy głosu |
| Plan głosów | Kolejność fragmentów, profile, korekty, wymowa, pauzy | Identyczny podgląd w karcie, generowaniu pojedynczym, partii i sprawdzaniu aktualności |
| Wersja audio | Nagranie, tekst, plan, model, język, przebieg, źródło i ocena | Zatwierdzenie dotyczy konkretnego wykonania. Warianty WAV, FLAC i OGG zachowują związek z nim |
| Cel wydania | Mechanizm odtworzenia, komponent, ewentualny zapis TLK, ResRef, plik | Wykryć sprzeczne zapisy TLK i kolizje plików we wszystkich wybranych komponentach |

### Reguły scalania

- **Jedna karta** przy zgodnym tekście, użyciu, głosie i przeznaczeniu. Dołączać informacje z wszystkich źródeł. Różne konteksty widać jako listę. Przy różnych wykonaniach pokazać warianty i wybrany do gry. Podstawowe liczniki opisują kwestie do nagrania. Dodatkowe opisują unikalne STRREF, użycia, wersje i pliki.
- **Pierwszeństwo** ma udokumentowana decyzja użytkownika dla danego kontekstu i języka. Potem zgodne powiązanie ze źródłem gry, dalej zatwierdzone mapowanie projektu. EN i EN2 mogą proponować mówcę. Rozbieżności lub kilku możliwych właścicieli wymagają decyzji. Zachować historyczny wybór TP2 jako jawne przypisanie importowane ze wskazaniem jego źródła.
- **Podobna treść** służy do wyszukiwania. Normalizacja bez interpunkcji może zgubić podział ról. Nie przenosić automatycznie zatwierdzeń, głosu ani pliku między STRREF. Użytkownik może odsłuchać i jawnie powiązać zgodną wersję. Wcześniejszy lokalny audyt z 26.12.2026 wykazał 1 555 wpisów z wieloma kandydatami.
- **Wyjątki** — zasób ROBTEST odseparować od rzeczywistych dialogów, np. 166 to nazwa przedmiotu. Zachować blokady zmiennych i możliwość ręcznej kontroli. Treści spoza lokalnego TLK oznaczać jako wymagające zgodnej wersji gry lub moda. Brak dopasowania nie jest ciszą. Nie usuwać dawnych decyzji po aktualizacji gry.
- **Napisy i głos** — domyślnie tekst docelowy pochodzi z TLK. Zachować kolejność „korekta użytkownika → tłumaczenie projektu → TLK”. Brak tłumaczenia udostępnia edytor z EN. Propozycja tłumaczenia ma osobny status do akceptacji. Oddzielić zmianę napisu w grze od korekty wymowy. Przy edycji wspólnego napisu pokazać wszystkie dotknięte użycia.
- **Starsze pliki** — zachować mapę dawnych ID pozycji TRA, numerów gracza, identyfikatorów próbek EN2, ścieżek i zatwierdzeń. Przypisać istniejące polskie dane do `pl_PL` po weryfikacji pochodzenia. Braki i niejednoznaczności trafiają do raportu. Żadnego automatycznego kasowania, przenoszenia ani generowania na etapie importu.

### Głosy, synteza i języki

1. Wspólny podział oparty na [voice_segments.py](../app/voice_segments.py). Obecnie EN2 ma oddzielne wyrażenie regularne w `revoiced_speech_segments`. Obsłużyć cudzysłowy języka docelowego, wyjątki postaci, m.in. Vhailora, niedomknięte cytaty i ręczną korektę fragmentów. Budowę tekstu określać niezależnie od tego, czy tę samą barwę wybrano dla dwóch ról.
2. Domyślna reguła użytkownika pozostaje wspólna. Poza cudzysłowem czyta Narrator, w cudzysłowie wybrana postać, dla odpowiedzi gracza domyślnie Bezimienny. Brak pewnego mówcy dla cytatu wymaga przypisania. W dzienniku i biografiach można jawnie ustawić głos całego wpisu lub grupy. Nazw w cudzysłowach wewnątrz opisów nie traktować bez kontroli jako nowej postaci. Wyjątki i źródło przypisania pokazać przed generowaniem.
3. Lista, kolejka i eksport korzystają z tych samych statusów. Oddzielne pola opisują dostępność tłumaczenia, oryginał gry, plik projektu, zgodność tekstu, decyzję o zatwierdzeniu i gotowość do gry. „Zatwierdzone, zmieniono profil” nadal dopuszcza zatwierdzone wykonanie. Zmiana tekstu do wypowiedzenia, języka lub niezgodność mówcy wymaga przeglądu, zachowuje wcześniejszą ocenę i pokazuje przyczynę.
4. Kolejka na serwerze przechowuje skład partii, wersje ustawień i stan każdej pozycji. Przed startem użytkownik widzi brakujące profile, blokady, liczbę fragmentów i planowane ponowne nagrania. Po przerwaniu wznowienie obejmuje niedokończone pozycje. Zmiana filtra nie zmienia uruchomionej partii. Grupować pracę zgodnie z możliwościami silnika, ograniczyć jednoczesne obciążenie GPU i składać długie wypowiedzi z fragmentów bez trzymania całej partii w RAM.
5. Rozdzielić język interfejsu, źródłowy EN, język dubbingu i język próbki. W [server.py](../app/server.py) zmienić m.in. `voice_instruction`, ścieżkę tłumaczeń, konfigurację ASR/TTS, sygnatury i eksport. W [game_voices.py](../app/game_voices.py) i [game_voice_mapping.py](../app/game_voice_mapping.py) uwzględnić zasoby danego języka i stałe ID postaci niezależne od nazw PL. Zastosować jawne kodowanie awaryjne per język, oznaczać błędy dekodowania.
6. Profile barwy mogą być współdzielone świadomie. Osobno przechowywać transkrypcje, reguły wymowy, ustawienia akcentu, wersje, akceptacje, oryginalny dubbing, wykluczenia, cache i wydania dla każdego języka. Obsługę języków pokazywać osobno dla modelu i ASR. Obecność TLK nie gwarantuje obsługi przez syntezator. Pierwsza próba dodatkowego języka może objąć `de_DE` na zgodnym silniku.

## 5. Jeden plan wydania, różne sposoby odtworzenia

**Naprawione: „Zbadaj”** wymaga dźwięku przypisanego we wpisie TLK. Eksport kategorii `examine` tworzy teraz `STRING_SET` z polskim tekstem i ResRef `VT<STRREF>`, którego oczekuje hook Forever. Zwykłe kategorie read-aloud nadal korzystają z bezpośredniego odczytu `VT` w Lua i nie tworzą zbędnych przypisań TLK. Kod źródłowy Forever jest przypięty do [commita e540cfc](https://github.com/b5635/pst-ee-forever/tree/e540cfc54b4a62ce65e7140ebf430500e7c4a8a8). Nadal trzeba potwierdzić kliknięcie punktu „Zbadaj” w grze po instalacji paczki.

| Kontekst | Docelowy sposób wydania | Kontrola |
|---|---|---|
| NPC oraz potwierdzony dodatkowy dialog | Tekst z ResRef w TLK przez WeiDU, plik w override | Jeden wynik dla jednego wpisu TLK. Zachować aliasy długich nazw i ochronę oryginału |
| Odpowiedź Bezimiennego | Zasób PN + sześć cyfr szesnastkowych, mapowanie do rzeczywistej odpowiedzi | Nie nadpisywać dźwięku NPC pustym wpisem. Potwierdzić znaczenie markera, kliknięcia i skróty w grze |
| Punkt „Zbadaj” | `STRING_SET` przypisuje TLK dźwięk `VT<STRREF>` i polski tekst | Potwierdzić obszar, kliknięcie, przerwanie przy dialogu i działanie bez pozostałych tekstów ekranowych |
| Dziennik, zadanie, biografia, bestiariusz, przedmiot, czar | VT + dziesiętny STRREF zgodnie z [obsługą ekranów](https://github.com/b5635/pst-ee-forever/blob/e540cfc54b4a62ce65e7140ebf430500e7c4a8a8/src/modules/voice/text_voice_lua.cpp) | To samo VT może wystąpić w kilku kontekstach. Potwierdzić indeks, wariant tekstu i dostępność odtwarzania na danym ekranie |
| Nieznany, testowy lub przywrócony bez zasobu | Widoczny w raporcie i ewentualnie w odsłuchu roboczym | Wydanie dopiero po ustaleniu właściwego kontekstu i wymaganych dodatków |

**Przykład ryzyka** — 27608 jest równocześnie odpowiedzią gracza „Mam kilka innych pytań…” i numerem przekazanym w `createEntry(60565, 27608, …)`. Istnieje też VT27608. Wymaga sprawdzenia treści w grze. Obecne wyłączenie wszystkich numerów gracza z eksportu EN2 pomija takie sytuacje. Różne mechanizmy PN i VT mogą współistnieć, lecz samo istnienie plików nie rozstrzyga poprawności użycia.

[Skrypt odpowiedzi](../app/nameless_preview.py) traktuje `marker` jak STRREF i zaraz po rozpoczęciu dźwięku przekazuje kliknięcie do gry. Nie gwarantuje to kolejności NPC → gracz → NPC. Osobno potwierdzić mapowanie i oczekiwanie na koniec nagrania. Sprawdzić 65604 → 65605 → 65608, dwa identyczne teksty odpowiedzi, wybór cyfrą, głośnik, wyjście z dialogu i przełącznik numerów. Do potwierdzenia oznaczać funkcję jako eksperymentalną.

### Zasady kreatora i instalatora

- Dzisiaj dla aktywnych NPC wystarczy bieżące lub zatwierdzone audio. Gracz wymaga właściwego silnika, zgodnego tekstu i akceptacji. EN2 korzysta z ostatniej zaakceptowanej próbki niezależnie od modelu. Brak raportu EN2 potrafi dać pustą listę bez komunikatu.
- Proponowany domyślny wybór to zatwierdzona wersja wskazana do wydania, dalej aktywna zatwierdzona, następnie ostatnia zgodna zatwierdzona dla danej kwestii. Preferencja modelu i ograniczenie do konkretnej partii są odrębnymi opcjami. Jeżeli ograniczenie pomija nagrania, pokazać ich liczbę i listę. Pokazać różnice względem dotychczasowej polityki NPC przed zmianą domyślnej reguły.
- Wyliczyć raz i zamrozić listę wraz z wersją tekstu, plikiem, językiem, komponentem i powodem każdego pominięcia. Podgląd, liczniki, TP2, archiwum, raport i launcher korzystają z tej samej listy. Zmiana pliku w trakcie budowy wymaga ponownego sprawdzenia. Rozróżniać „brak danych”, „0 wyników”, „pominięte” i „blokuje wydanie”.
- Akceptacja dotyczy nagrania. Zgodny OGG od tej wersji ma pierwszeństwo, jeśli spełnia parametry gry. Inaczej użyć źródła i przekonwertować raz. Sam czas pliku i nagłówek OggS nie potwierdzają pochodzenia. Sprawdzać relację źródło–wariant i parametry, zachować właściwe dla gry rozszerzenie WAV.
- Utrzymać dotychczasowe zakresy pełne, same postacie i sam gracz wraz z ich numeracją. Dodać jawny wybór tekstów ekranowych w pełnym wydaniu. Zachować kolejność i identyfikatory istniejących komponentów. Zbudować mapę starych wydań i przekazywać jawne numery do [launchera](../launcher/resources/app.js). Uzgodnić język w TRA, TP2, sprawdzaniu folderu, `--use-lang`, instrukcji ręcznej i historii. Nie mieszać aktualizacji różnych języków.
- Uwzględnić wspólny folder override. Pierwszy wariant wielojęzyczny zakłada jeden aktywny dubbing na instalację, z kontrolowaną zmianą i odinstalowaniem. Przy odczycie dodatkowym sprawdzić zgodność gry, dołączenie runtime, kopie istniejących plików, licencje i źródła. Osobno raportować zawartość ZIP bez launchera i obecność bibliotek DLL. Procent instalacji wynika z ukończonych etapów, przy braku danych z WeiDU pokazać operację, czas i aktualizowany log.

## 6. Podział odpowiedzialności i wydajność

Proponowana organizacja wewnątrz obecnej aplikacji Python i JavaScript. Zachować FastAPI, istniejące silniki, proces budowania i motyw UI. Wydzielać kod przy przełączaniu kolejnych funkcji. Dawne trasy przez okres przejściowy powinny wywoływać tę samą logikę co nowy widok.

| Moduł docelowy | Odpowiedzialność | Punkt startowy |
|---|---|---|
| `catalog/sources` | Odczyt TLK, KEY/BIFF, DLG, CRE, ITM, SPL, ARE i danych menu. Osobno nakładki EN, EN2, VV i VT | [budowanie manifestu](../scripts/build_dialogue_manifest.py), [gracz](../app/player_responses.py), [porównanie](../app/revoiced_coverage.py) |
| `catalog/contexts` | Wykaz użyć, wiarygodność przypisania, rozbieżności, zgodność z instalacją, decyzje użytkownika | [mapowanie](../app/game_voice_mapping.py), wyjątki serwera |
| `catalog/query` | Wspólne filtry, sortowanie, liczniki, strony i zaznaczanie po identyfikatorach | [zapytania](../app/dialogue_query.py), filtry gracza i EN2 |
| `speech` | Segmenty, profile, reguły językowe, wskazówki aktorskie i podgląd tekstu do syntezy | [podział głosów](../app/voice_segments.py), [synteza](../app/dialogue_synthesis.py), [słownik PL](../app/polish_lexicon.py) |
| `jobs` | Trwałe zadania, postęp, zasoby modeli, zatrzymanie i wznowienie | Generatory serwera, pętla EN2 z przeglądarki, kolejka hybrydowa |
| `recordings` | Wersje, pochodzenie, jakość, konwersja, aktywacja, blokada usunięcia używanych plików | [status](../app/audio_status.py), [pliki](../app/audio_storage.py), [wersje modeli](../app/model_audio_storage.py), [hybrydy](../app/hybrid_dubbing.py) |
| `release` | Reguły wydania, kolizje, wybór pliku, formaty TLK/PN/VT, raport zgodności, wariant instalatora | [proces kompilacji](../app/package_worker.py), funkcje `package_*` i `write_*` z serwera |
| `web/` | Warstwa wspólna filtrów, karty, odtwarzacza, wyboru stron i zaznaczeń. Osobne panele szczegółów kontekstu | [app.js](../web/app.js), [index.html](../web/index.html), [style wspólne](../web/styles.css), [tłumaczenia](../web/i18n.js) |

**Kontrakt listy.** Jedno zapytanie określa język, typy treści, kontekst, głos, filtr audio, tekst i porządek. Zwraca numer rewizji, wyniki, liczniki i przyczyny blokad. Zaznaczenie wszystkich tworzy po stronie serwera zbiór ID z tej samej rewizji. Dodanie do kolejki przyjmuje ten zbiór z wyłączeniami. Przy zmianie danych pokazać różnice przed rozpoczęciem. Szczegóły historii i odtwarzacze pozostałych wersji pobierać na żądanie.

**Magazyn i szybkość.** Na początek proponuję lokalny, odbudowywalny indeks SQLite obok istniejących danych. Trzymać w nim powiązania i stan plików bez kopiowania audio. Zmiany użytkownika pozostają w obecnych plikach aż do sprawdzenia migracji. Następnie jeden właściciel zapisu dla każdego typu danych, transakcje dla decyzji i zadań, osobna kopia danych nieodtwarzalnych. Przebudowa indeksu nigdy nie kasuje wyborów użytkownika. Przy zmianie jednego nagrania odświeżyć tylko zależne wyniki.

- Dzisiaj widok i masowe zaznaczanie EN2 oddzielnie budują dopasowania tekstów i przeglądają katalog. Część indeksów audio jest już buforowana. Ponownie wykorzystać te mechanizmy, ograniczyć przeliczanie do zmienionych danych i przenieść paginację przed przygotowanie odtwarzaczy.
- Start pokazuje ostatni spójny widok z datą. Indeksowanie w tle ma etapy, postęp i możliwość ponowienia. W trakcie skanowania brak danych wyświetlać jako „Sprawdzam”, nie jako zero plików. Podczas szybkich zmian filtra wyświetlić wyłącznie rezultat ostatniego zapytania.
- Najpierw zmierzyć zimny start, czas do pierwszej użytecznej listy, p50/p95 filtrowania, zaznaczenia wszystkich, gotowości wydania i szczyt RAM. [Starsze pomiary](plan-application-performance.md) dotyczyły mniejszego zakresu. Proponowane cele dla rozgrzanego indeksu na tej maszynie to p95 poniżej 300 ms dla pierwszych 50 wyników i poniżej 1 s dla zaznaczenia całego filtra. Są to cele do pomiaru.
- Rozważyłem samo połączenie widoków, jednorazową wymianę magazynu oraz stopniowe wdrażanie wspólnego indeksu. Pierwsze utrzymuje różne reguły wykonania. Drugie utrudnia wycofanie zmian przy dziesiątkach tysięcy nagrań. Trzecie pozwala wykryć różnice przed zmianą danych.

## 7. Kolejność wdrażania

| Etap | Zakres | Warunek zakończenia |
|---|---|---|
| 0. Zabezpieczenie projektu | Kopia stanu, profili, korekt, metadanych i nagrań. Lista kontrolna plików. Zapis dotychczasowych wyników dla trzech zakresów wydania. Osobno zdiagnozować „Zbadaj” i kliknięcie gracza | Odtworzenie kopii na oddzielnej ścieżce, znane wyjątki i lista różnic. Można wrócić do wcześniejszego widoku |
| 1. Katalog tylko do odczytu | EN + PL z gry, konteksty, indeks plików VV/VT, powiązania dotychczasowych ID i raport braków. Wczytywanie danych skryptów bez ich wykonywania | Każdy dawny identyfikator ma przypisanie lub opisany konflikt. Bez EN/EN2 nadal widać treści gry. Zgadzają się liczby na tej samej migawce |
| 2. Pierwszy wspólny ekran | Jedna karta, wyszukiwarka, kategorie, filtrowanie DLG, głosy i odsłuch istniejących wersji. Osobny tryb porównania w szczegółach | 427, 2844, 2894, 5045, 5389, 39732 i 51017 da się odnaleźć i wyjaśnić z jednego widoku. Wyszukiwanie i zaznaczenie dają ten sam zbiór na każdej stronie |
| 3. Wspólny zapis nagrań | Import powiązań i akceptacji. Wspólna biblioteka, odtwarzacz, konwersja i wybór wersji. Oddzielić próbki od wyników syntezy | Każda wcześniejsza wersja pozostaje dostępna lub ma szczegółowy raport braku. Aktywacja OGG i powrót do WAV zachowują ocenę tej samej wersji |
| 4. Generowanie | Jeden plan głosów, reguły języka, kolejka serwerowa, podgląd wymowy, przerwanie i wznowienie | Partia NPC + gracz + dziennik + przedmiot zachowuje głosy, wyniki i zaznaczenie po ponownym otwarciu. Nie powtarza ukończonych zadań |
| 5. Wydanie i gra | Wspólny plan paczki, stabilne numery WeiDU, TLK/PN/VT, kontrola oryginałów, zgłoszenia i launcher | Podgląd, archiwum i instalator zgadzają się co do plików i komponentów. Każda różnica względem etapu 0 wyjaśniona. Próba w kopii gry, aktualizacja oraz odinstalowanie |
| 6. Kolejny język i porządki | Próba pełnej ścieżki drugiego języka. Usunięcie starych widoków i powielonych procedur po osiągnięciu zgodności. Aktualizacja instrukcji PL/EN, API, pomocy i historii migracji | Zmiana języka i powrót do PL nie zmieniają tekstów, zatwierdzeń ani plików PL. Zgodność potwierdzona na obu ścieżkach |

### Co sprawdzić przed wyłączeniem starych modułów

- REST i UI — spójność między filtrem, podsumowaniem, zaznaczeniem i kolejką. Pusta lista, brak przekładu, ukryte zaznaczenie, przełączenie modelu, ostatnia strona, odłączenie EN2, błędy odczytu i przerwanie skanowania.
- Dane — 101 powtarzanych numerów NPC, różne osoby o takim samym tekście, 10 wspólnych numerów gracza, 35 tłumaczeń, 43 cisze, 112 zapisanych decyzji zastąpienia oryginału, historyczne wersje oraz ręczne przypisania i wykluczenia.
- Głos — narracja, dialog, tekst łączony, różne cudzysłowy, długi tekst, zmienne, liczby i opisy statystyk. Porównać tekst wyświetlany, tekst faktycznie wysyłany do TTS i odsłuch. ASR wskazuje kandydatów do kontroli, decyzję o akceptacji zachowuje użytkownik.
- Gra — pełny mod, same postacie, sam gracz, z launcherem i ręcznie. Sprawdzić oryginalny głos, sekwencję rozmowy, zadanie przed i po zmianie stanu, dziennik, biografię, oba stany przedmiotu, czar, opis bestiariusza, punkt na mapie i przerwanie czytania. Potwierdzić działanie skrótu lub przełącznika STRREF niezależnie od języka.
- Wycofanie — przed przełączeniem zapisu porównać starą i nową listę na tych samych danych. Po przełączeniu dziennik zmian lub eksport zgodności musi umożliwić zachowanie nowej pracy przy powrocie do starego systemu.

**Pierwszy zakres wdrożeniowy** obejmuje etapy 0–2. Po nim użytkownik zobaczy pełniejszy katalog i posiadane nagrania w jednym miejscu. Następny etap można rozpocząć po rozliczeniu wszystkich zgubionych, powielonych i niejednoznacznych identyfikatorów.
