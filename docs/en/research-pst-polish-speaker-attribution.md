# Polish PST dialogue speaker attribution

Checked 2026-12-10 against IESDP format references and this repository's local manifest/audit notes. This answers whether `pl_PL/dialog.tlk` alone identifies speakers, and what the installed game resources add.

## Finding

`dialog.tlk` alone does not identify a character or even guarantee that a string is spoken by an actor. A TLK entry is indexed by a numeric StrRef and contains text plus flags and an optional sound ResRef. The TLK format has no speaker field. The Polish and English TLKs can therefore be joined by StrRef where the builds preserve matching indices, but that join supplies text identity, not character identity. [IESDP TLK v1](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm)

The game's DLG resources add useful role context. A DLG is a conversation state machine: each actor-response state stores its text StrRef, while each player-response transition stores a separate player-choice StrRef. Thus indexing only state-table StrRefs identifies strings used as actor responses in at least one DLG, and filtering out transition strings avoids treating player choices as actor speech. A DLG state still does not contain the actor's name or CRE ResRef; it only provides the StrRef and conversation graph. [IESDP DLG v1](https://burner1024.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm)

Character attribution is available from the surrounding resources, rather than from the StrRef itself. PST CRE v1.2 has a `Dialog file` ResRef field. PST ARE actors also have a `Dialog` ResRef and a `CRE file` ResRef; PST ARE doors can have a dialog speaker-name StrRef and dialog ResRef. PST:EE's `pdialog.2da` maps named party NPC death variables to post/join DLG resources (for example `DAKKON` → `DDAKKON`). These records let a tool connect a DLG to one or more game actors, then connect that DLG's actor-response states back to StrRefs. [IESDP PST CRE v1.2](https://argent77.github.io/iesdp/file_formats/ie_formats/cre_v1.2.htm), [IESDP PST ARE v1](https://argent77.github.io/iesdp/file_formats/ie_formats/are_v1.htm), [IESDP PST:EE `pdialog.2da`](https://iesdp.bgforge.net/files/2da/2da_pstee/pdialog)

## Feasibility and limits

For ordinary character dialogue, this is practically feasible without the English PST_AI_Voices mod if the installed game's KEY/BIFF resources, CRE/ARE files, and relevant 2DAs are available. The process is: enumerate DLG state StrRefs; resolve each DLG ResRef to actors through CRE dialog fields, ARE actor dialog/CRE links, and party mappings such as `pdialog.2da`; then resolve StrRefs in the Polish TLK. Actor names can be translated/looked up through CRE name StrRefs or game conventions. The result should retain a set of candidate speakers and evidence/provenance rather than force one name for every StrRef.

This is not a guaranteed one-to-one mapping. One DLG may be assigned to multiple actors, one actor's dialog can cross-link to another DLG, and a StrRef may occur in multiple DLGs. The repository's local audit demonstrates those cases: it indexed 15,582 distinct actor-response StrRefs; the source-mod conflict report lists shared strings under multiple DLG resources, e.g. StrRef 55,077 occurs in `DEBLADE`, `DSUPWEP`, `EAXE`, `EDAG`, `EFIST`, `EHAM`, and `EMACE`. Those resource names alone show co-occurrence, not which actor spoke in every context. [Local audit](research-weidu-audio-packaging.md)

There are also TLK strings that are not actor lines at all (menus, item or journal text, and other engine/UI strings), and actor dialogue may be supplied by scripts, spawned creatures, overrides, or mods not represented by a simple static CRE-to-DLG lookup. Conversely, an actor-response state can contain a valid StrRef that is blank or a placeholder in the Polish TLK. The local audit found 78 such placeholders among the voice-mod's referenced strings. Coverage is therefore best described as “strong attribution for many static NPC actor responses, with explicit ambiguous/unmatched cases,” not a complete speaker label inherent in Polish TLK.

## What this repository currently does

`scripts/build_dialogue_manifest.py` reads the installed Polish TLK and scans DLG resources listed in `chitin.key` to collect the actor-response state StrRefs. Its `game_dialog_resources` field records the DLG ResRefs in which a StrRef is used. It does not parse CRE/ARE actor ownership to derive a speaker. The manifest's `speaker_id` values instead come from the English mod's per-character TRA filenames, and cross-speaker resource collisions are resolved using the source mod TP2's ordered `STRING_SET` assignments. [Manifest builder](../../scripts/build_dialogue_manifest.py), [local audit](research-weidu-audio-packaging.md)

So the English voice mod is not required to derive an initial roster or candidate character attribution from game resources. It is the current project's source for its 480 voice identities, per-line English text/audio, and deterministic resolution of certain shared-StrRef sound choices. Replacing that source with game-only attribution would require implementing and auditing CRE/ARE/2DA ownership joins, adding an ambiguity model, and would still not recover the mod's voice samples or its canonical choice in shared-string conflicts.

## Primary references

- [IESDP TLK v1 format](https://argent77.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm)
- [IESDP DLG v1 format](https://burner1024.github.io/iesdp/file_formats/ie_formats/dlg_v1.htm)
- [IESDP PST CRE v1.2 format](https://argent77.github.io/iesdp/file_formats/ie_formats/cre_v1.2.htm)
- [IESDP PST ARE v1 format](https://argent77.github.io/iesdp/file_formats/ie_formats/are_v1.htm)
- [IESDP PST:EE `pdialog.2da`](https://iesdp.bgforge.net/files/2da/2da_pstee/pdialog)
