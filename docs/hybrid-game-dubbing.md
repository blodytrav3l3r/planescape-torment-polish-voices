# Lokalny dubbing hybrydowy

Funkcja pozwala zachować słowa z polskiego nagrania gry i wygenerować brakujące fragmenty przy użyciu wybranego w aplikacji silnika TTS. Standardowe generowanie VoxCPM2 i Reverb-TTS pozostaje bez zmian.

## Lokalny model ASR

ASR używa Whisper large-v3-turbo przez Transformers. W panelu **Model ASR** w zakładce Dubbing hybrydowy można jednorazowo pobrać przypiętą wersję modelu do domyślnego katalogu `models/asr/whisper-large-v3-turbo`. Pobieranie uruchamia się wyłącznie po kliknięciu; pokazuje postęp i można je anulować. Wymaga około 1,62 GB pobrania oraz dodatkowego wolnego miejsca. Po pobraniu rozpoznawanie działa lokalnie i offline; audio oraz tekst nie trafiają do usług zewnętrznych.

Panel pokazuje stan pobierania, wczytywania, pracy i zwalniania pamięci, ścieżkę, wolne miejsce, błędy oraz urządzenie obliczeniowe. Można wczytać model z wyprzedzeniem albo zwolnić pamięć GPU. Rozpoznawanie automatycznie wczyta model, jeśli wagi są obecne, a panel odświeża się podczas tej pracy. Model jest przypięty do repozytorium `openai/whisper-large-v3-turbo` i zatwierdzonej rewizji źródłowej; nie pobieramy aktualizacji samoczynnie.

Domyślną ścieżkę można zmienić w `config/local.toml`:

```toml
[paths]
asr_model = "D:/Modele/whisper-large-v3-turbo"
```

Przy instalacji przez interfejs nie trzeba ręcznie układać plików. Ręczne umieszczenie modelu nadal jest obsługiwane: katalog musi zawierać konfigurację modelu i procesora (`config.json`, `generation_config.json`, `preprocessor_config.json`), pliki tokenizera oraz wagi `*.safetensors`. Jeśli używany jest indeks shardów, każdy plik wymieniony w `model.safetensors.index.json` musi być obecny obok niego. Wagi nie są częścią repozytorium.

Kod transkrypcji ustawia tryb offline Transformers i ładuje model przez `local_files_only`. Plik audio pozostaje w pamięci procesu; rekordy transkrypcji i podziału są zapisywane lokalnie obok stanu aplikacji. Nie są wysyłane do usług zewnętrznych.

## Zakładka Dubbing hybrydowy

Zakładka zbiera wszystkie kwestie z polskim dubbingiem gry w jednej, paginowanej bibliotece. Można je filtrować po statusie rozpoznania, postaci i grupie, wyszukiwać po STRREF/ResRef/tekście, sortować oraz zaznaczać do 250 pozycji w kolejce. Przycisk w karcie dialogu otwiera tę samą kwestię w nowym widoku.

Przed dodaniem partii do kolejki aplikacja pokazuje kontrolę gotowości i powody pominięcia pozycji. Kolejka przetwarza jedną kwestię naraz, pokazuje postęp etapami i utrwala stan lokalnie obok pliku stanu projektu. Po restarcie można ponowić pozycje przerwane w trakcie; bieżąca kwestia jest uruchamiana ponownie od początku. Można przerwać bieżącą kwestię albo całą kolejkę.

## Przepływ w szczegółach kwestii

1. Rozwiń **Zachowaj dubbing i dograj braki** i uruchom lokalne rozpoznanie.
2. Sprawdź transkrypcję i segmenty. Dla każdego fragmentu wybierz źródło: oryginalny dubbing albo AI. Fragment z gry wymaga poprawnych granic czasu; wybierz też głos narratora lub postaci.
3. Zapisz podział jako potwierdzony, a następnie wygeneruj brakujące fragmenty. Długie zadanie pokazuje postęp i można je anulować między etapami inferencji.
4. Odsłuchaj osobnego kandydata. Dopiero przyciskiem **Użyj jako aktywne nagranie** tworzysz nowy wariant. Oryginał i poprzednie nagranie zostają zachowane; nowy wariant nadal wymaga zwykłego zatwierdzenia audio przed użyciem w paczce.

Transkrypcja i dopasowanie są propozycją. Wymowa nazw własnych, hałas, muzyka i różnice między dubbingiem a tekstem TLK mogą obniżyć dokładność. Jeśli rozpoznanie wykryje słowa z oryginalnego nagrania, których nie ma w polskim tekście, interfejs pokaże je i zablokuje potwierdzenie podziału, dopóki użytkownik ich nie odsłucha i świadomie nie zaznaczy, że można je pominąć. Dzięki temu dodatkowe słowa oryginału nie znikają po cichu. Interfejs wymaga sprawdzenia segmentów przed syntezą i odsłuchu przed przejęciem kandydata. Kolejka pozwala przetwarzać partie, ale decyzja o podziale i aktywacji audio pozostaje ręczna. Benchmark modeli i wyrównywanie zewnętrznym alignerem pozostają osobnym etapem planu.

Stan i postęp kolejki wracają po odświeżeniu strony oraz po restarcie serwera. Po restarcie nie da się wznowić przerwanego wywołania modelu w środku: kolejka ponownie uruchamia bieżącą kwestię od początku, a zapisane transkrypcje i zatwierdzone podziały pozostają dostępne. Anulowanie zatrzymuje zadanie między wywołaniami modelu — aktualnego wywołania ASR/TTS nie da się przerwać w połowie.

## Dane i bezpieczeństwo

- Klient przekazuje identyfikator znany z lokalnego manifestu, nigdy ścieżkę pliku.
- Transkrypcja jest dostępna tylko dla kwestii z przypisanym dubbingiem z gry.
- Czas audio i rozmiar wejścia są ograniczone; wadliwe zakresy segmentów są odrzucane.
- Kandydat otrzymuje sumę kontrolną oraz fingerprint źródła i tekstu. Zmiana tekstu, głosu lub źródła wymaga utworzenia nowego kandydata.
- Kandydat najpierw powstaje w lokalnym katalogu roboczym i nie trafia do paczki bez przejęcia, odsłuchu oraz zwykłego zatwierdzenia.

Plan dalszego benchmarku i rozwoju: [plan dubbingu hybrydowego](plan-hybrid-game-dubbing.md) oraz [badanie lokalnych modeli ASR](research/research-local-polish-asr-alignment.md).
