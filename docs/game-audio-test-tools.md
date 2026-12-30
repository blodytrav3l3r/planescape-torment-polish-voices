# Przechwytywanie audio gry do testów

Narzędzia zapisują wyjście domyślnego urządzenia audio Windows przez WASAPI loopback. Nie zmieniają głośności ani ustawień gry. Nagranie obejmuje cały dźwięk odtwarzany przez domyślne urządzenie, także inne aplikacje.

## Przygotowanie

Zainstaluj zależności testowe. `PyAudioWPatch` udostępnia urządzenia loopback WASAPI w Windows.

```powershell
py -3.11 -m venv .venv-tests
.\.venv-tests\Scripts\python.exe -m pip install -r requirements-test.txt
```

Opcjonalnie sprawdź dostępne wyjścia loopback:

```powershell
.\.venv-tests\Scripts\python.exe scripts\capture_game_audio.py --list-devices
```

## Nagranie próby

Przygotuj dialog w grze, uruchom rejestrator i w czasie odliczania wróć do gry. Wybierz odpowiedź, poczekaj na następną kwestię NPC, a rejestrator zakończy pracę po zadanym czasie. `Ctrl+C` kończy nagranie wcześniej.

```powershell
.\.venv-tests\Scripts\python.exe scripts\capture_game_audio.py `
  --output local-test-captures\dak-kon-59168.wav `
  --seconds 25 `
  --start-delay 5 `
  --strref 59168 `
  --label "Odpowiedź Bezimiennego przed kolejną kwestią Dak'kona"
```

Obok WAV powstanie plik JSON z czasem UTC, długością, urządzeniem, parametrami audio, STRREF-em i opisem próby. Przedziały próbek audio są indeksowane od początku pliku WAV.

## Raport aktywności

```powershell
.\.venv-tests\Scripts\python.exe scripts\analyze_game_audio_capture.py `
  local-test-captures\dak-kon-59168.wav `
  --json-out local-test-captures\dak-kon-59168.analysis.json
```

Raport pokazuje odcinki powyżej progu `-48 dBFS`; próg, rozmiar okna i łączenie krótkich przerw można zmienić argumentami CLI. To wskazuje, czy w nagraniu jest sygnał audio, ale **nie rozpoznaje mówcy ani tekstu**. Odcinek trzeba porównać ze znanym plikiem Bezimiennego i przebiegiem dialogu.

Przykładowy test logiki analizy bez uruchamiania gry i bez urządzenia audio:

```powershell
python -m pytest tests\test_game_audio_diagnostics.py -q
```

Katalog `local-test-captures` jest lokalny i pomijany przez Git. Nie umieszczaj tam prywatnych nagrań przeznaczonych do publikacji.
