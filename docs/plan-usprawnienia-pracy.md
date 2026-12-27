# Plan usprawnienia generowania nagrań

## Stan wyjściowy

- Backend ma 36 modułów Pythona, ale `app/server.py` zawiera około 188 tras i około 13,6 tys. linii.
- Interfejs ma 8 głównych zakładek; `web/app.js` ma około 8,3 tys. linii i obsługuje większość widoków.
- Dialogi postaci, odpowiedzi Bezimiennego i teksty EN2 mają osobne źródła, zapis audio i ścieżki eksportu.
- Widok porównania EN2 już pozwala wygenerować pojedynczy polski plik dla wiersza EN2 z polskim tekstem. Wynik trafia jednak do biblioteki próbek głosu jako `revoiced-polish`; nie jest elementem kolejki zatwierdzania dialogów ani standardowego eksportu moda.
- Wiersze EN2 bez DLG można ręcznie sklasyfikować jako dziennik, zadanie, `examine`, biografię, bestiariusz, przedmiot, czar lub inną kategorię. Sama klasyfikacja nie potwierdza jeszcze, że tekst będzie odczytywany w danym miejscu gry.

## Docelowy przepływ

1. Użytkownik wybiera kategorię tekstu i filtr, na przykład „Dziennik → bez audio”.
2. Aplikacja pokazuje liczbę pozycji gotowych, wymagających polskiego tekstu, już nagranych i zablokowanych.
3. Użytkownik ustawia głos docelowy. Wartość domyślna wynika z kategorii, ale jest widoczna i możliwa do zmiany.
4. Generowanie partii tworzy wersje audio z postępem, możliwością przerwania i wznowienia.
5. Nagrania trafiają do wspólnego przeglądu, gdzie można odsłuchać, poprawić tekst, zatwierdzić lub wygenerować ponownie.
6. Budowanie moda pokazuje osobno liczbę dialogów, odpowiedzi Bezimiennego i tekstów dodatkowych oraz wyjaśnia, że komponent odczytu EN2 dołącza własny runtime.

## Model treści

Do wspólnej kolejki należy wprowadzić stabilny `content_id`, niezależny od samego STRREF-u. Powinien uwzględniać źródło, zasób lub ekran gry, rodzaj pola i STRREF. Rekord przechowuje oryginalny i polski tekst, kategorię, kontekst wyświetlania, docelowy głos, wersje audio, status zatwierdzenia oraz wymagany sposób odtwarzania.

Wspólna kolejka powinna obsłużyć dialog NPC, odpowiedź Bezimiennego i treści do odczytu. Adaptery źródeł mogą pozostać osobne, ale status, postęp, wersje, akceptacja i eksport powinny korzystać ze wspólnego modelu.

## Etapy prac

## Wdrożone w pierwszym kroku

- Widok porównania EN2 ma nazwę „Teksty do nagrania”, filtr obecności polskiego audio i akcje zaznaczania bieżącej strony lub całego wyniku filtrów.
- Kolejka generuje próbki sekwencyjnie, pokazuje licznik i pozwala zatrzymać pracę po zakończeniu bieżącego wpisu. W czasie partii głos jest stały.
- Generowanie blokuje wpis poza DLG bez kategorii oraz wpis bez polskiego tekstu. Masowe zaznaczanie całego filtra pomija takie wpisy i pokazuje ich licznik.
- Przy odświeżaniu widoku próbki są indeksowane raz po STRREF, a sprawdzanie czy STRREF należy do EN2 używa indeksu dołączonego do cache raportu. Usuwa to powtarzane przeszukiwanie całej listy wpisów i próbek.
- Próbkę EN2 można osobno zatwierdzić do eksportu. Pełna paczka dodaje osobne komponenty dla zgodnych, zatwierdzonych dialogów oraz ręcznie sklasyfikowanych wpisów odczytu.
- Dziennik, zadania, examine, biografie, bestiariusz, przedmioty i czary są dołączane jako opcjonalny komponent audio oraz runtime PST:EE Forever GPL-2.0-or-later; osobna instalacja Forever nie jest potrzebna.
- Budowa używa istniejącego, aktualnego OGG, gdy jego nagłówek jest poprawny i plik nie jest starszy od aktywnego źródła; bez takiego OGG używa aktywnego WAV/FLAC i konwertuje go do formatu gry.

To jest warstwa przygotowania i generowania. Etap wspólnego magazynu, przeglądu, zatwierdzania i eksportu pozostaje do wykonania.

### Etap 1 — wspólny przegląd tekstów do nagrania

- Zbudować listę pozycji z DLG i sklasyfikowanych źródeł EN2.
- Dodać filtry kategorii oraz statusów audio i tekstu.
- W widoku EN2 odróżnić „wygenerowano próbkę głosu” od „gotowe nagranie do moda”.
- Nie klasyfikować automatycznie każdego stringu TLK jako tekstu do odczytu.

### Etap 2 — kolejka generowania

- Przenieść pojedynczy generator EN2 z biblioteki próbek do wersjonowanego magazynu nagrań treści.
- Dodać zaznaczanie wyników filtra i generowanie sekwencyjne z licznikiem, logiem błędów, anulowaniem i wznowieniem.
- Ujednolicić reguły aktualności wersji i zatwierdzania.

### Etap 3 — odtwarzanie i eksport

- Najpierw obsłużyć typy, dla których istnieje potwierdzony punkt odtwarzania w grze.
- Wykonać instalację na wspieranym PST:EE 3.2.2.0 x64 i sprawdzić w grze komponent read-aloud, głośność, przerywanie wypowiedzi i zgodność z innymi loaderami.
- Nie klasyfikować wpisów poza DLG automatycznie; wymagaj ręcznej kategorii przed eksportem.

### Etap 4 — uproszczenie interfejsu i kodu

- Dodać ekran „Rozpocznij nagrywanie” z jednym przepływem wyboru treści, głosu, generowania, przeglądu i eksportu.
- Zakładki techniczne pozostawić jako widoki zaawansowane.
- Wydzielać trasy z `app/server.py` i funkcje widoków z `web/app.js` według istniejących odpowiedzialności, zachowując aktualne kontrakty.

## Kryteria dalszych prac

- Dziennik lub zadanie z polskim tekstem może być wybrane i wygenerowane jako wersjonowane nagranie, a nie tylko próbka głosu.
- Interfejs pokazuje kategorię, kontekst, głos, status i postęp dla każdego wpisu.
- Partię można przerwać i wznowić bez utraty już zapisanych nagrań.
- Raport moda rozróżnia wygenerowane audio od audio, które gra rzeczywiście potrafi odtworzyć.
