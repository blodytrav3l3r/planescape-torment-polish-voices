# Lokalna pracownia polskich głosów

Dokumentacja architektury aplikacji, instalacji, bezpieczeństwa i API znajduje się w [pełnej dokumentacji aplikacji](application.md); lista tras i formatów żądań jest w [referencji API](api-reference.md).

Pracownia łączy 480 plików TRA angielskiego moda z tekstami o tych samych StrRefach w lokalnym `pl_PL/dialog.tlk`. Manifest dialogów i raport są generowane do ignorowanego przez Git `manifests/generated/`; nie zapisują się w repozytorium teksty gry ani ścieżki audio.

## Uruchomienie

W PowerShell, z katalogu projektu:

```powershell
.\scripts\run_voice_studio.ps1
```

Otwórz `http://127.0.0.1:8765`. Serwer nasłuchuje wyłącznie na loopback. Wymaga środowiska `.venv-voices` opisanego w głównym README, lokalnego moda EN oraz instalacji gry z polskim `dialog.tlk`.

## Przepływ danych

- `scripts/build_dialogue_manifest.py` parsuje definicje `@StrRef = ~tekst~ [ResRef]`, odczytuje TLK V1 (najpierw UTF-8, a przy niepoprawnych sekwencjach Windows-1250), indeksuje StrRefy odpowiedzi z plików KEY/BIFF/DLG i sprawdza audio w grupie wskazanej przez komponent WeiDU.
- `manifests/generated/dialogues.json` zawiera angielski tekst moda, polski tekst gry, postać, komponent, StrRef, ResRef i względną ścieżkę audio. `dialogues-report.json` wylicza braki oraz StrRefy z wieloma ResRefami.
- `app/server.py` udostępnia manifest, lokalne audio z obsługą HTTP Range, stan zaznaczeń, próbki postaci, kolejkę syntezy wybranego silnika, poprawki tekstu, wykluczenia, gotowość paczki i kompilowanie archiwum WeiDU. Dostępne silniki TTS to VoxCPM2, Reverb-TTS, OmniVoice, Drama 3 Q3/Q4 GGUF oraz Drama 3 W4A8 w osobnym runtime ComfyUI/PyTorch. Próbki głosu generowane w panelu trafiają lokalnie do `generated/voice-samples/`; nie podmieniają aktywnej próbki, dopóki użytkownik ich nie odsłucha i nie wybierze.
- `web/` zawiera interfejs bez zewnętrznych usług. Referencje wgrane przez użytkownika trafiają do ignorowanego `models/voices/`; własny stan do `manifests/generated/studio-state.json`; wyniki TTS do ignorowanego katalogu `generated/audio/`.
- Widok Bezimiennego korzysta z osobnego parsera DLG/TLK w `app/player_responses.py`. Przechowuje wersje audio i recenzje oddzielnie od dialogów NPC. Z kreatora paczki można opcjonalnie dodać eksperymentalny komponent WeiDU patchujący `UI.MENU` do odsłuchu odpowiedzi przed wyborem; rzeczywiste działanie w PST:EE wymaga weryfikacji na kopii gry. Zobacz [instrukcję odpowiedzi Bezimiennego](nameless-responses.md).
- Dla każdej postaci domyślna próbka referencyjna jest dobierana z czystej, cytowanej wypowiedzi tej postaci w modzie EN, jeśli taka istnieje. Interfejs oznacza próbkę według tekstu źródłowego jako czysty dialog, krótką wypowiedź, tekst mieszany z narracją albo brak wykrytej kwestii postaci. Z listy można odsłuchać i ustawić inną czystą wypowiedź; można też wgrać plik WAV/OGG/FLAC. Ocena tekstu nie potwierdza akustycznie tożsamości głosu, dlatego referencję trzeba odsłuchać.
- Profil narratora pozwala przeglądać wszystkie nagrania z moda, wyszukiwać je po postaci, StrRefie, ResRefie lub tekście, odsłuchiwać i wybierać jako wzorzec barwy. Wybrane nagranie nadal zawiera głos postaci źródłowej; nie jest to oryginalny głos narratora. Można też wskazać nagranie do wycięcia czystego fragmentu przed zapisaniem go jako referencji.
- Jeśli nagranie zawiera jednocześnie narratora i postać, panel ustawień pozwala odsłuchać wybrany zakres, podać początek i koniec w sekundach oraz zapisać wycinek jako nową referencję. Wycinek trwa od 1 do 30 sekund, jest zapisywany jako osobny PCM WAV, a plik źródłowy pozostaje bez zmian. Opcjonalnie można dopisać transkrypcję wyciętej kwestii.
- Tryb domyślny „Steruj polską wymową i zachowaj barwę” przekazuje do VoxCPM2 próbkę audio bez angielskiej transkrypcji. Polecenie głosowe ustawia naturalną polską wymowę, a użytkownik może opisać wysokość tonu, barwę i styl. W trybie „Wiernie odtwórz audio i transkrypcję” model dostaje także tekst referencji; może lepiej zachować ekspresję, ale angielski tekst źródłowy może utrwalić angielską wymowę.
- Przycisk „Wygeneruj próbkę głosu” tworzy polskie audio z tekstu próbnego i aktualnej referencji postaci. Kandydatów można odsłuchać, wybrać jako nową aktywną próbkę albo usunąć wraz z lokalnym plikiem audio. Usunięcie kandydatki nie zmienia aktywnej referencji postaci. Polski tekst aktywowanej próbki jest zapisywany jako jej transkrypcja.
- Instrukcje tonu, barwy i akcentu są sterowaniem promptem VoxCPM2, nie twardą korekcją sygnału. Mogą zmienić wynik między próbami; nie gwarantują całkowitego usunięcia akcentu. Przed generowaniem całej obsady należy odsłuchać kilka prób.
- Generowanie audio zapisuje PCM WAV do odsłuchu. Podczas kompilacji paczki lokalne biblioteki `soundfile` i `scipy` konwertują pliki do mono Ogg Vorbis 22,05 kHz pod rozszerzeniem `.WAV`, zgodnie z zasobami angielskiego moda.

## Zawartość źródeł na tej instalacji

Manifest zbudowany 8 grudnia 2026 r. zawiera 14 404 kwestie dla 480 postaci: 2 401 towarzyszy, 749 ważnych NPC, 1 284 NPC pobocznych i 9 970 NPC pomniejszych. Wszystkie wpisy mają ResRef i istniejące nagranie źródłowe. 78 kanonicznych StrRefów ma tekst zastępczy w polskim TLK: 69 to `.`, siedem `[no text]`, jeden `NULL NODE` i jeden `(.)`. Czterdzieści trzy wpisy oznaczone w angielskim modzie jako Null/Empty/Blank node, NULL albo brak tekstu zachowują kropkę i otrzymują w paczce prawidłowy plik Ogg Vorbis z 0,1 sekundy ciszy; nie trafiają do TTS. Pozostałe wymagają polskiego tekstu albo jawnego wykluczenia.

21 StrRefów z wieloma ResRefami jest przypisanych według ostatniego `STRING_SET` w komponencie `BEGIN @4` moda EN. Raport zawiera kandydatów, wybór i zasoby DLG z gry. Szczegóły są w [audycie mapowania](research-weidu-audio-packaging.md).

Dwa oryginalne ResRefy moda EN przekraczają limit 8 znaków (`HA106497V`, `VH106513V`). Filtr „Długie ResRefy” pokazuje je, a karta zachowuje nazwę źródłową i obok pokazuje jawne mapowanie używane w polskiej paczce (`HA106497`, `VH106513`). Kompilator wpisuje tę samą ośmioznakową nazwę w nawiasie TRA i nazwie pliku WAV, więc po instalacji wpis TLK wskazuje istniejący zasób audio. Nieznane długie ResRefy blokują kompilację do czasu dodania jawnego mapowania. To naprawia polską paczkę; nie zmienia źródłowej paczki EN.

Tłumaczenia uzupełniające i oznaczenia ciszy są śledzone w Git w `translations/pl_PL/dialogue-overrides.json`. Plik zawiera 35 polskich wersji brakujących tekstów oraz 43 wpisy z kropką oznaczone jako cisza. Nie modyfikuje to binarnego `pl_PL/dialog.tlk` gry.

## Tekst i kompilowanie paczki

- Panel pokazuje tekst źródłowy z `pl_PL/dialog.tlk` i osobno edytowalny polski tekst roboczy. Zapis tekstu dotyczy wszystkich wystąpień tego StrRefu i pozostaje w lokalnym stanie ignorowanym przez Git.
- Po wybraniu postaci przycisk „Zaznacz całą postać” zaznacza wszystkie jej kanoniczne kwestie kwalifikujące się do paczki, niezależnie od strony, wyszukiwania i filtrów. Ten sam przycisk zmienia się w „Odznacz postać”; brakujące teksty, wykluczenia i wpisy ciszy nie są wybierane do TTS.
- Przy dowolnym zaznaczeniu pojawia się „Odznacz całość” w pasku narzędzi; usuwa zaznaczenia ze wszystkich stron. „Odznacz stronę” nadal dotyczy tylko aktualnej strony.
- W ustawieniach głosów lista obsady pokazuje status referencji każdej postaci. Karta profilu podaje ocenę wybranej próbki, jej StrRef/ResRef i pozwala odsłuchać alternatywne, czyste kwestie z angielskiego moda. Jeśli mod nie zawiera czystej kwestii danej postaci, aplikacja oznacza referencję do ręcznej kontroli zamiast przedstawiać ją jako pewną.
- Gdy żadna czysta kwestia nie jest dostępna, wybierz istniejące nagranie jako aktywną referencję, odsłuchaj fragment w karcie „Wytnij czysty fragment z tej próbki”, ustaw granice i zapisz go. Wycinek zastępuje aktywną referencję, ale nie usuwa oryginalnego audio. Dla generowania w trybie wiernej referencji wpisz również transkrypcję wyciętych słów.
- Audyt tekstów EN dla 480 domyślnych referencji po automatycznym wyborze wykrył 323 czyste dialogi, 2 krótkie dialogi, 24 teksty mieszane i 131 bez wykrytej wypowiedzi postaci. Dobór preferuje pliki o długości 5–30 s; 448 z 480 mieszczą się w tym zakresie. To klasyfikacja tekstu i długości, nie odsłuchowe potwierdzenie aktora; wpisy mieszane i niepewne trzeba ręcznie odsłuchać albo zastąpić czystą próbką.
- Karty „Do odsłuchu” i „Zatwierdzone” filtrują listę dialogów według statusu nagrania. Ponowne kliknięcie aktywnej karty wyłącza filtr. Licznik „Do odsłuchu” obejmuje tylko aktualne polskie audio TTS bez zatwierdzenia; podglądy pilota i wpisy ciszy pustych węzłów nie są liczone jako próbki do odsłuchu. Zatwierdzenie można cofnąć również wtedy, gdy plik audio został ręcznie usunięty.
- Przycisk „Brak polskiego tekstu” filtruje nierozwiązane wpisy. Ich edytor ma puste pole z podpowiedzią; wpisz polski tekst i wybierz „Zapisz polski tekst”. Zapis dotyczy wszystkich wystąpień tego StrRefu i usuwa kwestię z filtra braków. Każdy wpis można też jawnie wykluczyć.
- „Kompiluj paczkę” jest aktywny, kiedy wszystkie uwzględniane StrRefy mają tekst i aktualne wygenerowane audio, mapowanie ResRefów jest poprawne, a lokalne WeiDU jest dostępne. Wynik to ZIP z instalatorem, TP2, TRA dla `pl_PL` i mono Ogg Vorbis 22,05 kHz w plikach `.WAV`, w `generated/packages/`. Sama kompilacja nie instaluje moda do gry.

## Zasady dystrybucji

Manifesty, wyciągnięte teksty TLK, źródłowe nagrania moda, modele i syntezy pozostają lokalne. Projekt śledzi jedynie kod i dokumentację. Przed udostępnieniem paczki moda trzeba osobno sprawdzić prawa do źródeł, referencji głosu i wyników.
