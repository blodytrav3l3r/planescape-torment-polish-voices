# PST EE Forever: audio relevance to Voice Studio

## Findings

`pst-ee-forever` is a native plugin for Planescape: Torment: Enhanced Edition 3.2.2.0, 64-bit Windows. The README says it hooks the original executable and leaves the game's scripts and dialogue in use. Its audio features include raising simultaneous sound playback from 12 to 64 and reading examine text, journal and quest entries, biographies, bestiary entries, and item and spell descriptions aloud. Playback stops when the player moves on; a new line or dialogue cuts off the previous readout. [Project README](https://github.com/b5635/pst-ee-forever#and-more)

The README attributes dialogue voice files to the separate PST Revoiced EE mod. Forever adds read-aloud behavior for the other text categories and enables it when Revoiced EE is installed. It does not describe a TTS engine or new generated voices for the Nameless One or NPCs. [Voice-over section](https://github.com/b5635/pst-ee-forever#voice-over)

## Relevance to this project

- **Useful reference for in-game playback triggers:** journal entries, quest text, examine descriptions, and other non-dialogue text already have clear read-aloud events and interruption behavior in Forever. These are good integration requirements for any future game-side playback layer.
- **Useful reference for playback lifecycle:** stop the current readout when the player advances, opens a new dialogue, or otherwise changes context. The sound-channel increase may also matter if generated speech must coexist with effects and ambient audio.
- **Not a source of voice samples or a generation backend:** the project depends on PST Revoiced EE for spoken dialogue and describes no voice synthesis pipeline.
- **Not directly reusable as our current app integration:** Forever is a version-specific Windows DLL that hooks the game executable, while Voice Studio currently manages dialogue by StrRef, maps original audio through ResRef, and generates/reviews audio candidates. See [Polish voice mapping](../en/polskie-glosy.md) and [hybrid dubbing plan](../en/plan-hybrid-game-dubbing.md).

## Recommendation

The package builder creates an optional WeiDU component for approved, manually classified EN2 journal, quest, examine, biography, bestiary, item and spell audio. The upstream runtime resolves those screen recordings directly as `VT<decimal STRREF>.WAV` from `override`; they do not use `VV<STRREF>` or TLK `STRING_SET`. The builder now exports the read-aloud group with those exact names.

The user has authorized replacing the separate PST:EE Forever installation with an integrated solution and permits reusing the required source. The runtime is pinned to commit [`aa8c23988a1d93a314ab1ba0b7380cb2e1e50d4e`](https://github.com/b5635/pst-ee-forever/tree/aa8c23988a1d93a314ab1ba0b7380cb2e1e50d4e). The upstream repository is GPL-2.0-or-later. The package carries the full license text, a notice identifying the separately licensed runtime, a compressed archive of the complete corresponding source, and the exact source commit link. The root repository records the upstream path in `.gitmodules`; runtime binaries are built locally and are not checked into the app source.

The full release path packages the unmodified x64 runtime with a voice-only config, language strings and the WeiDU audio component. The launcher checks the exact supported executable SHA-256 before making changes, copies the runtime only when the read-aloud component is selected, backs up overwritten loader/config files, and restores them on uninstall. Runtime copy and WeiDU failures roll back the files changed by the attempt. The build script accepts only the pinned upstream commit and stages the complete source archive with the license notices. A pre-existing `version.dll` is preserved for restore, but another loader may conflict while this runtime is active. The app readiness endpoint blocks a read-aloud build unless the runtime and license/source notices are staged.

This cannot be implemented as only a label or WeiDU audio mapping: `src/modules/voice/text_voice.cpp` installs native engine/Lua bridges and a dynamic UI.MENU transform; `text_voice_lua.cpp` resolves the exact displayed entry; and `narration.cpp` manages sound channels, interruption and resume. The upstream README documents an MSVC 2019 x64/CMake build and PST:EE 3.2.2.0 compatibility. [Upstream source](https://github.com/b5635/pst-ee-forever/tree/main/src/modules/voice), [build and compatibility notes](https://github.com/b5635/pst-ee-forever#installing)

## Local implementation status and limitations

- The pinned source builds successfully in this workspace as `version.dll` and `pst_forever.dll`; the staged runtime currently contains 17 files, about 6.1 MB, including language strings and GPL notices.
- The launcher is designed to reject unsupported `Torment.exe` hashes before starting WeiDU when the read-aloud component is selected.
- The previously referenced game path `L:\\GRY\\steamapps\\common\\Project P` does not currently expose a loose `UI.MENU`; it is not a suitable source for live menu compatibility checks.
- A live installation and in-game check have not yet been performed. Runtime startup, menu patches, audio interruption and Windows loader coexistence therefore still need verification in PST:EE 3.2.2.0 x64 before calling the behavior confirmed.

## Local comparison status

The source is available locally in `EN2/PST_Revoiced`. Its `voices.tra` contains 15,971 unique STRREFs, each with a `VV<STRREF>` ResRef. The current project manifest contains 14,404 lines with 14,303 unique STRREFs. The exact comparison found 14,196 shared STRREFs, 1,775 EN2-only STRREFs, and 107 project-only STRREFs. Of the shared refs, 14,181 English texts match after case/punctuation normalization and 15 differ.

Using the local English and Polish TLKs and full DLG index, 1,248 EN2-only STRREFs are referenced by DLG resources in the installed game. Another 527 have no DLG reference in this installation; 412 of those have usable Polish TLK text. The no-DLG set can contain examine/description/read-aloud strings, and may also contain dialogue restored by PST-UB-Reloaded, which is not installed in the local game. It is therefore exposed as an unclassified review scope rather than assigned a guessed category. The remaining EN2-only refs lack usable Polish text: 99 are outside the current Polish TLK and 16 use placeholders.

The 15 shared English-text differences were checked against the installed English TLK:

- STRREF 39300: the game and EN2 say “tell a tale”; our English source has a `tell a tell` typo. The Polish translation is present.
- STRREFs 49647, 49659, 49670, 49681, 49686, 49690, 49710, 49712, 49718, 49720, 49722, 49724, and 49729: the installed English TLK and our source name Ratbone; EN2 names Carver. These DLG entries are associated with `DCARVER` and `DR_BONE`, so this is a character/source mismatch that should remain flagged.
- STRREF 64883: the installed English TLK and our source point northwest; EN2 points southeast. Keep this line flagged for manual review.

The comparison view shows each source, installed English and Polish TLK text, project variants, DLG refs, and match status. The manifest stores a complete STRREF-to-DLG index so the view can distinguish installed dialogue from entries with no current DLG reference. For entries without DLG refs, export depends on the user's explicit category assignment; the builder does not guess whether an unclassified TLK string is a journal or another screen.

## Dialogue speaker and STRREF patch audit

The local `EN2/setup-PST_Revoiced.tp2` copies its audio assets to `override`, loads `PST_Revoiced/tra/voices.tra`, and assigns each text/audio pair using `STRING_SET`. Its TRA entries include a ResRef in brackets, such as `@5 = ~...~ [VV5]`. This is a useful reference for the existing NPC path: explicit STRREF-to-ResRef assignment. EN2 does not modify `UI.MENU` or add per-response speaker buttons.

PST:EE Forever is a native Windows plugin for a specific PST:EE executable version. Its README describes engine hooks and read-aloud behavior for examine text, journals, quests, biographies, bestiary, item and spell descriptions. It does not describe the `>` dialogue-choice button or a STRREF toggle in `UI.MENU`; it is a behavior reference, not a patch to reuse. [PST:EE Forever README](https://github.com/b5635/pst-ee-forever#and-more)

The local game's WeiDU log lists the Nameless One, speaker, and STRREF components as installed. Its current `override/UI.MENU` contains the `>` control inside `worldPlayerDialogChoicesList` and STRREF controls in `WORLD_DIALOG_LEFT`. The installed `M_PNCLK.lua` is still the older generated file with a text-keyed map; identical Polish text therefore collapses to the first ResRef in that map. The code generator now keys recordings by the numeric `dialogTable[row].marker` passed to `worldScreen:OnDialogReplyClick`, which removes that ambiguity. The dialog row marker pattern is also visible in the PST:EE UI-modder example for `worldPlayerDialogChoicesList`. [Beamdog UI modding discussion](https://forums.beamdog.com/discussion/88534/solved-how-to-make-answers-in-the-dialogue-greyed-out)

The STRREF buttons now write `Program Options / Strref On` through UI Lua's `SetPrivateProfileString`, rather than treating console syntax as a menu callback. The workspace tests validate the generated Lua map, loader, component defaults, and package selection. The new files have not been installed in the user's game, and no live click-through was done.
