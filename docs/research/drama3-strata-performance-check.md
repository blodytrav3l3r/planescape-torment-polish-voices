# Drama 3 i pomysł Strata: pomiary na tym komputerze

**Data pomiaru:** 17 grudnia 2026 r.  
**Cel:** sprawdzić, czy pomysł Strata może przyspieszyć generowanie Drama 3 na tym komputerze bez pogorszenia jakości.

## Wniosek

Strata nie jest silnikiem, który można podłączyć do generowania mowy Drama 3. To osobny silnik dla tekstowych modeli MoE. Jego równoległe liczenie zimnych ekspertów na CPU i ciepłych na GPU oraz spekulacyjne przewidywanie tokenów są związane z architekturą obsługiwanych modeli tekstowych. MTP nie przenosi się na dekoder audio Drama 3. [Opis działania Strata](https://github.com/Niko1221/Strata/blob/main/docs/HOW_IT_WORKS.md) i [lista obsługiwanych modeli](https://github.com/Niko1221/Strata).

Można natomiast sprawdzić podobny pomysł przenoszenia wag ekspertów przez RAM. Zawiera go używana przez aplikację wersja `audio.cpp`, ale w trybach `disk_experts` / `pin_experts`. To inny mechanizm niż Strata: eksperci są pobierani z magazynu i przesyłani do GPU, a nie obliczani przez CPU równolegle z GPU. Dokumentacja wskazuje, że przypięcie ekspertów w RAM może zmniejszyć koszt przesyłania, kosztem dużego zapotrzebowania na pamięć gospodarza. [Dokumentacja Drama 3 dla używanej rewizji audio.cpp](https://github.com/0xShug0/audio.cpp/blob/4faef969850e2dd485e717fe2159875b91cfa3dc/docs/models/fish_drama3.md).

Na badanej próbce `pin_experts` był tylko nieznacznie szybszy podczas samego generowania, a wolniejszy po uwzględnieniu zimnego startu. Nie ma podstaw, by włączać go jako domyślną optymalizację. Tryb z ekspertami stronicowanymi, ale nieprzypiętymi, był wyraźnie wolniejszy. Wyniki nie potwierdzają identycznej jakości audio.

## Konfiguracja i metoda

- Komputer: NVIDIA RTX 4090, 24 564 MiB VRAM; 63,9 GiB RAM. Dostępne RAM przed testem: około 44,2 GiB.
- Wersja runtime: `audio.cpp` `4faef969850e2dd485e717fe2159875b91cfa3dc`.
- Model: Drama 3 Q4_K_S, próbki rzeczywistych kwestii mówionych Dakkona, profil głosu Dakkona z polskim nagraniem referencyjnym.
- Ustawienia generowania: 4 warstwy ekspertów CPU w trybie standardowym, kontekst 2048, `max_tokens=1024`, temperatura 1,0, `top_p=0.9`, `top_k=4097`, chunk 128, seed 1234.
- Porównano 10 kwestii, po jednym przebiegu na wariant. Ten sam seed i tekst nie gwarantowały identycznego kształtu audio.
- Warianty eksperckie korzystały z `disk_experts=true`, cache 32; tryb przypięty: `pin_experts=true`, 0 warstw CPU. Tryb nieprzypięty: `pin_experts=false`, 0 warstw CPU.
- To mały, nieprzeplatany benchmark aplikacyjny. Nie przeprowadzono ślepego odsłuchu; Whisper służył wyłącznie do porównania rozpoznanych słów.

## Wyniki

| Wariant | Czas ładowania | Generowanie 10 kwestii | Długość wyjściowego audio | Ocena |
| --- | ---: | ---: | ---: | --- |
| Standard: eksperci rezydentni, 4 warstwy CPU | 17,65 s | 88,13 s | 99,11 s | Punkt odniesienia |
| Eksperci stronicowani i przypięci w RAM | 25,12 s | 85,01 s | 102,23 s | Generowanie szybsze o ok. 3,5%; po doliczeniu startu wolniej |
| Eksperci stronicowani, nieprzypięci | 12,55 s | 93,62 s dla 7 kwestii | — | O ok. 29% wolniej niż standard dla tych samych 7 kwestii |

Dla bezpośrednio porównywalnych siedmiu kwestii: standard wygenerował je w 72,55 s, a przypięty tryb w 70,53 s. Zimny przebieg z ładowaniem trwał odpowiednio 90,20 s i 95,65 s. Wariant nieprzypięty zajął 93,62 s wobec 72,55 s standardu.

Whisper rozpoznał ten sam tekst (bez rozróżniania wielkości liter) w 7 z 10 par. Rozbieżności dotyczyły nazw własnych i wariantu zapisu; sam wynik ASR nie dowodzi różnicy jakości ani jej braku. Długość wygenerowanego audio różniła się między przebiegami, mimo tego samego seeda. Potrzebny byłby odsłuch w ciemno z oceną wymowy, barwy, emocji i artefaktów.

## Co oznacza to dla aplikacji

1. Zostawić standardowy, rezydentny tryb ekspertów jako domyślny.
2. Nie integrować Strata z torem TTS i nie stosować MTP do Drama 3.
3. Nie włączać automatycznie nieprzypiętego `disk_experts`: w tym pomiarze spowalniał generowanie.
4. `pin_experts` można rozważyć jako opcjonalny eksperymentalny tryb dopiero po serii powtórzeń i ślepym odsłuchu. Wymaga kontroli dostępnej RAM, bo przypięty bufor może być duży, a nieudana alokacja może zakończyć sesję.
5. Jeśli dalsze testy potwierdzą korzyść, pokazywać osobno czas ładowania i czas generowania, a także zużycie przypiętej RAM. Na tej próbce przewaga samego generowania była mała i nie rekompensowała dłuższego startu.

## Pliki QA

To niezatwierdzone nagrania kontrolne. Nie zastępują zaakceptowanych plików projektu:

- Q4 standard: [STRREF 6473](../../generated/drama3-qa/dakkon-2026-12-17-ab/baseline/STRREF-6473-Q4.wav), [STRREF 15023](../../generated/drama3-qa/dakkon-2026-12-17-ab/baseline/STRREF-15023-Q4.wav)
- Q4 przypięty: [STRREF 6473](../../generated/drama3-qa/dakkon-2026-12-17-ab/staged/STRREF-6473-Q4-staged.wav), [STRREF 15023](../../generated/drama3-qa/dakkon-2026-12-17-ab/staged/STRREF-15023-Q4-staged.wav)
- Q4 nieprzypięty: [STRREF 6473](../../generated/drama3-qa/dakkon-2026-12-17-ab/disk-unpinned/STRREF-6473-Q4-disk-unpinned.wav), [STRREF 15023](../../generated/drama3-qa/dakkon-2026-12-17-ab/disk-unpinned/STRREF-15023-Q4-disk-unpinned.wav)

## Granice wniosku

Wyniki dotyczą wyłącznie tej konfiguracji, rewizji runtime, wariantu Q4_K_S i 10 kwestii Dakkona. Nie przewidują wyników Q3, innych postaci, długości ani wszystkich 266 zaznaczonych kwestii. To też nie jest test jakości percepcyjnej. Strata może inspirować ogólną ideą zarządzania pamięcią, lecz wykazane rozwiązania nie są bezpośrednio przenośne do Drama 3.
