# Ustawienia inferencji VoxCPM dla szybkości i jakości

Sprawdzono 8 grudnia 2026 r. na podstawie aktualnej dokumentacji i repozytorium VoxCPM2 firmy OpenBMB.

## Zalecany punkt wyjścia

Użyj udokumentowanych ustawień VoxCPM2: `cfg_value=2.0`, `inference_timesteps=10` i `retry_badcase=True`. To wartości domyślne API Pythona, użyte także w przykładzie szybkiego startu. OpenBMB określa CFG 2.0 jako zrównoważone, a 10 kroków stosuje w podstawowym przykładzie. To rozsądny punkt wyjścia, którego wyniki zależą od głosu, tekstu i urządzenia. [Szybki start](https://voxcpm.readthedocs.io/en/latest/quickstart.html) · [Przewodnik](https://voxcpm.readthedocs.io/en/latest/usage_guide.html) · [Referencja API](https://voxcpm.readthedocs.io/en/latest/reference/api.html)

## Dobór parametrów

- **`inference_timesteps`**: domyślnie 10, udokumentowany zakres 4–30. Więcej kroków dyfuzji poprawia szczegółowość i naturalność kosztem czasu. Dla szybkości zmniejszaj liczbę kroków w kierunku 4. Gdy ważniejsze są szczegóły, zwiększaj ją w zalecanym zakresie. [Przewodnik](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
- **`cfg_value`**: domyślnie 2.0, typowy zakres 1.0–3.0. OpenBMB opisuje 1–2 jako swobodniejsze i naturalniejsze, z pewnym ryzykiem odejścia od tekstu. Wartość 2 jest zrównoważona, a 2–3 mocniej trzyma się tekstu, zwiększając ryzyko szumu i artefaktów przy trudnym wejściu. Przy brzęczeniu lub szumie w długich wypowiedziach przewodnik zaleca próbę z 1.5–1.6. [Przewodnik](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
- **Ponawianie**: `retry_badcase=True` ponawia wyniki o nienormalnie krótkim lub długim czasie względem tekstu. Domyślne maksimum API to 3 ponowienia, a próg proporcji wynosi 6.0. Mechanizm chroni przed nieprawidłową długością, a jego działanie nie obejmuje ogólnej oceny jakości ani wymowy. Pozostaw go włączonego dla stabilności, chyba że opóźnienie ponowień ma priorytet. [Referencja API](https://voxcpm.readthedocs.io/en/latest/reference/api.html)
- **Długie wypowiedzi**: dziel długi tekst na krótsze segmenty. OpenBMB ostrzega, że długi tekst może powodować niestabilność, przyspieszanie mowy, brzęczenie, zużycie pamięci KV cache lub brak zakończenia generowania. [Przewodnik](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)

## Ładowanie i przyspieszanie

- **`optimize=True`** jest domyślne i włącza `torch.compile`. Dokumentacja API wskazuje, że przyspieszenie jest szczególnie przydatne na CUDA. Ustawienie uruchamia też krótką syntezę rozgrzewającą podczas inicjalizacji. Pozostaw je włączone na obsługiwanych konfiguracjach CUDA. Ustaw `optimize=False` podczas debugowania lub aby uniknąć problemów kompilacji zależnych od platformy. [Referencja API](https://voxcpm.readthedocs.io/en/latest/reference/api.html) · [OpenBMB core.py](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py)
- **`load_denoiser=False`** to ustawienie szybkiego startu OpenBMB, które pomija inicjalizację ZipEnhancer. Wczytaj go, jeśli chcesz odszumić zaszumioną próbkę referencyjną. Odszumianie wpływa na próbkę, a nie wygenerowany wynik. Może nieznacznie zmienić cechy głosu i pogorszyć klonowanie czystej próbki. [Szybki start](https://voxcpm.readthedocs.io/en/latest/quickstart.html) · [Przewodnik](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)

## Strumieniowanie i przetwarzanie wsadowe

API Pythona udostępnia `generate_streaming()` do zwracania fragmentów audio. Do zastosowań interaktywnych OpenBMB zaleca dzielenie napływającego tekstu na zdania i generowanie każdego z osobna. Dwukierunkowe strumieniowanie tekstu i audio token po tokenie nie jest obecnie obsługiwane. [Przewodnik](https://voxcpm.readthedocs.io/en/latest/usage_guide.html) · [OpenBMB core.py](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py)

Do równoległej obsługi żądań dokumentacja VoxCPM wskazuje vLLM-Omni i jego ciągłe przetwarzanie wsadowe. Jest to integracja serwerowa, bez odpowiedniego parametru w standardowym wywołaniu `VoxCPM.generate()`. [Dokumentacja VoxCPM](https://voxcpm.readthedocs.io/en/latest/) · [vLLM-Omni](https://github.com/vllm-project/vllm-omni)

## Źródła

Wykorzystano wyłącznie dokumentację i repozytorium OpenBMB oraz README projektu vLLM-Omni. Zakresy parametrów, kompromisy i zasady ponawiania pochodzą z udokumentowanych zaleceń. Nie przeprowadzono lokalnego testu szybkości ani jakości.
