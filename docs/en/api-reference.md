# Voice Studio API reference

The API serves the local interface and development tools. Examples assume the server is running at http://127.0.0.1:8765. FastAPI Swagger UI, ReDoc and OpenAPI endpoints are disabled. The server binds to loopback. POST, PUT, PATCH and DELETE require a matching local Origin header.

## Conventions

- JSON requests and responses use UTF-8.
- `line_id` identifies a manifest dialogue. `strref` identifies a TLK entry that several dialogues may share.
- `speaker_id` is a stable character ID. Special profiles are `narrator` and `nameless` (the Nameless One).
- Errors return an HTTP status and usually `{"detail":"..."}`. Common statuses include 400 for invalid input, 403 for a nonlocal Origin, 404 for unknown resources, 409 for state conflicts and 413 for oversized files.
- Long-running jobs return an ID. The client polls a separate endpoint for status.

## Project and models

| Method and path | Purpose |
| --- | --- |
| `GET /api/summary` | Dialogue, character, audio, approval, selection, missing-text and group counts. `include_model_counts=false` skips the expensive model-version catalog; fetch full counts from `/api/audio/model-versions`. |
| `GET /api/report` | Manifest report and StrRef/ResRef conflicts, when available. |
| `GET /api/revoiced/coverage?scope=all&group=all&compatibility=all&page=1&page_size=50&q=` | Paginated PST Revoiced EN2 comparison against the TLKs and project manifest. Group: `all`, `dialogue`, `restored_dialogue`, `examine`, `journal`, `quest`, `biography`, `bestiary`, `item`, `spell`, `other`, `unclassified`. Categories for entries outside DLG are saved in project state. `polish_audio` contains EN2 samples and active project library recordings matched by STRREF, with a `source_kind` and playback URL. |
| `GET /api/revoiced/{strref}/audio` | Plays the validated EN2 WAV file for a STRREF entry. |
| `POST /api/revoiced/{strref}/category` | Sets the category for an entry outside DLG. JSON: `{"category":"journal"}`. |
| `POST /api/revoiced/{strref}/polish-audio` | Generates Polish audio under the STRREF using the selected voice profile and engine. JSON: `{"speaker_id":"dakkon","text":"Polish text"}`. The file is added to the voice sample list and can be previewed from the EN2 report. |
| `GET /api/runtime` | Model, device, memory and generation statistics. |
| `GET /api/local-models` | Read-only catalog of VoxCPM2, Reverb-TTS, OmniVoice, Drama 3 variants and Whisper, including model and cache roots. Does not load weights. |
| `POST /api/local-models/{model_id}/install` | Starts installation of a local model. |
| `POST /api/local-models/{model_id}/install/cancel` | Cancels installation. |
| `POST /api/local-models/{model_id}/validate` | Validates local model files. |
| `GET /api/local-models/install` | Installation status. |
| `POST /api/local-models/drama3-w4a8/move` | Starts an asynchronous move of W4A8 weights and codec. JSON: `{"destination_root":"<existing folder>"}`. The model must be unloaded and other jobs idle. Returns a job ID. |
| `GET /api/local-models/drama3-w4a8/move/{job_id}` | Returns stage, percentage, current file, processed bytes, result or move error. `{job_id}` comes from the POST response. |
| `DELETE /api/local-models/{model_id}` | Removes managed VoxCPM2, Reverb-TTS, Whisper or Drama 3 Q3/Q4 weights after confirming the path/repository. W4A8 is not removed through this route. Blocks removal of an engine in use. |
| `GET /api/server/logs?limit=50` | Recent generation logs, with a limit of 1–100. |
| `GET /api/voice-settings/quality` | Global quality step count. |
| `PUT /api/voice-settings/quality` | Sets integer `inference_steps` from 4 to 50. Rejects changes during generation. |
| `GET /api/audio/settings` | Default output `format`, `quality` and `sample_rate`. |
| `PUT /api/audio/settings` | Sets output format (wav, flac, ogg), quality (compact, balanced, high) and sample rate (source, 22050, 24000, 32000, 48000). |
| `PUT /api/model/engine` | Selects `engine_id` from the available TTS engines. |
| `POST /api/model/load` | Starts loading the selected engine. |
| `DELETE /api/model` | Releases the model from GPU memory when no job is active. |

## Model installation and adapters

| Method and path | Purpose |
| --- | --- |
| `GET /api/omnivoice/model` | OmniVoice weight status, path, revision, size, free space and installation progress. |
| `POST /api/omnivoice/model/install` | Installs dependencies in `.tools/venvs/omnivoice/` and downloads the pinned snapshot to `models/tts/omnivoice/`. |
| `POST /api/omnivoice/model/cancel` | Cancels installation, retaining downloaded files for validation or retry. |
| `POST /api/omnivoice/model/validate` | Validates manually placed weights. |
| `POST /api/omnivoice/model/open-folder` | Opens the managed weight directory locally. |
| `DELETE /api/omnivoice/model` | Requires `{"confirm_path":"<exact path from GET>"}`. Unloads OmniVoice and removes weights, preserving the Python environment. |
| `GET /api/omnivoice/adapters` | Lists LoRA adapters and the active selection. |
| `POST /api/omnivoice/adapters/import` | Multipart `name` and ZIP file up to 128 MB. Imports only `adapter_config.json` and `adapter_model.safetensors`. |
| `PUT /api/omnivoice/adapters/active` | Sets `{"adapter_id":"name"}` or null for the base model. OmniVoice must be unloaded. |
| `DELETE /api/omnivoice/adapters/{adapter_id}` | Requires `{"confirm_id":"name"}`. Cannot remove the active adapter or remove adapters while OmniVoice is running. |
| `GET /api/voxcpm2/adapters` | Lists VoxCPM2 adapters and the active selection. |
| `POST /api/voxcpm2/adapters/import` | Imports a ZIP using multipart `name` and `file`, up to 512 MB. Requires complete VoxCPM2 weights. |
| `PUT /api/voxcpm2/adapters/active` | Sets `adapter_id` or null for the base model. Unload VoxCPM2 first. |
| `DELETE /api/voxcpm2/adapters/{adapter_id}` | Removes an inactive adapter after confirming its ID. |
| `GET /api/drama3/settings`, `PUT /api/drama3/settings` | Reads or saves Drama 3 settings. |

## Characters and dialogues

| Method and path | Parameters / body | Purpose |
| --- | --- | --- |
| `GET /api/characters` | — | Characters with counts, voice profiles, samples and reference audits. |
| `GET /api/characters/localized-names` | — | Available Polish character names from the local TLK. |
| `GET /api/characters/roster` | — | Lightweight roster with counts and a short reference status; omits profile details and samples for faster startup views. |
| `GET /api/characters/roster/progress` | — | Streaming lightweight roster endpoint with progress while the audio status index is built. |
| `GET /api/dialogues` | `speaker_id`, `group_id`, `q`, `missing_only`, `hide_polish_audio`, `long_resref_only`, `audio_status`, `page`, `page_size` | Paginated dialogues. `q=STRREF 5` or `q=5` matches the exact STRREF. Audio status is review or approved. Page size is 1–100, default 35. Returns items, total and pages. |
| `PUT /api/dialogues/{line_id}/translation` | `{"text":"..."}` or `{"excluded":true}` | Saves text for the StrRef or excludes/restores it in the package. Text must be nonempty, not a placeholder, and at most 4000 characters. |
| `PUT /api/dialogues/{line_id}/acting-direction` | `segment_index`, `intent`, `delivery`, optional `custom_instruction` | Saves performance direction for a dialogue segment. |
| `PUT /api/selection` | `{"ids":["..."],"selected":true}` or `{"speaker_id":"dakkon","selected":true}` | Selects or deselects individual lines or eligible lines for a character. Returns selection counts and skipped items. |
| `PUT /api/selection/without-audio` | Dialogue filters: speaker, group, query, missing text, long ResRef and audio status | Selects matching lines without Polish audio. |
| `DELETE /api/selection` | — | Clears all selections. |

## Nameless One responses

This view uses a separate catalog of player choices parsed from game DLG files. Dialogue codes are linked to DLG resources from the voice manifest to show the conversation partner as context, not as proof of who speaks the selected option. Uncertain replies remain excluded by default; a user can explicitly include one after review when a context match exists. Text shared with an NPC or containing variables remains blocked. The voice profile and reference transcripts also use the general `/api/voices/nameless/...` routes documented below.

| Method and path | Parameters / body | Purpose |
| --- | --- | --- |
| `GET /api/nameless/responses` | `query`, `speaker`, `dialogue`, `status`, `structure`, `assignment`, `offset`, `limit` | Paginated catalog; every item includes `strref` and its assigned `resref`, `PN` plus the six-digit hexadecimal STRREF. `structure` is `all`, `mixed`, `narration` or `quoted`; `assignment` is `all`, `unassigned` or `assigned` for manual speaker choices. Status is `all`, `missing`, `has_audio`, `outdated`, `review`, `approved` or `uncertain`, limit 1–100 (default 50). `missing` has no saved version for the active engine; `outdated` has a saved version with stale text/voice/routing; `has_audio` includes both states when an active-engine version is saved. `review` and `approved` refer to the current voice plan. |
| `GET /api/nameless/selectable-refs` | Same filters, without pagination | Returns eligible StrRefs under the current filters; `has_audio` also includes saved outdated versions from the active engine, while `outdated` selects only stale versions. |
| `GET /api/nameless/audio-files` | Same filters, without pagination; `format`: `all`, `has_ogg` or `missing_ogg` | Returns WAV versions with OGG availability, freshness, active engine and approval metadata. |
| `GET /api/nameless/reviewable-refs` | Same filters, without pagination | Returns uncertain replies or replies shared with an NPC that contain no variables, for bulk manual attribution. |
| `PUT /api/nameless/attribution` | `{"strrefs":[706,...],"include":true}`; max. 50,000 | Bulk includes selected uncertain or NPC-shared replies; game variables remain blocked. Returns updated/skipped counts. |
| `PUT /api/nameless/attribution/{strref}` | `{"include":true}` or `false` | Manually includes or excludes an uncertain or NPC-shared reply. Game variables remain blocked. |
| `PUT /api/nameless/voice/{strref}` | `{"speaker_id":"auto"}` or a voice ID | Sets the voice for quoted speech. The Narrator always reads text outside quotation marks; quoted speech defaults to the Nameless One. Changing the plan invalidates approval of older audio. |
| `GET /api/nameless/samples` | — | Game voice samples available for the Nameless One profile. |
| `GET /api/nameless/summary` | — | Response totals and generated/approved counts by engine. |
| `PUT /api/nameless/direction/{strref}` | `intent`, `delivery`, optional `custom_instruction` | Saves per-response emotion and delivery direction. |
| `POST /api/nameless/generate/{strref}` | — | Starts generation for one response. |
| `POST /api/nameless/generate` | `{"strrefs":[706, ...]}` | Starts sequential generation for a list. Returns `job_id`; common `/api/generation/{job_id}` and `/cancel` routes provide progress and cancellation. |
| `GET /api/nameless/audio/{strref}/{version}` | `format`: `preferred`, `wav` or `ogg`; optional `Range` header | Plays one version or requested format. `preferred` chooses a current OGG when available, otherwise WAV. |
| `PUT /api/nameless/review/{strref}/{version}` | `{"approved":true}` or `false` | Approves or revokes a version. A version from an older voice routing plan cannot be approved. |
| `PUT /api/nameless/review` | `{"strrefs":[706,...],"approved":true}` or `{"items":[{"strref":706,"version":"<32 hex chars>"}],"approved":true}`; max. 50,000 | Bulk approves current recordings for the active engine. `items` identifies exact versions from the library; for duplicate STRREFs, the last selected version is used. Returns updated/skipped counts. |
| `DELETE /api/nameless/audio` | `{"items":[{"strref":706,"version":"<32 hex chars>"}]}`; 1–250 items | Removes selected generated WAV versions and their OGG sidecars; game source recordings remain untouched. Blocked while project jobs are active. |
| `GET /api/nameless/export` | `audio_source` engine ID | Downloads a standalone WeiDU ZIP with current approved versions for the selected engine. |

If the active Nameless One reference has no transcript, generation first runs local Whisper and saves the recognized text to the profile; only then does the TTS engine start. The local ASR model must be installed.

## Pronunciation

| Method and path | Purpose |
| --- | --- |
| `GET /api/polish-lexicon` | Returns the Polish pronunciation lexicon. |
| `GET /api/pronunciation-rules` | Lists rules, optionally filtered by `speaker_id`. |
| `POST /api/pronunciation-rules` | Adds `term`, `spoken_as` and optional `speaker_id`. Terms are limited to 120 characters and spoken forms to 160, on one line without control tags. |
| `DELETE /api/pronunciation-rules/{rule_id}` | Deletes a rule. |
| `POST /api/pronunciation-preview` | Returns source and speech text for `text` and optional `speaker_id`. |
| `GET /api/dialogues/{line_id}/tts-preview` | Shows the text prepared for synthesis. |

## Voice profiles and library

| Method and path | Parameters / body | Purpose |
| --- | --- | --- |
| `GET /api/voices/{speaker_id}` | — | Returns the profile and active reference for a character or narrator. |
| `POST /api/voices/{speaker_id}/transcript/suggest` | — | Uses local Whisper to suggest a reference transcript without saving it. The user listens, edits and saves separately. |
| `PUT /api/voices/{speaker_id}/reference` | `line_id` or `filename`, optional `transcript`, `reference_language` and profile settings | Activates a mod reference or saved file. |
| `GET /api/voices/{speaker_id}/reference-options` | `include_all`, `query`, `offset`, `limit` | Recommended references or full catalog when include_all is true or for the narrator. Limit 1–100. |
| `GET /api/voices/{speaker_id}/reference-audio` | `query`, `offset`, `limit` | Searches and pages through source mod recordings. |
| `POST /api/voices/{speaker_id}/upload` | Multipart `file`, `transcript`, `reference_language` and voice parameters | Saves a WAV, OGG or FLAC as an active reference, up to 50 MB. |
| `POST /api/voices/{speaker_id}/samples/import` | Multipart `file`, optional `sample_name`, `activate`, `transcript`, `reference_language` | Imports a library sample as WAV. Setting activate to true also activates it. |
| `POST /api/voices/{speaker_id}/samples` | `text`, optional `preview` and voice parameters | Generates and saves a sample. Preview uses fewer steps. |
| `POST /api/voices/{speaker_id}/samples/current` | — | Saves the active reference as a library sample when eligible. |
| `POST /api/voices/{speaker_id}/samples/{sample_id}/activate` | — | Activates a library sample. |
| `POST /api/voices/{speaker_id}/samples/assign` | `source_speaker_id`, `sample_id` | Assigns another character's sample without copying audio or changing the recipient's settings. |
| `PUT /api/voices/{speaker_id}/samples/{sample_id}/transcript` | Transcript fields | Updates a saved sample's transcript. |
| `DELETE /api/voices/{speaker_id}/samples/{sample_id}` | — | Removes a sample and attempts file cleanup. Returns 409 if any profile uses it. Cleanup problems return `cleanup_warning`. |
| `GET /api/voices/{speaker_id}/samples/{sample_id}/audio` | Optional Range header | Plays a library sample. |
| `PUT /api/voices/{speaker_id}/settings` | Voice settings including mode, accent, pitch, timbre, style, inference_steps, cfg_value and retry | Saves the character profile. |
| `POST /api/voices/{speaker_id}/trim` | `start_seconds`, `end_seconds`, optional `source_line_id`, `transcript` and settings | Creates a WAV sample from a 1–30 second excerpt. |

For a mod reference, use `{"line_id":"<line-id>","transcript":"Exact spoken text","reference_language":"en"}`. Reference language must match the recording. Reverb-TTS requires an exact transcript.

## Review and playback

| Method and path | Parameters / body | Purpose |
| --- | --- | --- |
| `PUT /api/review/{line_id}` | `{"approved":true}` or false | Approves or revokes approval of the current audio. Cannot approve missing or generating audio. |
| `POST /api/review/bulk` | `{"scope":"selected"}` or speaker/group scope with corresponding ID | Approves eligible saved audio. Missing, stale and generating files are skipped. |
| `GET /api/media/original/{line_id}` | Optional Range header | Plays source mod audio. |
| `GET /api/media/generated/{line_id}` | Optional Range header | Plays the selected audio with the matching WAV, FLAC or OGG Content-Type. |
| `POST /api/audio/{line_id}/quality-check` | — | Runs local Whisper on saved audio and returns WER/CER, text differences, signal warnings and SHA-256. The first request may wait for model loading. Limits are 16 MB, 60 seconds and 48 kHz. Only one check runs at a time. Reports do not approve or replace audio. |
| `GET /api/media/voice/{speaker_id}` | Optional Range header | Plays the active voice reference. |

## Model-specific recordings

| Method and path | Purpose |
| --- | --- |
| `GET /api/audio/model-versions` | Returns per-model saved and approved counts and generation versions. |
| `GET /api/dialogues/{line_id}/model-audio` | Returns the latest recordings by model for a dialogue. |
| `GET /api/dialogues/{line_id}/model-audio/{engine}` | Plays a model recording. Optional `version` selects a specific version. |
| `PUT /api/dialogues/{line_id}/model-audio/{engine}/review` | Sets `{"version":"<id>","approved":true}` or false for a specific version. |

## Audio library and conversion

| Method and path | Parameters / body | Purpose |
| --- | --- | --- |
| `GET /api/voice-library/local-files` | — | Lists WAV files directly in `models/voices` with inferred owner, label, users, duration and import status. Does not scan subdirectories or symlinks. |
| `GET /api/voice-library/local-files/{filename}/audio` | Optional Range header | Plays a safe filename in the local voice directory. |
| `PUT /api/voice-library/local-files/{filename}/name` | `{"name":"<name>"}`, 1–120 characters | Saves a display label without renaming the WAV. |
| `DELETE /api/voice-library/local-files/{filename}` | — | Removes the source WAV unless active. Imported copies remain. |
| `POST /api/voice-library/local-files/import` | `{"filenames":["<file.wav>"]}`, 1–100 names | Copies WAVs into character libraries based on filename. Leaves source and active profiles unchanged, skips existing imports and returns per-file results. Normalized batch limit is 500 MB. |
| `GET /api/audio/library` | `page`, `page_size` (1–200), optional speaker, group, query, `format`, `sort` and `scan_id` | Pages through generated dialogues and variants. Format is wav, flac or ogg. Sort is default, format_asc or format_desc. Format filtering considers all saved variants. |
| `GET /api/audio/library/progress/{scan_id}` | — | Returns scan progress for the supplied scan ID. |
| `GET /api/audio/library/selection` | Optional speaker, group, query, `format`, `exclude_format` | Returns matching recording IDs. Conversion still uses active files. |
| `POST /api/audio/{line_id}/active` | `{"filename":"<saved-variant>"}` | Activates a saved variant belonging to the dialogue. |
| `POST /api/audio/versions/deletions` | `{"items":[{"line_id":"...","filename":"..."}]}`, 1–20,000 items | Starts asynchronous deletion of inactive variants. Active files are protected. Returns job ID and total. |
| `GET /api/audio/versions/deletions/active` | — | Active deletion job or null. |
| `GET /api/audio/versions/deletions/{job_id}` | — | State, completed, total, deleted, failed, recovered bytes and recent errors. |
| `POST /api/audio/versions/selections` | Empty JSON object | Starts a project-wide inactive-variant scan. Returns job ID and dialogue count. |
| `GET /api/audio/versions/selections/active` | — | Active scan or null. |
| `GET /api/audio/versions/selections/{job_id}` | — | Scan counts and, on completion, items with line_id, filename and size_bytes. |
| `POST /api/audio/conversions` | Scope selected, speaker, group, project or `nameless_selected`; latter accepts `nameless_items` entries `{strref, version}`; profile; mode variant or replace | Starts conversion. `nameless_selected` creates missing or stale OGG files for selected Nameless One versions. Variant activates a new file, replace retains the previous file as a variant. Missing and silent lines are skipped. |
| `GET /api/audio/conversions/{job_id}` | — | Progress, skipped and failed counts, input/output bytes and limited errors. |
| `POST /api/audio/conversions/{job_id}/cancel` | — | Stops after the current file. |

Conversion, scan and deletion job status is held in process memory. Input audio is limited to 32 MB and five minutes. Scanning and deletion cannot run alongside generation, conversion or package building.

## Generation

| Method and path | Purpose |
| --- | --- |
| `POST /api/generation` | Starts generation with optional `{"ids":["line-id"]}`. An empty or omitted list uses the current selection. Returns job ID and count. |
| `GET /api/generation/active` | Returns the active job or `{"job":null}`. |
| `GET /api/generation/{job_id}` | Returns state, completed, total, failed, current item, remaining items, elapsed time, ETA and token counts. |
| `POST /api/generation/{job_id}/cancel` | Requests cancellation. The state may be cancelling while the current unfinished dialogue is discarded. |

States include queued, running, cancelling, completed, completed_with_errors, failed and cancelled. Generation status is held in server memory.

## Package export

| Method and path | Purpose |
| --- | --- |
| `GET /api/package/readiness` | Returns readiness, included/excluded counts and blocker codes. For the full scope it also returns `revoiced_included`, `revoiced_read_aloud` and `native_runtime_included` for approved EN2 entries. Read-aloud blocks packaging when the runtime or its GPL/source notices are not staged. `audio_source` selects audio; `include_weidu_exe` controls whether local WeiDU and the built graphical launcher are required. |
| `GET /api/package/readiness/progress` | Streams readiness progress for the selected audio source and installer option. |
| `GET /api/package/releases` | Local full-release and update history, including ZIP, manifest and manifest-declared file availability status. |
| `DELETE /api/package/releases/{release_id}` | Removes a release history entry and its generated ZIP archive. The UI asks for confirmation; archive names are restricted to the managed package folder. |
| `GET /api/package/jobs` | Lists package jobs. |
| `POST /api/package/build` | Starts a versioned build when ready. Returns job ID and total. |
| `GET /api/package/build/{job_id}` | Stage, main dialogue count, `nameless_completed` / `nameless_total`, current StrRef and up to 80 log events. Completed jobs include download URL and SHA-256. |
| `POST /api/package/build/{job_id}/cancel` | Requests cancellation. |
| `DELETE /api/package/build/{job_id}` | Removes an eligible terminal job. |
| `GET /api/package/download/{filename}` | Downloads a completed ZIP using an application-generated filename. |

Build JSON example: `{"version":"1.2.3","package_scope":"full","release_type":"full","base_release_id":null,"notes":"Changes","audio_source":"active","nameless_preview":false,"game_strref_toggle":true,"include_weidu_exe":false}`. `package_scope` can be `full` (characters and Nameless One), `characters` (characters only), or `nameless` (Nameless One only). Character scopes use separate WeiDU IDs (`PST_PL_Voices` and `PST_PL_Characters`); Nameless One has its own (`PST_Nameless`). `nameless` cannot be an update, and updates must use a base release from the same scope. The source can be active, an engine ID, or `engine:version_id` from the model catalog. The Nameless One responses component always patches response clicks in `UI.MENU` and maps each response STRREF directly to a `PN` plus six-digit hexadecimal ResRef; it does not search by text. `nameless_preview:true` adds the experimental choice-menu `>` preview button in the full or standalone Nameless One scope and requires eligible, approved Nameless One audio and a compatible `UI.MENU`. `game_strref_toggle` defaults to `true` and adds a separate component with `STRREF +`/`STRREF −` buttons to the dialogue window, toggling NPC and Nameless One numbers through `C:StrrefOn()`/`C:StrrefOff()`. `include_weidu_exe` defaults to `true`; the package then contains `PST_Voices_Launcher.exe` and `launcher-manifest.json`, and readiness requires local WeiDU plus the built launcher. Set it to `false` to omit the executable and include WeiDU installation instructions and the official download link in README. Readiness is evaluated for the selected scope, source and installer option; `/api/package/readiness` accepts the same `package_scope`, `audio_source` and `include_weidu_exe` parameters. Approved model audio must match the current text. Versions use X.Y.Z; auto-numbering is separate per scope and the version can be set manually. An update requires a higher version and a base release from the same scope. An update is a complete package, not a delta. Archives and history remain in `generated/packages/`. Each ZIP contains its own `release-manifest.json` with metadata and SHA-256 checksums. Building never installs files into the game.

## PowerShell examples

```powershell
$base = "http://127.0.0.1:8765"
Invoke-RestMethod "$base/api/summary"
Invoke-RestMethod "$base/api/package/readiness"
```

Mutating requests outside the browser must include the matching local Origin:

```powershell
$headers = @{ Origin = $base }
Invoke-RestMethod "$base/api/selection" -Method Put -Headers $headers `
  -ContentType "application/json" -Body '{"ids":["<line-id>"],"selected":true}'
```

Read the line ID from `GET /api/dialogues`. The angle-bracketed value is a placeholder.
