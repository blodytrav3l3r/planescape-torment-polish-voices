# Polskie audio do Planescape: Torment EE

[English documentation](README.en.md) · [Indeks dokumentacji](docs/README.md)

Voice Studio to lokalna pracownia polskiego dubbingu do Planescape: Torment Enhanced Edition. Łączy polskie teksty gry z kwestiami i referencjami angielskiego moda, generuje audio i przygotowuje odwracalny instalator WeiDU.

## Wymagania

- Windows, PowerShell, Python 3.11 i Git.
- Lokalna gra z `lang/pl_PL/dialog.tlk` i `chitin.key` oraz źródła angielskiego moda z TP2, TRA i audio.
- Kompatybilna karta NVIDIA i środowisko CUDA dla syntezy GPU. Wymagania zależą od modelu.
- Lokalny WeiDU do budowania instalatora. FFmpeg przydaje się do niezależnego odsłuchu i konwersji.

## Instalacja i uruchomienie

```powershell
py -3.11 -m venv .venv-voices
.\.venv-voices\Scripts\python.exe -m pip install --upgrade pip
.\.venv-voices\Scripts\python.exe -m pip install torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu128
.\.venv-voices\Scripts\python.exe -m pip install -r requirements-lock.txt
.\scripts\run_voice_studio.ps1
```

Przy pierwszym uruchomieniu launcher zapyta o katalogi gry i angielskiego moda, zapisze je w `config/local.toml`, zweryfikuje cache manifestu i wyświetli adres lokalny. Manifest przebuduje, gdy zmienią się źródła lub pliki wynikowe będą uszkodzone. Domyślnie jest to `http://127.0.0.1:8765`. Jeśli port jest zajęty, użyj adresu z konsoli. Serwer zatrzymasz przez Ctrl+C. Szczegóły konfiguracji znajdziesz w [instrukcji aplikacji](docs/application.md).

## Praca z audio

1. Wybierz postać i sprawdź aktywną referencję w ustawieniach głosu. Możesz zaimportować próbkę lub zapisać ją w bibliotece. Próbka Hi-Fi dla VoxCPM2 zawiera dokładną transkrypcję.
2. Wybierz silnik syntezy. W zakładce **Modele lokalne** zarządzaj pobieraniem i plikami modeli.
3. Generuj kwestie, obserwuj postęp, odsłuchuj i zatwierdzaj wyniki. Słownik wymowy i podgląd tekstu pozwalają poprawiać wejście TTS bez zmiany tekstu gry.
4. Sprawdzaj wersje audio w kartach kwestii. Zmiana silnika zachowuje przypisane głosy i pokazuje liczniki danego modelu.
5. Odpowiedzi gracza są dostępne w osobnym widoku **Bezimienny**, otwieranym z panelu **Kwestie**. Można tam ustawić jego głos, generować i zatwierdzać odpowiedzi oraz przeglądać kontekst dialogu.
6. W **Budowanie moda** wybierz źródło audio lub konkretną wersję generowania, sprawdź gotowość i zbuduj ZIP. Opcjonalnie dodaj eksperymentalny komponent głośniczków Bezimiennego do UI gry; wymaga zgodnego `UI.MENU`. Aplikacja nie instaluje moda w grze.

VoxCPM2, Reverb-TTS, OmniVoice oraz Drama 3 Q3_K_S, Q4_K_S i W4A8 są wariantami lokalnej syntezy. Q3/Q4 używają `audio.cpp`; W4A8 korzysta z osobnego, izolowanego środowiska ComfyUI/PyTorch. W4A8 wymaga przygotowania runtime i wag zgodnie z [instrukcją W4A8](docs/drama3-w4a8.md); aplikacja nie pobiera tego środowiska. Whisper large-v3-turbo służy do lokalnej transkrypcji i kontroli jakości. Zobacz [instrukcję dubbingu hybrydowego](docs/hybrid-game-dubbing.md) i [odpowiedzi Bezimiennego](docs/nameless-responses.md).

Błędy polskiego dubbingu zgłaszaj przez [formularz GitHub Issues](https://github.com/blodytrav3l3r/planescape-torment-polish-voices/issues/new?template=audio-bug.yml). Nie potrzeba Voice Studio ani dodatkowych narzędzi. STRREF i zrzut ekranu są opcjonalne. Szczegóły: [instrukcja zgłaszania błędów](docs/reporting-audio-issues.md).

## Testy

```powershell
py -3.11 -m venv .venv-tests
.\.venv-tests\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv-tests\Scripts\python.exe -m pytest --quiet --tb=short
node --check web/app.js
node --check web/i18n.js
```

Testy korzystają z danych testowych i nie wymagają GPU ani wag. Hooki Git można zainstalować przez `.\scripts\install_git_hooks.ps1`. Hook pre-commit zwiększa wersję patch w `VERSION`.

Do prób dźwięku gry na Windows użyj [narzędzi przechwytywania audio](docs/game-audio-test-tools.md). Nagranie loopback obejmuje wyjście domyślnego urządzenia audio i zapisuje lokalne metadane.

## Prywatność i licencje

Pliki gry i moda, manifesty, próbki, wagi, konfigurację lokalną i wygenerowane audio trzymaj poza Git. Licencje modeli są różne. Przed dystrybucją sprawdź osobno prawa do tekstów gry, referencji głosu i wyników syntezy. [Indeks dokumentacji](docs/README.md) prowadzi do instrukcji, badań i planów historycznych.
