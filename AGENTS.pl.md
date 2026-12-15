# Zasady interfejsu projektu

[English instructions](AGENTS.md)

## Spójność wizualna

Każdy nowy lub zmieniony element musi pasować do systemu projektowego Planescape: Torment Voice Studio. Korzystaj ze wspólnych kolorów, typografii, powierzchni, obramowań, zaokrągleń, odstępów, stanów fokusu i przycisków z `web/styles.css` oraz stylów sąsiedniego komponentu. Nie pozostawiaj domyślnych kontrolek przeglądarki ani jednorazowych stylów.

Uwzględnij niezależnie renderowane kontrolki, zwłaszcza wybór pliku, listy, daty i suwaki. Dopasuj ich widoczną część do aplikacji lub użyj dostępnej obudowy, zachowując obsługę klawiatury i czytników ekranu. Sprawdź stany najechania, fokusu, wyłączenia, wyboru i błędu. Porównaj widok z sąsiednimi komponentami na szerokim i wąskim ekranie.

## Formularze

Listy wyboru korzystają ze wspólnego ciemnego stylu, obramowania, czytelnych odstępów, minimum 36 px wysokości i wewnętrznej strzałki. W siatkach filtrów zajmują pełną szerokość. Zostaw miejsce na strzałkę i zachowaj wspólny fokus. Przycisk wyboru pliku również musi mieć ciemny styl.

Kontrolki wyrównuj wysokością i odstępami do sąsiednich pól. Dla nietypowego rozmiaru listy stosuj lokalną regułę zachowującą wspólne kolory, obramowanie, fokus i strzałkę. Na szerokim i wąskim ekranie sprawdzaj czytelność etykiet i wybranych wartości oraz brak przycięcia.

## Odstępy i hierarchia

Oddziel nagłówki, opisy, kontrolki i wyniki. Stosuj odstępy 8, 16 i 24 px, a 4 px dla blisko powiązanych szczegółów. Używaj `gap` w siatkach i układach flex. Ogranicz powtórzenia i unikaj wąskich kolumn tekstu obok pustej przestrzeni. Panele zagnieżdżone powinny być wizualnie podrzędne.

Przed dodaniem komponentu sprawdź sąsiednie elementy oraz wspólne tokeny, typografię, obramowania, promienie i przyciski. Wykorzystuj istniejące ciemne powierzchnie i kolory semantyczne. Kontrolki nie mogą dotykać krawędzi karty ani nakładać się po zawinięciu.

## Biblioteka głosów

Rozróżniaj referencję z gry, zapisaną próbkę biblioteczną i aktywny głos postaci. Pokazuj wybraną postać i cel przypisania. Oddziel próbki postaci, wspólne próbki i nagrania z gry. Główna ścieżka to wybór postaci, odsłuch i przypisanie lub aktywacja. Tworzenie i import próbek umieść w jasno opisanej akcji dodatkowej.

Nie uzależniaj globalnej akcji od niewidocznego wyboru postaci. Przed kontrolkami wyjaśnij zakres każdej listy.
