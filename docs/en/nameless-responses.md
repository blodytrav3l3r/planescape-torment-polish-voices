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

The **Nameless One responses** component installs `M_PNCLK.lua` and patches `worldScreen:OnDialogReplyClick` calls in `UI.MENU`. Audio is mapped by exact reply STRREF to `PN` plus its six-digit hexadecimal form (for example `65605` → `PN010045`). The row's `dialogTable[row].marker` is the value the engine passes to its original click handler, so duplicate text cannot select another reply's recording. On a normal click the script plays that ResRef through `Infinity_PlaySound` and then calls the original handler. NPC audio remains mapped by STRREF and ResRef through WeiDU components.

## Optional in-game speaker buttons

Speaker buttons (`>`) are included by default in new full releases and Nameless One releases. Each button previews the response recording before it is selected. It uses the same STRREF map as playback on a normal click and can be disabled in the release builder. It requires the Nameless One responses component (component 4 in the full package, component 0 in the standalone package) and a compatible `UI.MENU`.

A separate **Dialogue STRREF switch** component adds **STRREF +** and **STRREF −** buttons to the dialogue window. They call the engine's `C:StrrefOn()`/`C:StrrefOff()` functions to immediately toggle numbers for NPC lines and Nameless One replies. `SetPrivateProfileString` preserves the choice when the game closes. It works while a dialogue window is open; it is not a global shortcut available on every screen. The component can be included in character-only, Nameless One-only or full releases.

I checked the local PST:EE installation. Its `WeiDU.log` lists both the speaker and STRREF components, and `override/UI.MENU` contains both sets of buttons. The installed `M_PNCLK.lua` is older and maps replies by text, which can route identical lines to the wrong recording. Package-generator changes require building a new ZIP and reinstalling its components; the game folder is not modified here.

## API

See the [API reference](api-reference.md) for routes and parameters. Catalog, generation, approval, deletion and export endpoints use the `/api/nameless/` prefix. Generation jobs use the shared `/api/generation/{job_id}` and `/cancel` routes.
