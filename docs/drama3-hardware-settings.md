# Drama 3: ustawienia startowe dla RTX 4090

## Sprzęt i źródło

Komputer ma kartę NVIDIA GeForce RTX 4090 z 24 564 MiB VRAM; podczas sprawdzenia było wolne 22 890 MiB. Wersja sterownika: 621.01. Nie udało się odczytać CPU i RAM przez CIM, więc ustawienia nie zakładają konkretnej liczby rdzeni ani ilości pamięci systemowej.

Źródłem parametrów jest przypięta w projekcie rewizja audio.cpp [`4faef969850e2dd485e717fe2159875b91cfa3dc`](https://github.com/JarodMica/audio.cpp/blob/4faef969850e2dd485e717fe2159875b91cfa3dc/docs/models/fish_drama3.md), sekcje generowania, próbkowania i Windows. Dokumentacja rekomenduje dla konfiguracji 24 GB `cpu_expert_layers=4` dla wariantu z Q4-experts i `0` dla pozostałych pakietów, w tym Q3. Autor zaznacza, że te ustawienia są punktami startowymi, a karty 24 GB nie były sprzętowo testowane w jego pomiarach.

## Ustawienia startowe

| Parametr | Q3_K_S | Q4_K_S | Uzasadnienie |
| --- | ---: | ---: | --- |
| CPU expert layers | 0 | 4 | Rekomendacja pinned docs dla 24 GB; Q4 wymaga większego offloadu |
| Context length | 2048 | 2048 | Wspiera długie referencje z miejscem na tekst; automatyczny retry w aplikacji zwiększa go do 4096/8192 po błędzie budżetu kontekstu |
| Max tokens | 1024 | 1024 | Zachowuje aktualny limit; przy długich kwestiach aplikacja dzieli tekst |
| Temperature | 1.0 | 1.0 | Pinned docs zalecają zachować sampling; strojenie jakości powinno zmieniać jedną zmienną naraz |
| Top-p | 0.9 | 0.9 | Wartość zgodna z dokumentacją modelu |
| Top-k | 4097 | 4097 | Wartość domyślna Drama 3; zachowuje pełny zbiór kandydatów semantycznych i ogranicza ryzyko zatrzymania w ciszy |
| Chunk size | 128 | 128 | Wartość domyślna tag-aware chunkera |
| Threads | 8 | 8 | Stała przekazywana obecnie przez adapter; brak odczytu CPU uniemożliwia uzasadnienie innej liczby |

## Stan implementacji i ograniczenia

Adapter ustawia top-k 4097, tag-aware chunking, chunk size 128, seed 123, osiem wątków, kontekst 2048 i limit 1024. Model jest utrzymywany przez aplikacyjny `audiocpp_server` i współdzielony przez kolejne żądania syntezy. Warstwa ekspertów jest wybierana zależnie od wariantu: Q3=0, Q4=4.

UI nie oferuje pola dla CPU expert layers; obecne wartości per wariant pochodzą z profilu startowego backendu.

## Opcjonalny tryb oszczędzania RAM

W ustawieniach modelu Drama 3 można włączyć dyskowe banki ekspertów dla Q3/Q4. Runtime odczytuje wtedy wybrane banki z GGUF do ograniczonego cache'u zamiast utrzymywać wszystkie banki w pamięci procesu. System może nadal buforować odczyty w odzyskiwalnym cache'u pliku. Cache ma zakres 8–256 wpisów na warstwę; wartość początkowa 8 ogranicza cache, ale zwiększa liczbę odczytów i może wydłużyć generowanie. Zalecany jest szybki dysk NVMe. Tryb jest domyślnie wyłączony i nie dotyczy W4A8. Nie został jeszcze porównany jakościowo ani czasowo na rzeczywistych kwestiach tego komputera.

## Pomiar Q4 na RTX 4090

17 grudnia 2026 uruchomiono po dwa żądania dla tej samej kwestii „Ty, cóż cię tutaj sprowadza?” i referencji Hi‑Fi STRREF 706. Czasy są pojedynczym smoke testem, nie uśrednionym benchmarkiem.

| CPU expert layers | Ładowanie | Pierwsze żądanie | Drugie żądanie | Szczyt VRAM | Szczyt working set |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 17,64 s | 3,89 s | 2,07 s | 23 293 MiB | 25 289 MiB |
| 6 | 15,11 s | 4,10 s | 2,56 s | 22 161 MiB | 26 154 MiB |
| 8 | 17,63 s | 3,86 s | 3,36 s | 21 623 MiB | 27 017 MiB |

Przy tej krótkiej kwestii cztery warstwy były najszybsze po rozgrzaniu, ale zostawiły około 1,2 GiB VRAM przy bazowym użyciu 1,3 GiB. Sześć warstw obniżyło szczyt GPU o około 1,1 GiB kosztem 0,49 s na drugim żądaniu; osiem warstw oszczędziło kolejne 0,5 GiB, ale było wolniejsze o 1,29 s względem sześciu i zwiększyło working set. Pozostawiamy 4 jako domyślny profil wydajnościowy; 6 to awaryjny kompromis przy presji na VRAM, a 8 nie wygląda korzystnie dla tej krótkiej próbki. Większy offload zwiększa koszt pamięci systemowej. Nie podnoś globalnie kontekstu: dłuższe konteksty zwiększają zużycie pamięci i nie zastępują dzielenia tekstu.
