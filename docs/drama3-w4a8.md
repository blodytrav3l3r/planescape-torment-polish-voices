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

Jedno zadanie generowania jest dzielone na grupy do 32 kwestii, aby ograniczyć pamięć workflow i audio. Każda grupa współdzieli jeden loader modelu Drama 3 i jeden loader kodeka. Audio referencyjne jest kodowane raz dla każdej unikalnej pary audio/transkrypcja. Każda kwestia ma własne węzły generowania, dekodowania i zapisu. Zwrócone pliki są archiwizowane pod identyfikatorem silnika `drama3-w4a8`, więc można niezależnie zatwierdzać je i wybierać do paczki moda.

ComfyUI zachowuje załadowany model między grupami i kwestiami. Wyładowanie silnika kończy odizolowany proces i zwalnia pamięć GPU oraz przypiętą pamięć hosta. Pliki referencyjne większe niż 128 MB są odrzucane. Tymczasowe pliki WAV są usuwane z katalogu wyjściowego ComfyUI po przekazaniu ich do aplikacji.

## Wybór silnika i eksport

Wybierz **Drama 3 · W4A8 · PyTorch** w selektorze silnika syntezy. Nagrania pozostają rozdzielone według identyfikatora silnika. Ten wybór jest dostępny również jako źródło audio w kreatorze moda i eksporcie odpowiedzi Bezimiennego.

Przed generowaniem wybierz próbki głosu z zapisaną, dokładną transkrypcją. Pierwsze generowanie uruchamia osobny runtime i ładuje W4A8; następne zadania korzystają z tego samego runtime’u, dopóki go nie wyładujesz.

## Ograniczenia

- Aplikacja nie pobiera automatycznie modelu 24,6 GB, kodeka, ComfyUI ani środowiska PyTorch.
- W4A8 używa domyślnych parametrów temperatury i top-p Drama 3; ustawienia `audio.cpp` dla Q3/Q4 go nie dotyczą.
- Suwaki dostrajania próbki głosu są dostępne obecnie tylko dla Q3/Q4.
