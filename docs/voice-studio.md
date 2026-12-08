# Lokalna pracownia polskich głosów

Pracownia łączy 480 plików TRA angielskiego moda z tekstami o tych samych StrRefach w lokalnym `pl_PL/dialog.tlk`. Manifest dialogów i raport są generowane do ignorowanego przez Git `manifests/generated/`; nie zapisują się w repozytorium teksty gry ani ścieżki audio.

## Uruchomienie

W PowerShell, z katalogu projektu:

```powershell
.\scripts\run_voice_studio.ps1
```

Otwórz `http://127.0.0.1:8765`. Serwer nasłuchuje wyłącznie na loopback. Wymaga środowiska `.venv-voices` opisanego w głównym README, lokalnego moda EN oraz instalacji gry z polskim `dialog.tlk`.

## Przepływ danych

- `scripts/build_dialogue_manifest.py` parsuje definicje `@StrRef = ~tekst~ [ResRef]`, odczytuje TLK V1 (najpierw UTF-8, a przy niepoprawnych sekwencjach Windows-1250) i sprawdza audio w grupie wskazanej przez komponent WeiDU.
- `manifests/generated/dialogues.json` zawiera angielski tekst moda, polski tekst gry, postać, komponent, StrRef, ResRef i względną ścieżkę audio. `dialogues-report.json` wylicza braki oraz StrRefy z wieloma ResRefami.
- `app/server.py` udostępnia manifest, lokalne audio z obsługą HTTP Range, stan zaznaczeń, próbki postaci, kolejkę generowania VoxCPM2 i ręczne zatwierdzanie. Kandydackie próbki głosu generowane w panelu trafiają lokalnie do `generated/voice-samples/`; nie podmieniają aktywnej próbki, dopóki użytkownik ich nie odsłucha i nie wybierze.
- `web/` zawiera interfejs bez zewnętrznych usług. Referencje wgrane przez użytkownika trafiają do ignorowanego `models/voices/`; własny stan do `manifests/generated/studio-state.json`; wyniki TTS do ignorowanego katalogu `generated/audio/`.
- Dla każdej postaci domyślna próbka referencyjna jest pierwszą kwestią tej postaci w modzie EN. W panelu można wybrać inną linię tej postaci lub wgrać plik WAV/OGG/FLAC.
- Tryb domyślny „Steruj polską wymową i zachowaj barwę” przekazuje do VoxCPM2 próbkę audio bez angielskiej transkrypcji. Polecenie głosowe ustawia naturalną polską wymowę, a użytkownik może opisać wysokość tonu, barwę i styl. W trybie „Wiernie odtwórz audio i transkrypcję” model dostaje także tekst referencji; może lepiej zachować ekspresję, ale angielski tekst źródłowy może utrwalić angielską wymowę.
- Przycisk „Wygeneruj próbkę głosu” tworzy polskie audio z tekstu próbnego i aktualnej referencji postaci. Kandydatów można odsłuchać i wybrać jako nową aktywną próbkę. Polski tekst aktywowanej próbki jest zapisywany jako jej transkrypcja.
- Instrukcje tonu, barwy i akcentu są sterowaniem promptem VoxCPM2, nie twardą korekcją sygnału. Mogą zmienić wynik między próbami; nie gwarantują całkowitego usunięcia akcentu. Przed generowaniem całej obsady należy odsłuchać kilka prób.
- Generowanie audio zapisuje PCM WAV do odsłuchu i późniejszego przygotowania do formatu gry.

## Zawartość źródeł na tej instalacji

Manifest zbudowany 8 grudnia 2026 r. zawiera 14 404 kwestie dla 480 postaci: 2 401 towarzyszy, 749 ważnych NPC, 1 284 NPC pobocznych i 9 970 NPC pomniejszych. Każdy wpis ma niepusty tekst PL, ResRef i istniejące nagranie źródłowe. 21 StrRefów łączy się z więcej niż jednym ResRefem; pracownia je oznacza, a raport zapisuje pełne konflikty. Przed przygotowaniem instalatora WeiDU trzeba ręcznie rozstrzygnąć, które przypisanie audio ma obowiązywać w tych przypadkach.

## Zasady dystrybucji

Manifesty, wyciągnięte teksty TLK, źródłowe nagrania moda, modele i syntezy pozostają lokalne. Projekt śledzi jedynie kod i dokumentację. Przed udostępnieniem paczki moda trzeba osobno sprawdzić prawa do źródeł, referencji głosu i wyników.
