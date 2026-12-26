# Globalny skrót do STRREF-ów w PST:EE

## Wniosek

**Skrót działający w każdym ekranie PST:EE nie jest potwierdzony jako coś, co można zrobić samym `UI.MENU`.** `UI.MENU` obsługuje skróty przypisane do elementów interfejsu. To nie jest udokumentowany globalny nasłuch klawiatury silnika; element musi należeć do aktywnego interfejsu. Przykłady modderów przypisują `on 'x'` do konkretnego przycisku/elementu, również tylko w obrębie jego menu.

EEex ma udokumentowaną funkcję nasłuchującą wciśnięcie klawisza, która byłaby właściwym rodzajem haka do globalnego skrótu. **Oficjalna tabela zgodności EEex nie obejmuje PST:EE**, a starszy loader wprost mówi o niezaimplementowanych różnicach PST:EE. Nie należy więc instalować EEex do PST:EE ani obiecywać, że jego listener zadziała. Dałoby się badać osobny port loadera do konkretnej wersji PST:EE, ale to byłby projekt zależny od wersji gry i potencjalnie niestabilny.

W praktyce:

- **Bez dodatkowego programu:** można włączyć wyświetlanie STRREF na stałe przez opcję `Program Options / Strref On` w pliku ustawień gry. Developer Beamdog potwierdził wpis `SetPrivateProfileString('Program Options', 'Strref On', 1)`. To nie daje skrótu do przełączania w czasie gry.
- **Skrót ograniczony do części UI:** można dodać `on 'klawisz'` do odpowiedniego elementu `UI.MENU`, ale musi on istnieć i odbierać klawisze w danym ekranie. Trzeba osobno sprawdzić ekrany dialogu, ekwipunku, mapy i menu; jeden wpis nie daje gwarancji działania wszędzie.
- **Najbardziej realny skrót bez modyfikacji silnika:** zewnętrzny helper Windows z globalnym skrótem, który tylko wtedy, gdy aktywne jest okno PST:EE, otwiera konsolę i wysyła `C:StrrefOn()` lub `C:StrrefOff()`. PST:EE ma konsolę dostępną z klawisza `-` po jej włączeniu. To obejście trzeba przetestować na konkretnej wersji gry, układzie klawiatury i każdym ekranie: wysyłanie klawiszy może zostać przejęte przez menu, a helper musi pilnować stanu włącz/wyłącz. Nie jest to funkcja moda ani gwarantowany interfejs gry.

## Ustalenia źródłowe

1. **EEex nie wymienia PST:EE jako zgodnej gry.** README projektu wymienia BG:EE, BG2:EE i IWD:EE dla wersji 2.5/2.6. [EEex README — compatibility](https://github.com/Bubb13/EEex/blob/master/README.md)
2. **EEex ma API dla keydown**, `EEex_AddKeyPressedListener`, ale jest to dokumentacja EEex i nie rozszerza listy zgodnych gier. [EEex Key API](https://eeex-docs.readthedocs.io/en/engine-x86/EEex%20Functions/Key/)
3. **Starszy loader jawnie ostrzega o PST:EE.** Obsługuje BGEE/BG2EE/BGSOD/IWDEE; dla PST:EE wymaga dodatkowej pracy, a część funkcji może nie być możliwa z powodu różnic. [EEexLoader README](https://github.com/mrfearless/EEexLoader)
4. **`UI.MENU` jest ładowany jako jeden zasób przy starcie**, a jego Lua działa we wspólnym stanie UI. To nie oznacza, że każdy element menu jest aktywny na wszystkich ekranach. [IESDP: MENU format](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/menu_v1.htm)
5. **Przykład `on 'x'` przypina hotkey do przycisku**, a przykład jego wyłączenia przypisuje klawisz do elementu w tym samym menu. To potwierdza skróty menu, nie globalny callback procesu gry. [Beamdog: Dragonspear UI++ — przykład hotkey w `UI.MENU`](https://forums.beamdog.com/discussion/50357/mod-dragonspear-ui-v2-42/p13)
6. **Konsola PST:EE jest dostępna w grze po włączeniu debug mode**, a developer Beamdog wskazuje klawisz `-` do jej otwarcia. [Beamdog: PST:EE console how-to](https://forums.beamdog.com/discussion/comment/900645)
7. **Stałe wyświetlanie STRREF można włączyć ustawieniem**, bez wywoływania komendy po każdym uruchomieniu. [Beamdog: Enable “StrrefOn()” without cheats?](https://forums.beamdog.com/discussion/59810/enable-strrefon-without-cheats)

## Stan lokalnych plików

W repozytorium nie znaleziono lokalnego `UI.MENU`, `Baldur.lua` ani `WeiDU.log` PST:EE, więc nie dało się sprawdzić konkretnej instalacji ani wersji pliku UI użytkownika. Ocena dotyczy udokumentowanych możliwości silnika i projektu; zachowanie skrótu w konkretnej instalacji wymaga testu w grze.

## Rekomendacja

Jeśli STRREF-y mogą być stale widoczne, użyć ustawienia `Strref On=1` — to najprostsza i najmniej zawodna opcja. Jeśli wymagane jest przełączanie skrótem w dowolnym miejscu, najpierw zrobić mały prototyp z zewnętrznym helperem Windows i sprawdzić go w dialogu, ekwipunku, mapie oraz menu. Nie opierać tego na EEex, dopóki ktoś nie przygotuje i nie przetestuje portu dla dokładnej wersji PST:EE.
