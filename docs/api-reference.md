# Referencja API Voice Studio

API jest przeznaczone dla lokalnego interfejsu i narzędzi deweloperskich. Wszystkie przykłady zakładają działający serwer pod `http://127.0.0.1:8765`. FastAPI Swagger UI, ReDoc i endpoint OpenAPI są wyłączone. Serwer wiąże się z loopback, a metody `POST`, `PUT`, `PATCH` i `DELETE` wymagają zgodnego lokalnego nagłówka `Origin`.

## Konwencje

- Dane wejściowe i wyjściowe JSON są kodowane jako UTF-8.
- Identyfikator `line_id` wskazuje kwestię w manifeście; `strref` wskazuje wpis TLK, który może być współdzielony przez kilka kwestii.
- `speaker_id` to stabilny identyfikator postaci. Specjalne profile to `narrator` i `nameless` (Bezimienny).
- Błędy zwracają status HTTP i zwykle obiekt `{"detail":"..."}`. Endpointy mogą zwrócić `400` dla nieprawidłowych danych, `403` dla żądań spoza lokalnego Origin, `404` dla nieznanych zasobów, `409` dla konfliktu stanu i `413` dla zbyt dużego pliku.
- Zadania długotrwałe zwracają identyfikator, a klient pobiera ich stan osobnym endpointem.

## Stan projektu i model

| Metoda i ścieżka | Zastosowanie |
| --- | --- |
| `GET /api/summary` | Liczniki dialogów, postaci, audio, zatwierdzeń, zaznaczeń, braków tekstu i statystyki grup. `include_model_counts=false` pomija kosztowny katalog wersji audio; pełne liczniki zwraca `/api/audio/model-versions`. |
| `GET /api/report` | Raport manifestu i konflikty StrRef/ResRef, jeśli raport jest dostępny. |
| `GET /api/revoiced/coverage?scope=all&group=all&compatibility=all&page=1&page_size=50&q=` | Stronicowane porównanie EN2 PST Revoiced z TLK i manifestem. Grupa: `all`, `dialogue`, `restored_dialogue`, `examine`, `journal`, `quest`, `biography`, `bestiary`, `item`, `spell`, `other`, `unclassified`. Kategorie bez DLG zapisują się w stanie projektu. `polish_audio` zawiera próbki EN2 oraz aktywne nagrania biblioteki projektu dopasowane po STRREF-ie, z osobnym `source_kind` i adresem do odsłuchu. |
| `GET /api/revoiced/{strref}/audio` | Odtwarza sprawdzony plik WAV EN2 dla wpisu STRREF. |
| `POST /api/revoiced/{strref}/category` | Ustawia kategorię wpisu bez DLG. JSON: `{"category":"journal"}`. |
| `POST /api/revoiced/{strref}/polish-audio` | Generuje i zapisuje polskie audio pod STRREF-em, używając wybranego profilu głosu i silnika. JSON: `{"speaker_id":"dakkon","text":"Polski tekst"}`. Zwrócony plik trafia do listy próbek głosu i jest odtwarzany z raportu EN2. |
| `GET /api/runtime` | Stan modelu, urządzenia, pamięci i statystyki generowania. |
| `GET /api/local-models` | Zbiorczy, tylko odczytowy katalog VoxCPM2, Reverb-TTS, OmniVoice, wariantów Drama 3 i Whisper wraz z `models_root` i `cache_root`; nie ładuje modeli. |
| `POST /api/local-models/{model_id}/install` | Rozpoczyna instalację modelu obsługiwanego przez instalator. |
| `POST /api/local-models/{model_id}/install/cancel` | Anuluje bieżącą instalację; pobrane pliki mogą pozostać do walidacji lub ponowienia. |
| `POST /api/local-models/{model_id}/validate` | Sprawdza pliki modelu umieszczone ręcznie lub pobrane wcześniej. |
| `GET /api/local-models/install` | Zwraca bieżący stan instalacji. |
| `DELETE /api/local-models/{model_id}` | Usuwa zarządzane wagi VoxCPM2, Reverb-TTS, Whisper lub Drama 3 Q3/Q4 po potwierdzeniu ścieżki/repozytorium. Nie usuwa W4A8 tą trasą; blokuje usuwanie silnika używanego w tej chwili. |
| `GET /api/server/logs?limit=50` | Ostatnie wpisy z lokalnego bufora generowania; `limit` ma zakres 1–100. |
| `GET /api/voice-settings/quality` | Globalna liczba kroków jakości. |
| `PUT /api/voice-settings/quality` | Ustawia globalne `inference_steps` (liczba całkowita 4–50); odrzuca zmianę w trakcie generowania. |
| `GET /api/audio/settings` | Domyślny profil zapisu `format`, `quality`, `sample_rate`. |
| `PUT /api/audio/settings` | Zapisuje domyślny format/jakość/próbkowanie nowych i ponownie generowanych nagrań. Format: `wav`, `flac`, `ogg`; jakość: `compact`, `balanced`, `high`; próbkowanie: `source`, `22050`, `24000`, `32000`, `48000`. |
| `PUT /api/model/engine` | Ustawia `engine_id` z katalogu dostępnych silników TTS (VoxCPM2, Reverb-TTS, OmniVoice i warianty Drama 3). Przykład: `{"engine_id":"omnivoice"}`. |
| `POST /api/model/load` | Rozpoczyna ładowanie wskazanego silnika; zwraca stan `loading` lub `loaded`. |
| `DELETE /api/model` | Zwalnia model z pamięci GPU, jeśli nie ma aktywnego zadania. |
| `GET /api/omnivoice/model` | Zwraca stan i ścieżkę wag, rewizję, rozmiar, wolne miejsce, środowisko oraz postęp instalacji. |
| `POST /api/omnivoice/model/install` | Instaluje zależności w `.tools/venvs/omnivoice/` i pobiera przypięty snapshot do `models/tts/omnivoice/`. Operacja jawnie inicjowana przez użytkownika. |
| `POST /api/omnivoice/model/cancel` | Anuluje instalację/pobieranie. Zachowuje pobrane pliki do późniejszej walidacji lub ponowienia. |
| `POST /api/omnivoice/model/validate` | Waliduje pliki umieszczone ręcznie w katalogu wag. |
| `POST /api/omnivoice/model/open-folder` | Otwiera dokładny, zarządzany katalog wag na lokalnym komputerze. |
| `DELETE /api/omnivoice/model` | Wymaga JSON `{"confirm_path":"<dokładna ścieżka z GET>"}`. Wyładowuje OmniVoice i usuwa tylko katalog wag, nigdy środowisko Pythona. |
| `GET /api/omnivoice/adapters` | Lista gotowych adapterów LoRA w `models/tts/omnivoice-adapters/` i jednego aktywnego wyboru. |
| `POST /api/omnivoice/adapters/import` | Multipart `name` + archiwum ZIP do 128 MB; waliduje i importuje wyłącznie `adapter_config.json` oraz `adapter_model.safetensors` do zarządzanego katalogu. |
| `PUT /api/omnivoice/adapters/active` | Ustawia `{"adapter_id":"nazwa"}` albo `null` dla modelu bazowego. OmniVoice musi być wyładowany; wybór zaczyna działać po następnym wczytaniu. |
| `DELETE /api/omnivoice/adapters/{adapter_id}` | Wymaga `{"confirm_id":"nazwa"}`. Nie pozwala usuwać aktywnego adaptera ani adaptera, gdy OmniVoice pracuje. |

### Modele i adaptery

Katalog lokalny obejmuje także warianty Drama 3. Wybór silnika przyjmuje identyfikatory zwracane przez katalog i ustawienia wykonawcze. W danej chwili działa jeden silnik TTS.

| Metoda i ścieżka | Zastosowanie |
| --- | --- |
| `POST /api/local-models/drama3-w4a8/move` | Rozpoczyna asynchroniczne przenoszenie wag W4A8 i kodeka. JSON: `{"destination_root":"<istniejący folder>"}`. Model musi być wyładowany, a inne zadania zakończone. Zwraca identyfikator zadania. |
| `GET /api/local-models/drama3-w4a8/move/{job_id}` | Zwraca etap, procent, bieżący plik, przetworzone bajty, wynik lub błąd przenoszenia. `{job_id}` pochodzi z odpowiedzi POST. |
| `GET /api/voxcpm2/adapters` | Lista adapterów VoxCPM2 i aktywny wybór. |
| `POST /api/voxcpm2/adapters/import` | Importuje adapter LoRA z pól multipart `name` i `file` (ZIP do 512 MB). |
| `PUT /api/voxcpm2/adapters/active` | Ustawia `adapter_id` albo `null` dla modelu bazowego. Wymaga wyładowania VoxCPM2. |
| `DELETE /api/voxcpm2/adapters/{adapter_id}` | Usuwa nieaktywny adapter po potwierdzeniu identyfikatora. |
| `GET /api/drama3/settings`, `PUT /api/drama3/settings` | Odczytuje lub zapisuje ustawienia Drama 3. |

## Postacie i kwestie

| Metoda i ścieżka | Parametry / treść | Zastosowanie |
| --- | --- | --- |
| `GET /api/characters` | — | Lista postaci z licznikami, profilem głosu, biblioteką próbek i audytem referencji. |
| `GET /api/characters/localized-names` | — | Zwraca dostępne polskie nazwy postaci z lokalnego TLK. |
| `GET /api/characters/roster` | — | Lekka obsada z licznikami i krótkim statusem próbki; pomija szczegóły profili i próbki, więc nadaje się do startowego widoku. |
| `GET /api/characters/roster/progress` | — | Strumieniowa wersja lekkiej obsady z postępem budowania indeksu statusów audio. |
| `GET /api/dialogues` | `speaker_id`, `group_id`, `q`, `missing_only`, `hide_polish_audio`, `long_resref_only`, `audio_status`, `page`, `page_size` | Stronicowana lista dialogów. `q=STRREF 5` lub `q=5` dopasowuje dokładny STRREF. `audio_status` to `review` albo `approved`; `page_size` 1–100 (domyślnie 35). Odpowiedź zawiera `items`, `total`, `pages` i bieżące parametry strony. |
| `PUT /api/dialogues/{line_id}/translation` | `{"text":"..."}` lub `{"excluded":true}` | Zapisuje tekst roboczy dla StrRefu albo wyklucza/przywraca go w paczce. Tekst ma maksymalnie 4000 znaków i nie może być pusty ani placeholderem. |
| `PUT /api/selection` | `{"ids":["..."],"selected":true}` lub `{"speaker_id":"dakkon","selected":true}` | Zaznacza/odznacza wskazane kwestie albo kwalifikujące się kwestie postaci. Zwraca liczbę zaznaczeń, pominięte pozycje i podsumowanie postaci. |
| `PUT /api/selection/without-audio` | Filtry dialogów: `speaker_id`, `group_id`, `q`, `missing_only`, `long_resref_only`, `audio_status` | Zaznacza pasujące kwestie bez polskiego audio. Zakres odpowiada filtrom interfejsu. |
| `DELETE /api/selection` | — | Czyści wszystkie zaznaczenia. |

## Odpowiedzi Bezimiennego

Widok korzysta z osobnego katalogu wyborów gracza z DLG gry. Kody dialogów są łączone z zasobami DLG manifestu głosów, by pokazać rozmówcę jako kontekst. To powiązanie nie dowodzi, kto wypowiada opcję. Niepewne pozycje są domyślnie wyłączone; można je ręcznie uwzględnić po sprawdzeniu, także gdy rozmówca DLG nie został ustalony. Teksty współdzielone z NPC albo zawierające zmienne pozostają zablokowane. Profil głosu i transkrypcje próbki korzystają też z ogólnych tras `/api/voices/nameless/...` opisanych niżej.

| Metoda i ścieżka | Parametry / treść | Zastosowanie |
| --- | --- | --- |
| `GET /api/nameless/responses` | `query`, `speaker`, `dialogue`, `status`, `structure`, `assignment`, `offset`, `limit` | Stronicowany katalog; każdy element zawiera `strref` oraz przypisany `resref` w formacie `PN` + sześciocyfrowy zapis szesnastkowy STRREF-u. `structure` to `all`, `mixed`, `narration` albo `quoted`; `assignment` to `all`, `unassigned` albo `assigned` i opisuje ręczny wybór mówcy. Status to `all`, `missing`, `has_audio`, `outdated`, `review`, `approved` albo `uncertain`, limit 1–100 (domyślnie 50). `missing` nie ma zapisanej wersji aktywnego silnika, `outdated` ma zapisaną wersję z nieaktualnym tekstem/głosem/podziałem, a `has_audio` obejmuje oba stany z zapisaną wersją aktywnego silnika. `review` i `approved` dotyczą aktualnego planu głosów. |
| `GET /api/nameless/selectable-refs` | Te same filtry, bez paginacji | Zwraca kwalifikujące się StrRefy w bieżącym zakresie filtrów; `has_audio` obejmuje także zapisane nieaktualne wersje aktywnego silnika, a `outdated` wybiera tylko nieaktualne wersje. |
| `GET /api/nameless/audio-files` | Te same filtry, bez paginacji; `format`: `all`, `has_ogg` lub `missing_ogg` | Zwraca wersje WAV z informacją o OGG, aktualności, aktywnym silniku i zatwierdzeniu. |
| `GET /api/nameless/reviewable-refs` | Te same filtry, bez paginacji | Zwraca kwestie o niepewnym autorze lub współdzielone z NPC, które nie zawierają zmiennych; służy do grupowego ręcznego przypisania. |
| `PUT /api/nameless/attribution` | `{"strrefs":[706,...],"include":true}`; maks. 50 000 | Grupowo uwzględnia wybrane kwestie o niepewnym autorze lub współdzielone z NPC; zmienne gry pozostają zablokowane. Zwraca liczbę zmienionych i pominiętych pozycji. |
| `PUT /api/nameless/attribution/{strref}` | `{"include":true}` albo `false` | Ręcznie uwzględnia lub wyłącza pozycję niepewną albo współdzieloną z NPC. Teksty ze zmiennymi pozostają zablokowane. |
| `PUT /api/nameless/voice/{strref}` | `{"speaker_id":"auto"}` albo ID głosu | Ustawia głos cytowanej wypowiedzi. Narrator zawsze czyta tekst poza cudzysłowem; cytat domyślnie czyta Bezimienny. Zmiana planu unieważnia zatwierdzenie starszej wersji. |
| `GET /api/nameless/samples` | — | Lista próbek głosu z zasobów gry dla profilu Bezimiennego. |
| `GET /api/nameless/summary` | — | Liczba odpowiedzi i zapisanych/zatwierdzonych odpowiedzi według każdego silnika. |
| `PUT /api/nameless/direction/{strref}` | `intent`, `delivery`, opcjonalnie `custom_instruction` | Zapisuje emocję i sposób wykonania dla odpowiedzi. |
| `POST /api/nameless/generate/{strref}` | — | Rozpoczyna generowanie pojedynczej odpowiedzi. |
| `POST /api/nameless/generate` | `{"strrefs":[706, ...]}` | Rozpoczyna sekwencyjne generowanie listy odpowiedzi. Zwraca `job_id`; status i anulowanie obsługują wspólne trasy `/api/generation/{job_id}` i `/cancel`. |
| `GET /api/nameless/audio/{strref}/{version}` | `format`: `preferred`, `wav` lub `ogg`; opcjonalny nagłówek `Range` | Odtwarza konkretną wersję lub wskazany format. `preferred` wybiera OGG, jeśli jest aktualny, w przeciwnym razie WAV. |
| `PUT /api/nameless/review/{strref}/{version}` | `{"approved":true}` albo `false` | Zatwierdza lub cofa zatwierdzenie wersji. Nie można zatwierdzić wersji wygenerowanej według wcześniejszego podziału lub przypisania głosów. |
| `PUT /api/nameless/review` | `{"strrefs":[706,...],"approved":true}` albo `{"items":[{"strref":706,"version":"<32 znaki hex>"}],"approved":true}`; maks. 50 000 | Grupowo zatwierdza aktualne nagrania aktywnego silnika. `items` wskazuje dokładne wersje z biblioteki; dla powtórzonych STRREF-ów zatwierdzana jest ostatnia wskazana wersja. Zwraca liczbę zatwierdzonych i pominiętych pozycji. |
| `DELETE /api/nameless/audio` | `{"items":[{"strref":706,"version":"<32 znaki hex>"}]}`; 1–250 pozycji | Usuwa wskazane wygenerowane wersje WAV oraz powiązane OGG; nie usuwa źródłowych nagrań z gry. Blokowane podczas aktywnych zadań projektu. |
| `GET /api/nameless/export` | `audio_source` — identyfikator silnika | Pobiera osobny ZIP WeiDU z aktualnymi, zatwierdzonymi wersjami wybranego silnika. |

Jeśli wybrana próbka Bezimiennego nie ma transkrypcji, generowanie najpierw używa lokalnego Whispera i zapisuje rozpoznany tekst w profilu, a dopiero później uruchamia silnik TTS. Wymaga to zainstalowanego modelu ASR.

## Profile i biblioteka głosów

| Metoda i ścieżka | Parametry / treść | Zastosowanie |
| --- | --- | --- |
| `GET /api/voices/{speaker_id}` | — | Zwraca profil i aktywną referencję głosu postaci/Narratora. |
| `POST /api/voices/{speaker_id}/transcript/suggest` | — | Rozpoznaje próbkę referencyjną lokalnym Whisper i zwraca propozycję `{text, confirmed:false}`. Nie zapisuje tekstu; użytkownik odsłuchuje, poprawia i zapisuje go osobno. |
| `PUT /api/voices/{speaker_id}/reference` | `line_id` lub `filename`, opcjonalnie `transcript`, `reference_language` i ustawienia profilu | Przypisuje referencję z moda albo zapisany plik jako aktywną. |
| `GET /api/voices/{speaker_id}/reference-options` | `include_all`, `query`, `offset`, `limit` | Zwraca rekomendowane referencje; katalog pełny jest używany przy `include_all=true` oraz dla Narratora. `limit` 1–100. |
| `GET /api/voices/{speaker_id}/reference-audio` | `query`, `offset`, `limit` | Przeszukuje i stronicuje nagrania źródłowe moda. |
| `POST /api/voices/{speaker_id}/upload` | `multipart/form-data`: `file`, `transcript`, `reference_language` i parametry głosu | Zapisuje WAV/OGG/FLAC jako własną aktywną referencję. Limit 50 MB. |
| `POST /api/voices/{speaker_id}/samples/import` | `multipart/form-data`: `file`, opcjonalnie `sample_name`, `activate`, `transcript`, `reference_language` | Importuje i nazywa próbkę w bibliotece wskazanej postaci; `activate=true` atomowo ustawia ją jako aktywną referencję. Audio jest normalizowane do WAV. |
| `POST /api/voices/{speaker_id}/samples` | JSON: `text`, opcjonalnie `preview` i parametry głosu | Generuje nową próbkę i zapisuje ją w bibliotece; `preview=true` tworzy krótszy podgląd. |
| `POST /api/voices/{speaker_id}/samples/current` | — | Zapisuje aktywną referencję jako pozycję biblioteki, jeśli spełnia warunki endpointu. |
| `POST /api/voices/{speaker_id}/samples/{sample_id}/activate` | — | Ustawia wskazaną próbkę z biblioteki jako aktywną referencję generatora. |
| `POST /api/voices/{speaker_id}/samples/assign` | JSON: `source_speaker_id`, `sample_id` | Przypisuje postaci próbkę należącą do innej postaci lub Narratora bez kopiowania pliku; ustawienia profilu pozostają po stronie odbiorcy. |
| `DELETE /api/voices/{speaker_id}/samples/{sample_id}` | — | Usuwa wpis próbki i próbuje skasować jej lokalne audio; zwraca `409`, jeśli próbka jest aktywnym głosem któregokolwiek profilu. W razie problemu z czyszczeniem zwraca `cleanup_warning`. |
| `GET /api/voices/{speaker_id}/samples/{sample_id}/audio` | Obsługuje żądanie audio i zakres bajtów | Odtwarza plik próbki z biblioteki. |
| `PUT /api/voices/{speaker_id}/settings` | Parametry głosu (m.in. `mode`, `accent`, `pitch`, `timbre`, `style`, `inference_steps`, `cfg_value`, retry i ustawienia Reverb) | Zapisuje ustawienia profilu postaci. |
| `POST /api/voices/{speaker_id}/trim` | JSON: `start_seconds`, `end_seconds`, opcjonalnie `source_line_id`, `transcript` i ustawienia | Tworzy nową próbkę WAV z wybranego wycinka audio 1–30 s. |

Przykład zapisu referencji z kwestii moda:

```json
{
  "line_id": "<line-id>",
  "transcript": "Dokładny tekst wypowiedzi",
  "reference_language": "en"
}
```

`reference_language` powinien wskazywać język rzeczywistej próbki; dla polskiego ustaw `pl`. Reverb-TTS wymaga dokładnej transkrypcji referencji. Szczegóły walidacji parametrów są w implementacji serwera; interfejs ogranicza użytkownika do wartości dopuszczonych dla aktualnego silnika.

### Wymowa i wykonanie

| Metoda i ścieżka | Zastosowanie |
| --- | --- |
| `GET /api/polish-lexicon` | Zwraca polski leksykon wymowy. |
| `GET /api/pronunciation-rules` | Zwraca reguły wymowy, opcjonalnie filtrowane przez `speaker_id`. |
| `POST /api/pronunciation-rules` | Dodaje `term`, `spoken_as` i opcjonalnie `speaker_id`. |
| `DELETE /api/pronunciation-rules/{rule_id}` | Usuwa regułę. |
| `POST /api/pronunciation-preview` | Dla `text` i opcjonalnego `speaker_id` zwraca tekst źródłowy i tekst dla syntezy. |
| `GET /api/dialogues/{line_id}/tts-preview` | Pokazuje tekst przygotowany do syntezy. |
| `PUT /api/dialogues/{line_id}/acting-direction` | Zapisuje `segment_index`, `intent`, `delivery` i opcjonalne `custom_instruction` dla segmentu kwestii. |

## Odsłuch i zatwierdzanie

| Metoda i ścieżka | Parametry / treść | Zastosowanie |
| --- | --- | --- |
| `PUT /api/review/{line_id}` | `{"approved":true}` lub `false` | Zatwierdza lub cofa zatwierdzenie pojedynczego aktualnego pliku audio. Nie pozwala zatwierdzić kwestii bez audio albo właśnie generowanej. |
| `POST /api/review/bulk` | `{"scope":"selected"}` albo zakres `speaker`/`group` z odpowiednim `speaker_id`/`group_id` | Zatwierdza aktualne, zapisane audio w wybranym zakresie. Nieaktualne, brakujące i generowane pliki są pomijane. |
| `GET /api/media/original/{line_id}` | Nagłówek `Range` opcjonalny | Odtwarza audio źródłowe z moda. |
| `GET /api/media/generated/{line_id}` | Nagłówek `Range` opcjonalny | Odtwarza aktywny plik WAV, FLAC lub OGG i zwraca odpowiadający mu `Content-Type`. |
| `POST /api/audio/{line_id}/quality-check` | — | Synchronicznie transkrybuje zapisane audio lokalnym Whisperem i zwraca WER/CER, różnice tekstu, ostrzeżenia o sygnale i SHA-256. Pierwsze użycie może czekać na wczytanie modelu. Wymaga wygenerowanego audio i lokalnie zainstalowanego ASR; raport nie jest zapisywany i nie zatwierdza ani nie podmienia nagrania. Limit: 16 MB, 60 sekund, 48 kHz; działa tylko jedna kontrola naraz. |
| `GET /api/media/voice/{speaker_id}` | Nagłówek `Range` opcjonalny | Odtwarza aktualną referencję głosu. |

## Biblioteka i konwersja plików audio

| Metoda i ścieżka | Parametry / treść | Zastosowanie |
| --- | --- | --- |
| `GET /api/voice-library/local-files` | — | Zwraca WAV-y z bezpośredniego katalogu `models/voices`, wraz z nazwą właściciela rozpoznaną z prefiksu, etykietą biblioteczną, postaciami używającymi głosu, czasem trwania i informacją o imporcie. Nie skanuje podkatalogów ani dowiązań symbolicznych. |
| `GET /api/voice-library/local-files/{filename}/audio` | Nagłówek `Range` opcjonalny | Odtwarza bezpośredni, lokalny plik WAV z `models/voices`; akceptuje wyłącznie bezpieczną nazwę pliku z tego katalogu. |
| `PUT /api/voice-library/local-files/{filename}/name` | `{"name":"<nazwa>"}`; 1–120 znaków | Zapisuje etykietę widoczną w bibliotece. Nie zmienia nazwy ani zawartości WAV-a. |
| `DELETE /api/voice-library/local-files/{filename}` | — | Usuwa źródłowy WAV z `models/voices`. Operacja jest blokowana, jeśli plik jest aktywnym głosem. Zaimportowana kopia pozostaje w bibliotece próbek. |
| `POST /api/voice-library/local-files/import` | `{"filenames":["<plik.wav>"]}`; 1–100 nazw z katalogu | Kopiuje pliki WAV jako próbki biblioteczne przypisane do postaci rozpoznanej z nazwy. Nie usuwa źródeł i nie zmienia aktywnego profilu. Zwraca wynik per plik, pomijając już zaimportowane pliki; przewidywany rozmiar znormalizowanej partii nie może przekroczyć 500 MB. |
| `GET /api/audio/library` | `page`, `page_size` (1–200), opcjonalnie `speaker_id`, `group_id`, `q`, `format` (`wav`, `flac`, `ogg`), `sort` (`default`, `format_asc`, `format_desc`), `scan_id` | Stronicuje wygenerowane kwestie wraz z aktywnym plikiem, wariantami, rozmiarem i stanem zatwierdzenia. `format` ogranicza wynik do kwestii mających zapisany wariant tego typu (aktywny lub nieaktywny); `sort` porządkuje według formatu aktywnego pliku. `scan_id` umożliwia odczyt bieżącego postępu skanowania. |
| `GET /api/nameless/responses` | `query`, `speaker`, `dialogue`, `status`, `structure`, `assignment`, `offset`, `limit` (1–100) | Stronicuje odpowiedzi Bezimiennego i ich wszystkie zapisane wersje audio. `status=has_audio` obejmuje kwestie z dowolnym zapisanym silnikiem; każde audio ma URL do odtwarzacza. |
| `GET /api/audio/library/progress/{scan_id}` | Identyfikator z `GET /api/audio/library` | Zwraca liczbę przeskanowanych kwestii względem całości. |
| `GET /api/audio/library/selection` | Opcjonalnie `speaker_id`, `group_id`, `q`, `format`, `exclude_format` | Zwraca identyfikatory nagrań pasujących do filtrów. `format` i `exclude_format` sprawdzają wszystkie zapisane warianty; konwersja wybranych nagrań nadal używa ich aktywnego pliku. |
| `POST /api/audio/{line_id}/active` | `{"filename":"<zapisany-wariant>"}` | Ustawia jeden z zapisanych wariantów kwestii jako aktywny. Akceptuje wyłącznie nazwy z biblioteki tej kwestii, nigdy ścieżki systemowe. |
| `POST /api/audio/versions/deletions` | `{"items":[{"line_id":"...","filename":"..."}]}`; 1–20 000 pozycji | Uruchamia asynchroniczne usuwanie wybranych, nieaktywnych wariantów. Aktywnych plików nie można usunąć. W odpowiedzi zwraca `job_id` i `total`. |
| `GET /api/audio/versions/deletions/active` | — | Zwraca aktywne zadanie usuwania wersji do wznowienia monitorowania po odświeżeniu interfejsu albo `null`. |
| `GET /api/audio/versions/deletions/{job_id}` | — | Zwraca postęp: `state`, `completed`, `total`, `deleted`, `failed`, odzyskane bajty oraz ostatnie błędy. |
| `POST /api/audio/versions/selections` | Puste JSON `{}` | Uruchamia skan wszystkich kwestii i zbiera nieaktywne warianty; zwraca `job_id` i liczbę kwestii do sprawdzenia. |
| `GET /api/audio/versions/selections/active` | — | Wznawia monitorowanie aktywnego skanu po odświeżeniu strony albo zwraca `null`. |
| `GET /api/audio/versions/selections/{job_id}` | — | Zwraca liczbę przeskanowanych kwestii i wersji; po zakończeniu zawiera też `items` z `line_id`, `filename` i `size_bytes`. |
| `POST /api/audio/conversions` | `scope`: `selected`, `speaker`, `group`, `project` lub `nameless_selected`; przy ostatnim `nameless_items`: lista `{strref, version}`; `profile`; `mode`: `variant` albo `replace` | Uruchamia konwersję asynchroniczną. `nameless_selected` tworzy brakujące lub nieaktualne OGG dla wskazanych wersji Bezimiennego. `variant` tworzy i aktywuje nowy plik, `replace` podmienia aktywny plik, zachowując poprzedni jako wariant. Brakujące i ciche kwestie są pomijane. |
| `GET /api/audio/conversions/{job_id}` | — | Zwraca postęp: `completed`, `total`, `skipped`, `failed`, `bytes_before`, `bytes_after`, `state` i ograniczoną listę błędów. |
| `POST /api/audio/conversions/{job_id}/cancel` | — | Zleca zatrzymanie konwersji po bieżącym pliku. |

Zadania konwersji, skanowania i usuwania wariantów przechowują status w pamięci procesu, podobnie jak generowanie i kompilowanie. Każdy nowy format trafia do osobnego, sprawdzonego pliku; starsze WAV bez metadanych pozostają zgodne i są wykrywane automatycznie. Plik wejściowy nie może przekraczać 32 MB ani 5 minut. Endpoint `/api/media/generated/{line_id}` zwraca właściwy `Content-Type` dla aktywnego formatu. Skan i usuwanie wersji nie działają równolegle z generowaniem, konwersją ani budowaniem paczki. Usuwanie sprawdza każdą nazwę względem kwestii i katalogu audio oraz aktualizuje metadane wariantów.

## Generowanie

| Metoda i ścieżka | Parametry / treść | Zastosowanie |
| --- | --- | --- |
| `POST /api/generation` | Opcjonalne `{"ids":["line-id"]}`; brak lub pusta lista oznacza bieżące zaznaczenie. | Rozpoczyna jedno zadanie generowania. Zwraca `job_id` i liczbę pozycji. |
| `GET /api/generation/active` | — | Odnajduje aktywne zadanie; zwraca `{"job":null}` albo bieżący obiekt postępu. |
| `GET /api/generation/{job_id}` | — | Zwraca stan i postęp zadania: `state`, `completed`, `total`, `failed`, `current`, pozostałe pozycje, czas, ETA i liczniki tokenów. |
| `POST /api/generation/{job_id}/cancel` | — | Zleca przerwanie. Odpowiedź może mieć stan `cancelling` zanim aktywna, niedokończona kwestia zostanie odrzucona. |

Dozwolone stany zadania obejmują `queued`, `running`, `cancelling` oraz stany końcowe `completed`, `completed_with_errors`, `failed`, `cancelled`. Postęp zadania jest przechowywany w pamięci procesu, a nie w pliku stanu.

### Nagrania według modelu

| Metoda i ścieżka | Zastosowanie |
| --- | --- |
| `GET /api/audio/model-versions` | Zwraca katalog modeli, liczniki zapisanych i zatwierdzonych nagrań oraz wersje generowania. |
| `GET /api/dialogues/{line_id}/model-audio` | Zwraca ostatnie nagrania według modelu. |
| `GET /api/dialogues/{line_id}/model-audio/{engine}` | Odtwarza nagranie modelu. Opcjonalny parametr `version` wybiera konkretną wersję. |
| `PUT /api/dialogues/{line_id}/model-audio/{engine}/review` | Zapisuje `{"version":"<id>","approved":true}` lub `false` dla konkretnej wersji. |

## Eksport paczki

| Metoda i ścieżka | Zastosowanie |
| --- | --- |
| `GET /api/package/readiness` | Zwraca `ready`, liczniki włączonych/wykluczonych kwestii i kody blokad. Dla pełnego zakresu zwraca też `revoiced_included`, `revoiced_read_aloud` i `native_runtime_included` dla zatwierdzonych wpisów EN2. Komponent odczytu blokuje budowę, gdy runtime lub jego informacje GPL/source nie są przygotowane. `audio_source` wybiera źródło audio, a `include_weidu_exe` określa, czy wymagany jest lokalny WeiDU i zbudowany graficzny launcher. |
| `GET /api/package/readiness/progress` | Strumieniowo zwraca postęp sprawdzania gotowości dla wybranego źródła audio i ustawienia instalatora. |
| `GET /api/package/releases` | Zwraca historię pełnych wydań i aktualizacji wraz ze stanem ZIP-a, manifestu oraz obecności plików zadeklarowanych w manifeście. |
| `DELETE /api/package/releases/{release_id}` | Usuwa wpis historii oraz wygenerowane archiwum ZIP tego wydania. Wymaga potwierdzenia w interfejsie; ogranicza nazwę archiwum do zarządzanego folderu paczek. |
| `POST /api/package/build` | Rozpoczyna budowanie wersjonowanego wydania, jeżeli `ready=true`; zwraca `job_id` i `total`. |
| `GET /api/package/build/{job_id}` | Zwraca etap, licznik głównych kwestii, `nameless_completed` / `nameless_total`, bieżący STRREF i ostatnie do 80 zdarzeń kompilacji; po ukończeniu także adres pobrania i SHA-256. |
| `GET /api/package/download/{filename}` | Pobiera ukończony ZIP z katalogu paczek. Nazwa musi pasować do wzorca generowanego przez aplikację. |

`POST /api/package/build` przyjmuje JSON `{"version":"1.2.3","package_scope":"full","release_type":"full","base_release_id":null,"notes":"Opis zmian","audio_source":"active","nameless_preview":false,"game_strref_toggle":true,"include_weidu_exe":false}`. `package_scope` może wynosić `full` (postacie i Bezimienny), `characters` (same postacie) albo `nameless` (sam Bezimienny). Warianty postaci używają osobnych identyfikatorów WeiDU: `PST_PL_Voices` i `PST_PL_Characters`; Bezimienny ma `PST_Nameless`. Źródło może być `active`, identyfikatorem silnika albo `silnik:identyfikator_wersji` z katalogu wersji. Komponent odpowiedzi Bezimiennego zawsze patchuje kliknięcie odpowiedzi w `UI.MENU` i mapuje bezpośrednio STRREF odpowiedzi na ResRef `PN` + sześciocyfrowy zapis szesnastkowy; nie wyszukuje nagrania po tekście. `nameless_preview:true` dodaje eksperymentalny przycisk `>` odsłuchu w menu wyboru do pełnego lub osobnego moda Bezimiennego i wymaga aktualnych zatwierdzonych odpowiedzi dla tego źródła oraz zgodnego `UI.MENU`. `game_strref_toggle` domyślnie wynosi `true` i dodaje niezależny komponent z przyciskami `STRREF +`/`STRREF −` do okna dialogu; przełącza numery NPC i Bezimiennego przez `C:StrrefOn()`/`C:StrrefOff()`. `include_weidu_exe` domyślnie wynosi `true`; paczka zawiera wtedy `PST_Voices_Launcher.exe` oraz `launcher-manifest.json`, a gotowość wymaga lokalnego WeiDU i zbudowanego launchera. Wartość `false` pomija instalator EXE i tworzy README z krokami instalacji oraz oficjalnym linkiem do WeiDU. Gotowość jest sprawdzana dla wybranego zakresu, źródła i wariantu instalatora; `/api/package/readiness` przyjmuje te same parametry `package_scope`, `audio_source` i `include_weidu_exe`. `version` musi być semver `X.Y.Z`; wersje i automatyczne podpowiedzi numerów są osobne dla każdego zakresu, a pole wersji można edytować ręcznie. Dla `release_type="update"` wymagane jest bazowe wydanie tego samego zakresu i wyższy numer. Aktualizacja jest pełną paczką, nie deltą. Historia i archiwa pozostają lokalnie w `generated/packages/`; każdy ZIP ma własny manifest `release-manifest.json` z metadanymi i sumami SHA-256. Kompilacja nigdy nie instaluje plików do katalogu gry.

## Przykłady PowerShell

Odczyt podsumowania i gotowości paczki:

```powershell
$base = "http://127.0.0.1:8765"
Invoke-RestMethod "$base/api/summary"
Invoke-RestMethod "$base/api/package/readiness"
```

Modyfikujące żądania zewnętrzne wobec przeglądarki muszą podać zgodny lokalny `Origin`:

```powershell
$headers = @{ Origin = $base }
Invoke-RestMethod "$base/api/selection" `
  -Method Put `
  -Headers $headers `
  -ContentType "application/json" `
  -Body '{"ids":["<line-id>"],"selected":true}'
```

Wartość `<line-id>` należy odczytać z `GET /api/dialogues`; nawiasy ostrokątne w przykładzie są tylko symbolem zastępczym.
