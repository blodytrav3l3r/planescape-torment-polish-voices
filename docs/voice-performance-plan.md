# Plan: ekspresja i jakość polskiego dubbingu

**Status:** realizacja MVP trwa; kierunek aktorski per segment, domyślne wskazówki z angielskiej narracji oraz znaczniki stylu dla fragmentu tekstu wdrożone. Warianty TTS i dalsze etapy pozostają do realizacji; bez zmian w silnikach ani wagach modeli.
**Zakres:** sterowanie wykonaniem pojedynczych kwestii, dobór próbek referencyjnych, warianty do odsłuchu i kontrola wymowy.
**Zasada:** jeśli użytkownik nie wybierze dodatkowych ustawień, aplikacja generuje dokładnie tak jak dotychczas.

## Cel

Ułatwić uzyskiwanie polskich kwestii, które brzmią naturalnie, czytelnie i pasują emocjonalnie do sceny, zachowując rozpoznawalną barwę postaci. Użytkownik ma móc wskazać intencję wypowiedzi, porównać bezpiecznie kilka wykonań i zachować najlepsze.

Nie zakładamy, że większa liczba kroków lub nowy suwak sam poprawi realizm. Efekt zależy głównie od jakości referencji, sposobu sterowania właściwego dla silnika, polskiego tekstu i odsłuchu.

## Stan obecny

- **VoxCPM2:** profile mają ustawienia tonu, barwy i stylu. Aplikacja buduje z nich instrukcję sterującą dla trybu controlled. Tryb faithful przekazuje referencyjny WAV i jego transkrypcję, aby lepiej zachować wykonanie; instrukcje aktorskie nie powinny być traktowane jako gwarantowane w tym trybie. Domyślne instrukcje zawierają też wymowę i zachowanie barwy.
- **Reverb-TTS:** synteza polskiego tekstu działa z próbką i dokładną transkrypcją źródła. Aplikacja udostępnia kroki, tempo i remasking. Model nie ma niezależnej kontroli emocji ani stylu; wykonanie i warunki nagrania referencyjnego wpływają na wynik.
- **Biblioteka głosów:** przechowuje próbki per postać i globalnie, z aktywacją, odsłuchem oraz opisem/transkrypcją w przypadku Voice Design. Próbki nie mają jeszcze formalnych oznaczeń emocji ani selekcji kilku referencji według emocji.
- **Dialogi:** karta pokazuje tekst i nagranie, a kwestie mogą być dzielone na segment Narratora i postaci. Chronione nagrania dubbingowe są osobnym źródłem i wymagają jawnego zezwolenia AI na zastąpienie.
- **Tekst:** aplikacja oczyszcza tekst wejściowy; pakiet Reverb normalizuje tekst i transkrypcję domyślnie. Istniejące oznaczenia, próbki i profile nie mają słownika wymowy dla nazw własnych projektu.

| Funkcja | Stan | Plan |
|---|---|---|
| Voice Design bez WAV | Jest dla VoxCPM2; osobny plan opisuje generowanie i bibliotekę kandydatów. | Nie dublować. |
| Segmenty Narrator / postać w cudzysłowie | Są wyznaczane przez obecną segmentację kwestii. | Dodać sterowanie do konkretnego segmentu; obsłużyć powtórne segmenty tej samej postaci. |
| Profile jakości i stylu | Są per postać. | Zachować jako ustawienia bazowe; doprecyzować pierwszeństwo instrukcji dla pojedynczej kwestii. |
| Wersje audio | Biblioteka audio zarządza wersjami plików po konwersji. | Nie używać ich automatycznie jako magazynu wielu wykonań TTS. |
| Akceptacja i zgodność podpisu | Zatwierdzenie użytkownika jest osobne od zgodności pliku z bieżącym profilem; zatwierdzony starszy plik może pozostać dopuszczony do paczki. | Zachować tę semantykę i jawnie pokazywać, że zaakceptowany plik powstał z wcześniejszych ustawień. |

## Decyzje projektowe

1. Nie zmieniamy modelu, wag, wersji zależności ani domyślnego zachowania syntezy w ramach tej pracy.
2. Instrukcja aktorska jest metadanymi generowania przypisanymi do segmentu kwestii; nie modyfikuje polskiego tekstu dialogu ani plików moda.
3. Sterowanie emocją tekstem stosujemy do VoxCPM2 w trybie controlled. W trybie faithful pokazujemy, że priorytetem jest zachowanie wykonania z referencji.
4. Dla Reverb emocję uzyskujemy przez świadomy dobór referencji niosącej podobne wykonanie. Nie wysyłamy do modelu fikcyjnych instrukcji emocjonalnych.
5. Brak wskazanej emocji oznacza dotychczasowe zachowanie. Domyślne wartości nie zmieniają się.
6. Warianty generujemy sekwencyjnie, tylko na żądanie. Żaden wynik nie nadpisuje po cichu aktywnego pliku ani zatwierdzonego nagrania.
7. Chroniony dubbing pozostaje wyłączony z generowania, chyba że użytkownik jawnie włączy zastępowanie dla danej kwestii.
8. MVP nie wymaga alternatywnych próbek Reverb, słownika wymowy ani automatycznej analizy sygnału. Każde z nich trafia do późniejszego, osobno mierzonego etapu.

## Planowane zmiany

### 1. Kierunek aktorski na karcie kwestii

Dodać zwijany panel „Wykonanie głosu” w karcie dialogu. Panel ma zawierać:

- wybór intencji: neutralnie, radośnie, smutno, gniewnie, przestraszenie, ironicznie;
- wybór sposobu mówienia: szept, podniesiony głos, spokojnie, stanowczo;
- opcjonalną krótką instrukcję własną z limitem długości;
- wyraźny podgląd tego, do którego segmentu i postaci odnosi się ustawienie;
- akcję przywrócenia neutralnego/domyślnego wykonania.

Każda wartość jest przypisana do stabilnej tożsamości segmentu: identyfikatora kwestii, roli/mówcy i kolejności segmentu. Przy zmianie tekstu polskiego lub granic cytatu aplikacja nie może po cichu zastosować starej instrukcji do innego fragmentu; ma ją oznaczyć do sprawdzenia albo zresetować zgodnie z migracją.

Pierwsza wersja nie dodaje wielu suwaków intensywności i tempa. Używa krótkich, testowanych szablonów instrukcji; użytkownik może je nadpisać krótkim opisem. Unikamy długich, sprzecznych promptów.

Instrukcja per kwestia uzupełnia, a nie kasuje ustawienie profilu. Kolejność składania dla controlled: instrukcja bazowa postaci, wybrana intencja, krótka instrukcja własna. Neutralna wartość nie dodaje nowego tekstu sterującego. Walidacja limituje długość i odrzuca puste/sprzeczne pola. W faithful informujemy, że wykonanie ma pierwszeństwo nad instrukcją i nie obiecujemy zmiany emocji.

Jeśli karta zawiera Narratora i postać, każda instrukcja dotyczy konkretnego segmentu mowy. Generowanie AI obu segmentów pozostaje obecnym wyborem; plan nie łączy ani nie rozdziela audio inaczej.

Wskazówki z angielskiej narracji mogą być stosowane automatycznie tylko dla jednoznacznych, pobliskich czasowników wykonania (np. „whispers”, „shouts”, „hisses”) i tylko wtedy, gdy podział ról Narratora/postaci w EN i PL jest zgodny. Są domyślnie aktywne; ręczne ustawienie segmentu ma pierwszeństwo. Niejednoznaczne opisy, takie jak sam śmiech, nie są mapowane na emocję.

W kontrolowanym VoxCPM2 użytkownik może oznaczyć fragment polskiego tekstu sparowanymi znacznikami, np. `<szept>fragment</szept>`. Aplikacja syntezuje oddzielnie fragmenty o różnych stylach i składa audio. Znaczniki są metadanymi lokalnymi: nie trafiają do tekstu `.tra`. Nie działają w Reverb ani trybie faithful; przy zmianie silnika trzeba usunąć je albo wrócić do obsługiwanego trybu.

### 2. Dobór próbki referencyjnej według emocji

Rozszerzyć istniejącą bibliotekę próbek o opcjonalne, opisowe etykiety wykonania, np. „neutralna”, „gniewna”, „spokojna”, „przestraszona”. Etykieta nie jest automatycznym rozpoznaniem emocji.

- Zachować jeden aktywny głos bazowy dla postaci.
- Pozwalać przypisać dodatkową próbkę jako alternatywną referencję dla określonej intencji, bez zmieniania bazowego aktywnego głosu.
- Przy Reverb pokazać wymagany język i dokładną transkrypcję wybranej referencji; stan potwierdzenia pozostaje obowiązkowy.
- Przy VoxCPM2 próbka nadal służy do zachowania tożsamości głosu, a tekstowa instrukcja kieruje wykonaniem.
- Bez oznaczonej próbki Reverb używa obecnej aktywnej referencji.
- Nie zmieniać głosu automatycznie na podstawie klasyfikatora emocji. Wybór pozostaje widoczny i możliwy do ręcznej korekty.

### 3. Warianty audio i wybór najlepszego wykonania

Dodać do generowania wybranych kwestii tryb „Utwórz warianty TTS do porównania” (domyślnie 2, limit konfigurowalny w bezpiecznym zakresie). Generować kolejno, nie równolegle. Reverb dostaje jawne, zapisane ziarno dla wariantu; VoxCPM2 używa ziarna tylko jeśli przypięta wersja API je obsługuje.

- Odtwarzacze wariantów są obok siebie z tym samym tekstem, postacią i etykietą emocji.
- Użytkownik wybiera „Zachowaj jako wersję” lub odrzuca wariant.
- Przed UI sprawdzić kontrakt istniejących markerów aktywnego audio. Kandydat TTS musi mieć własny, jawny cykl życia i nie może być pomylony z wersją WAV/OGG po konwersji. Jeśli obecny model danych nie rozróżnia kandydata od aktywnego audio, dodać osobny rekord wersji dialogu.
- Dopiero jawna akcja może ustawić wybrany wynik jako bieżący. Poprzedni plik pozostaje dostępny do przywrócenia.
- Gotowość paczki sprawdza wyłącznie jawnie wybrany plik bieżący; kandydaci do odsłuchu nigdy sami nie trafiają do paczki.
- Interfejs pokazuje postęp każdej kolejnej próby i pozwala przerwać kolejne warianty bez utraty już utworzonych.

### 4. Słownik wymowy projektu

Dodać osobny panel w ustawieniach głosów z parami „tekst w dialogu → zapis do wymowy”. Dotyczy wyłącznie tekstu przekazywanego do syntezy.

- Obsługiwać nazwy własne, imiona, skróty i problematyczne odmiany.
- Pokazać podgląd tekstu przed i po zastosowaniu reguł.
- Stosować słownik konsekwentnie dla preview, pojedynczej kwestii i generowania zbiorczego.
- Nie wprowadzać automatycznego polskiego IPA ani ręcznego przepisywania wszystkich dialogów fonetycznie.
- Zmiana słownika zmienia podpis generowania dla przyszłych plików, ale nie unieważnia ani nie kasuje istniejących zaakceptowanych audio. Karta i raport paczki pokazują osobno, że zaakceptowany plik używa poprzedniej wersji słownika. Zachować obecną semantykę ręcznego zatwierdzenia nawet wtedy, gdy plik ma starszy podpis.

### 5. Kontrola jakości referencji i wyników

Biblioteka ma podpowiadać przy dodawaniu referencji: jedna osoba, czysta mowa bez muzyki, dokładna transkrypcja dla Reverb, bez długich ciszy i przesterowania. Dla Reverb zalecany punkt startu to czysty fragment 3–10 sekund; dłuższe referencje nie są automatycznie lepsze.

Po wygenerowaniu pokazać checklistę odsłuchu:

- czy wymowa jest poprawna;
- czy emocja pasuje do kontekstu;
- czy postać nadal brzmi rozpoznawalnie;
- czy nie ma zlepek, obciętych słów, szumu lub nienaturalnych pauz.

Opcjonalna analiza techniczna może wykrywać clipping, ciszę na krawędziach i nietypową długość. Nie nazywać tych pomiarów oceną emocji ani poprawności słów. Model ASR może być późniejszym narzędziem pomocniczym, ale nie zastępuje odsłuchu i zatwierdzenia.

## Dane i zgodność

Przed implementacją ustalić wersjonowany kształt metadanych. Wymagane informacje dla każdej wygenerowanej wersji:

- segment/StrRef i docelowa postać;
- silnik i istniejące parametry jakości;
- wersja próbki referencyjnej oraz jej język/transkrypcja, jeśli silnik ich użył;
- wybrana intencja/instrukcja, zastosowany słownik wymowy i seed, jeśli API obsługuje seed;
- data, stan odsłuchu i jawny wybór użytkownika.

Kontrakt backendu powinien jawnie określić: klucz segmentu i jego hash tekstu, walidowane pola instrukcji, wybraną referencję, identyfikator kandydata, przejścia stanów (candidate → retained → selected/rejected) oraz wpływ pól na `generation_signature()`. Zmiany polskiego tekstu, segmentacji, instrukcji, referencji lub słownika tworzą nowy podpis. Zgodność podpisu nie może nadpisywać statusu akceptacji.

Nie zapisywać sekundowych zrzutów WAV w JSON. Zachować istniejące granice uprawnień, lokalne katalogi audio, ochronę aktywnych próbek i obecny kontrakt danych. Zmiana instrukcji, referencji lub słownika tworzy inny podpis dla nowych generacji; nie anuluje ręcznego zatwierdzenia poprzedniego pliku.

## Etapy wdrożenia i kryteria akceptacji

### Postęp realizacji

- **Etap 1 (część MVP):** gotowy — ustawienia intencji, sposobu mówienia i krótkiej instrukcji są przypisane do segmentu kwestii; działają w VoxCPM2 controlled, mają osobny podpis generowania i nie zmieniają aktywnego pliku ani ręcznego zatwierdzenia. Jednoznaczne wskazówki z angielskiej narracji są domyślnie aktywne, a sparowane znaczniki `<szept>…</szept>` i pozostałe style oznaczają fragmenty tekstu. Znaczniki są usuwane podczas budowania paczki.
- **Pozostała część etapu 1:** przegląd UX i testy na zestawie reprezentatywnych kwestii, w tym odsłuch narrator/postać i sprawdzenie trybu faithful.
- **Etapy 2–5:** do wdrożenia.

**MVP do pierwszego odbioru:** etapy 0–2: instrukcja per segment VoxCPM2 controlled, jej podpis oraz warianty TTS do ręcznego porównania. Etapy 3–5 są późniejszymi, osobnymi zakresami; nie blokują MVP.

| Etap | Praca | Kryterium akceptacji |
|---|---|---|
| 0. Zestaw odbiorczy | Zebrać 30–50 reprezentatywnych kwestii, rozdzielonych na Narratora, postać i segmenty mieszane; krótkie/długie, pytania i emocje. Zapisać referencje oraz parametry bazowe. | Ten sam tekst i referencja mogą być porównane przed i po; oceny wymowy, naturalności, emocji i podobieństwa są zapisane. |
| 1. **MVP VoxCPM2** | Opracować krótkie instrukcje i dodać opcjonalne sterowanie dla pojedynczego segmentu w trybie controlled. Uwzględnić klucz segmentu, walidację, `generation_signature()`, PL/EN UI i obsługę zmian tekstu/cudzysłowów. | Bez ustawienia wynik pozostaje dotychczasowy; ustawienie dotyczy tylko właściwego segmentu; zmiana podpisu nie kasuje ani nie cofa ręcznej akceptacji. Tryb faithful i chroniony dubbing zachowują obecne reguły. |
| 2. **Warianty TTS** | Dodać sekwencyjne warianty, ziarna, postęp, przerwanie i jawne wybieranie. Ustalić osobny rekord kandydata, jeśli format wersji konwersji nie pasuje. | Kandydaci nie nadpisują aktywnego pliku i nie trafiają do paczki; awaria/przerwanie nie usuwa zapisanych kandydatów; wybrany plik pozostaje odwracalny. |
| 3. Alternatywne referencje Reverb | Dodać oznaczenia próbek i wskaźnik do alternatywnej referencji per intencja/segment. Sprawdzić właściciela, język i potwierdzoną transkrypcję. | Nie zmienia bazowego profilu; fallback do bazowej referencji jest jawny; Reverb nie wygeneruje z niepotwierdzonej próbki. |
| 4. Słownik wymowy | Dodać reguły projektu, podgląd, zakres, deterministyczną kolejność i testowe generowanie. | Reguła dotyczy wyłącznie tekstu TTS, nie zapętla ani nie kaskaduje zamian, nie zmienia tekstu paczki; zatwierdzone starsze audio jest jawnie oznaczone jako starszy podpis, ale pozostaje zaakceptowane. |
| 5. Odsłuch i rollout | Dodać checklistę oceny. Ewentualne automatyczne wskaźniki ograniczyć do technicznych problemów audio i traktować jako podpowiedzi. Wdrożyć etapami na wybranych postaciach. | Porównanie tych samych kwestii potwierdza poprawę bez pogorszenia wymowy lub tożsamości; brak poprawy pozwala wyłączyć nową funkcję bez utraty danych. |

## Weryfikacja jakości

Każdy wynik pilota ocenić w skali 1–5 osobno dla:

1. naturalności;
2. zgodności emocjonalnej z kontekstem;
3. zrozumiałości i wymowy;
4. podobieństwa do postaci;
5. stabilności poziomu głośności i pauz.

Porównanie powinno być odsłuchiwane w losowej kolejności, a gdy to możliwe bez informacji, która wersja użyła nowego ustawienia. Poprawę uznajemy tylko wtedy, gdy emocja lub naturalność rośnie, a wymowa i podobieństwo nie spadają. Czas generowania raportujemy osobno; dłuższy czas nie jest dowodem lepszej jakości.

## Miejsca integracji

- `line_voice_segments()` w `app/server.py`: wykorzystać istniejące role Narratora i postaci; stabilny klucz musi rozróżniać kilka segmentów tej samej postaci w jednej kwestii.
- `voice_instruction()`, `generation_options()` i `engine_generation_options()` w `app/server.py`: dołączyć per-segmentowe sterowanie tylko w ścieżce VoxCPM2 controlled; zachować bieżące opcje Reverb i faithful.
- `generation_signature()` i snapshot zadania: uwzględnić tekst segmentu, kierunek aktorski, referencję i słownik wymowy. Zadanie w toku korzysta z jednego snapshotu ustawień.
- Trwały stan głosów: przechowywać instrukcje i referencje jako walidowane metadane; dla alternatywnej próbki potwierdzić, że istnieje i jest dostępna dla tej postaci.
- `web/index.html` / `web/app.js`: umieścić zwijany panel w karcie kwestii obok właściwego segmentu; filtrowanie i zapis nie mogą przeładowywać całej listy.
- Biblioteka audio: osobno reprezentować kandydat TTS, aktywny plik i wariant konwersji. Builder paczki pobiera wyłącznie jawnie wybrany plik dialogowy.
- Testy powinny używać atrap silnika i lokalnego stanu; nie pobierać modelu, nie wymagać CUDA ani nie wykonywać rzeczywistej syntezy w CI.

## Ryzyka i zabezpieczenia

| Ryzyko | Zabezpieczenie |
|---|---|
| Prompt emocjonalny zmienia barwę albo wymowę VoxCPM2 | Krótkie presety, A/B na tym samym WAV, brak zmian domyślnych, szybki reset do neutralnego. |
| Tryb faithful nie stosuje kontroli stylu | Nie obiecywać sterowania w tym trybie; pokazać, że pierwszeństwo ma wierne odwzorowanie referencji. |
| Reverb nie reaguje na emocjonalny tekst w UI | Przekazywać dobór referencji jako sterowanie; nie wysyłać instrukcji, których API nie obsługuje. |
| Zbyt wiele wariantów spowalnia lub przeciąża serwer | Limit, kolejka sekwencyjna, brak automatycznego masowego wariantowania i możliwość przerwania. |
| Wybór alternatywnej próbki nadpisuje głos bazowy | Oddzielić referencję bazową od referencji emocjonalnych; stan aktywny zawsze widoczny. |
| Słownik zmienia znaczenie tekstu lub trafia do paczki | Podgląd, wyraźny zakres „tylko synteza”, testy zgodności tekstu paczki. |
| Metryka techniczna daje fałszywą pewność co do jakości | Oznaczyć ją jako wskazówkę; emocje, akcent i poprawność oceniać odsłuchem. |

## Poza zakresem

- trenowanie/fine-tuning modeli, podmiana silnika, aktualizacja wag lub zmiana ich licencji;
- automatyczne rozpoznawanie emocji i automatyczna zmiana głosu bez zgody użytkownika;
- generowanie emocji dla Reverb samym promptem tekstowym;
- fonetyczna konwersja całego polskiego dialogu;
- automatyczna regeneracja lub usuwanie istniejących zaakceptowanych nagrań;
- automatyczne nadpisanie aktywnej referencji lub bieżącego pliku audio.
- uczenie lub używanie klasyfikatora emocji do samodzielnego wyboru wykonania.

## Źródła i materiały projektu

- [Reverb-TTS: ograniczenia, języki i przygotowanie tekstu](https://huggingface.co/software-mansion/Reverb-TTS)
- [Reverb-TTS: API generowania i sampler](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/reverb_tts/tts.py)
- [VoxCPM2: kontrolowane klonowanie i sterowanie stylem](https://huggingface.co/openbmb/VoxCPM2)
- [Badania sterowania VoxCPM2](research-voxcpm-voice-controls.md)
- [Badania wymowy i jakości VoxCPM2](research-voxcpm-pronunciation-quality.md)
- [Plan Voice Design i biblioteki próbek](voice-design-plan.md)
