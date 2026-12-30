# Quest and bestiary runtime sources for Sigil

## Finding

The installed game's `override/UI.MENU` exposes the UI's quest and bestiary records as runtime Lua tables. It does not define those tables or provide a standalone static quest/bestiary index. The current Sigil resource scanner can index only references found in static game resources such as DLG, BCS, ITM, SPL and ARE; it cannot infer all runtime-visible bestiary records from `UI.MENU` alone.

## Authoritative UI references

- `L:\\GRY\\steamapps\\common\\Project P\\override\\UI.MENU`, around lines 15143–15160: quest rows read `quests[row].text` and the selected quest displays the latest `quest.entries[#quest.entries].text`.
- The same file around lines 15252–15282: bestiary rows use `bestiary[row].name`; the selected description uses `desc0`, or `desc` plus the current script-global value, then resolves the chosen value through `Infinity_FetchString`.
- The same file around lines 15535–15564: the journal screen binds its list to the runtime `bestiary` table and renders the selected bestiary description.
- `vendor/pst-ee-forever/src/modules/voice/text_voice_lua.cpp` mirrors these UI paths: `pstfTvQuest()` reads the newest quest entry's `id`; `pstfTvBeast()` resolves the description field selected by the creature's runtime global. This corroborates that a bestiary record can have multiple description STRREF variants.

## Static sources already covered

- `app/sigil_sources.py` indexes quest/journal references from DLG transition journal flags, `AddJournalEntry` actions in DLG, and opcode 173 actions in BCS, resolving the BCS journal type through `JOURTYPE.IDS`.
- `docs/research/sigil-quest-source-audit.md` records that the installed game has 2,222 BCS resources; all were checked, and none contains `AddJournalEntry`. Existing DLG/BCS parsing therefore has no further quest references to add from those script actions.
- The KEY scan found 138 actual 2DA resources, with no resource name indicating a quest, journal, or bestiary table. `override` contains `UI.MENU` and `M_PNCLK.lua`; it has no separate bestiary Lua/table file.
- The EN and EN2 voice mods do not provide DLG, BCS, BAF, TLK, or 2DA data for these runtime collections. Their TRA/audio data is not a reliable substitute for the game's quest or bestiary membership.

## Implementation consequence

The current counts (`quest_strrefs = 1`, `bestiary_strrefs = 0`) are counts of statically confirmed references, not proof that the in-game runtime lists contain only one quest or no bestiary entries. A complete automatic list needs a supported way to export or inspect the live game's `quests` and `bestiary` tables, including `entries[].id` and all `desc*` variants. Until that is available, guessing from TLK wording or classifying every journal entry as a quest would create false associations.

## Runtime export path added

- `vendor/pst-ee-forever/src/modules/voice/text_voice_lua.cpp` now builds a deterministic JSON export from the live `quests` and `bestiary` tables. Quest export preserves title STRREFs, state type, every entry index and entry STRREF. Bestiary export preserves name STRREFs and every `desc`/`descN` field.
- The Journal screen receives a `Sigil: eksport katalogu` button. It writes the export in numbered chunks to `pst_forever/logs/pst_forever.log` through the runtime's existing `PSTF_Note` logger.
- The Sigil header imports that log through `/api/sigil/catalog/runtime-import`. The importer checks schema, duplicate indexes/fields, STRREF range against the configured English TLK, and a fingerprint of `chitin.key` plus `override/UI.MENU`. The catalog loads the resulting sidecar only while that fingerprint still matches.
- Catalog summary exposes whether a fingerprint-matched runtime export has been imported, counts quest records/entries and bestiary records/descriptions separately from unique STRREF counts, and the sidebar marks the runtime categories incomplete until import. English and Polish labels use the app locale.
- Tests for log chunk parsing, truncated retries, validation, API import, context indexing, category counts and rendered context labels pass. The Windows `pstf_tests` target builds and passes all 709 cases, including Lua syntax/serialization and Journal button injection. A clean `pst_forever` DLL build currently fails with MSVC C1902 across unchanged engine files; a new VS 2022 CMake build fails earlier with LNK1101 (`invalid version of MSPDB140.DLL`) during CMake's compiler check. Microsoft documents C1902 as a mismatch among compiler PDB components; the installation contains `mspdb` files with `14.44.35215` and `14.44.35230` versions, and trying the VC environment did not resolve it. The runtime has not been installed or exercised in game; the configured game install currently has no `pst_forever` folder, so it cannot produce the log until the DLL build issue is resolved and runtime installed.


## Update: voice-only runtime and character help

The previous build-failure note above is historical. The supported `build-sigil-no-pdb` configuration now builds and stages `version.dll` and `pst_forever.dll` with `[runtime] voice_only=1`; the source is still not installed in the game directory. The latest Windows unit run passed 713 cases, and the focused Sigil Python/UI run passed 145 with one skipped.

The runtime export now also reads exact STRREF fields from the live `chargen.ability`, `chargen.proficiency`, and `chargen.thief_skill` tables. Sigil validates those references, includes them under `character_help`, exposes the category and its counters, and treats approved generated audio as read-aloud content. The UI.MENU transform queues only the ability/proficiency references selected by the game's own help panel. The latest build has not yet been smoke-tested in-game, so runtime import and actual playback remain open. No `Torment.exe` inspection was used.
