# Odpowiedzi Bezimiennego

Widok **Bezimienny** jest osobnym katalogiem odpowiedzi gracza, dostępnym przyciskiem z panelu **Kwestie**. Nie jest główną zakładką pracowni. Aplikacja odczytuje przejścia odpowiedzi z plików DLG lokalnej gry oraz teksty polskie i angielskie z TLK. Zachowuje StrRef, kontekst dialogu, rozmówcę, warunki i warianty przejść. Dla tej instalacji katalog jest budowany z plików gry i może się różnić między instalacjami.

## Przygotowanie głosu

1. W widoku Bezimiennego wybierz próbkę głosu z zasobów gry albo wgraj własny plik WAV, OGG lub FLAC.
2. Odsłuchaj próbkę i zapisz dokładną transkrypcję. Możesz poprosić lokalny Whisper o propozycję, a potem poprawić i zapisać rozpoznany tekst.
3. Wybierz silnik w panelu silnika audio. Profil Bezimiennego i jego transkrypcja są oddzielne od Narratora i NPC.
4. Jeśli transkrypcja aktywnej próbki jest pusta, generowanie automatycznie uruchomi lokalnego Whispera, zapisze rozpoznany tekst do profilu i dopiero potem rozpocznie syntezę. Whisper i TTS współdzielą GPU, więc aplikacja zwalnia załadowany model TTS przed transkrypcją. Brak lokalnego modelu ASR lub nierozpoznana transkrypcja zatrzymują generowanie z komunikatem błędu.

## Przeglądanie i generowanie

Katalog ma filtry tekstu/StrRefu, rozmówcy, kodu dialogu, budowy kwestii, ręcznego przypisania głosu i statusu polskiego audio aktywnego silnika. „Bez audio” oznacza brak zapisanej wersji aktywnego silnika; „Nieaktualne” oznacza zapisaną wersję z tekstem, głosem lub podziałem różnym od bieżącego; „Z audio” obejmuje oba stany z zapisaną wersją. „Do zatwierdzenia” i „Zatwierdzone” dotyczą wersji zgodnych z bieżącym planem głosu. „Bez przypisania” oznacza brak ręcznego wyboru głosu; automatyczny podział nadal kieruje mowę według cudzysłowów. Lista jest stronicowana; można zaznaczyć stronę, wszystkie kwalifikujące się wyniki filtrów albo osobno wyniki bez audio, z audio i bez ręcznego przypisania głosu.

Filtr **Budowa kwestii** pozwala pokazać tylko kwestie łączone, narrację bez cudzysłowu albo wypowiedzi w cudzysłowie. Fragment poza cudzysłowem zawsze czyta Narrator. W kwestii łączonej Narrator czyta narrację, a Bezimienny domyślnie czyta fragment w cudzysłowie. Dla tekstu cytowanego można wybrać Bezimiennego albo postać powiązaną z dialogiem; pole **Inna postać z obsady** pozwala wyszukać dowolną postać. Zmiana głosu oznacza, że wcześniejsze audio pozostaje dostępne do odsłuchu, ale trzeba je ponownie wygenerować przed zatwierdzeniem i eksportem.

Aplikacja łączy kod rozmowy z zasobami dialogowymi używanymi przez manifest głosów NPC. Pokazuje rozmówcę jako kontekst rozmowy, a nie dowód, kto wypowiada zaznaczoną opcję. Niektóre opcje opisują czynność albo nie mają pewnego właściciela, więc nie są automatycznie generowane. Po ręcznym sprawdzeniu można zaznaczyć **Po sprawdzeniu uwzględnij jako kwestię Bezimiennego** także wtedy, gdy nie ustalono rozmówcy DLG. Dopiero wtedy odpowiedź kwalifikuje się do zaznaczania, generowania, zatwierdzania i eksportu. Teksty współdzielone z kwestią NPC i teksty ze zmiennymi gry pozostają zablokowane.

Wygeneruj pojedynczą odpowiedź lub zaznaczoną listę. Kolejka działa sekwencyjnie i można ją anulować w panelu zadania. Każdy wynik jest osobną wersją przypisaną do aktywnego silnika; samo wygenerowanie nie zatwierdza audio. Wiersz odpowiedzi pozwala odtworzyć, zatwierdzić/cofnąć zatwierdzenie i usunąć wersję. Grupowa akcja zatwierdzania zatwierdza najnowszą istniejącą wersję aktywnego silnika dla każdej zaznaczonej odpowiedzi i pokazuje liczbę pominiętych pozycji bez audio. Można również zaznaczyć wiele wersji na stronie i usunąć je grupowo. Usuwanie dotyczy tylko wygenerowanych plików, nie nagrań źródłowych z gry. Zatwierdzenie dotyczy wersji audio konkretnego silnika i odpowiedzi.

## Eksport odpowiedzi

Sekcja **Eksport do moda** pobiera osobny ZIP WeiDU z aktualnymi, zatwierdzonymi odpowiedziami wybranego silnika. Główna zakładka **Budowanie moda** może włączyć te odpowiedzi do wspólnej paczki; wybór źródła audio i konkretnej wersji wydania musi pasować do zatwierdzonych nagrań. Eksport pomija wersje nieaktualne względem tekstu, głosu lub kierunku wykonania oraz pozycje niekwalifikujące się do syntezy. Nazwy zasobów audio są sprawdzane pod kątem kolizji z zasobami gry i głównego komponentu NPC.

## Opcjonalne głośniczki w grze

W kreatorze wydania zaznacz **Głośniczki odpowiedzi Bezimiennego w grze**. Ta eksperymentalna opcja dodaje do instalatora dodatkowy komponent WeiDU, który patchuje `UI.MENU` i pozwala odsłuchać zatwierdzoną odpowiedź przed jej wybraniem. Wymaga odpowiedzi Bezimiennego w tej samej paczce oraz zgodnego fragmentu `UI.MENU`. Głośniczek jest obecnie renderowany jako znak `>` w stylu przycisku gry.

Patch wiąże audio z widoczną odpowiedzią przez znormalizowany tekst TLK. Gdy identyczny tekst ma kilka StrRefów lub tekst zawiera zmienne, aplikacja nie dodaje przycisku do tej odpowiedzi. Jeśli struktura `UI.MENU` różni się od oczekiwanej, WeiDU zgłasza błąd patchowania zamiast po cichu zmieniać inny układ.

Składnia komponentu TP2 jest sprawdzana przez WeiDU podczas prac nad paczką. Rzeczywista instalacja i odsłuch w PST:EE nie są jeszcze potwierdzone. Przed użyciem przygotuj kopię gry, zainstaluj komponenty odpowiedzi oraz podglądu i sprawdź różne dialogi, wybory i konflikty z innymi modyfikacjami UI. Samo zbudowanie ZIP-a nie instaluje moda.

## API

Trasę po trasie opisuje [referencja API](api-reference.md). Najważniejsze endpointy katalogu, generowania, zatwierdzania, usuwania i eksportu mają prefiks `/api/nameless/`. Zadania generowania korzystają ze wspólnych tras `/api/generation/{job_id}` i `/cancel`.
