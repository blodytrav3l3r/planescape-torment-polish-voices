# Project promotional site

The site source is in `promo-site/`. It is standalone static HTML, CSS and JavaScript and uses neither the audio studio server nor mod files. The `.github/workflows/deploy-promo-site.yml` workflow publishes only `promo-site/` as a GitHub Pages artifact.

## Configuring links

Before publication, enter the creator's addresses in `promo-site/site-config.json`:

- `nexus` — the mod page on Nexus Mods.
- `paypal` — a direct PayPal.me or donation page address.
- `buymeacoffee` — the Buy Me a Coffee page.
- `kofi` — the Ko-fi page.
- `patreon` — the Patreon page.

Each value must be a full `https://` address. Empty or invalid addresses leave the button disabled. The repository and audio studio instructions currently link to `blodytrav3l3r/planescape-torment-polish-voices`.

## Reporting issues

The “Report a bug” section opens the appropriate GitHub form, with separate forms for the application and Polish recordings. Forms are in `.github/ISSUE_TEMPLATE/`. Site buttons select them using the `template` parameter in the new-issue URL.

## Publication

1. In repository settings, choose **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. Push the change to `main`. The workflow runs when `promo-site/` files or the deployment definition change.
3. The site address appears in the workflow run summary and Pages settings.

GitHub Pages makes the published site public. The workflow uploads only `promo-site/`, excluding application, mod, model and recording sources from the artifact. Repository code visibility and Pages availability for private repositories depend on the GitHub plan. The site has no backend, forms, accounts, analytics or external scripts. Its local CSP restricts scripts, styles, images and connections to its own origin.

## Graphics

The header and footer display the game title as text beside the project's own `promo-site/assets/sigil-voices-mark.svg` icon. The original game logo was removed from the site, repository and local commit history. `promo-site/assets/torment-inspired-backdrop.png` is an original concept illustration inspired by the mood of Planescape: Torment. It is not a screenshot or game asset. The site uses an optimized WebP version, and `social-preview.jpg` is a lightweight sharing preview.

The Displate section has three initial static HTML cards, so thumbnails remain visible when opening the file locally. When served over HTTP, JavaScript fills the gallery from `displateArtworks` in `promo-site/site-config.json`. Cards have metallic frames and links with the referral parameter `art=5bfc245c989af`. The shuffle button shows other works from the profile, and the CTA links to the artist's profile. The game gallery, video and audio players show placeholders until materials are added.

## Fonts

Headings use Cinzel and narrative text uses Crimson Pro. Both fonts are hosted locally under SIL Open Font License 1.1. License copies are beside the font files in `promo-site/assets/fonts/`. No external font-provider requests are needed.

## Adding media

- Place screenshots in `promo-site/assets/screenshots/`.
- Place audio samples in `promo-site/assets/audio/`.
- In `promo-site/site-config.json`, enter the YouTube video ID (11 characters, without a full URL) and gallery and recording filenames. External video is embedded through `youtube-nocookie.com`.

Example media configuration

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

Up to three screenshots and three audio files can be added. Supported image formats are PNG, JPG/JPEG and WebP. Audio formats are MP3, WAV, OGG, M4A and FLAC. Filenames are checked before use. Empty fields leave visible placeholders.
