# Plan: głosy narratora i postaci

## Cel główny

Każdą polską kwestię powinien wypowiedzieć narrator lub właściwa postać. Kwestie mieszane powinny brzmieć jak jedna scena z zachowaną kolejnością wypowiedzi i dać się zainstalować jako jeden zasób audio gry na STRREF.

## Faza 0: Dokumentacja i rozpoznanie danych źródłowych

**Związek z celem głównym:** Ustalić rzeczywiste przypisanie źródeł do mówców oraz obsługiwane wejścia VoxCPM2 przed wyborem sposobu dzielenia dialogów lub wycinania referencji.

### Ustalenia i dostępne API

- `scripts/build_dialogue_manifest.py:245-298` odczytuje angielskie pliki `*_voices.tra` do wierszy z jednym `speaker_id`, `strref`, `resref`, tekstem angielskim, polskim tekstem TLK i ścieżką oryginalnego audio. Identyfikator mówcy pochodzi z nazwy pliku, która nie oznacza segmentów narracji i dialogu.
- `scripts/build_dialogue_manifest.py:301-341` rozstrzyga kanoniczne wiersze STRREF na podstawie przypisań WeiDU `STRING_SET`. Zachować to rozstrzygnięcie jako końcowe źródło jednego wybranego wiersza STRREF/ResRef dla paczki gry.
- `app/server.py:179-183` wybiera całą kwestię źródłową jako domyślną referencję głosu. `app/server.py:232-248` wywołuje VoxCPM2 z `reference_wav_path`, a w trybie faithful również z `prompt_wav_path` i dokładną transkrypcją profilu. `app/server.py:1158-1185` generuje jedną falę na kwestię i zapisuje jeden WAV.
- Zainstalowany pakiet to `voxcpm==2.0.3`. Publiczny interfejs to `model.generate(text, reference_wav_path=..., prompt_wav_path=..., prompt_text=..., cfg_value=..., inference_timesteps=...)`. W VoxCPM2 `reference_wav_path` wyodrębnia barwę bez transkrypcji. `prompt_wav_path` wymaga dokładnego `prompt_text`. Oficjalny przewodnik zaleca czyste klipy 5–30 sekund. Zobacz [przewodnik](https://voxcpm.readthedocs.io/en/latest/usage_guide.html) i [opis API](https://voxcpm.readthedocs.io/en/latest/reference/api.html).
- `STRREF 30708` występuje w `EN/PST_AI_Voices/tra/en_US/able_voices.tra` z ResRef `AB30708V`. Angielski mod przypisuje cały wpis do Able. To przypisanie nie dowodzi obecności dwóch mówców w WAV. Przed uznaniem nagrania za mieszane należy go odsłuchać.
- Wpis TLK przechowuje jeden 8-bajtowy ResRef dźwięku. Końcowy zasób gry pozostaje więc jednym WAV na STRREF, nawet jeśli aplikacja łączy kilka segmentów głosu. Zobacz [format TLK V1 w IESDP](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm).
- Do opcjonalnej lokalnej analizy nagrań [pyannote.audio](https://github.com/pyannote/pyannote-audio) proponuje przedziały mówców i czasu, w tym wykrywa nakładanie głosów. [WhisperX](https://github.com/m-bain/whisperX) dostarcza czasy słów i diarization. Żadne z tych narzędzi samo nie rozpoznaje głosu jako „Able” lub „narrator”. Człowiek musi oznaczyć i odsłuchać proponowane wycinki.

### Wdrożona reguła przypisania

- Tekst wewnątrz `"…"`, `„…”,`, `“…”` lub `«…»` jest przypisywany postaci wskazanej przez STRREF. Tekst poza cudzysłowami, w tym cała kwestia bez cudzysłowów, trafia do narratora. Pojedyncze cudzysłowy i apostrofy nie wyznaczają granic segmentów.
- Karta kwestii pokazuje kolejność głosów przed generowaniem. To praktyczna heurystyka przyjęta w projekcie. Myśli i cytaty w cudzysłowach oraz niecytowana wypowiedź postaci mogą wymagać ręcznej korekty tekstu przed generowaniem.
- VoxCPM2 nie należy traktować jako narzędzia do separacji ani diarization wejściowego WAV. Klonuje głos z referencji audio. Separację lub przycięcie trzeba wykonać przed wywołaniem.
- Dla czystej referencji postaci preferować inną kwestię zawierającą jednego mówcę. Jeśli głosy rzeczywiście się przeplatają, użyć diarization i wyrównania transkrypcji wyłącznie do zaproponowania czasów, a potem ręcznie odsłuchać i przyciąć ciągły fragment docelowego mówcy. Przy nakładających się głosach wybrać inne źródło. Separacja jest rozwiązaniem awaryjnym i może uszkodzić barwę.

## Faza 1: Jawne role kwestii i adnotacje segmentów

**Związek z celem głównym:** Zapisać jawnie, kto wypowiada każdą część tekstu, aby generator nie wyprowadzał ostatecznego głosu wyłącznie z interpunkcji.

### Co wdrożyć

- Tworzyć podczas pracy uporządkowany plan segmentów z obowiązującego polskiego tekstu. Segmenty cytowane używają profilu przypisanej postaci, a pozostałe wspólnego profilu narratora.
- Zachować oryginalny tekst angielski, tekst polskiego TLK, kanonicznego mówcę i kanoniczny ResRef. Adnotacje przechowywać jako nadpisania projektu, aby przebudowanie manifestu nie usuwało wyników przeglądu.
- Zapewnić czysty parser i walidator sprawdzający kolejność segmentów, niepusty wymagany tekst, poprawne odwołania do mówców oraz zgodność połączonego tekstu segmentów z zamierzoną polską kwestią, z wyjątkiem jawnie cichych węzłów.

### Dokumentacja i istniejące wzorce

- Stosować niemutowalne aktualizacje stanu z `app/server.py:158-164` i `app/server.py:836-865`.
- Rozszerzyć serializację manifestu w pobliżu `scripts/build_dialogue_manifest.py:287-298`. Zachować kanoniczną logikę STRREF używaną przez grę.

### Lista weryfikacyjna

- Sprawdzić stare pliki stanu bez adnotacji narracji i zachować ich dotychczasowe zachowanie.
- Sprawdzić zapis i odczyt kwestii samej postaci, samego narratora, kwestii mieszanej i cichego węzła z kropką.
- Potwierdzić, że połączenie mieszanych segmentów odtwarza zamierzony polski tekst w odpowiedniej kolejności.

### Czego unikać

- Nie uznawać wyniku parsowania cudzysłowów za ostateczną klasyfikację i nie zatwierdzać automatycznie przypuszczalnych ról.
- Nie nadpisywać tekstu źródłowego TLK gry ani angielskiego TRA moda podczas klasyfikacji.

## Faza 2: Propozycje ról i przegląd w interfejsie

**Związek z celem głównym:** Umożliwić sprawną klasyfikację wielu kwestii, pokazując niepewne i mieszane przypisania oraz pozwalając je poprawić przed generowaniem.

### Co wdrożyć

- Pokazać sugerowaną kolejność głosów na każdej karcie kwestii, aby użytkownik mógł sprawdzić przypisanie z cudzysłowów przed generowaniem.
- Dodać wybór roli per kwestia i edytor segmentów pokazujący angielski tekst źródłowy, polski tekst, rolę każdego segmentu i przypisaną postać. Obsłużyć ręczny podział, scalanie i zmianę mówcy.
- Dodać wspólny profil głosu Narratora i pozwolić przypisać go sprawdzanemu segmentowi. Zachować obecne profile postaci i kontrolki odsłuchu próbek.
- Zacząć od pilotażu z ręcznym przeglądem towarzyszy i reprezentatywnych NPC. Na podstawie częstości korekt ustalić, jaka część pozostałych 14 404 kwestii może bezpiecznie korzystać z automatycznych sugestii.

### Dokumentacja i istniejące wzorce

- Stosować wzorce renderowania i filtrowania dialogów z `web/app.js` i `web/index.html`. Zachować filtrowanie per postać.
- Wykorzystać istniejące wzorce API profili głosowych i próbek w `app/server.py:836-1008`. Narrator powinien mieć własny stabilny klucz profilu, bez udawania NPC z gry.

### Lista weryfikacyjna

- Sprawdzić mowę bezpośrednią, mowę bez cudzysłowów, myśli w cudzysłowach, cytowane wyróżnienia, samą narrację oraz połączenie działania z dialogiem.
- Potwierdzić, że zmiana roli utrzymuje się po przeładowaniu i jest widoczna w filtrach takich jak „niesprawdzone/mieszane/narrator”.
- Potwierdzić, że niepewne sugestie nigdy nie trafiają do generowania zbiorczego jako zatwierdzone decyzje.

### Czego unikać

- Nie przypisywać wszystkiego w cudzysłowach postaci bez sprawdzenia kontekstu dialogu.
- Nie klasyfikować wszystkich kwestii bez cudzysłowu jako narracji.
- Nie traktować pojedynczego `speaker_id` z angielskiego moda jako dowodu, że każde zdanie w STRREF wypowiada ta postać.

## Faza 3: Czyste, wielokrotnego użytku referencje głosów

**Związek z celem głównym:** Zapewnić każdej postaci i narratorowi stabilną referencję jednego mówcy, która nie miesza tożsamości głosów.

### Co wdrożyć

- Dodać edytor referencji pozwalający wgrać klip lub wybrać oryginalną kwestię, przyciąć początek i koniec, odsłuchać wycinek i zapisać go jako aktywną referencję profilu.
- Opcjonalnie uruchamiać lokalną diarization i wyrównanie słów dla źródeł z wieloma mówcami, aby sugerować granice. Użytkownik musi wskazać, która etykieta odpowiada narratorowi lub postaci, i zatwierdzić każdy wycinek.
- Używać jednej globalnej referencji narratora i jednej wybranej czystej referencji na postać, najlepiej 5–30 sekund jednego mówcy.
- VoxCPM2 w zainstalowanym lokalnym pakiecie wymaga audio wejściowego do generowania. Przed podglądem narratora wgrać jego czystą referencję. Model nie tworzy pierwszej próbki narratora z samego tekstu.
- Domyślnie używać `reference_wav_path` do klonowania barwy z naciskiem na naturalny polski. Udostępnić odsłuch A/B z trybem wyższej wierności `prompt_wav_path` i dokładnym `prompt_text`. Ten tryb uwzględnia niuanse angielskiego źródła, więc wymaga sprawdzenia pod kątem niepożądanego przenoszenia angielskiej wymowy.

### Dokumentacja i istniejące wzorce

- Stosować sygnatury zainstalowanego `voxcpm==2.0.3` i oficjalny [przewodnik VoxCPM](https://voxcpm.readthedocs.io/en/latest/usage_guide.html). Przed wdrożeniem sprawdzić lokalny pakiet, ponieważ może różnić się od aktualnej dokumentacji online.
- Używać pyannote/WhisperX wyłącznie jako opcjonalnych lokalnych sugestii. Przycinanie, odsłuch i zatwierdzanie pozostawić w interfejsie projektu.

### Lista weryfikacyjna

- Odsłuchać każdą zapisaną referencję osobno i potwierdzić obecność jednego docelowego głosu, bez innego mówcy, muzyki i uciętych fonemów.
- Wygenerować kilkakrotnie tę samą polską frazę testową ze sprawdzonym profilem i porównać spójność barwy oraz polską wymowę.
- Potwierdzić, że wymiana referencji zmienia przyszłe generowanie dla roli bez przepisywania wcześniej zaakceptowanego audio.

### Czego unikać

- Nie podawać całego wielomówcowego pliku jako referencji postaci.
- Nie utożsamiać etykiet diarization z tożsamością postaci i nie ufać szacowanym czasom bez odsłuchu.
- Nie obiecywać odzyskania czystej mowy z nakładających się głosów.

## Faza 4: Generowanie segmentów i składanie jednego WAV gry

**Związek z celem głównym:** Syntezować narrację i wypowiedzi postaci z ich stabilnymi referencjami, zachowując istniejący model paczki gry z jednym zasobem na STRREF.

### Co wdrożyć

- Dla każdego kwalifikującego się STRREF generować uporządkowane segmenty kolejno. Segmenty narratora używają globalnego profilu narratora, a segmenty postaci profilu przypisanej postaci. Stosować ustawienia VoxCPM profilu, domyślnie 30 kroków inferencji i CFG 2.0.
- Zapisywać pośrednie audio segmentów i metadane do odsłuchu i ponowień. Składać końcowy WAV z krótkimi konfigurowalnymi pauzami na granicach, spójną częstotliwością i głośnością bez przesterowania. Zachować wybrany końcowy WAV pod istniejącą ścieżką kwestii, aby kompilacja nadal widziała jeden plik audio na kanoniczny STRREF.
- Udostępnić odsłuch segmentów i całości. Ponowne zbudowanie segmentu ma unieważnić i przeliczyć wyłącznie końcowe audio danego STRREF.
- Zachować kanoniczną logikę aliasów ResRef w paczce, w tym limit 8 znaków i kontrolę kolizji.

### Dokumentacja i istniejące wzorce

- Stosować wzorce serializacji generowania i zapisu plików z `app/server.py:232-248` i `app/server.py:1158-1185`.
- Używać udokumentowanego interfejsu `VoxCPM.generate()`. Przy zapisie wyjścia używać częstotliwości `sample_rate` raportowanej przez model, tak jak w obecnym kodzie.
- Zachować ograniczenie TLK opisane w [IESDP](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm): jeden ResRef dźwięku na końcowy wpis STRREF.

### Lista weryfikacyjna

- Wygenerować mieszaną kwestię z narratorem przed postacią oraz postacią przed narratorem. Sprawdzić kolejność i pauzy w końcowym WAV.
- Potwierdzić, że kwestie samej postaci i samego narratora nadal tworzą jeden WAV pod oczekiwaną kanoniczną ścieżką.
- Skompilować paczkę i sprawdzić, czy każdy końcowy ResRef wskazuje jeden poprawny WAV, nie ma kolizji aliasów, a ciche i puste węzły pozostają ciche.
- Odsłuchać złożoną próbkę pod kątem polskiej wymowy, przypisania głosów, przejść, poziomów i przesterowania.

### Czego unikać

- Nie zapisywać osobnych ResRef do pojedynczego wpisu TLK ani nie zmieniać kanonicznych referencji gry dla ról głosowych.
- Nie zakładać, że wyniki wielu wywołań można połączyć bez pauz, wyrównania poziomów i końcowego odsłuchu.
- Nie używać samego ASR do poświadczania zgodności wygenerowanych słów z zatwierdzonym polskim tekstem.

## Faza 5: Weryfikacja i wdrożenie

**Związek z celem głównym:** Wykryć błędy ról, referencji, składania i pakowania przed użyciem nowego przepływu do generowania zbiorczego.

### Lista weryfikacyjna

- Sprawdzić migracje, edycje ról i segmentów, tworzenie/odczyt/edycję/usuwanie profilu narratora, ręczne zakresy przycięcia, zadania generowania, ponawianie i końcowe składanie paczki.
- Przetestować reprezentatywny pilotaż: sam narrator, sama postać, mieszana narracja/dialog, cytowana myśl, niecytowana wypowiedź, podwójne mapowanie STRREF, długi alias ResRef i cichy węzeł.
- Porównać wyjściowe audio z zatwierdzonymi tekstami segmentów i odsłuchać każdy wynik pilotażu. Zachować raport roli, referencji, ustawień generowania i ResRef dla każdego wyniku.
- Generowanie zbiorcze pozostałych sprawdzonych kwestii włączyć dopiero po zatwierdzeniu pilotażu.

### Czego unikać

- Nie uruchamiać generowania całej gry przed zatwierdzeniem wycinków referencyjnych i klasyfikacji ról.
- Nie uznawać funkcji za ukończoną wyłącznie dlatego, że powstały WAV. Wymagać odsłuchu i sprawdzenia rozwiązywania zasobów paczki.

## Odłożone

- W pełni automatyczna klasyfikacja semantyczna mówców bez ręcznego przeglądu.
- Odzyskiwanie czystych głosów z jednoczesnej, nakładającej się mowy przy braku alternatywnej referencji.
- Dostrajanie osobnego modelu VoxCPM2/LoRA dla narratora lub postaci. Najpierw potwierdzić skuteczność klonowania referencyjnego w pilotażu.
