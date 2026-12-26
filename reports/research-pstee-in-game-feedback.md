# Zgłaszanie błędnych nagrań w PST:EE — wstępna analiza

## Wniosek

Da się zbudować użyteczny system zgłoszeń, ale trzeba rozdzielić dwie rzeczy:

1. **Ustalenie STRREF-u** jest osiągalne bez własnego haka do silnika. PST:EE ma opcję „Show Strrefs” (udostępnianą przez mod Reveal Hidden Gameplay Options); wyświetla numery referencji przy tekstach. Włączenie jej i zrobienie zrzutu ekranu pozwala zgłosić kwestię wraz z widocznym STRREF-em.
2. **Własny skrót, który jednocześnie pokaże STRREF i zapisze screenshot** nie jest potwierdzony jako funkcja dostępna zwykłemu modowi WeiDU/UI.MENU. UI.MENU jest modyfikowalne, ale źródła sprawdzone nie dokumentują globalnego keydown handlera ani API screenshotu ani funkcji, która zwraca aktualny STRREF wybranej odpowiedzi w dowolnym miejscu gry.

## Co mówią źródła

- Modyfikacja PST:EE może udostępnić ukrytą opcję „Show Strrefs”. Wątek moddera opisuje tę opcję oraz wymienia PST:EE wśród obsługiwanych gier EE: [Reveal Hidden Gameplay Options](https://forums.beamdog.com/discussion/64524). To jest najlepsza ścieżka do diagnostyki bez pisania własnego kodu silnikowego.
- DLG rozdziela wypowiedź NPC (`SAY`) od odpowiedzi gracza (`REPLY`); odpowiedź jest oddzielnym tekstem, zwykle prezentowanym jako wybór dialogowy. [WeiDU README](https://weidu.org/WeiDU/README-WeiDU.html)
- Tekst TLK ma indeksowany numer StrRef oraz może mieć referencję do sound resource. To daje stabilny identyfikator do raportu i późniejszego odnalezienia pliku w katalogu aplikacji. [IESDP TLK format](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm)
- PST:EE pozwala modyfikować `UI.MENU` i tryb edycji UI jest dostępny; przykłady społeczności pokazują modyfikację interfejsu. To jednak nie dowodzi możliwości rejestrowania dowolnego skrótu ani wykonywania zrzutów ekranu z Lua/UI.MENU. [Beamdog UI modding discussion](https://forums.beamdog.com/discussion/71397/help-modding-the-font-and-ui-for-ps-t-ee)
- Dodatkowym ostrzeżeniem jest niejednolita obsługa klawiszy w PST:EE: zgłaszano, że wewnętrzna kolejność bindingów różni się od innych EE. [Beamdog keybinding issue](https://forums.beamdog.com/discussion/64524/p6)

## Proponowany MVP

1. Dołączyć do moda lub instrukcji testowej komponent włączający wyświetlanie STRREF-ów (jeżeli da się go bezpiecznie zintegrować z aktualnym UI.MENU; w przeciwnym razie dokumentować instalację osobnego komponentu).
2. Dodać do pracowni stronę „Zgłoś błąd audio”: pole STRREF, kategoria (wymowa / zły tekst / zły głos / artefakt / synchronizacja), komentarz, wersja gry/moda i opcjonalny screenshot.
3. Screenshot wykonać standardowym skrótem systemowym/Steam, a potem dodać do zgłoszenia. Zrzut powinien być dobrowolny; numer STRREF i krótki opis wystarczą jako podstawowe zgłoszenie.
4. W pracowni dopasować STRREF do tekstu PL/EN, postaci, wygenerowanego pliku i wersji audio. W efekcie zgłoszenie trafia do kolejki odsłuchu i może od razu otworzyć właściwą kwestię.

## Wariant ze skrótem

Najmniej ryzykowny prototyp to zewnętrzny mały helper desktopowy: skrót globalny otwiera okno zgłoszenia, użytkownik wpisuje STRREF odczytany z widoku gry i helper zapisuje screenshot. OCR na ekranie może próbować odczytać widoczny STRREF, ale powinien pokazać rozpoznaną wartość do potwierdzenia, bo OCR może pomylić cyfry. Automatyczne pobranie aktywnej odpowiedzi ze stanu gry wymagałoby udokumentowanego interfejsu debug/API albo rozwiązania zależnego od wersji silnika; nie potwierdziłem takiego publicznego API.

## Ograniczenia i ryzyka

- Włączenie StrRefów może zmienić szerokość/układ tekstu dialogu. Trzeba sprawdzić w rozdzielczości używanej przez gracza i na różnych UI.
- Modyfikacja `UI.MENU` może kolidować z innymi modami UI; PST:EE ma własny wariant silnika/UI, więc nie należy kopiować bez testu rozwiązania dla BG:EE.
- Screenshot sam nie potwierdza błędu wymowy. Przy zgłoszeniu warto dołączyć nazwę ResRef/STRREF, silnik, wersję nagrania i krótki opis; odsłuch powinien pozostać kryterium weryfikacji.
- Nie należy obiecywać, że WeiDU sam wykryje, która kwestia aktualnie gra. To narzędzie instaluje/modyfikuje zasoby, a nie działa jako runtime monitor.

## Zalecenie

Najpierw wdrożyć w pracowni prosty formularz zgłoszenia i udokumentować istniejącą opcję **Show Strrefs**. Potem można zrobić eksperymentalny helper skrótowy do screenshotu/OCR z potwierdzeniem STRREF-u. Bez potwierdzonego API gry nie projektować tego jako funkcji samego moda, która niezawodnie odczytuje aktywny dialog.
