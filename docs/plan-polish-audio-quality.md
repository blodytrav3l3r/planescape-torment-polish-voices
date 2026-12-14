# Lokalna kontrola jakości polskiego audio

## Cel

Ułatwić wychwycenie niepoprawnie wymówionych, pominiętych lub powtórzonych słów oraz podstawowych usterek sygnału w wygenerowanych kwestiach. Kontrola pozostaje lokalna i wspomagająca. Nie ocenia emocji ani aktorstwa, nie zatwierdza i nie podmienia nagrań.

## Stan obecny

- Aplikacja używa lokalnego Whisper large-v3-turbo przez Transformers, zarządza jego instalacją i pamięcią oraz transkrybuje audio po polsku.
- SoundFile jest już używany do odczytu i zapisu audio.
- Przed wdrożeniem brakowało ścieżki sprawdzającej transkrypcję zapisanego polskiego TTS w widoku kwestii.

## Wdrożone

1. Przycisk **Sprawdź wymowę i jakość** w karcie z wygenerowanym polskim audio.
2. Endpoint `POST /api/audio/{line_id}/quality-check`; przyjmuje wyłącznie ID kwestii z manifestu, nie ścieżkę pliku.
3. Ponowne użycie istniejącego lokalnego Whispera. Jeśli model nie jest zainstalowany lub plik nie istnieje, API zwraca czytelny konflikt zamiast pobierać model samoczynnie.
4. Zachowawcze porównanie WER/CER, ignorujące wielkość liter i interpunkcję, ale zachowujące polskie znaki. Raport pokazuje transkrypcję, podejrzane różnice i powtórzenia.
5. Podstawowe sprawdzenie sygnału: czas trwania, częstotliwość, cisza na początku/końcu i możliwe przesterowanie.
6. Audio jest limitowane do 16 MB, 60 sekund i 48 kHz. W jednym procesie działa najwyżej jedna kontrola; kolejne żądanie dostaje 409 zamiast czekać i gromadzić dane w pamięci. Wynik jest odrzucany, jeżeli tekst albo aktywny plik zmienią się w trakcie analizy.
7. Interfejs aktualizuje tylko kartę danej kwestii. Zmiana tekstu lub ponowne generowanie usuwa raport z bieżącego widoku.

## Decyzje i ograniczenia

- Wykorzystujemy istniejący Whisper zamiast instalować Faster-Whisper jako drugi ASR: aplikacja ma już model, lokalny tryb pracy oraz wspólną blokadę GPU.
- Wynik ASR jest wskazówką. Whisper może błędnie rozpoznać poprawną wymowę lub nie wykryć błędu; WER/CER nie mierzą naturalności i ekspresji.
- Normalizacja nie przepisuje liczb, nazw własnych ani fleksji. Taka normalizacja mogłaby ukryć błędną wymowę. Zachowujemy polskie diakrytyki.
- Nie uruchamiamy tej kontroli automatycznie po każdej syntezie: ASR może długo wczytywać model i używa GPU. Nie dodajemy automatycznych prób zmiany seed/CFG ani rankingu „najlepszego” nagrania na podstawie WER.
- Kontrola działa synchronicznie w lokalnym żądaniu HTTP, bez osobnej kolejki ani anulowania. Pierwsze użycie może czekać na wczytanie Whispera; UI komunikuje ten czas, a pozostałe przyciski kontroli są wyłączone do końca analizy.
- Kontrola używa istniejącego mechanizmu synchronizacji ASR/TTS. Jej wynik jest tymczasowy i nie jest trwałym rekordem projektu.
- Źródła i licencje bibliotek opisano w [researchu](research/polish-audio-qc.md). Na tym etapie nie dodano nowych zależności.

## Następne etapy po zebraniu odsłuchów

1. Zebrać ręcznie oceniony zestaw polskich kwestii, w tym trudne nazwy, liczebniki, szept i syczące głoski.
2. Porównać transkrypcje Whisper z odsłuchem i ustalić progi ostrzeżeń; nie przyjmować WER=0 jako kryterium automatycznego zatwierdzenia.
3. Ewentualnie dodać trwały raport z fingerprintem wersji audio/tekstu/modelu, jeśli okaże się potrzebny do pracy na wielu nagraniach.
4. Dopiero po benchmarku rozważyć dodatkowy aligner, VAD lub kontrolowane ponowienie syntezy. Każdy retry musi zachowywać poprzednie wersje i wymagać odsłuchu.
