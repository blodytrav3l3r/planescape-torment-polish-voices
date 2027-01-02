# Audyt źródeł modów i integracji

Stan sprawdzenia: 27 grudnia 2026. Audyt obejmuje publiczne opisy i dokumentację wskazanych modów oraz lokalne pliki źródłowe i kod budowania paczki. Nie pobierano archiwów ani audio z serwisów zewnętrznych. Bez uruchomienia gry z finalną paczką nie da się potwierdzić zachowania w runtime.

## Wnioski

Projekt ma rozdzielone trzy role: `EN` to źródło dialogów PST AI Voices, `EN2` to PST Revoiced EE, a `Inne mody/Planescape Torment EE Forever Overhaul (Windows)` zawiera runtime Forever. Własny builder nie kopiuje tych trzech folderów wprost do wydania. Dialogi postaci składa z wybranych nagrań projektu, zatwierdzone dialogi EN2 dostaje jako osobny komponent WeiDU, a zaakceptowany odczyt tekstów Sigil V2 dostaje jako oddzielny komponent z runtime PST:EE Forever.

Architektura odpowiada funkcjom opisanym przez autorów źródeł: PST AI Voices i PST Revoiced EE dostarczają dźwięk dialogów, zaś Forever dodaje odczyt tekstów interfejsu i świata. Z kodu wynika, że komponenty EN2 i Sigil mają oddzielne wpisy w TP2, a Sigil zapisuje pliki `VT<STRREF>.WAV`. To jest prawidłowe mapowanie dla lokalnego runtime Forever. Nie potwierdza to jeszcze, że build rzeczywiście uruchamia się i odczytuje każdy ekran w grze.

Najważniejsza różnica w stosunku do archiwów źródłowych: builder eksportuje zaakceptowane nagrania z własnego stanu projektu, a nie wszystkie pliki z `EN` lub `EN2`. Dlatego liczba dźwięków paczki zależy od aktywnych i zaakceptowanych pozycji oraz od wybranych sekcji. To jest celowa selekcja, ale raport gotowości musi jawnie pokazywać liczbę kandydatów, zaakceptowanych plików oraz pominięte STRREF-y.

## Źródła zewnętrzne

| Źródło | Rola według źródła | Istotne wymagania / uwagi |
| --- | --- | --- |
| [Nexus #16: Planescape Torment AI voices](https://www.nexusmods.com/planescapetormentenhancededition/mods/16) | Głosy dialogów i narracji, rozdzielone na wybieralne grupy postaci; instalacja WeiDU. Opis podaje 14 404 linii głosowych. | Opis mówi o AI TTS, a nie klonowaniu występów aktorów. Zgodność modułowa nie oznacza, że można bezwarunkowo instalować obok drugiego moda nadpisującego te same STRREF-y/audio. |
| [Nexus #27: PST:EE Forever](https://www.nexusmods.com/planescapetormentenhancededition/mods/27) i [repozytorium PST:EE Forever](https://github.com/b5635/pst-ee-forever) | Natywny plugin Windows, który dodaje zachowania gry, w tym odczyt tekstów: oględzin, dziennika, zadań, biografii, bestiariusza, opisów przedmiotów i zaklęć. | Repo opisuje `version.dll` proxy i `pst_forever.dll`, PST:EE 3.2.2.0 x64 oraz instalację obok `Torment.exe`. Działa z WeiDU, ale inne proxy `version.dll` mogą kolidować. Dla read-aloud oczekuje nagrań `VT<STRREF>.WAV` w `override`. |
| [ModDB: Planescape Torment EE AI Voiceovers](https://www.moddb.com/mods/planescape-torment-ee-ai-voiceovers) / [PST Revoiced EE](https://www.moddb.com/mods/planescape-torment-ee-ai-voiceovers/downloads/pst-revoiced-ee) | Lokalny `EN2/PST_Revoiced-README.txt` opisuje PST Revoiced EE jako głosy dialogów, także dla treści przywróconych. | Lokalny README wymaga PST-UB-Reloaded przed instalacją oraz angielskiej wersji gry; Revoiced ma być ostatnim modem WeiDU. Forever nie jest wymagany do standardowego odtwarzania dialogów, ale dodaje obsługę tekstów opisanych w tabeli. Nie użyto archiwum ModDB do tego audytu. |

Bezpośrednie strony Nexus i ModDB nie udostępniły w tym sprawdzeniu kompletnej treści technicznej, więc ich opis opiera się na widocznych publicznych listingach i lokalnych README/TP2. Repozytorium PST:EE Forever oraz pliki lokalne dają mocniejszy materiał do oceny implementacji.

## Co zawierają lokalne foldery

- `EN/README.txt` deklaruje 480 postaci, 14 404 linie dialogowe i cztery komponenty: towarzysze, ważni NPC, poboczni NPC i pomniejsi NPC. Lokalny katalog ma 14 324 pliki WAV oraz 481 plików TRA. `EN/setup-PST_AI_Voices.tp2` kopiuje audio do `override` i ustawia STRREF-y przez `STRING_SET`.
- `EN2/PST_Revoiced-README.txt` opisuje około 18 tys. linii, zależność od PST-UB-Reloaded i kolejność instalacji. Katalog ma 18 095 WAV, jeden TRA i jeden TP2. Lokalny TP2 kopiuje audio do `override`, ładuje `voices.tra` i mapuje tekst/audio przez `STRING_SET`.
- `Inne mody/Planescape Torment EE Forever Overhaul (Windows)` zawiera `version.dll`, `pst_forever.dll`, `pst_forever_config.exe`, `pst_forever/` i zasoby `override`; nie jest źródłem dialogowych WAV-ów do bezpośredniego eksportu.
- Repozytorium upstream jest podpięte w `.gitmodules` jako `vendor/pst-ee-forever`.

Liczby plików WAV obejmują zasoby fizyczne, nie liczbę unikalnych kwestii ani gwarantowaną liczbę plików w wydaniu. Duplikaty, zapasowe warianty i audio nieaktywne nie są tu interpretowane jako kwestie do moda.

## Ocena lokalnej integracji

1. **Dialogi postaci:** `app/server.py::write_package_sources` generuje wybrane komponenty postaci i Bezimiennego. Dla głosów projektu eksportuje bieżące źródło audio do `override` i tworzy mapowania WeiDU. Nie instaluje w całości `EN/setup-PST_AI_Voices.tp2`; to pozwala uwzględnić polskie teksty i głosy wybrane w tym projekcie, ale oznacza, że kompletność zależy od selekcji i gotowości.
2. **EN2:** `write_revoiced_package_component` wydziela kategorie dialogowe do komponentu `Dialogi NPC · EN2`. `write_revoiced_component_group` kopiuje wybrane pliki i tworzy `STRING_SET` dla tych kwestii. To jest oddzielne od `EN` i poprawnie zachowuje EN2 jako dodatkowe źródło, zamiast mieszać mapy dialogowe bezwarunkowo.
3. **Odczyt tekstów Sigil:** osobna grupa `Odczyt tekstów w grze · Katalog Sigil V2` eksportuje zaakceptowane kategorie read-aloud jako `VT<STRREF>.WAV`. Dziennik, zadania, biografie, bestiariusz, pomoc postaci, przedmioty i zaklęcia są odtwarzane bezpośrednio przez UI.MENU Lua. Oględziny są szczególne: natywny hook Forever odtwarza dźwięk przypisany we wpisie TLK, więc generator dodaje `STRING_SET` dla kategorii `examine`, zachowując tekst PL i wskazując `[VT<STRREF>]`. Przy wyborze takich nagrań builder dołącza runtime Forever. Readiness sprawdza jego dostępność, liczbę brakujących kandydatów i zwraca ich STRREF-y. Dla ograniczonego wydania runtime jest dołączany tylko wtedy, gdy komponent read-aloud ma wybrane pliki.
4. **Bezpieczeństwo instalacji runtime:** README paczki informuje o backupie istniejącego loadera/ustawień i konflikcie z innym `version.dll` proxy. Z dokumentacji upstream wynika, że runtime jest specyficzny dla Windows/PST:EE 3.2.2.0 x64; należy traktować to jako wymaganie zgodności, nie ogólną gwarancję dla każdej wersji gry.

### Wykryta niezgodność przypięcia źródła Forever

Lokalny submoduł `vendor/pst-ee-forever` oraz wpis drzewa Git projektu wskazują commit `e540cfc54b4a62ce65e7140ebf430500e7c4a8a8` (`feat: add in-game Sigil text voice controls`). Skrypty `scripts/prepare_pst_forever_source.ps1` i `scripts/build_pst_forever_runtime.ps1` zostały ujednolicone do tego commita, a następnie runtime i dołączone źródła zbudowano ponownie z tego przypięcia.

Weryfikacja statyczna lokalnych archiwów: EN zawiera 14 324 unikalne nazwy WAV; jego TRA ma 14 404 wpisy audio, wszystkie wskazujące istniejące WAV-y. TP2 ma 14 404 instrukcje `STRING_SET`, ale 14 303 unikalne STRREF-y, więc liczba instrukcji nie jest liczbą unikalnych kwestii. EN2 ma 18 095 WAV, 15 971 unikalnych wpisów audio w TRA i 15 872 unikalne `STRING_SET`; nie należy traktować liczby plików w folderze jako liczby kwestii, które powinny wejść do paczki.

Naprawy po audycie: spójne przypięcie i staging Forever są budowane z commita `e540cfc54b4a62ce65e7140ebf430500e7c4a8a8`; launcher wyznacza katalog runtime’u z `native_runtime.source_dir` manifestu; komponent `examine` ustawia dźwięk w TLK; błędy kopiowania podają ścieżkę źródła i celu. Rozmiar, przesuwanie, minimalizowanie i maksymalizowanie frameless launchera korzystają z jawnych uprawnień Tauri i uchwytów resize.

### Rzeczy do weryfikacji przed uznaniem całości za potwierdzoną

- Zbudować paczkę z co najmniej jednym przykładem z każdej wybranej sekcji i sprawdzić w archiwum: obecność właściwego TP2/TRA/audio oraz zgodność liczników manifestu z liczbą WAV.
- Na czystej kopii PST:EE 3.2.2.0 x64 zainstalować paczkę, następnie w grze sprawdzić dialog postaci, odpowiedź Bezimiennego, EN2 oraz teksty dziennika/zadań/opisu. Sprawdzić również reinstalację i przywrócenie istniejącego Forever/loadera.
- W przypadku `EN2` ustalić, czy wymagane przywrócone STRREF-y PST-UB-Reloaded są obecne w danych docelowej gry i w selekcji. Samo posiadanie plików z EN2 nie dowodzi, że wszystkie ich kwestie powinny trafić do polskiej paczki.
- Potwierdzić obsługę instalacji nieangielskiej osobno: README PST Revoiced ostrzega, że jego standardowy pakiet podmienia tekst na angielski. Nasza polska ścieżka używa własnych mapowań, ale nie może dziedziczyć surowego EN2 `STRING_SET` bez polskiego tekstu.

## Lokalny kod źródłowy sprawdzony

- `EN/README.txt`, `EN/setup-PST_AI_Voices.tp2`
- `EN2/PST_Revoiced-README.txt`, `EN2/setup-PST_Revoiced.tp2`
- `app/server.py`: `write_package_sources`, `write_revoiced_package_component`, `write_revoiced_component_group`, `sigil_package_readiness`, `append_read_aloud_readme`
- `.gitmodules`, `vendor/pst-ee-forever`, `docs/research/pst-ee-forever-audio.md`
- `scripts/prepare_pst_forever_source.ps1`, `scripts/build_pst_forever_runtime.ps1`, `.tools/pst-ee-forever/sigil-voice-runtime/THIRD_PARTY_LICENSES/PST-EE-Forever-SOURCE.txt`
