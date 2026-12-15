# Application responsiveness optimization plan

## UI optimization implementation status

Implemented within the scope of this work

- Dialogue refresh does not wait for playback to finish. Players with the same source are retained, and playback stops for items leaving the view.
- Saving text, excluding lines, and changing dubbing protection no longer reload the entire cast. Project counters refresh together after a short debounce.
- Selecting a character's dialogues uses counts returned by the API without fetching the full character list again.
- Audio statuses share a per-line process cache. Expensive scans run outside the cache lock, and entries are saved only if the revision has not changed during computation.
- Audio markers use a cache based on file metadata, and dialogue search reuses normalized manifest fields.
- Startup progress for cast, summary, and package readiness includes the audio status scan. Progress bars no longer remain at 0% during that work.
- Manually refreshing the audio library invalidates the status cache to pick up changes made outside the application.

Full startup loading remains unchanged. Engines, models, inference settings, and audio generation code were not changed.

The remaining items require separate measurement or implementation: endpoint timing baselines on a running server, a lighter startup cast payload, launcher manifest caching, and reference directory indexing. The changes above do not establish that these items are complete.

## Overall goal

The interface should start and respond quickly with the full manifest of 14,404 lines and hundreds of characters. Counters, statuses, and package readiness must remain consistent with audio files and user state.

## Scope and invariants

- The plan covers loading, API reads, status calculations, search, and interface rendering.
- Audio engines, models, inference settings, synthesis functions, the generation queue, and generated file format and quality remain unchanged.
- Existing audio files, samples, approvals, text, exclusions, the local manifest, and current generation jobs are preserved.
- Caching may accelerate reads but must not retain incorrect state after a text, voice sample, approval, audio file, or configuration change.
- The startup window stays visible until data needed for initial use is loaded. Heavy data for unselected characters and unopened tools may load later.

## Phase 0 — measurement and correctness contract

**Purpose** Establish which operations actually slow the application before changing their behavior.

### Scope

- Measure cold launcher startup, time to a usable interface, endpoint response times, and view rendering time.
- Measure `GET /api/dialogues`, `/api/summary`, `/api/characters`, `/api/package/readiness`, and the audio reference catalog separately with the current manifest and a typical number of recordings.
- Record timings and record counts without logging dialogue text, private paths, or audio content.
- Establish baseline counts for generated, current, stale, awaiting review, approved, and missing audio, and package readiness.

### Sources and patterns

- Parallel startup requests: `web/app.js`, `startupTasks`, around line 2205.
- Recording currency: `app/server.py`, `generation_signature()` and `generated_audio_is_current()`, around lines 1070–1096.
- Character counters and audit: `app/server.py`, `counts_for_lines()` around line 1202 and `characters()` around line 1700.
- Read endpoints: `app/server.py`, `/api/summary`, `/api/package/readiness`, `/api/characters`, and `/api/dialogues`, around lines 1600–1778.
- Existing API and package tests: `tests/test_translation_package_api.py`.

### Verification

- Measure endpoints and views before changes and retain the results as a baseline.
- Confirm instrumentation does not change endpoint responses or disclose local data.

### Scope protection

- Do not add measurements to the inference loop or to `tracked_generate()` and `run_generation()`.
- Do not load or unload a model for measurement.

## Phase 1 — shared audio status index

**Purpose** Eliminate repeated file reads and status calculations while preserving status meanings.

### Scope

- Add a process-local read index that calculates audio presence, marker presence, signature match, approval, and package readiness once per line.
- Reuse the index for summaries, character counts, dialogue filtering, and package readiness.
- Cache voice profile signatures within a refresh and check reference files only when metadata or the profile changes.
- Add index revision and invalidation for text, sample/profile, approval, exclusion, completed audio file, and state reload changes.
- Scan audio files once at startup and update only changed records during operation.
- Preserve the semantics of `generated_audio_is_current()` and generation signatures. Use them as the source of truth.

### Sources and patterns

- Atomic state writes and central updates: `app/server.py`, `update_state()` and `save_state()`, around lines 400–440.
- Text changes and approval invalidation: `app/server.py`, `update_translation()`, around line 1779 onward.
- Completed file and marker writes: `app/server.py`, around lines 3150–3180. This location may notify the index of a new file without changing synthesis.
- Statuses to preserve: `line_status()`, `audio_ready_for_package()`, and existing tests in `tests/test_translation_package_api.py` and `tests/test_generation_signature_compat.py`.

### Verification

- Compare new index responses and counts against direct calculations on fixtures with missing, current, and stale audio, manual approval, silence, and excluded lines.
- Check invalidation after text, profile, approval, and file replacement changes.
- Measure that repeated summary, character, and readiness reads do not recheck every marker.

### Scope protection

- Do not change the `generation_signature()` format, engine parameters, text splitting, sample generation, `run_generation()`, or `tracked_generate()`.
- The index changes reads and aggregation only. An incorrect or missing cache entry must be safely recomputable from sources.

## Phase 2 — fast startup and lightweight character lists

**Purpose** Show a usable interface sooner without calculating the detailed audit of all 480 characters on every refresh.

### Scope

- Separate the lightweight character list (names, categories, counts, sample status) from selected-character details (full sample audit, voice variants, suggested text).
- Move `reference_audit()`, `samples_for_character()`, and `suggested_sample_text()` calculations to the selected-character detail endpoint.
- Render the character list from cache and debounce search. Consider list virtualization if measurements show DOM costs.
- Keep the blocking startup window until the main elements required for work are loaded. Voice details for inactive characters may load after selection.
- Load installer readiness when the user opens the package section or starts a build.

### Sources and patterns

- Current full character payload: `app/server.py`, `characters()`, around lines 1700–1730.
- Current list search and rendering: `web/app.js`, `refreshCharacters()` and `renderCharacters()`, around lines 511–570.
- Startup sections and loading window: `web/app.js`, `startupTasks` and `hideInterfaceLoading()`, around lines 2180–2235.
- Endpoint contract: `docs/api-reference.md`.

### Verification

- Check all categories, card statuses, character selection, and samples.
- Confirm that the voice view still shows the full audit after selecting a character.
- Compare time to interface readiness and the size of the `/api/characters` response.

### Scope protection

- Preserve data and functions available from the character list by separating summary and detail data.
- Do not show the ready screen before the data required for initial work is available.

## Phase 3 — dialogue search and filter indexes

**Purpose** Speed up queries and filter changes without scanning the full manifest for each interaction.

### Scope

- Maintain record indexes by character, group, missing text, ResRef length, and audio status.
- Store normalized English and Polish text and StrRef search fields. Draft text changes invalidate only the corresponding entry.
- Index reference recordings by speaker, ResRef, and quality so catalog pagination does not repeat the audit of every file. Tie duration and quality results to a file fingerprint and invalidate them on replacement.
- Use intersections of ID sets and stable sorting for filters instead of rebuilding the entire `filtered` list.
- Keep pagination at 35 lines and the API limit at 100. Render only the current page.
- Consider dialogue card virtualization only if benchmarks show rendering the current page is expensive.

### Sources and patterns

- Current full-list scanning and filtering: `app/server.py`, `dialogues()`, around lines 1732–1778.
- Current 35-line page: `web/app.js`, `refreshDialogues()`, around lines 1409–1423.
- Reference catalog filters and pagination: `app/server.py`, `reference_audio_catalog()` around line 956 and `/api/voices/{speaker_id}/reference-options` endpoints around lines 1967–1992. The current flow calculates candidates and quality before returning a page.
- Catalog and pagination tests: `tests/test_translation_package_api.py`, cases around lines 506–531 and 579–606.
- Text and exclusion changes: `app/server.py`, `update_translation()`.
- API endpoints are covered by `tests/test_translation_package_api.py`.

### Verification

- Compare IDs, order, total results, and pages for a set of queries and filter combinations against behavior before optimization.
- Check correctness after Polish text edits, selection/exclusion, and audio status changes.
- Check reference catalogs for different speakers, queries, offsets, and source file replacements.
- Measure query times with no filter, text search, audio status filtering, and character selection.

### Scope protection

- Preserve generation and package eligibility criteria. Optimize only selection of records for display.

## Phase 4 — manifest cache and launcher startup

**Purpose** Reduce startup waiting when game and mod sources have not changed.

### Scope

- Measure `build_dialogue_manifest.py` and server import time separately.
- Add a local source fingerprint covering language and configuration paths, TLK, KEY/BIFF used for DLG reads, TP2, and TRA files.
- Reuse the manifest when the fingerprint and schema version match. Otherwise rebuild it atomically.
- Add an explicit forced rebuild mode for diagnostics and files whose size and timestamps were preserved.
- Keep the manifest and user data out of public directories.

### Sources and patterns

- The launcher always builds the manifest: `scripts/run_voice_studio.ps1`, around lines 49–54.
- Manifest loading and creation: `scripts/build_dialogue_manifest.py`, `build_manifest()`, around lines 258–415.
- The local manifest and report remain in the ignored `manifests/generated/` directory.

### Verification

- With unchanged sources, the cached manifest and report must match a rebuild.
- Changes to any source, path, language, or builder version must force a rebuild.
- An interrupted rebuild must not overwrite the last valid manifest.
- Compare cold and warm launcher startup.

### Scope protection

- Cache only game/mod text and mapping manifests. Leave TTS audio unchanged.
- Preserve `Cache-Control: no-store` for audio streams. This optimization covers metadata indexes and reads, with no browser buffering of recordings.

## Phase 5 — performance and regression verification

**Purpose** Confirm shorter work times while preserving correct data and control over existing audio files.

### Scope

- Repeat Phase 0 measurements with the same manifest and comparable file state.
- Set target thresholds from the baseline for time to a usable interface, endpoint p95, file scan count, and character payload size.
- Add semantic tests for indexes, caches, and filtering regressions. Preserve existing signature, API, and package tests.
- Review the diff to confirm changes did not enter the audio generator, models, or TTS pipeline.

### Verification

- Compare counts and records before and after optimization against the existing local state.
- Check cold and warm startup, filtering, character selection, approval, and package readiness.
- Run backend tests and frontend syntax checks during implementation. No tests or server were run during this planning phase.
- Roll out in small steps, starting with the status index, then lists and manifest caching. Compare measurements after each phase.

### Scope protection

- Tests cover application state and responsiveness, with synthesis quality, performance, and parameters outside their scope.

## Explicit exclusions

- Changes to TTS architecture, engines, weights, CUDA, or inference.
- Parallel generation, batching/chunking changes, version pipeline changes, or audio queue changes.
- Regenerating, deleting, converting, or rewriting user audio files.
- Rebuilding the game UI, WeiDU package, or speaker attribution logic.
