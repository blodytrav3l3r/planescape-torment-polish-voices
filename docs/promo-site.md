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

## Zgłaszanie błędów

Sekcja „Zgłoś błąd” otwiera odpowiedni formularz GitHub: osobny dla aplikacji i osobny dla polskich nagrań. Formularze są w `.github/ISSUE_TEMPLATE/`; przyciski na stronie wskazują je parametrem `template` w adresie tworzenia zgłoszenia.

## Publikacja

1. W ustawieniach repozytorium wybierz **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. Wypchnij zmianę do `main`; workflow uruchomi się po zmianie plików `promo-site/` albo definicji publikacji.
3. Adres strony pojawi się w podsumowaniu uruchomienia workflow i w ustawieniach Pages.

GitHub Pages udostępnia publicznie opublikowaną stronę. Workflow wysyła tylko pliki z `promo-site/`, a źródła aplikacji, moda, modeli i nagrań nie trafiają do artefaktu. Widoczność kodu repozytorium i dostępność Pages dla prywatnego repozytorium zależą od planu GitHub. Strona nie ma backendu, formularzy, kont, analityki ani zewnętrznych skryptów. Lokalna polityka CSP ogranicza skrypty, style, obrazy i połączenia do własnego źródła.

## Grafika

Nagłówek i stopka używają typograficznego znaku projektu „Sigil Voices”. Oryginalne logo gry zostało usunięte z witryny i repozytorium. Favicon `promo-site/assets/sigil-voices-mark.svg` jest odrębną ikoną projektu. `promo-site/assets/sigil-at-dusk.png` to ilustracja koncepcyjna strony, a nie zrzut ekranu z gry. Galeria, film i odtwarzacze audio pokazują ozdobne miejsca do czasu dodania materiałów.

## Fonty

Nagłówki korzystają z Cinzel, a teksty narracyjne z Crimson Pro. Obie czcionki są hostowane lokalnie i udostępnione na licencji SIL Open Font License 1.1; kopie licencji znajdują się obok plików fontów w `promo-site/assets/fonts/`. Nie są wymagane zewnętrzne żądania do dostawcy fontów.

## Dodawanie materiałów

- Zrzuty ekranu umieść w `promo-site/assets/screenshots/`.
- Próbki audio umieść w `promo-site/assets/audio/`.
- W `promo-site/site-config.json` wpisz identyfikator filmu YouTube (11 znaków, bez pełnego adresu), nazwy plików galerii i nagrań. Zewnętrzny film jest osadzany przez domenę `youtube-nocookie.com`.

Przykład konfiguracji mediów:

```json
{
  "youtubeId": "ABCdef12345",
  "screenshots": [
    {
      "file": "sigil.png",
      "alt": {
        "pl": "Bazar w Sigil",
        "en": "A market in Sigil"
      },
      "caption": {
        "pl": "Ulice Sigil",
        "en": "Streets of Sigil"
      }
    }
  ],
  "audioSamples": [
    { "file": "narrator.mp3" }
  ]
}
```

Można dodać do trzech zrzutów i trzech plików audio. Dozwolone formaty obrazów to PNG, JPG/JPEG i WebP; audio: MP3, WAV, OGG, M4A i FLAC. Nazwy plików są sprawdzane przed użyciem. Puste pola pozostawiają widoczne pola zastępcze.
