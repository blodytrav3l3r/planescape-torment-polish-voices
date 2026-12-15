# Głosy i pakowanie audio WeiDU

Sprawdzono 8 grudnia 2026 r. na podstawie lokalnie pobranego moda głosowego PST:EE i WeiDU 250. Dokument opisuje przypisywanie audio w pakiecie źródłowym oraz tworzenie polskiego instalatora przez lokalny builder. Nie instaluje on instalatora w grze.

## Odwołania do audio przez TLK

Przykład D/TRA w podręczniku WeiDU używa `SAY @1` w źródle D i definiuje tłumaczenie jako `@1 = ~Who is it?~ [SARLES02]` w TRA. Wartość w nawiasach kwadratowych to nazwa zasobu dźwiękowego WAV/WAVC (ResRef), do ośmiu znaków, bez rozszerzenia. Gramatyka `TRA` dopuszcza `[WAVEFILE]` po tekście oraz osobne pary tekst/dźwięk dla wariantów męskiego i żeńskiego. Zobacz [WeiDU `3-4, `7.8](https://weidu.org/WeiDU/README-WeiDU.html).

Nazwa zasobu znajduje się we wpisie TLK, a nie w rekordzie odpowiedzi aktora DLG. [Format IESDP TLK v1](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm) określa 8-bajtowy ResRef dźwięku w każdym wpisie, a [format DLG v1](https://argent77.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm) przechowuje StrRef w stanach odpowiedzi aktora. Łańcuch odczytu w grze wygląda więc tak: odpowiedź DLG → StrRef → wpis TLK aktywnego języka → ResRef dźwięku → zasób audio o tej samej nazwie.

Lokalnie zainstalowany TP2 PST AI Voices używa `LOAD_TRA`, a następnie `STRING_SET <StrRef> @<StrRef>` dla istniejących tekstów gry. Wiersze TRA zawierają znaczniki `[RESREF]`. Źródłowe pliki audio mają nazwy z rozszerzeniem `.WAV`, ale zawierają mono Ogg Vorbis 22 050 Hz. Polski builder konwertuje wygenerowane PCM WAV do tego samego formatu za pomocą zależności `soundfile` i `scipy` podczas kompilacji ZIP, a następnie kopiuje zasoby o nazwach `.WAV` do `override`. Podręcznik WeiDU opisuje `STRING_SET` i jego działanie na tekst oraz dźwięk. Przed dystrybucją należy sprawdzić pakiet z dokładną wersją WeiDU. Zobacz sekcje [string identity i STRING_SET](https://weidu.org/WeiDU/README-WeiDU.html).

Lokalny pakiet źródłowy zawiera `setup-PST_AI_Voices.tp2` z czterema wybieralnymi komponentami. W `BEGIN @4` „Other NPC Voices” wszystkie 21 kolizji między ResRefami jest zapisywanych przez wiele instrukcji `STRING_SET`. W TLK pozostaje ostatnie przypisanie w kolejności TP2 po zainstalowaniu komponentu. Generowany polski instalator grupuje głosy w tych samych czterech katalogach audio i wybiera jeden zasób dźwięku dla każdego StrRef.

## Struktura pakietu i budowania

Przy podmianie głosów dla istniejących StrRefów przechowuj lokalne wpisy TRA i zasoby audio razem w katalogu moda. W TP2 zadeklaruj `BACKUP`, `AUTHOR`, język docelowy i jeden lub więcej komponentów `BEGIN`. W każdym komponencie wczytaj TRA, ustaw istniejące StrRefy na wpisy z dźwiękiem i skopiuj pasujące zasoby do `override`. Minimalny przykład TP2:

```weidu
BACKUP ~MyVoiceMod/backup~
AUTHOR ~Mod author contact~

LANGUAGE ~Polski~ ~pl_PL~ ~PST_PL_Voices/tra/pl_PL/setup.tra~

BEGIN ~Companion voices~
  LOAD_TRA ~MyVoiceMod/tra/pl_PL/voices.tra~
  STRING_SET 1855 @1855
  COPY ~MyVoiceMod/audio/companions~ ~override~
```

Polski build zapisuje lokalne pliki TRA w UTF-8 dla Enhanced Edition oraz osobną deklarację języka `pl_PL`. Pakiet produkcyjny powinien używać ResRefów o długości do ośmiu znaków, zawierać każdy wskazany WAV i korzystać z normalnego mechanizmu kopii zapasowych i odinstalowania WeiDU. Builder w aplikacji skraca dłuższe nazwy źródłowe do ośmiu znaków tylko wtedy, gdy nie powoduje to kolizji. Odmawia archiwizacji pakietu, jeśli uwzględnione StrRefy nie mają rzeczywistego polskiego tekstu lub wygenerowanego WAV.

WeiDU przyjmuje WAV/WAVC bezpośrednio w `override`. `HANDLE_AUDIO` służy do wejściowych plików Ogg Vorbis i obsługuje konwersję oraz instalację zależną od platformy. Dla PST:EE, a nie BG:EE, oficjalna dokumentacja pomocnicza WeiDU podaje, że OGG jest rozpakowywany do WAV w `override`. Zobacz [oficjalną dokumentację HANDLE_AUDIO](https://weidu.org/~thebigg/README-WeiDU.html).

Aby uzyskać powtarzalny pakiet instalacyjny, stosuj sekcje WeiDU dotyczące [TP2 i dystrybucji modułów](https://weidu.org/WeiDU/README-WeiDU.html). Dołącz katalog moda z TP2 i zasobami źródłowymi oraz przemianowany plik wykonywalny WeiDU, np. `setup-MyVoiceMod.exe`. Użytkownik uruchamia go w katalogu gry, aby zainstalować lub usunąć wybrane komponenty. Nie każ builderowi przepisywać `CHITIN.KEY` gry. Pakiet głosowy może korzystać ze zwykłego mechanizmu `override`.

## Lokalny audyt mapowania

Lokalny build czyta zainstalowaną polską tabelę dialogów, pliki TRA/TP2 moda źródłowego oraz StrRefy odpowiedzi aktora z zasobów KEY/BIFF/DLG gry. Obecny audyt obejmuje 14 404 kwestie moda, 480 mówców, 14 303 unikalne StrRefy, wszystkie 14 404 oryginalne pliki audio i 15 582 różne StrRefy zindeksowane w zasobach dialogowych gry. 101 powtórzonych wierszy wskazuje istniejące StrRefy. Pakiet emituje jeden kanoniczny wpis na StrRef.

Wszystkie 21 przypisań z różnymi ResRefami znajduje się w źródłowym komponencie `BEGIN @4`, więc ostatni zapis rozstrzyga wybór deterministycznie.

| StrRefy | Mówca w źródłowym TP2 / prefiks ResRef | Zasoby DLG gry |
| --- | --- | --- |
| 7288, 7291, 7294, 7296, 7305, 7309, 7350, 7352, 7356, 7359, 7369, 7374, 7378, 7384, 7391, 7404, 7406 | `names` / `NA` | `DDEATHON`, `DNAMES` |
| 55077 | `supwep` / `SU` | `DEBLADE`, `DSUPWEP`, `EAXE`, `EDAG`, `EFIST`, `EHAM`, `EMACE` |
| 9338, 9340 | `stench` / `ST` | `DREEK`, `DSTENCH` |
| 3022 | `useme` / `US` | `DTIPSY`, `DUSEME` |

To nie są już 21 nieznane wybory. Dostarczony TP2 rozstrzyga każdy z nich ostatnim zapisem. StrRef współdzielony przez kilka zasobów DLG nadal ma jeden ResRef audio w TLK, a zatem jeden wybór dźwięku we wszystkich tych kontekstach. Raport manifestu zapisuje każdy źródłowy ResRef, kandydatów na mówców, wybranego mówcę i ResRef oraz listę zasobów DLG.

78 wartości polskiego TLK to symbole zastępcze zamiast użytecznego dialogu. 69 to `.`, siedem to `[no text]`, jeden to `NULL NODE` i jeden to `(.)`. Wszystkie 78 występują w zasobach DLG odpowiedzi aktora i mają wiersze/audio angielskiego moda. Projekt zachowuje kropkę w zlokalizowanym TRA dla 43 angielskich węzłów Null/Empty/Blank, znaczników NULL i wierszy bez tekstu. Polski pakiet otrzymuje prawidłowy, cichy zasób Ogg Vorbis. Interfejs oznacza je jako ciszę i nigdy nie wysyła do TTS. Pozostałe wpisy zastępcze trzeba przetłumaczyć lub jawnie wykluczyć przed kompilacją. StrRef 2844 z ekranu jest rzeczywistym stanem DLG Dakkona (`DDAKKON`), ale angielski tekst źródłowy to wyraźnie komentarz deweloperski/testowy. Kropka TLK nie wynika z braku powiązania interfejsu. UI pokazuje znacznik źródłowy i edytowalną polską poprawkę.

## Wnioski praktyczne

- Instalator podmienia istniejące lokalne wpisy TLK tą samą metodą `STRING_SET` oraz `[RESREF]` co mod źródłowy. Samo kopiowanie WAV nie wystarczy.
- Kompiluj względem aktualnych plików gry podczas instalacji, aby widzieć wcześniejsze modyfikacje dialogów i zachować kopie zapasowe oraz zgodność kolejności ładowania WeiDU.
- Utrzymuj każde lokalne TRA zgodne z odpowiednimi tekstami gry. Nazwa zasobu audio jest niezależna od języka tekstu. Aktywny TLK dostarcza ResRef dźwięku do odczytu.
- Po instalacji przetestuj rzeczywistą kwestię, a potem odinstaluj mod. Sprawdź poprawny tekst, odtwarzanie właściwego WAV o tej samej nazwie, brak brakujących zasobów oraz przywrócenie plików sprzed instalacji.

## Źródła

- [WeiDU README: składnia D/DLG, TRA, kompilacja TP2 i dystrybucja](https://weidu.org/WeiDU/README-WeiDU.html)
- [WeiDU README: HANDLE_AUDIO](https://weidu.org/~thebigg/README-WeiDU.html)
- [Format IESDP TLK v1](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm)
- [Format IESDP DLG v1](https://argent77.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm)
- [Repozytorium autora PST AI Voices](https://github.com/Drakonian/planescape-torment-ai-voices)
