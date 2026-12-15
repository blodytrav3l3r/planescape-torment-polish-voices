# Plan podniesienia jakości aplikacji do 9/10

## Cel i sposób oceny

Ocena 9/10 wymaga dowodów z testów, pomiarów i przeglądów. Sam podział plików nie wystarcza. Plan obejmuje backend, frontend, dane, bezpieczeństwo, wydajność, testy, operacje i dokumentację. Progi wydajności należy zatwierdzić po pomiarze bazowym na komputerze docelowym.

## Punkt wyjścia

Przegląd wykazał około 10 tys. linii w `app/server.py`, 6,5 tys. w `web/app.js`, 154 trasy API i 50 plików testowych. Uruchomienie `pytest tests` dało 410 zaliczonych, 1 niezaliczony i 3 pominięte. Domyślne `pytest` zbiera także kopie testów w `work/` i kończy się błędem importu. Wynik dotyczy lokalnego środowiska podczas przeglądu.

## Niezmienniki

- Zachować głosy, teksty, zatwierdzenia, wykluczenia, wersje audio i wybór źródła paczki.
- Nie zmieniać istniejącego audio ani wag podczas refaktoryzacji. Nie uruchamiać generowania masowego w testach.
- Zachować kontrakty API, format stanu i eksportu WeiDU. Migracje muszą mieć kopię i test odczytu starego stanu.
- Zachować izolację silników, działanie offline i obsługę anulowania. Testować na kopiach danych.

## Etap 1 — stabilna baza

1. Ustawić `testpaths = tests` i wykluczyć katalogi robocze z odkrywania testów.
2. Naprawić atrapę Whispera w `test_omnivoice_integration.py`, aby przyjmowała argument języka. Sprawdzić zachowanie API bez automatycznego zatwierdzania.
3. Ujednolicić lokalne i CI polecenia. Dodać lint Pythona i JS, kontrolę typów stopniowo dla nowych modułów oraz raport pokrycia.
4. Zapisać wyniki testów i pomiary bazowe startu, API, renderowania oraz zużycia pamięci. Zmierzyć zimny i ciepły start oddzielnie.

Odbiór — domyślne `pytest` i CI przechodzą, wszystkie pominięcia mają uzasadnienie, pomiary są odtwarzalne.

## Etap 2 — granice backendu

1. Wydzielić tworzenie aplikacji FastAPI i rejestrację routerów. Przenosić po jednym obszarze, zachowując adresy i odpowiedzi.
2. Kolejność wydzielania — odczyty dialogów i obsady, biblioteka głosów, modele i ASR, zadania syntezy, przegląd wersji audio, eksport i odpowiedzi Bezimiennego.
3. Wydzielić repozytorium stanu z atomowym zapisem, blokadami i walidacją. Przekazywać zależności jawnie. Ustalić właściciela każdej blokady i kolejność ich pozyskiwania.
4. Oddzielić logikę domenową od HTTP i operacji plikowych. Wyeliminować cykliczne importy oraz współdzielone mutowalne struktury tam, gdzie można stosować kopie.

Odbiór — testy kontraktów przed i po każdym przeniesieniu, brak utraty danych i nieplanowanych zmian API. `server.py` docelowo pełni rolę punktu składania aplikacji.

## Etap 3 — frontend i spójność

1. Podzielić JS na moduły widoków, klienta API, stanu, odtwarzaczy i wspólnych kontrolek. Zachować obecne tłumaczenia.
2. Wprowadzić wspólne komponenty kart, formularzy, filtrów, postępu i komunikatów. Usunąć zbędne nadpisania CSS po porównaniu widoków.
3. Dodać testy przeglądarkowe dla generowania, anulowania, odsłuchu, transkrypcji, zatwierdzania i budowy paczki. Sprawdzić klawiaturę, fokus i szerokości 375, 768, 1280 px.
4. Zabezpieczyć widoki przed spóźnionymi odpowiedziami API, zachować odtwarzanie przy odświeżaniu i obsłużyć błędy sieciowe.

Odbiór — krytyczne ścieżki działają na trzech szerokościach, brak nakładania i utraty edycji.

## Etap 4 — bezpieczeństwo i trwałość

1. Przetestować dostęp wyłącznie z loopback, kontrolę Host i Origin, walidację ścieżek, dowiązań, ZIP, limitów audio i rozmiarów żądań.
2. Przetestować przerwanie procesu w trakcie zapisu, pobierania i eksportu. Weryfikować kopie i odzyskiwanie stanu.
3. Wprowadzić limity współbieżności dla kosztownych operacji, bezpieczne komunikaty i logi bez treści dialogów oraz sekretów.
4. Skanować zależności i aktualizować je w kontrolowanych zmianach z testami kompatybilności GPU.

Odbiór — testy negatywne i odzyskiwania przechodzą, brak nierozwiązanych podatności wysokiej wagi w zakresie audytu.

## Etap 5 — wydajność

1. Na pełnym manifeście mierzyć p50/p95 endpointów, start, pamięć RAM/VRAM, liczbę skanów dysku i czas renderowania.
2. Optymalizować wykazane wąskie gardła przez stronicowanie, indeksy i cache z unieważnianiem po zmianach plików i stanu.
3. Porównywać liczniki i podpisy audio przed i po zmianach. Cel roboczy to p95 typowych odczytów poniżej 300 ms po rozgrzaniu oraz reakcja UI poniżej 200 ms. Zweryfikować wykonalność po pomiarach.
4. Benchmark GPU i jakość polskiej mowy badać osobno na stałym zestawie referencji, w tym STRREF 706. Zapisać model, parametry, czas, VRAM i wyniki odsłuchu.

## Etap 6 — testy i wydania

1. Rozszerzyć testy kontraktowe wszystkich silników, stanów błędów, anulowania, wersji audio oraz eksportu. Używać atrap w CI i osobnych testów sprzętowych lokalnie.
2. Dążyć do co najmniej 80% pokrycia nowej logiki domenowej i wszystkich krytycznych ścieżek; mierzyć także zachowanie przy błędach.
3. Dodać test instalacji i uruchomienia na czystym Windows oraz test paczki WeiDU na kopii gry. Testy sprzętowe i odsłuch oznaczać jako wykonane dopiero po rzeczywistym uruchomieniu.
4. Uaktualnić dokumentację PL/EN, diagram modułów, instrukcję odzyskiwania, procedurę wydania i listę kontrolną regresji.

## Kolejność i bramki

Etap 1 jest warunkiem bezpiecznego przenoszenia kodu. Etapy 2 i 3 realizować małymi zmianami z testami po każdej. Audyt bezpieczeństwa prowadzić równolegle, a optymalizacje wykonywać po pomiarach. Każdy etap kończy się przeglądem diffu, testami i możliwością wycofania zmiany.

## Ocena końcowa

Przyznać osobno punkty za architekturę, testy, bezpieczeństwo, UI, wydajność, niezawodność i dokumentację. Wynik 9/10 wymaga udokumentowanych kryteriów w każdym obszarze oraz braku otwartych problemów krytycznych. Bez pomiarów sprzętowych i testu w grze odpowiednie obszary pozostają niezweryfikowane.
