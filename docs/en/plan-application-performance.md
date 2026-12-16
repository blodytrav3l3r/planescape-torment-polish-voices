# Application responsiveness optimization plan

## Latest measurements and implemented improvements (2026-12-16)

Measurements used the local manifest with 14,404 dialogue lines and existing project audio. They include direct module imports, a separate Uvicorn startup, and Chrome against the live local app. Process caches were cleared for cold reads; the Windows disk cache remained warm. No TTS model was loaded and no audio was modified.

| Operation | Before | After |
| --- | ---: | ---: |
| Cold audio library open (14,404 lines) | 17.40 s | 5.13 s |
| Warm audio library filtering | 2.71 s | 0.19 s |
| Warm audio library bulk selection | previously scanned disk | 0.04 s |
| Manual audio library refresh | — | 2.69 s |
| Cold audio library index after removing duplicate file checks (14,361 recordings) | 5.02 s | 3.62 s |
| Forced index refresh in the same process (warm marker cache) | 2.90 s | 1.36 s |
| Cold VoxCPM2 project audio status index (14,404 lines; 3 fresh processes) | 26.8 s | 8.4 s median |
| Cold VoxCPM2 index after optimizing marker JSON reads (14,404 lines; 3 paired runs) | 8.272 s | 7.835 s median; identical results |
| Cleaning Polish and English TTS text (28,808 entries; 5 paired runs) | 1.314 s | 1.189 s median; identical results |
| Fast path for already-clean TTS segments (26,124 segments; 3 runs) | 0.643 s | 0.466 s median; identical output (−27.5%) |
| Preparing synthesis segments for 14,404 dialogue lines (full manifest; 3 passes → one) | 4.797 s | 1.373 s; 3.424 s saved, identical result; plan uses 18 MB |
| Acting-cue analysis for 14,404 dialogue lines (5 paired runs) | 0.507 s | 0.478 s median; identical results |
| Acting-cue inference for 14,404 lines after skipping segmentation without a candidate (5 runs) | 0.694 s | 0.527 s median; identical results (−24%) |
| Cold VoxCPM2 status index after text, cue, and marker-cache optimizations (14,404 lines; 3 paired runs) | 8.362 s | 7.643 s median; identical statuses |
| VoxCPM2 status index after service extraction and no-copy marker reads (14,404 lines; A/B, 3 runs) | 4.561 s | 4.339 s median; all 14,404 statuses identical (−4.9%) |
| Import `app.server` in a fresh Python process | 1.91 s | 1.04 s after lazy-loading SciPy (median of 5 processes) |
| Uvicorn process start → first `/api/summary` 200 response | — | 2.36 s |
| Narrator reference catalog (14,404 lines) | 6.59 s | 0.48 s before this change; 0.361 s first open / 0.146 s median subsequent pages |
| Unfiltered dialogue page, 35 items | 0.361 s before this change | 0.148 s after; audio record reads 24 → 4 |
| Warm dialogue-page route, 35 items | 0.076 s | 0.039 s median after sharing state and model-root validation |
| Warm HTTP `/api/dialogues` after ID-set optimization | — | 0.036 s in a profiled request; snapshot isolation is preserved |
| Warm HTTP `/api/dialogues` request, 35 items | — | 0.042 s median (5 requests) |
| Warm direct `dialogues()` (6 measurements, first omitted) | all: 48.5 → 31.2 ms; search: 56.8 → 45.7 ms; missing text: 26.9 → 11.3 ms; protection: 51.9 → 34.2 ms; character: 52.0 → 37.0 ms |
| Five warm `Ty!` searches in a profiled process | 0.355 s | 0.322 s; 562,846 → 452,323 calls |
| `Ty!` search matching (same process, 30 measurements) | text scan: 7.386 ms | trigram index: 0.214 ms; 34.5× faster |
| Warm `Ty!` route search (A/B, median of 10 requests) | scan: 0.0409 s | index: 0.0375 s |
| First and warm HTTP `/api/dialogues?q=Ty!` (TestClient, 35 items) | — | 0.069 s first; 0.038 s warm |
| Five warm `Ty!` searches in a profiled process after indexing | 0.322 s | 0.274 s; 452,323 → 364,691 calls |
| Narrator reference catalog search for `nature` (14,404 lines; index ready; 5 measurements) | full scan: 0.168 s | indexed: 0.044 s median; identical results (3.8× faster) |
| Chrome: navigation → DOMContentLoaded / app ready | 1.865 s in a single pre-change run | 0.177 s / 0.474 s medians across 3 fresh server processes; UI-ready range 0.471–1.329 s |
| Chrome: full roster ready after initial UI | blocked UI readiness | 1.312 s median; 80 visible cards out of 480 characters; 0 JS errors in each run |
| Voice-structure filter (14,404 lines) | 0.859 s without cache | 0.091 s warm-cache median; first cold filter 0.918 s |
| `_summary_data` without model-version catalog (3 fresh processes) | — | 0.12 s median |
| Cold summary with model-version catalog (3 fresh processes) | — | 3.88 s median |
| Cold manifest build (14,404 lines) | — | 7.08 s |
| Warm manifest cache validation | 7.08 s | 1.98 s |
| Manifest input fingerprint A/B, 14,404 audio references, warm OS file cache | 1.976 s | 0.742 s median |
| Manifest fingerprint after TRA parser optimization (480 files; 5 runs) | 0.619 s | 0.417 s median; identical hash (−33%) |
| Audio reference existence check alone (14,404 references) | 1.688 s | 0.345 s median; identical results |
| Model audio version catalog scan (synthetic 1,200 recordings, 2,400 JSON records) | 1.763 s | 0.443 s median; identical counts |
| Lightweight character roster (480 characters) | 7.5 s | 2.3 s |
| Warm `_characters_data` for 480 characters (cProfile) | 0.925 s | 0.427 s; 1.76M → 0.701M calls |
| Warm status index for 14,254 lines (cProfile) | 0.126 s | 0.081 s; `Path.resolve` 237 → 83 |
| Lightweight roster payload (480 characters) | 954 KB (full roster) | 264 KB |

FastAPI TestClient measurements (separate process and application cache for each endpoint; Windows system file cache remained warm):

| Endpoint | Cold / warm time | Decoded JSON size | Gzip response size |
| --- | ---: | ---: | ---: |
| `/api/summary?include_model_counts=false` | 0.206 / 0.138 s | 648 B | identity, below threshold |
| `/api/characters/roster` | 0.853 / 0.488 s | 251,917 B | 10,291 B (−95.9%) |
| `/api/dialogues?page=1&page_size=35` | 0.064 / 0.040 s after optimization | 79,524 B | 9,427 B (−88.1%) |
| `/api/package/readiness` | 0.275 / 0.246 s | 621 B | identity, below threshold |

Separate direct route-function timings after clearing application caches before the first request (6 calls, without a profiler): narrator catalog 0.361 s first and 0.146 s median on subsequent pages (0.143–0.180 s range); 35-item dialogue page 0.082 s first and 0.076 s median (0.076–0.077 s range). These are in-process measurements, not full HTTP or browser timings.

After sharing the state snapshot and audio data, a repeated FastAPI TestClient measurement for a 35-item page (8 warm requests in one process) had a 0.043 s median (0.040–0.046 s range). The difference from direct route timings comes from the TestClient and serialization layers; neither measurement includes a browser.

The audio library and bulk selection share a process-local index keyed by the project audio revision. Index builds are serialized so concurrent searches do not repeat the disk scan. App audio writes and deletes invalidate it; the Refresh action also invalidates it to pick up files changed outside the app. The reference catalog groups source audio by directory and reads each directory once, while retaining game-root containment checks and rejecting external file symlinks. Manifest cache inputs, invalidation, atomic output replacement, and the `--force` rebuild option are documented in the Polish and English user guides. These are local module-level measurements, not HTTP or browser benchmarks.

Narrator reference searches now narrow candidates with the dialogue trigram index, separately retain ResRef matches, and build the audio inventory only for matches. They snapshot only Polish text overrides instead of deep-copying the full project state. With the index ready, median `nature` search time fell from 0.168 s to 0.044 s (3.8×); results and all 101 matches were identical.

The TRA parser now jumps to the next `~` delimiter instead of processing every character. Escaped `~~` tildes, multiline text, missing ResRefs, and unterminated-text errors retain their behavior. Parsing 480 files containing 14,404 entries fell from 0.423 s to 0.095 s; the launcher input fingerprint fell from 0.619 s to 0.417 s with identical parsed output and fingerprint hash.

Dialogue pages read the selected engine record once per line and share it across status, approval, and player URL calculations. On a four-line page, record reads dropped from 24 to 4; a profiled cold call fell from 0.361 s to 0.148 s. The reference catalog caches its source-path index and quality classification by speaker and English text. It still scans relevant directories and revalidates audio paths, files, and symlinks before returning each page. For 14,404 narrator lines, later pages fell from 0.48 s to a 0.146 s median; first open built the cache in 0.361 s.

Character profile lookups now avoid an extra `Path.resolve()` for regular uploaded WAV files. Symlinks still undergo canonical path resolution and are rejected if they escape the voice directory. A warm, profiled `_characters_data` run for 480 characters measured 0.427 s and 701,000 calls after this change.

Automatic acting cues reuse a bounded speaker-name regex cache (256 entries) without changing match rules. The project status index trusts its already-validated audio inventory and skips a duplicate file-existence check during freshness comparison. Profiled cold VoxCPM2 status indexing fell from 18.36 s to 13.74 s; three fresh, unprofiled processes measured an 8.39 s median. A same-process warm rebuild returned identical statuses in 1.41 s.

Acting-cue analysis now checks a cheap combined cue candidate pattern and the speaker name in the full English text before segmenting it. Segmentation runs only when both conditions could produce a cue. On the 14,404-line manifest, isolated analysis median fell from 0.694 s to 0.527 s with identical results.

Gzip compression is bypassed for `/api/media/` responses. Compressing streamed audio broke HTTP Range semantics and could transfer a whole WAV when the player requested only a segment.

Routine UI summary refreshes now omit the model-version catalog; the package builder fetches it when opened. After generation completes while that tab is visible, the counts refresh again. A request sequence guard ignores older responses that arrive late and could otherwise overwrite fresh counts. On the current 14,404-line project, summary time fell from a 3.88 s median to 0.12 s (−96.8%).

Speech-structure classification uses a bounded cache keyed by exact text and speaker. It preserves TTS segment cleaning, so text edits naturally use a new key. Repeated full-manifest voice-structure filtering fell from 0.859 s to a 0.091 s median (−89.5%).

The dialogue route now passes its existing state snapshot into legacy dubbing-record normalization instead of taking a second deep copy. It also shares one audio-marker read per card and resolves the shared model storage root once per page. Warm reads for 35 dialogue lines fell from a 0.076 s median to 0.039 s; tests verify one marker read and one shared-root resolution.

Dubbing-protection filters and dialogue cards now share one replacement-StrRef set and one exclusion set per page instead of rebuilding them for each line. A regression test counts iterations over the state values.


The dialogue view no longer deep-copies the 14,361 legacy approval IDs it does not use. Default voice controls reuse the state snapshot already in hand instead of taking another full snapshot. A warm profile of five `Ty!` searches fell from 0.700 s to 0.367 s, and profiler calls fell from 1.01M to 563K; this reflects several optimizations together, not one isolated change.

Dialogue cards now reuse the audio status result instead of recalculating whether a recording is current and present. Five warm `Ty!` requests fell from 0.388 s to 0.367 s; building 175 cards fell from 0.132 s to 0.116 s, and profiler calls dropped from 581,654 to 562,846. API status, reviewability, and the stale-approved-audio flag remain covered by the dialogue route regression test.

Speech segmentation is cached by exact text and speaker. The cache stores immutable tuples, and each call materializes its own segment dictionaries, so edited text cannot reuse stale routing and callers cannot mutate cached values. Dialogue cards read the cached audio marker without copying it; public marker reads still return independent copies. In the same profiled scenario, five warm `Ty!` requests fell from 0.355 s to 0.322 s, and calls dropped from 562,846 to 452,323.

Substring searches of at least three characters now use a trigram index followed by an exact match check. The first request uses the old scan; index construction is scheduled after the response is sent and delayed by 0.5 s to avoid contending with that request for the GIL. Queries shorter than three characters keep the existing scan. Polish text overrides replace the base text as before, and results keep manifest order. For `Ty!`, matching fell from 7.386 ms to 0.214 ms; warm route A/B fell from 40.9 ms to 37.5 ms. The first HTTP request returned in 69 ms and the warm request in 38 ms. The current manifest's postings use 16.4 MB, plus Python object overhead; construction itself takes about 1.69 s.

SciPy imports for audio conversion and Drama 3 reference tuning are deferred until those operations are used. A fresh-process server import fell from a 1.91 s median to 1.04 s. Synthesis and tuned reference preview still load SciPy when processing a sample for the first time.

## UI optimization implementation status

Verification on 2026-12-16: full `pytest -q -rs` completed with 541 passed and 8 skipped after targeted cache invalidation. Playwright tests ran in local Chrome; symlink tests are skipped because the Windows sandbox does not allow creating symlinks.
`node --test tests/*.cjs` passed all 9 tests; CI now runs these JavaScript behavior tests alongside syntax checks. UI tests confirm the dialogue view is usable while the roster is still loading and package readiness is not requested during dialogue-view startup. The endpoint returns HTTP 200 after opening the Mod Builder tab. The local Chrome verification reported no JavaScript errors.

Implemented within the scope of this work

- Dialogue refresh does not wait for playback to finish. Players with the same source are retained, and playback stops for items leaving the view.
- Saving text, excluding lines, and changing dubbing protection no longer reload the entire cast. Project counters refresh together after a short debounce.
- Selecting a character's dialogues uses counts returned by the API without fetching the full character list again.
- Audio statuses share a per-line process cache. Expensive scans run outside the cache lock, and entries are saved only if the revision has not changed during computation.
- Audio markers use a cache based on file metadata, and dialogue search reuses normalized manifest fields.
- The dialogue state snapshot still copies all other values, but exposes selected and approved IDs as `frozenset` values. Membership checks while building cards are therefore constant time rather than linear, with tests preserving snapshot isolation and preventing mutation. In a synthetic case with 14,361 IDs, the route alone (excluding snapshot-copy cost) was 17% faster; including the real snapshot copy, total route improvement was 3.2% in one measurement.
- Manifest fingerprinting checks audio presence with one `os.scandir()` per audio group instead of `Path.is_file()` for all 14,404 dialogue lines. `DirEntry.is_file(follow_symlinks=True)` preserves file and symlink handling; a missing directory means no files, while a permission error falls back to the prior per-path checks. Tests cover duplicate ResRefs, filesystem case behavior, missing audio, and `PermissionError` fallback.
- The model audio version catalog scans each folder once: one `os.scandir()` gathers metadata records and existing audio filenames instead of calling `Path.is_file()` separately for every record. It does not follow symbolic links. On a synthetic set of 1,200 recordings, `/api/audio/model-versions` returned identical counts while the scan median fell from 1.763 s to 0.443 s.
- The legacy model-audio catalog scan reads marker metadata without creating a copy of the marker dictionary for each of the 14,404 dialogue lines. Public marker reads still return isolated copies.
- Canonical generated-audio paths use a bounded LRU cache keyed by project root, group, speaker, and dialogue ID. A changed root or line identity produces a distinct entry, so changing projects needs no manual invalidation. Together with the no-copy marker read, the local warm model-audio catalog scan median fell from 1.391 s to 0.825 s (−40.7%), with identical counts.
- Marker cache warmup uses up to eight threads, with 128 files per submitted job; inventories below 256 markers remain sequential. This reduced the 14,361-marker warmup median from 1.349 s to 1.118 s, with every marker still available in the cache.
- When building statuses from a large, already-verified audio inventory, the status index trusts that inventory for `saved` and skips a second `is_file()` call per dialogue line. The inventory entry must match the selected path; the fallback path returned for a missing file is not treated as audio. This is a directory snapshot: app-managed file changes invalidate the index, while external file changes appear after a status refresh. Small pages still check files directly. Status indexing reads cached marker dictionaries without copying them. After extraction into `app/audio_status.py`, an A/B across 14,404 lines measured a 4.561 s median when copying marker data and 4.339 s when using a read-only reference, with identical statuses (−4.9%).
- The audio status-index builder is in `app/audio_status.py` and has no import dependency on the API server. It receives an explicit set of functions for text, record, marker, and generation-signature operations. `app/server.py` retains the API boundary, locks, revision and cache ownership; its adapter passes the current helpers so existing test substitutions keep working.
- During status-index preparation, effective dialogue text is now calculated once and stored with its voice segments for the later currentness check. This removes a duplicate call per dialogue line; A/B did not show a stable change in total index time, which is dominated by audio scanning and signature checks.
- A recording change, approval, or version deletion now invalidates status for only the affected dialogue line. Unchanged status entries stay cached, and the file inventory rescans only directories touched by those lines. Global changes still trigger full invalidation. Every change advances the revision so a scan started before the change cannot publish stale cache data. The status key also includes current approval state. Tests cover approval changes, inventory refresh, and protection from stale concurrent scans. No post-change timing claim has been measured yet.
- Generation now prepares TTS segments once per line and shares them between token counting and synthesis. Across the full manifest, three segmentation passes took 4.797 s and one took 1.373 s, with identical output. Retaining the plan for 14,404 lines used 18 MB in this measurement.
- Audio marker files are passed to the JSON parser as bytes, without an intermediate UTF-8 text decode. On the local cold VoxCPM2 status index, the median of 3 paired runs fell from 8.272 s to 7.835 s, with all 14,404 statuses unchanged.
- TTS text cleaning reuses compiled regular expressions and an immutable allowed-punctuation set. Processing all 28,808 Polish and English manifest entries fell from a 1.314 s median to 1.189 s, with identical output.
- TTS text cleaning now returns text immediately when it already satisfies strict canonical-form checks. The fast path checks NFC, single spaces, and allowed punctuation; other input still uses the full cleaner. On 26,124 segments, output was identical and median time fell from 0.643 s to 0.466 s (−27.5%). Differential checks covered the manifest and 50,000 random strings; tests include combining diacritics, Unicode whitespace, and repeated punctuation.
- Acting-cue analysis skips English segmentation when the Polish segments have only one role. In the full manifest, 7,546 of 14,404 lines have one role; analysis fell from a 0.507 s median to 0.478 s, with identical cues.
- On a cold marker cache, status indexing reads marker JSON through a bounded pool of eight threads. A signature of paths and file metadata recognizes a previously warmed inventory; inventories below 64 markers remain sequential. An A/B of the full VoxCPM2 index with these optimizations disabled measured 8.362 s versus 7.643 s median (−8.6%); all 14,404 statuses were identical.
- Startup progress for cast, summary, and package readiness includes the audio status scan. Progress bars no longer remain at 0% during that work.
- Package readiness is deferred until the Mod Builder tab is opened. It no longer adds work to the initial dialogue view; readiness data is still fetched and displayed when the builder opens.
- Full roster loading is deferred until the primary interface is usable. The sidebar shows a loading state instead of a misleading zero, then restores normal filters and selection when data arrives; errors can be retried. Across three fresh server processes, median UI readiness was 0.474 s (0.471–1.329 s range), and median roster readiness was 1.312 s. The previous 1.865 s measurement was a single run, so treat that comparison as indicative.
- Manually refreshing the audio library invalidates the status cache to pick up changes made outside the application.
- The audio library builds its file and marker index once per project audio revision. Subsequent search and filter requests reuse it; app audio writes and deletes invalidate it.
- Index building no longer calls `stat()` again for every candidate: the directory listing has already verified regular files and allowed internal symlinks. Each page entry revalidates containment, file type, and fallback, while a regression test prevents the duplicate check during index construction. With 14,361 current recordings, cold index construction dropped from 5.02 s to 3.62 s; a forced refresh with warm marker cache dropped from 2.90 s to 1.36 s.
- The reference catalog resolves audio files with one directory scan per source directory instead of resolving and statting each line separately.
- Character and roster construction share canonical mod, uploaded-voice, and voice-sample-library roots across profiles. Sample files are canonicalized and checked to remain inside their storage directory; external sample directories are rejected, and an unavailable mod root does not block the character list.
- Model record scans resolve the canonical model root once and pass it to path validation and record reads. Both small and large lookups still validate each canonical path under the weights directory; missing model archives return before resolving the root. The warm status index for 14,254 lines fell from 0.126 s to 0.081 s, with `Path.resolve` calls reduced from 237 to 83.
- Per-engine audio archive operations now live in `app/model_audio_storage.py`. The module receives an explicit root and engine set, while the server keeps facades for the API, cache invalidation, and test substitutions. Reads and archives reject record symlinks before resolving paths; record fields, filenames, and revisions are validated. This improves change locality and path safety without claiming a runtime gain.
- `/api/dialogues` filtering, search, and pagination now live in `app/dialogue_query.py`; the endpoint still supplies current server dependencies, state, caches, and response construction. The module does not read global state and is tested for manifest order, filter combinations, Polish text overrides, trigram-index results, and empty pages. This improves separation without claiming a runtime gain.
- Suggested sample text uses a bounded LRU cache keyed by speaker, ordered segment speakers, and exact effective Polish text. Saved text overrides therefore produce a new cache key. Package eligibility is computed once and shared by character counters and totals. For 480 characters, a warm profiled `_characters_data` call fell from 0.925 s to 0.510 s, with calls dropping from 1.76M to 0.72M. This is directional profiler data, not an HTTP benchmark.
- The dialogue view no longer waits for the full audio library to load on startup. The library loads when its tab becomes active.
- The roster renders its first 80 characters and a “Show more” button appends the next chunk. Search and filters still cover the entire roster. The current view contained 964 entries; the initial render now creates at most 80 character cards, 91.7% fewer roster cards. A UI test covers chunking, loading more, and finding a character beyond the first chunk.
- Chromium measurement on a synthetic 964-entry roster (median of 7 renders in the same view): rendering 80 cards took 11.1 ms; rendering all 964 took 122.2 ms. That is about 91% less time for the initial render. This measures JS and DOM rendering, not full HTTP response time or app startup.
- HTTP responses with compressible content types use GZipMiddleware from 1 KiB; this includes JSON and textual UI assets. Starlette 1.10.0 skips audio, SSE, and `206` responses, preserving original bytes for playback and byte ranges. The local FastAPI TestClient confirmed a 95.9% smaller roster response and an 88.1% smaller dialogue page. `Vary: Accept-Encoding` keeps caches from mixing compressed and identity responses.
- Startup and routine summary refreshes omit the model-version catalog. The package tab loads counts when opened and refreshes them after completed generation while visible. A request sequence guard prevents late responses from replacing newer model counts.
- The dialogue manifest is rebuilt only when its input fingerprint changes, and output files are replaced atomically.

The initial UI now defers the audio library and package-readiness work until their tabs are opened. Engines, models, inference settings, and audio generation code were not changed.

The first view was also measured through a live Uvicorn server and Chrome. This does not include launcher stages before Uvicorn (configuration, model-cache migration, manifest validation) or view changes after switching tabs. Those paths and longer-session interactions still need separate measurements.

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
