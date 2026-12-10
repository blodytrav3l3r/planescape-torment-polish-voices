# Plan wdrożenia: projektowanie i zarządzanie głosami

**Status:** plan zapisany na przyszłość; wdrożenie odłożone na później.
**Zakres tego dokumentu:** planowanie i wymagania. Nie wprowadza zmian w kodzie aplikacji.

## Cel i decyzje

Umożliwić zaprojektowanie nowej próbki głosu na podstawie opisu, zapisanie kilku wariantów, odsłuchanie ich i przypisanie wybranego wariantu do postaci lub Narratora.

**Dialogi zawsze generujemy z aktywnego pliku WAV jako referencji.** Opis służy wyłącznie do stworzenia kandydackiej próbki WAV. Aplikacja nie generuje dialogów bezpośrednio z opisu.

Voice Design bez referencji jest dostępny tylko dla VoxCPM2. Reverb-TTS nadal wymaga pliku WAV i dokładnej transkrypcji próbki.

## Stan obecny projektu

- `app/server.py` ma istniejącą bibliotekę próbek: import, aktywację, usuwanie i współdzielenie próbki między postaciami. Współdzielona próbka może być wskazana przez profil bez kopiowania pliku.
- `profile_reference()` rozstrzyga aktywny plik WAV profilu. Generowanie dialogów powinno nadal korzystać z tego przepływu.
- `generation_options()` zawsze wymaga i przekazuje `reference_wav_path`. Endpoint generowania próbki również obecnie wymaga profilu z plikiem audio.
- `web/index.html` zawiera kartę biblioteki próbek, a `web/app.js` obsługuje podgląd, zapis, aktywację i przypisanie próbek. Interfejs blokuje obecnie generowanie próbki, jeśli postać nie ma `audio_url`.
- Zapisany stan jest walidowany ściśle. Dozwolone wartości `origin` próbki to obecnie `external` i `active-reference`; nowy rodzaj próbki wymaga rozszerzenia walidacji tak, by stan nadal poprawnie wczytywał się po restarcie.
- Sygnatura generowania uwzględnia profil i plik referencyjny. Zmiana aktywnego WAV pozwala wykryć audio wygenerowane dla poprzedniego głosu.
- Istniejące UI, backend, dokumentacja, CI i część zasobów promocyjnych mają niezapisane zmiany. Przed przyszłym wdrożeniem należy sprawdzić aktualny stan repozytorium i zachować te zmiany.
- Zależność w `requirements-lock.txt` jest przypięta do `voxcpm==2.0.3`. Przed implementacją trzeba potwierdzić zachowanie Voice Design na dokładnie tej wersji, nie tylko na najnowszej dokumentacji.

## Ważne ryzyka do rozwiązania przed wdrożeniem

1. **Zatwierdzone, ale nieaktualne audio może pozostać gotowe do paczki.** `audio_ready_for_package()` dopuszcza zapisany plik z zatwierdzonym identyfikatorem nawet wtedy, gdy sygnatura wskazuje nieaktualny głos. Po zmianie WAV rekomendowane jest unieważnienie zatwierdzeń kwestii, w których występuje dana postać. Plików audio nie trzeba usuwać; należy oznaczyć je jako wymagające ponownego wygenerowania i odsłuchu.
2. **Zmiana profilu podczas generowania może wyścignąć zadanie.** Generowanie pracuje na migawce stanu. Aktywacja próbki lub przypisanie nowego WAV powinno być odrzucane podczas aktywnego zadania albo obsłużone w sposób, który jasno pokazuje, z jakiego WAV zadanie skorzystało.
3. **Walidacja rekordu próbki może przerwać start aplikacji.** Nowe pola muszą być opcjonalne dla starych rekordów oraz jawnie walidowane. Wartość `origin` dla próbki projektowanej należy dopuścić bez odrzucania istniejących stanów. `VOICE_QUALITY_VERSION` obsługuje migracje ustawień jakości; nie należy wykorzystywać go jako niepowiązanej wersji schematu próbek.
4. **Nie wolno mieszać opisu projektu z ustawieniami aktywnego głosu.** Projektowanie głosu ma osobny opis. Obecne ustawienia barwy i stylu dotyczą syntezy z aktywnym WAV i nie powinny zmieniać ani zastępować opisu wariantu.
5. **Voice Design bez referencji nie gwarantuje stałej barwy między wywołaniami.** Kandydat należy wygenerować i zachować jako WAV. Kolejne kwestie muszą używać tego zapisanego WAV. Tekst podglądu powinien dawać kilka sekund mowy; bardzo krótkie wejścia bywają mniej stabilne.
6. **Przejście na Reverb wymaga wiarygodnej transkrypcji.** Tekst wysłany do syntezy VoxCPM2 może być proponowaną transkrypcją, ale przed użyciem próbki z Reverb użytkownik powinien móc ją sprawdzić i poprawić.
7. **Nie uruchamiać generowania wariantów równolegle na jednym silniku.** Generowanie próbek musi współdzielić istniejącą blokadę modelu/GPU i uwzględniać zmianę lub wyłączanie modelu.

## Etapy wdrożenia

| Etap | Zakres | Kryteria akceptacji | Trudność |
|---|---|---|---:|
| 0. Zabezpieczenie aktualności i zatwierdzeń | Ustalić i wdrożyć zachowanie przy zmianie aktywnego WAV: unieważnić zatwierdzenia kwestii zależnych od danego mówcy, zachować dotychczasowe pliki i oznaczyć je jako nieaktualne. Zabezpieczyć zmianę profilu podczas generowania. | Zmiana próbki nie pozostawia starego audio oznaczonego jako poprawnie zatwierdzone do paczki; zadanie nie przełącza po cichu źródła głosu w trakcie pracy. | 4/10 |
| 1. Osobna ścieżka Voice Design | Dodać generowanie kandydackiego WAV bez referencji wyłącznie dla VoxCPM2. Nie osłabiać wymogu WAV w generowaniu dialogów ani w walidacji Reverb. | Postać bez aktywnego WAV może wygenerować kandydacką próbkę. Dialogi nadal blokują się do czasu aktywacji istniejącego lub nowego WAV. | 4/10 |
| 2. Zapis kandydatów | Zapisywać plik próbki atomowo i rozszerzyć rekord o pochodzenie, opis, tekst podglądu, silnik, ziarno i ustawienia. W razie błędu zapisu stanu usunąć osierocony plik tymczasowy lub docelowy. | Kandydat i metadane przetrwają restart; stare rekordy stanu nadal się wczytują; błąd nie zostawia widocznego uszkodzonego wariantu. | 3/10 |
| 3. Warianty i odsłuch | Umożliwić wielokrotne tworzenie wariantów oraz porównywanie ich w istniejącej bibliotece postaci i globalnej bibliotece. Na początku tworzyć warianty kolejno, po jednym na żądanie; nie wprowadzać zbędnego równoległego batcha GPU. | Każdy wariant ma odrębny WAV, opis, tekst, ustawienia i odsłuch; samo utworzenie wariantu nie zmienia głosu aktywnego. | 3/10 |
| 4. Aktywacja próbki jako referencji | Użyć istniejącej aktywacji/przypisywania. Z wybranego WAV ustawić `profile_reference()`; nie dodawać osobnego magazynu głosów ani drugiej ścieżki generowania dialogów. | Następna synteza kwestii używa wskazanego WAV. Współdzielenie próbki nadal nie kopiuje audio bez potrzeby. | 4/10 |
| 5. Styl aktywnego głosu | Rozdzielić w interfejsie „Zaprojektuj nowy głos” od „Dostosuj aktywny głos”. Zachować obecne sterowanie wymową, barwą i stylem dla syntezy z WAV. | Użytkownik wie, czy edytuje opis wariantu, czy zachowanie generatora dla aktywnego profilu. | 2/10 |
| 6. Testy i wydanie | Dodać testy z atrapami silników oraz testy regresji stanu, zatwierdzeń i aktualności. Wykonać ręczny odsłuch na docelowym środowisku CUDA. | CI nie wymaga GPU/modelu; test ręczny potwierdza pełny przepływ od projektu próbki do dialogu wygenerowanego z aktywnego WAV. | 3/10 |

## Konkretne miejsca integracji

- **Silnik i format opcji:** `app/tts_engines.py` oraz `generation_options()` / `engine_generation_options()` w `app/server.py`. Dodać jawny tryb projektowania próbki; nie czynić referencji opcjonalną dla ogólnej syntezy dialogów.
- **Endpoint próbki:** `generate_voice_sample()` w `app/server.py`. Dopuścić brak istniejącego profilu tylko w Voice Design dla VoxCPM2. Zachować limity tekstu, blokadę GPU, progres i obsługę błędów.
- **Trwały stan:** `valid_persisted_state_shape()`, `read_state()` i migracje próbek w `app/server.py`. Zmiany kompatybilne wstecznie; walidować typy nowych metadanych.
- **Aktywacja i aktualność:** `activate_voice_sample()`, `assign_voice_sample()`, `voice_profile_signature()`, `generation_signature()` i reguły gotowości paczki. Przy aktywacji nowego WAV unieważnić zatwierdzenia wszystkich kwestii, których segmenty używają tego mówcy, także kwestie mieszane.
- **Interfejs:** istniejący `#voiceLibraryView` w `web/index.html` oraz renderowanie i obsługa w `web/app.js`. Zachować istniejące listy per postać i globalną, dodać pola opisu oraz czytelne stany tworzenia, zapisu, odsłuchu i aktywacji. Uwzględnić PL i EN.

## Minimalny zestaw weryfikacji

- VoxCPM2 projektuje kandydacki WAV bez podawania `reference_wav_path`.
- Zwykła synteza dialogu nadal wymaga istniejącego aktywnego pliku WAV.
- Reverb nadal wymaga WAV i poprawnej transkrypcji; projektowanie bez referencji nie jest dostępne w tym silniku.
- Nowa próbka oraz stary stan aplikacji przechodzą walidację po restarcie.
- Kandydat nie staje się aktywnym profilem bez jawnej akcji użytkownika.
- Aktywacja wariantu zmienia sygnaturę głosu i unieważnia zatwierdzenia zależnych, starych kwestii.
- Nie można usunąć próbki używanej przez aktywny profil lub przez inną postać.
- Nie można zmienić aktywnego WAV w sposób powodujący niejednoznaczność podczas generowania.
- Test integracyjny potwierdza, że dialog używa WAV aktywowanego wariantu, a nie opisu.

## Źródła techniczne

- [VoxCPM 2 Usage Guide — Voice Design, reference audio i długość próbki](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
- [VoxCPM 2 model guide](https://voxcpm.readthedocs.io/en/latest/models/voxcpm2.html)
- [VoxCPM — wydania, w tym 2.0.3](https://github.com/OpenBMB/VoxCPM/releases)
