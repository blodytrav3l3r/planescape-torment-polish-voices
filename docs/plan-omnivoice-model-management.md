# Plan OmniVoice i zarządzanie modelami

Celem jest dodać OmniVoice jako lokalny silnik TTS obok VoxCPM2 i Reverb oraz zapewnić czytelne zarządzanie plikami modeli: instalację, ścieżki, walidację, usuwanie i ponowne pobranie. Projekt jest lokalny i niekomercyjny; OmniVoice ma być dostępny bez dodatkowych blokad funkcji w aplikacji.

## Zakres

- Dodać OmniVoice jako wybieralny silnik do generowania kwestii obok VoxCPM2 i Reverb. Nie zmieniać domyślnego silnika ani wyników pozostałych silników.
- Udostępnić pobieranie z oficjalnego źródła oraz ręczne umieszczenie plików w tym samym katalogu. Po instalacji synteza działa lokalnie; przed gotowością sprawdzana jest kompletność i wersja plików.
- Pokazać status, wersję, rozmiar i dokładne ścieżki modelu oraz zależnych plików. Uzgodniony katalog wag: `models/tts/omnivoice/`.
- Umożliwić bezpieczne usuwanie modelu i ponowną instalację bez naruszania plików innych silników.
- Udostępnić wszystkie udokumentowane tryby OmniVoice: generowanie kwestii, klonowanie z referencji, projektowanie głosu z opisu oraz znaczniki niejęzykowe.
- Oznaczyć projektowanie głosu po polsku jako eksperymentalne. Nie obiecywać automatycznego sterowania emocjami bez osobnej weryfikacji.
- Zachować reguły UI aplikacji: wspólny styl kontrolek, czytelna hierarchia i odstępy w rytmie 8 px, spójne układy desktop/mobile oraz rozróżnienie silnika, modelu, referencji i aktywnego głosu postaci.
- Zweryfikować jakość polskiego, zgodność zależności, bezpieczeństwo operacji na plikach, wydajność i brak regresji istniejących silników.

## Obecny stan aplikacji

- [Adaptery TTS](../app/tts_engines.py) izolują API VoxCPM2 i Reverb. [Serwer](../app/server.py) rejestruje silniki, zapisuje wybór i zarządza jednym aktywnym modelem oraz blokadami ładowania i generowania.
- Aplikacja używa wspólnego cache Hugging Face w `.tools/huggingface`. Zgodnie z decyzją OmniVoice otrzyma osobny katalog, a usuwanie nie będzie czyściło cache ani plików innych silników.
- Obecny kontrakt generowania oczekuje pojedynczej fali audio; OmniVoice zwraca listę fal 24 kHz. Adapter będzie musiał zwalidować wynik, wybrać odpowiednią falę i znormalizować ją do obecnego przepływu.
- Istnieje osobny menedżer Whisper z postępem i statusem, który może posłużyć jako wzorzec UI; obecnie nie zarządza bezpiecznie usuwaniem modeli TTS.
- Voice design w aplikacji jest obecnie powiązany z VoxCPM2. Dodanie silnika do listy nie wystarczy do udostępnienia projektowania głosu — wymaga ono osobnej ścieżki adaptera i UI.

## Uzgodnione decyzje

- **Użycie:** mod jest lokalny i niekomercyjny. OmniVoice będzie normalnie dostępny do generowania bez technicznych blokad funkcji.
- **Licencja:** kod OmniVoice jest Apache 2.0, a karta modelu podaje CC-BY-NC dla wag. UI i dokumentacja zachowają atrybucję, informację o niekomercyjnej licencji wag oraz ostrzeżenie karty modelu przed nieautoryzowanym klonowaniem głosu. Nie wprowadzamy technicznej blokady w aplikacji, ale plan nie zakłada komercyjnego użycia ani dystrybucji wag. [Oficjalna karta modelu](https://huggingface.co/k2-fsa/OmniVoice) · [ocena i źródła](./research/omnivoice-assessment.md).
- **Pliki:** wagi i wymagane pliki modelu trafią do `models/tts/omnivoice/`. Środowisko Pythona będzie oddzielne od VoxCPM2 i Reverb; jego katalog nie jest jeszcze ustalony i nie będzie częścią usuwania samych wag.
- **Instalacja:** aplikacja pobierze model z oficjalnego źródła i pozwoli ręcznie umieścić pliki w katalogu. Po sprawdzeniu kompletności dalsza praca z modelem będzie lokalna.
- **Tryby:** dostępne będą generowanie, klonowanie z referencji, voice design i znaczniki niejęzykowe. Voice design dla polskiego dostanie oznaczenie eksperymentalne; automatyczne emocje nie będą obiecywane bez weryfikacji.
- **Niekompletne pliki:** pokazać konkretne braki lub uszkodzenia, zablokować ładowanie i zachować pliki. Ich usunięcie proponować dopiero po potwierdzeniu.
- **Usuwanie załadowanego modelu:** blokować usunięcie podczas generowania. Po zakończeniu zadania prosić o potwierdzenie, wyładować OmniVoice i usunąć tylko jego katalog wag. Zachować wybór silnika ze statusem „model niezainstalowany”; nie przełączać samoczynnie na inny silnik.
- **Proces:** OmniVoice działa w osobnym procesie i środowisku Pythona. Główna aplikacja zachowuje kontrolę nad zadaniami i pilnuje wspólnego użycia GPU.
- **Transkrypcja referencji:** jeśli aktywna próbka nie ma transkrypcji, istniejący lokalny Whisper zaproponuje tekst do odsłuchu, korekty i potwierdzenia. Gdy Whisper jest niedostępny, użytkownik wpisze tekst ręcznie. Nie przekazywać niepotwierdzonego ASR jako transkrypcji referencyjnej.
- **Język i jakość voice design:** opis głosu będzie wpisywany po angielsku, a tekst próbki po polsku, niezależnie od języka UI. Użyć istniejącej jakości postaci bez nowych kontrolek jakości; zapisać użyte parametry przy próbce i nie zmieniać ustawień postaci.

## Proponowana architektura i przebieg

### 1. Zarządzanie modelem

- Rozdzielić katalogi: wagi i tokenizer w `models/tts/omnivoice/`; odizolowane środowisko Pythona w osobnym katalogu aplikacji, np. `.tools/venvs/omnivoice/`. Usunięcie wag nie usuwa środowiska.
- Przypiąć rewizję oficjalnego modelu i wymaganych zależności; wyświetlić rewizję, źródło, rozmiar i pliki wymagane do gotowości. Główny checkpoint oraz tokenizer audio są wymagane; Whisper/ASR pozostaje osobnym komponentem.
- Pobierać do katalogu stagingowego, raportować postęp dla każdego komponentu, walidować wymagane pliki i dopiero wtedy publikować jako instalację gotową. Błąd lub przerwanie pozostawia pliki jako niekompletne i blokuje ładowanie.
- Ręczne wgranie kończy się akcją „Sprawdź pliki”. Raport wskazuje brakujące/niewłaściwe pliki i ścieżki; nie uruchamia dowolnego kodu znalezionego w folderze.
- Panel modelu pokazuje osobno ścieżkę wag i środowiska, stan (brak / niekompletny / gotowy / ładowanie / w pamięci / błąd), rewizję, rozmiar i miejsce na dysku. Akcje: pobierz, sprawdź pliki, wczytaj/wyładuj, pokaż folder i usuń.
- Usuwanie ograniczyć do kanonicznego, zarządzanego katalogu OmniVoice. Potwierdzenie pokazuje dokładną ścieżkę i ilość zwalnianego miejsca. Odrzucić ścieżki poza katalogiem oraz dowiązania/junctions prowadzące poza niego.
- Uwzględnić, że tryb offline dubbingu hybrydowego ustawia zmienne Hugging Face offline w procesie serwera. Pobieranie musi odbywać się jawnie w instalatorze z kontrolowanym dostępem do sieci; worker po instalacji ma ładować wyłącznie lokalne pliki.

### 2. Worker i integracja silnika

- Dodać nadzorowany worker w osobnym interpreterze Pythona. Główny serwer steruje startem, statusem, ładowaniem, generowaniem, anulowaniem, wyładowaniem i zamknięciem workera.
- Komunikacja wyłącznie prywatnym kanałem lokalnym; worker nie wystawia usługi dostępnej z sieci. Konkretny transport IPC dobrać w implementacji.
- Żądanie generowania przenosi typ operacji, tekst, parametry, ścieżkę lokalnej referencji i transkrypcję, a odpowiedź: plik/falę audio, częstotliwość, metadane, błędy i postęp.
- Wspólny scheduler blokuje równoległe użycie GPU i utrzymuje najwyżej jeden aktywny silnik TTS. Przełączenie silnika wyładowuje poprzedni model przed załadowaniem nowego.
- Normalizować wyjście OmniVoice do pojedynczej fali wymaganej przez pipeline, jawnie konwertować 24 kHz do docelowego formatu zapisu i zachować poprawne czasy, statystyki, tokeny, fingerprinty i `engine_id` wygenerowanego pliku.
- Awaria, timeout lub zamknięcie workera ma czytelnie zatrzymać dane zadanie, zwolnić blokady i umożliwić ponowne uruchomienie. Nie przełączać w tle na VoxCPM2/Reverb.

### 3. Przepływy głosów i UI

- Dodać OmniVoice do selektora silnika i statusu runtime. Jeżeli wagi są nieobecne, pozostawić OmniVoice wybrany i pokazać instalację; generowanie pozostaje niedostępne do czasu instalacji.
- Dialogi domyślnie klonują aktywną referencję postaci zgodnie z jej językiem i transkrypcją. Brakująca transkrypcja uruchamia lokalną propozycję Whisper do zatwierdzenia; bez Whispera użytkownik wpisuje ją sam. Zapisać silnik, rewizję modelu i użyte parametry przy wygenerowanym pliku.
- Rozszerzyć projektowanie próbki tak, aby OmniVoice mógł stworzyć kandydat z angielskiego opisu i polskiego tekstu. Użytkownik odsłuchuje, zatwierdza tekst/transkrypcję i jawnie zapisuje próbkę; parametry próbki zapisują się bez zmiany profilu postaci.
- Pokazać i parsować udokumentowane znaczniki niejęzykowe w tekście, nie usuwać ich po zapisie i ostrzegać o znacznikach nieobsługiwanych przez wybrany silnik. Nie mapować automatycznie zwykłych słów na emocje bez zweryfikowanej reguły.
- Zachować istniejące rozmieszczenie i hierarchię UI. Zarządzanie modelami umieścić przy statusie silnika, a obsługę referencji/próbek przy bibliotece głosów; nie mieszać plików wag z próbkami głosu.

### 4. Schemat przepływu lokalnego

```mermaid
flowchart LR
  UI[Interfejs] --> S[Serwer aplikacji i scheduler GPU]
  S -->|lokalne IPC| W[Worker OmniVoice · osobny Python]
  W --> M[models/tts/omnivoice · model i tokenizer]
  W --> O[Kandydat audio i metadane]
  S -->|gdy brakuje transkrypcji| ASR[Whisper lokalny]
  DL[Instalator: jawne pobranie lub import ręczny] --> M
```

Sieć służy wyłącznie do jawnego pobrania plików podczas instalacji. Synteza, klonowanie, voice design, transkrypcja i odsłuch działają lokalnie.

## Plan realizacji i weryfikacji

1. **Kontrakt workera i adaptera:** uruchamianie, status, IPC, obsługa błędów/anulowania, normalizacja fali 24 kHz, scheduler GPU i testy kontraktu bez wag.
2. **Instalator i walidator:** manifest wymaganych plików, rewizje, pobieranie do stagingu, postęp/anulowanie, ręczna walidacja, ścieżki i raport błędów.
3. **Bezpieczne usuwanie:** sprawdzanie zajętości, potwierdzenie, wyładowanie workera, kontrola ścieżki/dowiązań, usunięcie samych wag, ponowna instalacja.
4. **Integracja dialogów:** rejestracja i wybór silnika, klonowanie z próbek postaci, transkrypcje (Whisper + potwierdzenie lub ręczne), zapisywanie metadanych i odtwarzanie wyników.
5. **Voice design i znaczniki:** kandydackie próbki, angielski opis + polski tekst, użycie jakości postaci i zapis parametrów, oznaczenie eksperymentalne voice design PL, znaczniki niejęzykowe i ostrzeżenia walidacyjne.
6. **Panel UI i dokumentacja:** status silnika/modelu, lokalizacje, licencja/atrybucja, instalacja, import, walidacja, wczytanie, wyładowanie i usuwanie; kontrola stylu i responsywności.
7. **Pełna weryfikacja:** testy jednostkowe adaptera i parsera, integracyjne cyklu życia workera, scenariusze UI, testy ścieżek/dowiązań/usuwania, próba offline po instalacji, testy regresji VoxCPM2/Reverb/hybrydowego ASR oraz pomiary czasu i szczytowej pamięci GPU na RTX 4090.

## Kryteria akceptacji

- Użytkownik może pobrać albo ręcznie umieścić komplet plików; aplikacja pokazuje dokładną ścieżkę i nie oznacza niekompletnej instalacji jako gotowej.
- Po instalacji i wyłączeniu dostępu do sieci możliwe jest lokalne wczytanie oraz wygenerowanie/odsłuchanie pliku OmniVoice.
- Można usunąć wagi OmniVoice, ale nie podczas generowania; aplikacja pokazuje ścieżkę, wymaga potwierdzenia, wyładowuje model i nie usuwa środowiska Pythona, cache Hugging Face, próbek ani plików pozostałych silników.
- Po usunięciu OmniVoice pozostaje wybranym silnikiem ze statusem „model niezainstalowany”; żadna synteza nie przechodzi po cichu na inny silnik.
- Kwestie, próbki i ich metadane zachowują poprawny format/czas audio, źródło głosu, silnik i rewizję modelu; VoxCPM2/Reverb nie zmieniają wyników.
- Brakująca transkrypcja jest proponowana przez lokalny Whisper do potwierdzenia albo wpisywana ręcznie; niepotwierdzony tekst ASR nie jest używany do klonowania.
- Voice design opisuje ograniczenia jakości polskiej, a markery niejęzykowe są widoczne, zapisane i walidowane.
- Nie można przez manipulację ścieżką, dowiązanie ani ręczny import skasować plików poza katalogiem OmniVoice lub wykonać dołączonego kodu.

## Pomiary przed wydaniem

- Zmierzyć czas pierwszego i kolejnych generowań, zużycie pamięci GPU, czas przełączania silników i zwalnianie VRAM na RTX 4090; dobrać domyślne parametry jakości na podstawie odsłuchu, bez obiecywania szybkości benchmarkowej producenta.
- Odsłuchać polski zestaw kontrolny: klonowanie z polską próbką, voice design z angielskiego opisu, znaczniki niejęzykowe oraz problematyczne krótkie frazy, m.in. STRREF 706. Udokumentować wynik przed ustawieniem OmniVoice jako domyślnego (pozostaje VoxCPM2 bez osobnej decyzji).

## Stan wdrożenia · 13 grudnia 2026

- Dodano OmniVoice jako trzeci, lokalny silnik TTS z osobnym workerem i środowiskiem Pythona. Zintegrowano generowanie dialogów, klonowanie z referencji, projektowanie głosu z angielskiego opisu i polskiego tekstu oraz udokumentowane znaczniki niejęzykowe. Domyślny silnik pozostał VoxCPM2.
- Dodano instalator z przypiętą rewizją, postępem i anulowaniem, walidację ręcznych plików, staging z atomową publikacją, podgląd ścieżek i rozmiaru oraz potwierdzane usuwanie samych wag. Usuwanie i instalacja są synchronizowane z ładowaniem i generowaniem.
- Dodano lokalną propozycję transkrypcji Whisper z obowiązkowym odsłuchem/korektą i osobnym zapisem. Niepotwierdzony tekst nie jest używany do klonowania.
- Dodano walidację punktów przekierowania Windows i bezpiecznej ścieżki workera, limity oczekiwania oraz zatrzymanie workera przy anulowaniu generowania.
- Weryfikacja kodu: pełny zestaw `pytest` — **255 passed, 12 skipped**; walidacja składni Pythona i JavaScript oraz `git diff --check` bez błędów. Przegląd kodu i bezpieczeństwa nie wykazał otwartych blockerów.
- **Do wykonania po pobraniu wag na docelowym komputerze:** próbne wczytanie i generowanie offline, odsłuch polskiego zestawu kontrolnego (w tym STRREF 706), sprawdzenie wszystkich znaczników niejęzykowych oraz pomiar czasu i szczytowej pamięci GPU na RTX 4090. W tym wdrożeniu nie pobierano wag ani nie uruchamiano modelu, więc jakość i wydajność nie są jeszcze potwierdzone.
