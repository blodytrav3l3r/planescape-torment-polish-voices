# Przypisywanie mówców do polskich dialogów PST

Sprawdzono 10 grudnia 2026 r. na podstawie dokumentacji formatów IESDP oraz lokalnego manifestu i audytu repozytorium. Analiza odpowiada na pytanie, czy sam `pl_PL/dialog.tlk` identyfikuje mówców i jakie informacje dodają zasoby gry.

## Ustalenia

Sam `dialog.tlk` nie identyfikuje postaci ani nie gwarantuje, że tekst wypowiada aktor. Wpis TLK jest indeksowany liczbowym StrRef i zawiera tekst, flagi oraz opcjonalny ResRef dźwięku. Format TLK nie ma pola mówcy. Polskie i angielskie TLK można więc połączyć po StrRef, jeśli wydania zachowują zgodne indeksy. Takie połączenie identyfikuje tekst, a nie postać. [IESDP TLK v1](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm)

Zasoby DLG gry dodają kontekst roli. DLG jest maszyną stanów rozmowy. Stan odpowiedzi aktora przechowuje StrRef tekstu, a przejście odpowiedzi gracza osobny StrRef wyboru. Indeksowanie wyłącznie StrRefów stanów pozwala znaleźć teksty użyte jako odpowiedzi aktora w co najmniej jednym DLG. Pominięcie tekstów przejść chroni przed uznaniem wyborów gracza za wypowiedzi aktora. Stan DLG nadal nie zawiera nazwy aktora ani ResRef CRE. Dostarcza StrRef i graf rozmowy. [IESDP DLG v1](https://burner1024.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm)

Przypisanie postaci wynika z otaczających zasobów. PST CRE v1.2 ma pole `Dialog file` z ResRef. Aktorzy PST ARE mają również pola `Dialog` i `CRE file` z ResRef, a drzwi PST ARE mogą zawierać StrRef nazwy mówcy i ResRef dialogu. `pdialog.2da` w PST:EE mapuje zmienne śmierci nazwanych towarzyszy na zasoby DLG po dołączeniu i poza drużyną, np. `DAKKON` → `DDAKKON`. Pozwala to powiązać DLG z jednym lub kilkoma aktorami, a stany odpowiedzi aktora z powrotem ze StrRefami. [IESDP PST CRE v1.2](https://argent77.github.io/iesdp/file_formats/ie_formats/cre_v1.2.htm), [IESDP PST ARE v1](https://argent77.github.io/iesdp/file_formats/ie_formats/are_v1.htm), [IESDP PST:EE `pdialog.2da`](https://iesdp.bgforge.net/files/2da/2da_pstee/pdialog)

## Możliwości i ograniczenia

Dla zwykłych dialogów postaci jest to praktycznie wykonalne bez angielskiego moda PST_AI_Voices, jeśli dostępne są zasoby KEY/BIFF, pliki CRE/ARE i odpowiednie 2DA. Należy zebrać StrRefy stanów DLG, powiązać DLG z aktorami przez pola dialogu CRE, powiązania dialog/CRE w ARE i mapowania drużyny, takie jak `pdialog.2da`, a następnie odczytać StrRefy z polskiego TLK. Nazwy aktorów można odczytać ze StrRefów nazw CRE lub ustalić według konwencji gry. Wynik powinien zachować zbiór kandydatów i pochodzenie dowodów, zamiast wymuszać jedną nazwę dla każdego StrRef.

Nie ma gwarancji relacji jeden do jednego. Jeden DLG może należeć do kilku aktorów, dialog aktora może odsyłać do innego DLG, a StrRef może występować w wielu DLG. Lokalny audyt repozytorium pokazuje takie przypadki. Zindeksowano 15 582 różne StrRefy odpowiedzi aktora. Raport konfliktów moda wymienia współdzielone teksty w wielu DLG. StrRef 55 077 występuje w `DEBLADE`, `DSUPWEP`, `EAXE`, `EDAG`, `EFIST`, `EHAM` i `EMACE`. Same nazwy zasobów wskazują współwystępowanie, lecz nie rozstrzygają, kto mówił w każdym kontekście. [Lokalny audyt](research-weidu-audio-packaging.md)

Część wpisów TLK w ogóle nie jest wypowiedziami aktorów, np. teksty menu, przedmiotów i dziennika oraz inne teksty interfejsu. Dialogi mogą też pochodzić ze skryptów, dynamicznie tworzonych postaci, nadpisań lub modów, których prosty statyczny odczyt CRE–DLG nie obejmuje. Z kolei stan odpowiedzi aktora może wskazywać poprawny StrRef pusty lub tymczasowy w polskim TLK. Lokalny audyt znalazł 78 takich wpisów wśród tekstów moda głosowego. Wynik to mocne przypisanie wielu statycznych odpowiedzi NPC, z jawnym wskazaniem niejednoznacznych i nierozpoznanych przypadków.

## Obecne działanie repozytorium

`scripts/build_dialogue_manifest.py` czyta polski TLK i skanuje zasoby DLG wymienione w `chitin.key`, zbierając StrRefy stanów odpowiedzi aktora. Pole `game_dialog_resources` zapisuje ResRefy DLG używające danego StrRef. Skrypt nie analizuje właścicieli CRE/ARE w celu ustalenia mówcy. Wartości `speaker_id` pochodzą z nazw plików TRA angielskiego moda przypisanych postaciom. Kolizje między postaciami rozstrzyga kolejność `STRING_SET` w TP2 moda. [Builder manifestu](../scripts/build_dialogue_manifest.py), [lokalny audyt](research-weidu-audio-packaging.md)

Angielski mod głosowy nie jest więc konieczny do wstępnego ustalenia listy postaci i kandydatów na mówców z zasobów gry. Obecny projekt korzysta z niego jako źródła 480 tożsamości głosowych, angielskiego tekstu i audio każdej kwestii oraz jednoznacznego rozstrzygnięcia niektórych konfliktów dźwięku dla współdzielonych StrRefów. Zastąpienie go analizą samej gry wymagałoby implementacji i audytu powiązań CRE/ARE/2DA, modelu niejednoznaczności, a nadal nie odzyskałoby próbek głosów moda ani jego kanonicznych wyborów dla konfliktów współdzielonych tekstów.

## Źródła pierwotne

- [Format IESDP TLK v1](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm)
- [Format IESDP DLG v1](https://burner1024.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm)
- [Format IESDP PST CRE v1.2](https://argent77.github.io/iesdp/file_formats/ie_formats/cre_v1.2.htm)
- [Format IESDP PST ARE v1](https://argent77.github.io/iesdp/file_formats/ie_formats/are_v1.htm)
- [IESDP PST:EE `pdialog.2da`](https://iesdp.bgforge.net/files/2da/2da_pstee/pdialog)
