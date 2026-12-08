# WeiDU voice and audio packaging

Checked 2026-12-08 against the locally downloaded PST:EE voice mod and WeiDU 250. This note covers how the source package attaches audio and how the local build creates a Polish installer. It does not install that installer into the game.

## Audio references flow through TLK

The WeiDU manual's D/TRA example uses `SAY @1` in D source and defines the translation as `@1 = ~Who is it?~ [SARLES02]` in TRA. The bracketed value is the WAV/WAVC sound resource name (ResRef), up to eight characters and without a filename extension. The `TRA` grammar permits `[WAVEFILE]` after text; it also permits separate text/sound pairs for male and female variants. See [WeiDU §3-4, §7.8](https://weidu.org/WeiDU/README-WeiDU.html).

The resource name is stored in the TLK string entry, not in the DLG actor-response record. The [IESDP TLK v1 reference](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm) specifies an 8-byte sound ResRef in each entry; the [DLG v1 reference](https://argent77.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm) specifies that actor-response states store a StrRef. Thus the runtime lookup chain is DLG response → StrRef → active language TLK entry → sound ResRef → same-named audio resource.

The locally installed PST AI Voices TP2 explicitly uses `LOAD_TRA` followed by `STRING_SET <StrRef> @<StrRef>` for existing game strings, and its TRA lines carry `[RESREF]` markers. The source audio files have `.WAV` names but contain mono Ogg Vorbis at 22,050 Hz. The Polish builder converts generated PCM WAVs to that same format with the project's `soundfile` and `scipy` dependencies during ZIP compilation, then copies the `.WAV`-named resources into `override`. WeiDU's manual documents `STRING_SET` and its string/sound behavior; the package should be validated with the exact WeiDU release before distribution. See the [string identity and `STRING_SET` sections](https://weidu.org/WeiDU/README-WeiDU.html).

The local source package has a `setup-PST_AI_Voices.tp2` with four selectable components. In its `BEGIN @4` “Other NPC Voices” component, all 21 cross-ResRef collisions are written by multiple `STRING_SET` statements; the final assignment in TP2 order is the one left in the TLK when that component is installed. The generated Polish installer groups voices by the same four audio folders and collapses each StrRef to one chosen sound resource.

## Package/build shape

For voice replacement using existing game StrRefs, keep the localized TRA entries and audio resources together in a mod folder. In the TP2, declare `BACKUP`, `AUTHOR`, the target language, and one or more `BEGIN` components; in each component, load TRA and set existing StrRefs to sound-bearing entries while copying matching resources into `override`. A minimal schematic TP2 action sequence is:

```weidu
BACKUP ~MyVoiceMod/backup~
AUTHOR ~Mod author contact~

LANGUAGE ~Polski~ ~pl_PL~ ~PST_PL_Voices/tra/pl_PL/setup.tra~

BEGIN ~Companion voices~
  LOAD_TRA ~MyVoiceMod/tra/pl_PL/voices.tra~
  STRING_SET 1855 @1855
  COPY ~MyVoiceMod/audio/companions~ ~override~
```

The Polish build writes localized TRA files in UTF-8 for the Enhanced Edition target and a separate `pl_PL` language declaration. A production package should use ResRefs of no more than eight characters, include every referenced WAV, and rely on WeiDU's normal backup/uninstall bookkeeping. The in-app builder shortens longer source names to eight characters only when this remains collision-free, and refuses to archive a package while included StrRefs lack a real Polish text or generated WAV.

WeiDU accepts WAV/WAVC directly in `override`; `HANDLE_AUDIO` is for Ogg Vorbis inputs and handles platform-specific conversion/installation. For PST:EE (not BG:EE), the official WeiDU helper docs say OGG is decompressed to WAV in override. See the [official HANDLE_AUDIO docs](https://weidu.org/~thebigg/README-WeiDU.html).

For a reproducible installer package, follow WeiDU's [TP2 and module distribution sections](https://weidu.org/WeiDU/README-WeiDU.html): ship the mod folder containing the TP2 and source assets alongside a renamed WeiDU executable such as `setup-MyVoiceMod.exe`; users run it in the game directory to install/uninstall selected components. Do not have a build rewrite the game's `CHITIN.KEY`; a voice resource package can use the normal `override` mechanism.

## Local mapping audit

The local build reads the installed `L:\GRY\steamapps\common\Project P\lang\pl_PL\dialog.tlk`, the source mod's TRA/TP2 files, and actor-response StrRefs from the installed KEY/BIFF/DLG resources. The current audit has 14,404 mod lines, 480 speakers, 14,303 unique StrRefs, all 14,404 original audio files present, and 15,582 distinct StrRefs indexed in game dialogue resources. There are 101 repeated line rows that alias existing StrRefs; the package emits one canonical record per StrRef.

All 21 different-ResRef assignments are in source component `BEGIN @4`, so the last assignment can be read deterministically. The resulting choices are:

| StrRefs | Source TP2 speaker / ResRef prefix | Game DLG resources |
| --- | --- | --- |
| 7288, 7291, 7294, 7296, 7305, 7309, 7350, 7352, 7356, 7359, 7369, 7374, 7378, 7384, 7391, 7404, 7406 | `names` / `NA` | `DDEATHON`, `DNAMES` |
| 55077 | `supwep` / `SU` | `DEBLADE`, `DSUPWEP`, `EAXE`, `EDAG`, `EFIST`, `EHAM`, `EMACE` |
| 9338, 9340 | `stench` / `ST` | `DREEK`, `DSTENCH` |
| 3022 | `useme` / `US` | `DTIPSY`, `DUSEME` |

These are not 21 unknown choices anymore: the shipped TP2 itself resolves each one by its final write. A StrRef shared among several DLG resources still has one TLK audio ResRef and therefore one sound choice across all those contexts. The manifest report records every source ResRef, candidate speaker, chosen speaker/ResRef, and DLG resource list.

There are 78 Polish TLK values that are placeholders rather than usable dialogue: 69 are `.`, seven are `[no text]`, one is `NULL NODE`, and one is `(.)`. All 78 occur in installed actor-response DLG resources and all have English mod rows/audio. The project's 43 English Null/Empty/Blank nodes, NULL markers, and no-text rows preserve a dot in the localized TRA and receive a valid silent Ogg Vorbis resource in the Polish package. They are marked as silence in the UI and never enter TTS. The remaining placeholder rows are translated or explicitly excluded before package compilation. The screenshot's StrRef 2844 is a real Dakkon DLG state (`DDAKKON`), but its English source is clearly developer/test commentary; the TLK period is not a missing UI binding. The UI shows the source marker and editable Polish override.

## Practical implications

- The generated installer patches existing localized TLK entries via the same `STRING_SET` plus `[RESREF]` approach as the source mod; merely copying WAVs is insufficient.
- Compile against the current game files at install time, so earlier modded dialogue is visible and WeiDU can preserve backups/load-order compatibility.
- Keep each localized TRA aligned to the intended localized game strings. Audio resource naming is independent of the text language; the active TLK supplies the sound ResRef used for lookup.
- Test an actual dialogue line after installation and then uninstall. The expected checks are correct text, the intended same-named WAV playing, no missing-resource fallback, and restoration of pre-install files.

## Sources

- [WeiDU README: D/DLG syntax, TRA syntax, TP2 compilation and distribution](https://weidu.org/WeiDU/README-WeiDU.html)
- [WeiDU README: HANDLE_AUDIO](https://weidu.org/~thebigg/README-WeiDU.html)
- [IESDP TLK v1 format](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm)
- [IESDP DLG v1 format](https://argent77.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm)
- [PST AI Voices author repository](https://github.com/Drakonian/planescape-torment-ai-voices)
