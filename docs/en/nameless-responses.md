# Nameless One responses

The **Nameless One** view is a separate catalog of player replies, opened from the **Dialogues** panel. It is not a top-level studio tab. The app reads player-choice transitions from local game DLG files and Polish and English text from the TLK files. It retains StrRef, dialogue context, speaker, conditions and transition variants. The catalog is built from the installed game and can differ between installations.

## Set up the voice

1. In the Nameless One view, choose a voice sample from the game resources or upload a WAV, OGG or FLAC file.
2. Listen and save an exact transcript. You can ask local Whisper for a suggestion, then edit and save the recognized text.
3. Select the synthesis engine in the audio runtime panel. The Nameless One voice profile and transcript are separate from the Narrator and NPC profiles.
4. If the active reference has no transcript, generation automatically runs local Whisper, saves the recognized text to the profile and only then starts synthesis. Whisper and TTS share the GPU, so the app unloads a loaded TTS model before transcription. If local ASR is unavailable or no transcript can be recognized, generation stops with an error.

## Browse and generate

Filter the catalog by text/StrRef, speaker, dialogue code, speech structure, manual voice assignment and active-engine Polish audio status. “No audio” means there is no saved version for the active engine; “Outdated” means a version is saved but its text, voice, or routing differs from the current plan; “Has audio” includes both states when a version is saved. “Awaiting approval” and “Approved” apply to versions matching the current voice plan. “Unassigned” means no manual voice choice; automatic quote routing still applies. The list is paginated; select the current page, all eligible results matching the filters, or eligible results with or without audio and without a manual voice assignment. Dialogue codes are linked to DLG resources from the voice manifest to show the conversation partner as context, not as proof of who speaks the selected option. Uncertain replies remain excluded by default. After manual review, the user can explicitly include a reply even when the DLG speaker could not be identified. Text shared with an NPC line and text containing game variables remain blocked.

The **Speech structure** filter shows only mixed lines, narration without quotation marks, or quoted speech. The Narrator always reads text outside quotation marks. In mixed lines, the Nameless One reads quoted speech by default. Each card lets you choose the Nameless One or another character for quoted speech; the **Other character** field searches the full cast. Changing the voice keeps older audio available for playback but requires regeneration before approval and export.

Generate one reply or a selection. The queue runs sequentially and can be cancelled in the job panel. Each result is a separate version associated with the active engine; generation does not approve the audio. Each response row lets you play, approve/revoke approval, or delete a version. The bulk approval action approves the newest existing active-engine version for each selected response and reports entries skipped because they lack audio. You can also select multiple files on a page for bulk deletion. Deletion affects generated files only, not the game's source recordings. Approval applies to a specific response version and engine.

## Export responses

The **Export to mod** section downloads a quick WeiDU ZIP with current approved replies for the selected engine. In **Build mod**, choose **Standalone mod · Nameless One** to create a `PST_Nameless` release with its own version, installer and manifest. This archive contains only Nameless One responses, and readiness depends only on current approved Nameless One audio for the selected source. Export skips versions that are stale against the text, voice or delivery direction, and responses that are not eligible for synthesis. Audio resource names are checked for collisions with game resources.

## In-game response playback

The **Nameless One responses** component installs `M_PNCLK.lua` and routes reply clicks through a `UI.MENU` wrapper. Each approved `PN<hexadecimal STRREF>.WAV` is selected by the exact `dialogTable[row].marker`. The wrapper forwards the reply to the game and then calls `Infinity_PlaySound` for the matching ResRef. Reply audio is not attached to TLK, avoiding a second playback path; NPC lines remain associated with TLK sounds through WeiDU. The `>` preview button uses the same STRREF-to-ResRef map. This change is included in full releases, standalone Nameless One releases, and quick response exports.

## Optional in-game speaker buttons

Speaker buttons (`>`) are included by default in new full releases and Nameless One releases. Each button previews the response recording before it is selected. Normal selection plays the matching ResRef after the engine processes the reply click. The button can be disabled in the release builder. It requires the Nameless One responses component (component 4 in the full package, component 0 in the standalone package) and a compatible `UI.MENU`.

A separate **Dialogue STRREF switch** component adds **STRREF +** and **STRREF −** buttons to the dialogue window. They call the engine's `C:StrrefOn()`/`C:StrrefOff()` functions to immediately toggle numbers for NPC lines and Nameless One replies. `SetPrivateProfileString` preserves the choice when the game closes. It works while a dialogue window is open; it is not a global shortcut available on every screen. The component can be included in character-only, Nameless One-only or full releases.

I checked the local PST:EE installation. `M_PNCLK.lua` contains an exact map of 43,056 STRREFs to audio resources, and the files exist and match the TLK entries. The installed click wrapper forwards the reply to the game but does not play the mapped ResRef; the installed `UI.MENU` also lacks the `>` preview button. The changes require a new ZIP and reinstallation; the game folder is not modified here.

## API

See the [API reference](api-reference.md) for routes and parameters. Catalog, generation, approval, deletion and export endpoints use the `/api/nameless/` prefix. Generation jobs use the shared `/api/generation/{job_id}` and `/cancel` routes.
