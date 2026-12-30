# Audyt zgodności z dokumentacją WeiDU

**Zakres:** zasady authoringu i dystrybucji modów opisane w oficjalnym README WeiDU na weidu.org. To audyt dokumentacyjny, nie walidacja konkretnego TP2 ani test instalatora. Główne źródło: [WeiDU Documentation](https://weidu.org/WeiDU/README-WeiDU.html). Starsza kopia README zawiera też rozszerzone i nowsze opisy niektórych akcji: [README na stronie thebigg](https://weidu.org/~thebigg/README-WeiDU.html).

## Ustalenia

- **Struktura TP2 i komponenty.** TP2 składa się z prologu (`BACKUP`, `AUTHOR`, flagi, języki) oraz listy komponentów. Każdy `BEGIN` tworzy jednostkę instalacji, odinstalowania lub aktualizacji. Domyślna numeracja komponentów wynika z ich kolejności w TP2 i zaczyna się od `0`; pozycję zapisuje się w `WeiDU.log`, a `REQUIRE_COMPONENT` używa tego numeru. Dokumentacja odradza `DESIGNATED`, które może łatwo utworzyć kolizję numerów. `[README, TP2 Files / Component Flag](https://weidu.org/WeiDU/README-WeiDU.html)`

- **Backup, kopiowanie i cofanie.** `BACKUP` wskazuje katalog, gdzie WeiDU przechowuje kopie nadpisywanych plików do późniejszego odinstalowania. `COPY` kopiuje zasób moda i opcjonalnie wykonuje patche; standardowo istniejący plik docelowy jest zachowany, a odinstalowanie przywraca kopię. `COPY_EXISTING` działa podobnie, ale źródło pobiera z zasobów gry (`BIFF`) lub `override`, co jest przeznaczone do modyfikowania plików gry i zmian wcześniejszych modów. Modyfikator `+` wyłącza backup i cofanie tej operacji przy uninstall; dokumentacja mówi, by go nie używać. `[README, COPY/COPY_EXISTING i optNoBackup](https://weidu.org/WeiDU/README-WeiDU.html)`

- **Patch actions i powtarzalność.** `COPY`/`COPY_EXISTING` przyjmują listę patchy; README opisuje m.in. `WRITE_*`, `INSERT_*`, `REPLACE_*`, `PATCH_IF` oraz akcje dla struktur gry. Dokumentacja opisuje mechanizm patchowania, ale nie obiecuje ogólnej idempotencji patchy: w szczególności nie deklaruje, że powtórne zastosowanie dowolnego wstawienia lub zmiany bajtów daje ten sam stan. Przy ponownej instalacji WeiDU prowadzi komponenty i obsługuje reinstall; to nie jest gwarancja semantycznej idempotencji każdego patcha. Dla efektów, które mogą się dublować, TP2 powinien sprawdzać warunek/stan przed zmianą albo opierać się na udokumentowanym cyklu reinstalacji. `[README, COPY_EXISTING i TP2 processing options](https://weidu.org/WeiDU/README-WeiDU.html)`

- **LOAD_TRA / tłumaczenia.** `LANGUAGE` ładuje wskazane pliki TRA po wyborze języka. `LOAD_TRA` ładuje pliki do użycia w kolejnych akcjach TP2, tak jakby były zadeklarowane w `LANGUAGE`; `WITH_TRA` tworzy odizolowany zakres TRA, który znika po wyjściu z bloku. `AUTO_TRA` automatycznie wiąże pasujące pliki TRA z akcjami `COMPILE`/`EXTEND_TOP`. `[README, LOAD_TRA/AUTO_TRA/WITH_TRA](https://weidu.org/~thebigg/README-WeiDU.html)`

- **STRING_SET.** Składnia udokumentowana to `STRING_SET indexOrString newValue list [USING traFile]`; opis mówi, że zastępuje wskazane stringi w TLK użytkownika. Jednocześnie README wyraźnie dwukrotnie instruuje „Do not use this command”. To mocna wskazówka, by nie traktować jej jako zalecanego interfejsu do authoringu, mimo że składnia i działanie są opisane. `[README, STRING_SET](https://weidu.org/WeiDU/README-WeiDU.html)`

- **Zależności komponentów.** Flaga `REQUIRE_COMPONENT modToUninstall modComponent String` uniemożliwia instalację komponentu, jeżeli wskazany komponent innego moda nie jest zainstalowany; komunikat `String` wyjaśnia blokadę. `FORBID_COMPONENT` daje odwrotny warunek. W komponentach `SUBCOMPONENT` numer nadal wynika z kolejności w TP2, nawet gdy instalator prezentuje je jako jedną grupę. `[README, Component Flag](https://weidu.org/WeiDU/README-WeiDU.html)`

- **Dystrybucja instalatora.** README opisuje typowy instalator jako `WeiDU.exe` przemianowany na `Setup-MyMod.exe` wraz z odpowiadającym mu plikiem TP2; TP2 jest wejściem sterującym instalacją. Autor może dołączyć niezmodyfikowaną kopię binarną `WeiDU.EXE` do moda. Dokumentacja nie ustanawia obowiązku dostarczenia launchera w konkretnym formacie ani jednego uniwersalnego schematu paczki. `[README, About WeiDU / TP2 Files](https://weidu.org/WeiDU/README-WeiDU.html)`

- **Uninstall i logowanie.** WeiDU obsługuje uninstall oraz upgrade. Zainstalowane komponenty są normalnie zapisywane w `WeiDU.log` i mogą zostać odinstalowane; `NO_LOG_RECORD` sprawia, że instalacja jest niewidoczna dla WeiDU, może zostać wykonana wielokrotnie i nie może być odinstalowana tym narzędziem — README odradza tę flagę. `--uninstall` odpowiada na pytania TP2 wyborem uninstall, zaś `--reinstall` reinstaluje już zainstalowane komponenty. `[README, NO_LOG_RECORD / command line options](https://weidu.org/WeiDU/README-WeiDU.html)`

- **Kod wyjścia.** W przejrzanym oficjalnym README nie ma specyfikacji kodów wyjścia procesu dla sukcesu, błędu akcji TP2 ani uninstall. Nie należy zakładać konkretnego mapowania kodu bez potwierdzenia w źródle/kodzie wersji WeiDU używanej przez projekt.

## Wnioski dla zgodności

1. Zachować stabilną kolejność komponentów TP2; nie zmieniać jej lekko, bo numery logowane i używane przez `REQUIRE_COMPONENT` zależą od tej kolejności.
2. Deklarować `BACKUP` i korzystać ze standardowego backupu operacji. Unikać `+` oraz `NO_LOG_RECORD`, bo wyłączają normalne cofanie lub rejestrację uninstall.
3. Wykorzystać `LOAD_TRA`/`AUTO_TRA` zgodnie z zakresem działania i jawnie pilnować nazw/ścieżek plików TRA.
4. Traktować `STRING_SET` jako udokumentowane, lecz jawnie odradzane.
5. Nie przedstawiać samych mechanizmów reinstalacji WeiDU jako gwarancji idempotencji patch actions. Nie zakładać statusu procesu bez osobnego źródła dla używanej wersji.
