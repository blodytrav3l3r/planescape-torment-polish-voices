# Drama 3 W4A8: porównanie ustawień i wskazówki wydajnościowe

**Zakres:** porównanie ustawień projektu z dokumentacją ComfyUI-Drama3 oraz artykułem ComfyUI Wiki. To analiza read-only; nie zmieniałem kodu ani konfiguracji. Nie uruchamiałem nowego benchmarku.

## Wnioski

- **Wybrany wariant jest właściwy dla szybkości.** Aplikacja używa `drama3_w4a8experts_bf16.safetensors` (24,6 GB), który upstream wskazuje jako najszybszy wariant. Aktualny README podaje dla RTX 4090 około **3,8× czasu rzeczywistego** przy pełnym cache’u i W4A8; to nie jest gwarancja dla każdej kwestii ani konfiguracji.
- **Ustawienia próbkowania są zgodne z upstreamem:** `temperature=1.0`, `top_p=0.9`, `top_k=0`. To odpowiednie ustawienia dla kompletności wypowiedzi; obniżanie temperatury/top-p może zwolnić generowanie, a ograniczenie top-k może powodować ciszę. Nie widać tu oczywistego, bezpiecznego zysku przez zmianę samplerów.
- **Cache VRAM 18 GB jest blisko konfiguracji szybkiej z upstreamu.** README mierzy W4A8 przy 17 GiB; artykuł Wiki z 14 października pokazuje 52 ms/klatkę dla cache’u 16 GB oraz 67 ms dla 4 GB na RTX 4090. Mniejszy cache oszczędza VRAM, ale może wyraźnie wydłużyć generowanie. Warto zostawić 18 GB, jeśli karta ma wystarczająco wolnej pamięci i nie pojawia się OOM.
- **Domyślny przypięty RAM ma sens.** Upstream trzyma ekspertów w RAM i używa cache’u VRAM. Tryb projektowy `disk_cache` jest dodatkową, własną implementacją, a nie standardową opcją upstreamu; dokumentacja projektu ostrzega, że zimne/losowe odczyty z dysku mogą zwolnić syntezę, szczególnie z HDD. Tryb `pageable_ram` również nie zwalnia RAM-u modelu.
- **Aplikacja już ogranicza powtarzane koszty w grupie.** Jeden workflow współdzieli loader modelu i kodeka, koduje tylko unikalne pary próbka/transkrypcja i ma do czterech wyjściowych kwestii. Dokumentacja projektu zawiera zapis testu rozgrzanej RTX 4090: cztery kwestie Dakkona (37,84 s wygenerowanego audio) miały zająć 18,28 s w jednym workflow wobec 52,70 s osobno (2,9×). Zapis jest oznaczony datą 17 grudnia 2026, późniejszą niż data tej analizy, dlatego nie traktuję go jako potwierdzonego pomiaru.
- **Największa niewykorzystana wskazówka z aktualnego upstreamu to `lines_at_once=4`.** Nowa dokumentacja podaje dla W4A8 przyspieszenie długiego skryptu 48 linii z 225 s do 111 s. Aplikacyjny workflow obecnie tworzy osobny węzeł `Drama3Generate` na kwestię i nie podłącza węzła `Drama3SpeedOptions`; jego `lines_at_once` pozostaje domyślnie 1. To potencjalny kierunek do kontrolowanego testu, ale nie jest to prosta zmiana ustawienia: należy zachować niezależne pliki/STRREF, voice mapping i sprawdzić, czy wspólne generowanie kwestii nie zmienia jakości lub seedów.

## Różnica wersji źródeł i wag

Artykuł Wiki z **2026-10-14** opisuje wcześniejsze pomiary i starsze zachowanie. README aktualnego węzła opisuje retrening wag z **2026-10-29**, poprawę kompletności wypowiedzi i szybsze dekodowanie; podaje 12,1 ms/klatkę dla W4A8 na RTX 4090 z 17 GiB cache’u. Nie należy porównywać tych liczb wprost: różnią się wersje wag/kodu, pomiar oraz prawdopodobnie stan pamięci/kerneli. Lokalny checkout w `.tools/drama3-pytorch-bench/ComfyUI/custom_nodes/ComfyUI-Drama3` ma rewizję `cb44d7cbbe80f51611153579df58da69ee9dc01f`, a aplikacja oczekuje ComfyUI `d54bc8caa78b93b53f1c04a6e807331fa6d2922d`.

**Nie da się potwierdzić rewizji pliku wag samą nazwą i rozmiarem.** `inspect_w4a8()` sprawdza jego istnienie i rozmiar, nie sumę kontrolną ani pole wersji. Dlatego nie mogę stwierdzić na podstawie repozytorium, czy lokalny plik jest z aktualnego retreningu 29 października, czy z wcześniejszego zestawu o tej samej nazwie. To pierwsza rzecz do zweryfikowania przed zmianą ustawień.

## Czas pierwszego użycia

Projektowy opis środowiska raportuje około **52,58 s zimnego startu** w swoim pomiarze. Aplikacja kończy proces po 5 minutach bezczynności, by zwolnić pamięć; następne zadanie musi ponownie uruchomić runtime. Upstream również wskazuje, że pierwsze uruchomienie może czytać cały plik modelu z dysku, natomiast kolejne, gdy model jest załadowany, zaczynają szybciej. Dlatego warto rozdzielać w logach: start ComfyUI, ładowanie/warmup, kodowanie referencji, generowanie, dekodowanie i zapis. Bez tych etapów „wolno” nie wskazuje, czy wąskim gardłem jest model, zimny start czy I/O.

## Co warto sprawdzić przed zmianami

1. Zweryfikować pochodzenie/hash modelu względem aktualnego pliku upstream (rozmiar nie rozróżnia retreningów), a także potwierdzić, że log ComfyUI pokazuje działające skompilowane kernele/CUDA graphs. Gdy kompilacja nie działa, upstream opisuje wolniejszą ścieżkę kopiowania ekspertów.
2. Zmierzyć stały zestaw kwestii (krótka, średnia i długa, ta sama postać/referencja) po jednym zimnym i kilku ciepłych przebiegach. Zapisać czasy, długość wyjściowego audio, szczyt VRAM/RAM, cache i wersje runtime’u/modelu.
3. Porównać ustawienie 18 GB z niższym cache’em tylko wtedy, gdy jest presja VRAM; mniejszy cache nie jest optymalizacją szybkości.
4. Osobno prototypować `lines_at_once=4` dla dłuższych tekstów, z weryfikacją integralności STRREF-ów i jakości. Nie włączać go globalnie wyłącznie na podstawie benchmarku historii dialogowej.
5. Jeśli model utrzymuje się w RAM/VRAM, nie zmieniać ustawień CPU/offload na ślepo. Upstreamowe liczby dla RTX 4090 zakładają Core i9-14900K, czyste zasoby i określony test; lokalna dokumentacja sprzętu nie podaje procesora ani RAM-u.

## Źródła

- [Repozytorium ComfyUI-Drama3 — README i aktualne dane szybkości](https://github.com/PedroMarinhoDev/ComfyUI-Drama3) — model W4A8, wymagania RAM/VRAM, nowe wagi i `lines_at_once`.
- [ComfyUI Wiki: ComfyUI-Drama3 (14 października 2026)](https://comfyui-wiki.com/en/news/2026-10-14-comfyui-drama3) — wcześniejsze pomiary, cache ekspercki oraz wskazówki dla W4A8.
- [Lokalne ustawienia/runtime W4A8](../app/drama3_w4a8_runtime.py) — rewizje, domyślne zasoby, budowa workflow i parametry generowania.
- [Lokalna dokumentacja W4A8](../docs/drama3-w4a8.md) — model, środowisko, grupowanie, cache i pomiar batcha.
- [Lokalny checkout węzła: dokumentacja referencyjna](../.tools/drama3-pytorch-bench/ComfyUI/custom_nodes/ComfyUI-Drama3/docs/REFERENCE.md) — ustawienia węzłów i pomiary dostępne w przypiętej kopii.

**Ograniczenie:** brak świeżego pomiaru na aktualnym komputerze i brak weryfikacji pochodzenia wag oznaczają, że nie da się jeszcze wskazać jednej przyczyny wolnej syntezy.
