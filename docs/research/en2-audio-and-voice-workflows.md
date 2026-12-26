# EN2 audio and existing voice workflows

## Implementation update

The EN2 comparison view now filters by text group and persists manual classifications for entries outside DLG. It previews `VV<STRREF>.WAV` from the configured Revoiced audio folder through a catalog-validated route. A selected EN2 clip or an uploaded user clip can become the active reference for the selected character profile through the existing voice upload flow. Polish generation reuses the active profile and engine, stores the result in that profile's voice sample library with its STRREF association, and makes it playable in the EN2 row.

## Findings from the project source

- The EN2 comparison view currently calls `GET /api/revoiced/coverage`, renders source text, TLK text and DLG references, but does not expose an EN2 audio URL or a per-entry Polish generation action (`app/server.py`, `get_revoiced_coverage`; `web/index.html`, `#revoicedCoverageView`; `web/app.js`, `loadRevoicedCoverage` and `renderRevoicedCoverageItem`).
- PST Revoiced source audio is named by its voice resource (for example `VV828.WAV`) under `EN2/PST_Revoiced/audio`. The local EN2 inventory check found an audio file for all 15,971 parsed `voices.tra` entries. For adding previews, serve files from the configured Revoiced root through a validated route; do not expose arbitrary paths.
- The existing reference picker returns source-dialogue audio options with `line_id`, English and Polish text, quality and `audio_url` (`GET /api/voices/{speaker_id}/reference-options`, `GET /api/voices/{speaker_id}/reference-audio`; `app/server.py`, `reference_audio_catalog`). The existing UI renders and selects these in the voice profile controls (`web/index.html`, voice settings; `web/app.js`, reference-options and sample-library handlers).
- Existing character voice references support the original-mod recording (`kind=mod`, selected by `line_id`), a Polish game recording (`kind=game_pl`), or a user-uploaded recording (`kind=upload`). `profile_reference()` resolves those three kinds; it does not currently resolve an EN2 resource directly (`app/server.py`, `profile_reference`, `set_voice_reference`, `upload_voice_reference`). An EN2 reference needs an explicit supported source kind or must be imported into the existing voice sample library before it can drive synthesis.
- `POST /api/voices/{speaker_id}/samples` already generates Polish sample text with the selected engine and the active character reference, saves it in that character’s sample library and returns a playable `audio_url`. It is used by the quick/full voice-sample actions (`app/server.py`, `generate_voice_sample`; `web/index.html`, `#previewVoiceSample` and `#generateVoiceSample`; `web/app.js`, `generateVoiceSample`). This is the closest existing path for previewing a Polish voice, but it saves a voice sample rather than a translation keyed to an EN2 STRREF.
- For a Polish recording attached to a specific EN2 entry, use a separate STRREF-keyed generated-audio record and endpoint/UI state. Keep it independent from character voice samples and from the normal dialogue generation job, whose request requires project `line_id` values (`app/server.py`, `_start_generation`). That also leaves the normal voice-reference selection and engine controls reusable.

## Suggested interface seam

Extend the EN2 coverage response with a safe EN2 `audio_url`, and add a STRREF-keyed Polish-audio status/audio endpoint plus a generation action that resolves the chosen speaker’s existing voice profile. A read-only EN2 source preview should remain available independently from the selectable voice reference. The generation control should reuse the selected engine, voice-profile controls and reference resolution used by `generate_voice_sample()`; support EN2 audio as a reference only after `profile_reference()` and profile persistence explicitly understand that source type.

## Local sources

- `EN2/setup-PST_Revoiced.tp2` copies the mod’s `audio` folder into `override` and applies `STRING_SET` values loaded from `PST_Revoiced/tra/voices.tra`.
- `app/server.py`: `profile_reference`, `reference_audio_catalog`, `get_voice_reference_options`, `set_voice_reference`, `upload_voice_reference`, `generate_voice_sample`, `_start_generation`, and `/api/revoiced/coverage`.
- `web/index.html`: voice-profile and sample-library controls, and `#revoicedCoverageView`.
- `web/app.js`: voice reference/sample handlers and the EN2 comparison renderer.
