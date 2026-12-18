# Local Polish voice studio

The [application guide](application.md) covers architecture, installation, security and API usage. The [API reference](api-reference.md) lists routes and request formats.

The studio joins 480 TRA files from the English mod with text sharing the same StrRefs in the local `pl_PL/dialog.tlk`. The dialogue manifest and report are generated under Git-ignored `manifests/generated/`. Game text and audio paths are not committed to the repository.

## Startup

From PowerShell in the project directory:

```powershell
.\scripts\run_voice_studio.ps1
```

Open `http://127.0.0.1:8765`. The server listens only on loopback. It requires the `.venv-voices` environment described in the main README, local EN mod sources and a game installation with Polish `dialog.tlk`.

## Data flow

- `scripts/build_dialogue_manifest.py` parses `@StrRef = ~text~ [ResRef]` definitions, reads TLK V1 (UTF-8 first, then Windows-1250 for invalid sequences), indexes response StrRefs from KEY/BIFF/DLG files and checks audio in the group specified by the WeiDU component.
- `manifests/generated/dialogues.json` contains the mod's English text, Polish game text, character, component, StrRef, ResRef and relative audio path. `dialogues-report.json` lists missing entries and StrRefs with multiple ResRefs.
- `app/server.py` serves the manifest, local audio with HTTP Range support, selections, character samples, the selected synthesis engine queue, text corrections, exclusions, package readiness and WeiDU archive building. Available TTS engines are VoxCPM2, Reverb-TTS, OmniVoice, Drama 3 Q3/Q4 GGUF and Drama 3 W4A8 in a separate ComfyUI/PyTorch runtime. Voice samples generated in the panel go to `generated/voice-samples/`. They do not replace the active sample until the user listens and selects one.
- `web/` contains the interface without external services. Uploaded references go to the ignored `models/voices/` directory, working state to `manifests/generated/studio-state.json`, and TTS output to the ignored `generated/audio/` directory.
- The Nameless One view uses a separate DLG/TLK parser in `app/player_responses.py`. It stores audio versions and reviews separately from NPC dialogue. The package builder can optionally add an experimental WeiDU component that patches `UI.MENU` to preview a reply before selection; actual playback in PST:EE still needs verification on a separate game copy. See the [Nameless One response guide](nameless-responses.md).
- For each character, the default reference is selected from a clean quoted utterance by that character in the EN mod, when available. The interface classifies it from the source text as clean dialogue, short speech, mixed narration or no detected character speech. Preview and select another clean utterance or upload a WAV, OGG or FLAC file. Text classification cannot confirm voice identity acoustically. Listen to the reference.
- The narrator profile lets you browse all mod recordings, search by character, StrRef, ResRef or text, preview them and select a timbre reference. The chosen recording still contains the source character's voice. It is not an original narrator voice. You can also trim a clean excerpt before saving it as a reference.
- When a recording contains both narration and character speech, the settings panel lets you preview a range, enter start and end times in seconds and save the excerpt as a new reference. The excerpt lasts 1–30 seconds and is saved as a separate PCM WAV. The source remains unchanged. You may add a transcript of the excerpt.
- The default “Control Polish pronunciation and preserve timbre” mode passes reference audio to VoxCPM2 without its English transcript. The voice instruction requests natural Polish pronunciation. Users can describe pitch, timbre and style. In “Faithfully reproduce audio and transcript” mode the model also receives the reference text. This may preserve expression more closely, but English source text can reinforce English pronunciation.
- “Generate voice sample” creates Polish audio from the sample text and current character reference. Preview candidates, activate one as the new sample or delete it with its local audio file. Deleting a candidate leaves the active reference unchanged. The activated sample's Polish text is saved as its transcript.
- Pitch, timbre and accent instructions guide VoxCPM2 through prompts. They do not directly correct the signal and may produce different results across attempts. They cannot guarantee complete accent removal. Listen to several samples before generating the entire cast.
- Generation saves PCM WAV for review. During package compilation, the local `soundfile` and `scipy` libraries convert files to mono Ogg Vorbis at 22.05 kHz with the `.WAV` extension, matching the English mod assets.

## Source contents for this installation

The manifest built on December 8, 2026 contains 14,404 lines for 480 characters, including 2,401 companion lines, 749 major NPC lines, 1,284 side NPC lines and 9,970 minor NPC lines. All entries have a ResRef and an existing source recording. In the Polish TLK, 78 canonical StrRefs have placeholder text. These include 69 `.`, seven `[no text]`, one `NULL NODE` and one `(.)`. Forty-three entries marked in the English mod as Null/Empty/Blank node, NULL or no text retain a period and receive a valid Ogg Vorbis file containing 0.1 seconds of silence. They do not enter TTS. The rest require Polish text or explicit exclusion.

The 21 StrRefs with multiple ResRefs are resolved using the last `STRING_SET` in component `BEGIN @4` of the EN mod. The report includes candidates, the selected mapping and game DLG resources. See the [mapping audit](research-weidu-audio-packaging.md).

Two original EN mod ResRefs exceed the eight-character limit, `HA106497V` and `VH106513V`. The “Long ResRefs” filter shows them. The card retains the source name and displays the explicit mapping used in the Polish package, `HA106497` and `VH106513`. The compiler uses the same eight-character name in the TRA brackets and WAV filename so the installed TLK entry points to an existing audio resource. Unknown long ResRefs block compilation until an explicit mapping is added. This fixes the Polish package and leaves the EN source package unchanged.

Supplemental translations and silence markers are tracked in `translations/pl_PL/dialogue-overrides.json`. It contains 35 Polish translations for missing text and 43 period entries marked as silence. It does not modify the game's binary `pl_PL/dialog.tlk`.

## Text and package building

- The panel displays source text from `pl_PL/dialog.tlk` and separately editable Polish working text. Saving applies to every occurrence of the StrRef and remains in Git-ignored local state.
- After selecting a character, “Select whole character” selects all canonical lines eligible for the package, regardless of page, search or filters. The same button changes to “Deselect character”. Missing text, excluded lines and silence entries are not selected for TTS.
- Whenever any lines are selected, “Clear selection” appears in the toolbar and clears selections across all pages. “Deselect page” applies only to the current page.
- In voice settings, the cast list shows the reference status for each character. The profile card shows the selected sample's classification, StrRef and ResRef, and lets you preview alternative clean lines from the English mod. If the mod has no clean line for a character, the application marks the reference for manual review.
- When no clean line is available, choose an existing recording as the active reference, preview it in “Trim a clean excerpt from this sample”, set the boundaries and save. The excerpt replaces the active reference while preserving the original audio. For faithful-reference generation, also enter the transcript of the trimmed words.
- The EN text audit of 480 automatically selected default references found 323 clean dialogues, 2 short dialogues, 24 mixed texts and 131 with no detected character speech. Selection prefers files lasting 5–30 seconds. Of the 480 files, 448 fall within that range. This classification uses text and duration and cannot confirm the actor by listening. Manually preview mixed and uncertain entries or replace them with a clean sample.
- The “Awaiting review” and “Approved” cards filter the dialogue list by recording status. Click an active card again to clear its filter. The awaiting-review count includes only current, unapproved Polish TTS audio. Pilot previews and silent empty nodes are excluded. Approval can also be revoked when an audio file has been manually deleted.
- “Missing Polish text” filters unresolved entries. Its editor shows an empty field with a hint. Enter Polish text and choose “Save Polish text”. The save applies to all occurrences of the StrRef and removes the line from the missing-text filter. Each entry can also be explicitly excluded.
- “Build package” is available when every included StrRef has text and current generated audio, ResRef mapping is valid and local WeiDU is available. The result is a ZIP in `generated/packages/` containing the installer, TP2, TRA for `pl_PL` and mono Ogg Vorbis at 22.05 kHz in `.WAV` files. Compilation does not install the mod into the game.

## Distribution

Manifests, extracted TLK text, source mod recordings, models and synthesis outputs remain local. The project tracks code and documentation. Before sharing a mod package, independently verify the rights to source materials, voice references and generated results.
