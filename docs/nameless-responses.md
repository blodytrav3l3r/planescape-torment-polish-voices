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

Sekcja **Eksport do moda** pobiera szybki ZIP WeiDU z aktualnymi, zatwierdzonymi odpowiedziami wybranego silnika. W kreatorze **Budowanie moda** można wybrać **Osobny mod · Bezimienny**, aby utworzyć wydanie `PST_Nameless` z własnym numerem wersji, instalatorem i manifestem. Ta paczka zawiera tylko odpowiedzi Bezimiennego; nie dodaje komponentów NPC. Gotowość dla tego zakresu zależy wyłącznie od aktualnych, zatwierdzonych odpowiedzi Bezimiennego dla wskazanego źródła. Eksport pomija wersje nieaktualne względem tekstu, głosu lub kierunku wykonania oraz pozycje niekwalifikujące się do syntezy. Nazwy zasobów audio są sprawdzane pod kątem kolizji z zasobami gry.

## Odtwarzanie odpowiedzi w grze

Komponent **Odpowiedzi Bezimiennego** instaluje `M_PNCLK.lua` i kieruje kliknięcia odpowiedzi przez wrapper `UI.MENU`. Każde nagranie `PN<szesnastkowy STRREF>.WAV` jest dobierane po dokładnym `dialogTable[row].marker`. Wrapper najpierw przekazuje wybór do gry, a potem odtwarza odpowiadający mu ResRef przez `Infinity_PlaySound`. Odtwarzanie jest domyślnie włączone. Przycisk **Odpowiedzi: dźwięk wł./wył.** w oknie dialogu zapisuje ustawienie w `Baldur.lua`; taki sam przełącznik w launcherze odczytuje i zmienia ten sam wpis. Audio odpowiedzi gracza nie jest przypisywane do TLK, żeby silnik nie uruchomił go drugi raz; dźwięki NPC pozostają przypisane do TLK przez komponenty WeiDU. Przycisk `>` używa tej samej mapy STRREF → ResRef do ręcznego odsłuchu przed wyborem, także gdy automatyczne odtwarzanie odpowiedzi jest wyłączone. Zmiana trafia do pełnego wydania, osobnego moda Bezimiennego i szybkiego eksportu odpowiedzi.

## Opcjonalne głośniczki w grze

Głośniczki `>` są domyślnie dołączane do nowych pełnych wydań i modów Bezimiennego. Przycisk obok każdej odpowiedzi odtwarza przypisany jej ResRef przed wyborem. Zwykłe kliknięcie odtwarza nagranie po przekazaniu wyboru do silnika, dzięki czemu zmiana stanu dialogu nie powinna przerwać startu audio. Można je wyłączyć w kreatorze wydania. Wymaga komponentu odpowiedzi Bezimiennego (komponent nr 4 w pełnej paczce, nr 0 w osobnej paczce) i zgodnego `UI.MENU`.

Osobny komponent **Przełącznik STRREF w dialogach** dodaje przyciski **STRREF +** i **STRREF −** do okna dialogu. Wywołują silnikowe `C:StrrefOn()`/`C:StrrefOff()`, więc natychmiast przełączają numery kwestii NPC i odpowiedzi Bezimiennego. `SetPrivateProfileString` zachowuje wybór po zamknięciu gry. Działa to w trakcie gry, gdy okno dialogu jest otwarte; nie jest to globalny skrót dostępny na każdym ekranie. Komponent można dołączyć do paczek samych postaci, samego Bezimiennego albo pełnego wydania.

W aktualnie sprawdzonej instalacji `L:\GRY\steamapps\common\Project P` komponent Bezimiennego ma 8 862 wpisy mapy i 8 862 odpowiadające im pliki WAV; wszystkie odwołania w `M_PNCLK.lua` mają istniejący plik. `UI.MENU` zawiera 20 podpiętych wywołań kliknięcia odpowiedzi. To potwierdza obecność zasobów i hooków, ale nie zastępuje testu odsłuchu po kliknięciu rzeczywistej odpowiedzi w dialogu gry. Osobny przycisk `>` należy do dodatkowego komponentu głośniczków i nie jest wymagany do automatycznego odtwarzania po wyborze.

## API

Trasę po trasie opisuje [referencja API](api-reference.md). Najważniejsze endpointy katalogu, generowania, zatwierdzania, usuwania i eksportu mają prefiks `/api/nameless/`. Zadania generowania korzystają ze wspólnych tras `/api/generation/{job_id}` i `/cancel`.
