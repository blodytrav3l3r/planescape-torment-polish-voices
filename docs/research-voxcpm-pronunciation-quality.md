# VoxCPM2: udokumentowane sposoby poprawy czytelności

Sprawdzone 9 grudnia 2026 r. na oficjalnym repozytorium i dokumentacji OpenBMB. Raport obejmuje VoxCPM2 i jego użycie do polskich dialogów.

## Co potwierdzają źródła OpenBMB

- **Polski jest obsługiwany.** Cookbook wymienia go wśród 30 języków. Zaleca zacząć od czystego tekstu docelowego, bez dodatkowego tagu języka. [Cookbook: language support and clean target text](https://voxcpm.readthedocs.io/en/latest/cookbook.html#1-global-ingredients-multilingual-support)
- **Zwykły tekst jest właściwym trybem dla większości wypowiedzi.** Wejście fonemiczne jest udokumentowane tylko przykładami pinyin dla chińskiego oraz CMUDict-style dla angielskiego. Dokumentacja nie określa polskiego alfabetu fonemicznego ani reguł zamiany polskich głosek na symbole. Nie należy więc automatycznie przepisywać polskich słów do zgadywanego zapisu fonetycznego. [Usage Guide: regular text vs. phoneme input](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#regular-text-vs-phoneme-input)
- **Długie wejście może powodować przyspieszanie, brzęczenie i niestabilność.** OpenBMB zaleca dzielenie go na krótsze części i łączenie powstałych przebiegów audio. Przykład dokumentacji generuje kolejne fragmenty osobno. [Usage Guide: long text](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#long-text)
- **Bardzo krótkie wejścia mogą brzmieć słabo.** Dokumentacja wskazuje, że modele trenowano z minimalną długością audio około jednej sekundy, a mowa trwająca kilka sekund jest stabilniejsza. Nie podano jednak algorytmu, który bezpiecznie dopisywałby kontekst do krótkich kwestii gry. [Usage Guide: short text](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#short-text)
- **CFG ma kompromis między swobodą a wiernością tekstowi.** 2.0 jest wartością zrównoważoną; 2.0–3.0 silniej trzyma tekst, ale przy trudnym wejściu zwiększa ryzyko szumu i artefaktów. Dla długiego szumu/brzęczenia dokumentacja zaleca próbę 1.5–1.6. To nie jest udokumentowana korekta polskiej wymowy. [Usage Guide: CFG value](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#cfg-value)
- **Więcej kroków może poprawić detal i naturalność kosztem czasu.** Wartość domyślna to 10, zalecany zakres 4–30. Wyższe kroki nie są gwarancją poprawnej wymowy ani braku zlepków. [Usage Guide: generation parameters](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#generation-parameters)
- **Normalizacja tekstu pomaga przy liczbach i datach, ale ma wyjątki.** Model może wymagać ręcznego przygotowania nazw modeli lub nazw własnych; automatyczna normalizacja nie zawsze rozwiązuje je poprawnie. [Usage Guide: text normalization](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#text-normalization)
- **Referencja wpływa na klonowanie barwy.** OpenBMB zaleca czysty klip referencyjny, praktycznie 5–30 sekund; czystsze audio lepiej zachowuje barwę. Dla polskich kwestii z referencją angielską dokumentacja nie obiecuje usunięcia akcentu. [Usage Guide: reference audio quality](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#audio-quality)
- **Instrukcje sterujące należy ograniczać.** Cookbook zaleca czysty tekst i dodawanie kontroli dopiero, gdy jest potrzebna; wskazuje też, że złożone instrukcje mogą pogarszać efekt. Instrukcje w przykładach są po angielsku lub chińsku, nie po polsku. [Cookbook: clean target text](https://voxcpm.readthedocs.io/en/latest/cookbook.html#1-global-ingredients-multilingual-support) · [Usage Guide: controllable voice cloning](https://voxcpm.readthedocs.io/en/latest/usage_guide.html#controllable-voice-cloning)
- **`retry_badcase` nie jest kontrolą wymowy.** API ponawia wynik, gdy jego długość jest nietypowo krótka lub długa względem wejścia. Nie deklaruje ASR ani oceny poprawności słów. [API Reference: `VoxCPM.generate`](https://voxcpm.readthedocs.io/en/latest/reference/api.html#voxcpm.VoxCPM.generate)

## Wnioski dla tej aplikacji

1. Dla polskiego pozostawić zwykły tekst oraz `normalize=False` domyślnie. Normalizację włączać tylko przy kwestiach z liczbami/datami, a nazwy własne sprawdzać ręcznie.
2. Dzielić długie segmenty narratora lub postaci na zdania, zachowując znaki kończące zdania, a potem składać audio w oryginalnej kolejności. Krótkich kwestii nie dzielić dalej.
3. Skrócić domyślną instrukcję sterującą. Instrukcje barwy/stylu dodawać wyłącznie, gdy użytkownik je ustawił. Próbkę referencyjną pozostawić źródłem barwy.
4. Pozostawić CFG 2.0 jako bazę. CFG 1.5–1.6 testować jedynie dla długich, brzęczących wyników; nie ustawiać go globalnie bez odsłuchu porównawczego.
5. Użyć 30 kroków jako ustawienia jakości dla pełnej syntezy, jeśli priorytetem jest detal i czas nie jest ograniczeniem. To górny koniec zalecanego przedziału, nie naprawa wymowy.
6. Zachować automatyczne ponowienie długościowych anomalii, ale nie przedstawiać go jako sprawdzania transkrypcji. Dla błędnych słów potrzebny jest odsłuch lub osobny lokalny ASR; dokumentacja API nie oferuje automatycznej weryfikacji tekstu wygenerowanej polskiej mowy.

## Granice tego, co wiemy

Dokumentacja potwierdza obsługę języka polskiego, ale nie publikuje polskich reguł fonemicznych, procedury naprawiania zlepków liter ani gwarancji akcentu. Nie należy automatycznie zamieniać tekstu na polskie IPA, wstawiać powtórzonych liter ani ufać długości audio jako ocenie poprawności. Wymowę konkretnych polskich imion i trudnych zdań trzeba oceniać odsłuchem.
