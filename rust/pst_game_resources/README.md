# PST game resource parser

This crate provides native readers used by `app.game_voices.catalog` and the
private dialogue manifest builder. It reads installed KEY, TLK, BIFF and DLG
resources to return Polish voice labels and actor-state StrRefs. It does not
extract or copy game recordings.

Build the release executable from the repository root with:

```powershell
.\scripts\build_pst_game_resources.ps1
```

`app.game_voices.catalog` uses the release executable when it is present.
Without the executable, it keeps using the Python implementation. The Voice
Studio launcher builds the executable when Rust is installed and the binary is
missing or older than its source. A packaged release should include the
platform-specific executable if it is intended to use this parser without a
Rust toolchain.

The supported commands are `catalog <game-root>`, `dialogue-refs <game-root>`,
`voice-links <game-root>`, `voice-durations <game-root>`,
`nameless-samples <game-root>`, `tlk-sounds <game-root> <locale>` and
`response-structure <game-root>`. The latter reads CRE actor references and DLG
response transitions; Python applies bilingual text filtering and builds the
display catalog. The
original dubbing index uses the native TLK reader for the Polish and reference
locales; Python retains the policy that recovers overwritten sound links. The
manifest builder, voice mapper, voice
library and Nameless sample catalog keep their Python readers as fallbacks
when the native executable is unavailable.
