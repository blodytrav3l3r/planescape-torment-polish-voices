# Analiza odpowiedzi Bezimiennego o niepewnym autorze

Stan: bieżąca instalacja z konfiguracji aplikacji, katalog `L:\GRY\steamapps\common\Project P`. Analiza dotyczy 8,400 StrRefów oznaczonych przez DLG/CRE jako wymagające rozstrzygnięcia autora. CSV zawiera treść PL/EN, wszystkie konteksty DLG, mapowania kontekstu, przypisania tekstu do NPC i kontrole ścieżki audio.

## Wyniki mapowania i tekstu

- Katalog ma 8,400 odpowiedzi z niepewnym właścicielem kontekstu.
- 7,440 mają co najmniej jedno powiązanie rozmówcy DLG z manifestem głosów; to wskazuje rozmówcę/kontekst, a nie autora wybranej odpowiedzi.
- 960 nie mają takiego powiązania.
- 1 są dodatkowo współdzielone z tekstem NPC i nie powinny dostać głosu Bezimiennego automatycznie.
- Dokładna normalizowana zgodność z manifestem NPC: 404 po polsku, 98 po angielsku, 88 w obu językach. Po dokładnym dopasowaniu obu języków, żadna para nie ma tekstu polskiego długości co najmniej 25 znaków: zgodności dotyczą krótkich, powtarzalnych fraz (np. „Tak”, „Nie”, „Rozumiem”), więc nie uzasadniają przypisania NPC.
- Wyszukiwanie podobieństwa w obu językach (RapidFuzz, ratio ≥90, ten sam rekord NPC) znalazło 8 wierszy; żadna dłuższa zgodność nie daje bezpiecznego, unikalnego przypisania.

## Oryginalne nagrania z gry

- Dla samych StrRefów odpowiedzi nie znaleziono dźwięku przypisanego w polskim ani angielskim TLK: 0 z 8,400. W polskim TLK flaga dźwięku i ResRef są puste; zatem nie ma oryginalnego nagrania wskazanego bezpośrednio przez te odpowiedzi.
- Wyszukiwanie dokładnego polskiego tekstu w etykietach 1 695 zasobów `voice.bif` znalazło 65 odpowiedzi dopasowanych do zaledwie 4 krótkich zasobów. To nagrania postaci **Nie-Sławy** (`FFG003`, `FFG331B`, `FFG333`) i **Morte’a** (`MRT544B`), a nie Bezimiennego; podobieństwo tekstu nie czyni z nich właściwego głosu.
- Podobieństwo nie przekroczyło 85% dla żadnego nieidentycznego tekstu w banku nagrań. Restrykcja dotyczy więc głównie autorstwa, nie odnalezienia ukrytego audio.

## Wstępna klasyfikacja językowa

Klasyfikacja jest heurystyką do ręcznego przeglądu, nie przypisaniem głosu:
- Czynność / polecenie — sprawdzić przed syntezą: 245
- Niejednoznaczne — wymaga kontekstu: 1 905
- Prawdopodobna wypowiedź dialogowa: 12
- Rama narracyjna + cytowana wypowiedź: 27
- Wypowiedź bezpośrednia — mocny kandydat Bezimiennego: 6 211

Najmocniejszym sygnałem wypowiedzi jest tekst zaczynający się od cudzysłowu. Opisy, kwestie mieszane (np. „Rozlega się echo: …”) i polecenia należy oceniać oddzielnie; w części mieszanej można odczytać tylko cytat, a opis zostawić narratorowi albo bez głosu. Imperatyw typu „Odejdź” może być normalną kwestią wypowiadaną do NPC, więc samo słowo rozkazujące nie wystarcza do oznaczenia czynności.

## Metoda i ograniczenia

1. Zczytano przejścia odpowiedzi z DLG i tekst z polskiego oraz angielskiego TLK. Oznaczenia współdzielenia sprawdzono w CRE i stanach DLG.
2. Powiązania treści liczono po STRREF oraz przez normalizowany tekst PL i EN (Unicode NFKC, wielkość liter, tagi/znaki i spacje). Dokładne krótkie frazy traktowano jako niejednoznaczne.
3. Audio sprawdzono przez flagi/ResRef obu TLK oraz indeks zasobów lokalnego polskiego `voice.bif`; zgodność tekstu była raportowana oddzielnie od zgodności właściciela.
4. Kategorie tekstowe wynikają z jawnych wzorców językowych; nie zastępują odczytu pełnego kontekstu DLG ani odsłuchu. CSV pozwala przejrzeć każdy StrRef ręcznie.

Zewnętrzne źródła: [instrukcja PST:EE](https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/466300/manuals/PSTEE_Manual-v1.1.pdf) opisuje wybór dialogu jako linię, którą Bezimienny chce powiedzieć; [IESDP TLK format](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm) wyjaśnia, że wpis StrRef zawiera flagę dźwięku i ResRef; [In Dialogue with Planescape: Torment](https://dspacemainprd01.lib.uwaterloo.ca/server/api/core/bitstreams/2345791b-4cf2-44df-84fb-af26bfbb39ae/content) omawia rozdział mowy, tekstu ekranowego i tekstu dialogu oraz oszczędne użycie nagrań.
