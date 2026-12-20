# Drama 3 W4A8 · PyTorch / ComfyUI

## Runtime aplikacji

W4A8 jest osobnym silnikiem syntezy. Nie korzysta z `audio.cpp`, a PyTorch ani ComfyUI nie są dodawane do środowiska Pythona pracowni. Aplikacja uruchamia prywatny proces ComfyUI nasłuchujący wyłącznie na `127.0.0.1`; zamyka go po wyładowaniu modelu lub przy zamknięciu aplikacji.

Runtime korzysta z przypiętych rewizji ComfyUI `d54bc8caa78b93b53f1c04a6e807331fa6d2922d` i ComfyUI-Drama3 `cb44d7cbbe80f51611153579df58da69ee9dc01f`. Sprawdzone środowisko: Python 3.13.12, PyTorch 2.14.1+cu130 i RTX 4090.

## Pliki i ścieżki

Aplikacja oczekuje następującego odizolowanego układu:

```text
.tools/drama3-pytorch-bench/ComfyUI/
  .venv/Scripts/python.exe
  main.py
  custom_nodes/ComfyUI-Drama3/
  models/diffusion_models/drama3_w4a8experts_bf16.safetensors
  models/vae/drama3_codec.safetensors
```

Plik modelu ma 24 603 575 736 bajtów, a kodek 1 565 647 484 bajtów. Panel **Modele lokalne** sprawdza obecność obu plików, przypięte rewizje źródłowe i to, czy śledzony kod runtime’u nie został zmieniony. Pliki można pobrać z [repozytorium modelu Drama 3](https://huggingface.co/fishaudio/drama-3) i przygotować według [instrukcji ComfyUI-Drama3](https://github.com/PedroMarinhoDev/ComfyUI-Drama3). Aplikacja nie instaluje automatycznie tego osobnego runtime’u ani nie pobiera tych plików.

## Przenoszenie wag na inny dysk

Gdy oba pliki W4A8 są dostępne, a silnik jest wyładowany, na karcie W4A8 w zakładce **Modele lokalne** wybierz **Przenieś model do innego dysku**. Wskaż istniejący folder z co najmniej 26,2 GB wolnego miejsca. Aplikacja kopiuje model i kodek do podkatalogów `models/diffusion_models` oraz `models/vae`, sprawdza ich rozmiary i sumy SHA-256, zapisuje nowy katalog modelu, a następnie usuwa oryginalne pliki. Istniejące pliki docelowe nie są nadpisywane. Runtime ComfyUI/PyTorch pozostaje w katalogu `.tools` projektu.

Aplikacja tworzy osobną konfigurację dodatkowych ścieżek modeli ComfyUI i przekazuje ją podczas uruchamiania runtime’u, dzięki czemu ComfyUI nadal odnajduje pliki pod ich dotychczasowymi nazwami. Przenoszenie jest blokowane podczas generowania, ładowania, wyładowywania lub instalacji. Jeśli weryfikacja kopii albo zapis ścieżek się nie powiedzie, oryginalne wagi pozostają na miejscu.

Operacja działa w tle. Okno pokazuje etapy weryfikacji, kopiowania i konfiguracji, procent postępu, aktualną nazwę pliku oraz liczbę przetworzonych bajtów. Po błędzie źródłowe pliki zostają zachowane, a aplikacja pokazuje przyczynę.

## Generowanie partiami

Zadanie aplikacji może zawierać do 32 kwestii, a runtime dzieli je na workflow ComfyUI po maksymalnie cztery. Każdy workflow współdzieli jeden loader modelu Drama 3 i jeden loader kodeka. Audio referencyjne jest kodowane raz dla każdej unikalnej pary audio/transkrypcja. Każda kwestia ma własne węzły generowania, dekodowania i zapisu. Zwrócone pliki są archiwizowane pod identyfikatorem silnika `drama3-w4a8`, więc można niezależnie zatwierdzać je i wybierać do paczki moda.

Runtime wysyła do jednego workflow ComfyUI do czterech kwestii. To osobne węzły generowania z zachowaniem jednego pliku na STRREF; współdzielą załadowany model, kodek i zakodowaną próbkę głosu. Po potwierdzonym błędzie wykonania workflow aplikacja ponawia jego kwestie pojedynczo. Po niejednoznacznym błędzie transportu nie ponawia zadań, bo pierwotny workflow może nadal działać. Na tym komputerze, po rozgrzaniu modelu, cztery różne kwestie Dakkona (łącznie 37,84 s audio) wygenerowały się w 52,70 s osobno i 18,28 s w jednym workflow (2,9× szybciej). Pliki WAV były próbkowo identyczne dla obu trybów. Zimny start runtime’u w tym pomiarze trwał 52,58 s i jest osobnym kosztem pierwszego użycia.

Loader W4A8 rezerwuje osobny cache ekspertów w VRAM. Domyślna wartość panelu to 18 GB, pozostawiająca miejsce na pozostałe bufory GPU. Cache VRAM jest przekazywany jako `expert_cache_gb`; to limit cache’u ekspertów, nie limit całego użycia VRAM.

W panelu **Modele lokalne → Drama 3 · W4A8 → Budżet pamięci** są trzy tryby:

- **Przypięte w RAM** — pełny bank ekspertów trafia do przypiętej pamięci hosta; to dotychczasowy, najszybszy tryb, ale zajmuje dużo RAM.
- **Nieprzypięte w RAM** — cały bank nadal jest w RAM, lecz strony mogą być stronicowane przez Windows. Samo wyłączenie pinowania nie włącza odczytu z dysku.
- **Dysk · ograniczony cache RAM** — wagi ekspertów pozostają mapowane z pliku W4A8 safetensors. Cache jest wspólny dla wszystkich warstw, działa w zwykłym RAM i przechowuje tylko potrzebne wycinki ekspertów. Ustawienie **CACHE EKSPERTÓW · RAM** ogranicza jego rozmiar do 1–16 GB. Eksperci częściej używani są chronieni przed zastąpieniem przez pojedyncze zimne odczyty; remis rozstrzyga najdawniej używany wpis. Pozostałe żądane wiersze są kopiowane bezpośrednio z mapowanego pliku do VRAM.

Tryb dyskowy jest eksperymentalny i obsługuje wyłącznie W4A8 oraz dynamiczne mapowanie safetensors w przypiętej rewizji ComfyUI. Zapis ustawienia instaluje dokładnie wersjonowany patch do przypiętego węzła Drama 3; przed zmianą aplikacja sprawdza jego rewizję i odrzuca obce modyfikacje. Cache nie stanowi twardego limitu całej pamięci procesu: model zawiera również inne wagi, a Windows może trzymać odzyskiwalne strony pliku w cache’u systemowym. Odczyt losowych ekspertów z dysku może spowolnić syntezę, szczególnie na HDD. Podsumowanie generacji zapisuje trafienia, braki, ilość odczytanych danych, zajęty cache oraz najczęściej używane banki ekspertów w logu ComfyUI.

Pole **BUDŻET RAM · PLANOWANY** pozostaje informacyjne; nie jest limitem pamięci całego procesu. Zmiana trybu zatrzymuje działający runtime i obowiązuje przy następnym jego uruchomieniu. Domyślnie pozostaje tryb przypiętego RAM, więc dotychczasowy przepływ nie zmienia się bez jawnego wyboru.

ComfyUI zachowuje załadowany model między grupami i zadaniami, żeby nie ładować wag ponownie dla każdej kwestii. Po 5 minutach bezczynności aplikacja automatycznie kończy odizolowany proces i zwalnia pamięć GPU oraz pamięć hosta. Następne zadanie uruchamia runtime ponownie. Ręczne wyładowanie i zamknięcie aplikacji również zwalniają pamięć. Pliki referencyjne większe niż 128 MB są odrzucane. Tymczasowe pliki WAV są usuwane z katalogu wyjściowego ComfyUI po przekazaniu ich do aplikacji.

## Wybór silnika i eksport

Wybierz **Drama 3 · W4A8 · PyTorch** w selektorze silnika syntezy. Nagrania pozostają rozdzielone według identyfikatora silnika. Ten wybór jest dostępny również jako źródło audio w kreatorze moda i eksporcie odpowiedzi Bezimiennego.

Przed generowaniem wybierz próbki głosu z zapisaną, dokładną transkrypcją. Pierwsze generowanie uruchamia osobny runtime i ładuje W4A8; kolejne zadania w ciągu 5 minut korzystają z tego samego procesu. Po dłuższej bezczynności W4A8 zostaje wyładowany automatycznie.

## Ograniczenia

- Aplikacja nie pobiera automatycznie modelu 24,6 GB, kodeka, ComfyUI ani środowiska PyTorch.
- W4A8 używa domyślnych parametrów temperatury i top-p Drama 3; ustawienia `audio.cpp` dla Q3/Q4 go nie dotyczą.
- Panel **Dostrajanie barwy próbki** w ustawieniach głosu działa dla Q3, Q4 i W4A8. Zmiany dotyczą wybranej postaci, a oryginalny plik próbki pozostaje bez zmian.
- W panelu można opcjonalnie wskazać płeć próbki i docelową barwę. Dla jawnego wyboru żeńska→męska lub męska→żeńska aplikacja eksperymentalnie koryguje wysokość i formanty we wszystkich wariantach Drama 3. Nie jest to konwersja płci przez model i nie gwarantuje naturalnego głosu; zawsze odsłuchaj podgląd i dostrój suwaki.
