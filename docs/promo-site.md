# Strona promująca projekt

Źródło strony jest w `promo-site/`. To samodzielny, statyczny HTML, CSS i JavaScript; nie korzysta z serwera pracowni audio ani z plików moda. Workflow `.github/workflows/deploy-promo-site.yml` publikuje wyłącznie `promo-site/` jako artefakt GitHub Pages.

## Uzupełnianie linków

Przed publikacją wpisz adresy twórcy w `promo-site/site-config.json`:

- `nexus` — strona moda w Nexus Mods.
- `paypal` — bezpośredni adres PayPal.me lub strony darowizny.
- `buymeacoffee` — strona Buy Me a Coffee.
- `kofi` — strona Ko-fi.
- `patreon` — strona Patreon.

Każda wartość musi być pełnym adresem `https://`. Puste lub nieprawidłowe adresy pozostawiają przycisk nieaktywny. Link do repozytorium i instrukcji pracowni audio wskazuje aktualnie na `blodytrav3l3r/planescape-torment-polish-voices`.

## Publikacja

1. W ustawieniach repozytorium wybierz **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. Wypchnij zmianę do `main`; workflow uruchomi się po zmianie plików `promo-site/` albo definicji publikacji.
3. Adres strony pojawi się w podsumowaniu uruchomienia workflow i w ustawieniach Pages.

GitHub Pages udostępnia publicznie opublikowaną stronę. Workflow wysyła tylko pliki z `promo-site/`, a źródła aplikacji, moda, modeli i nagrań nie trafiają do artefaktu. Widoczność kodu repozytorium i dostępność Pages dla prywatnego repozytorium zależą od planu GitHub. Strona nie ma backendu, formularzy, kont, analityki ani zewnętrznych skryptów. Lokalna polityka CSP ogranicza skrypty, style, obrazy i połączenia do własnego źródła.

## Grafika

`promo-site/assets/sigil-at-dusk.png` to oryginalna ilustracja koncepcyjna wygenerowana na potrzeby strony. Nie jest zrzutem ekranu z gry ani oficjalną grafiką marki.
