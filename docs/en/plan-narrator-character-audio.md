# Plan: narrator and character voices

## Primary goal

Each Polish line should be spoken by the narrator or the correct character, and mixed lines should sound like one ordered scene while remaining installable as a single game audio resource per STRREF.

## Phase 0: Documentation and source-data discovery

**How this serves the primary goal:** Establish the actual source-speaker mapping and supported VoxCPM2 inputs before choosing how to split dialogue or extract references.

### Findings and allowed APIs

- `scripts/build_dialogue_manifest.py:245-298` reads each English `*_voices.tra` file into rows with one `speaker_id`, `strref`, `resref`, English text, Polish TLK text and original-audio path. The file name supplies the speaker ID; it does not mark narrator/dialogue segments.
- `scripts/build_dialogue_manifest.py:301-341` resolves canonical STRREF rows using the WeiDU `STRING_SET` assignments. Keep that game-facing resolution as the final source for the package's one selected STRREF/ResRef row.
- `app/server.py:179-183` chooses a whole source line as the default voice reference; `app/server.py:232-248` calls VoxCPM2 with `reference_wav_path`, and in faithful mode also `prompt_wav_path` plus the exact profile transcript. `app/server.py:1158-1185` generates one waveform for each line and saves one WAV.
- The installed package is `voxcpm==2.0.3`. Its public generation interface is `model.generate(text, reference_wav_path=..., prompt_wav_path=..., prompt_text=..., cfg_value=..., inference_timesteps=...)`. VoxCPM2's `reference_wav_path` extracts timbre without requiring a transcript; `prompt_wav_path` must be paired with the exact `prompt_text`. Official guide recommends clean 5–30 second reference clips. See [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html) and [API Reference](https://voxcpm.readthedocs.io/en/latest/reference/api.html).
- `STRREF 30708` appears in `EN/PST_AI_Voices/tra/en_US/able_voices.tra` with ResRef `AB30708V`; the English mod maps that whole entry to Able. This mapping does not prove that the WAV contains two speakers. Listen to the actual WAV before calling it a mixed recording.
- A TLK entry stores one 8-byte sound ResRef. The final game resource therefore remains one WAV per STRREF, even if the application builds that WAV by joining several voice segments. See [IESDP TLK V1 format](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm).
- For optional local assistance with source recordings: [pyannote.audio](https://github.com/pyannote/pyannote-audio) proposes speaker/time regions (including overlap detection); [WhisperX](https://github.com/m-bain/whisperX) provides word-level timestamps and diarization. Neither tool identifies a voice as “Able” or “narrator” by itself; a human must label and audition proposed crops.

### Implemented routing rule

- Text inside `"…"`, `„…”,`, `“…”` or `«…»` is assigned to the character mapped to the STRREF. All text outside quoted spans, including a whole line with no quotes, is assigned to the narrator. Single quotes and apostrophes do not mark segment boundaries.
- The dialogue card displays the voice order before generation. This is a practical heuristic requested for the project; quoted thoughts or quotations and unquoted character speech may still need manual text correction before generation.
- Do not assume VoxCPM2 separates or diarizes an input WAV. It clones from the audio reference; source separation/cropping must happen before the call.
- For a clean character reference, prefer a different single-speaker line from that character. If an audio file really alternates voices, use diarization and transcript alignment only to propose timestamps, then manually audition and trim one continuous target-speaker crop. If voices overlap, prefer another source line; separation is a fallback and may damage timbre.

## Phase 1: Add explicit line roles and segment annotations

**How this serves the primary goal:** Store who speaks each piece of text explicitly so the generator does not infer a final voice from punctuation alone.

### What to implement

- Generate an ordered segment plan from the effective Polish text at runtime. Quoted segments use the mapped character profile; unquoted spans use the shared narrator profile.
- Keep original English text, Polish TLK text, canonical speaker and canonical ResRef unchanged. Store annotations as project overrides so rebuilding the manifest does not erase review work.
- Provide a pure parser/validator that verifies segment order, non-empty required segment text, valid speaker references, and that concatenated segment text equals the intended Polish line (except explicitly silent nodes).

### Documentation and existing patterns

- Follow immutable state updates in `app/server.py:158-164` and `app/server.py:836-865`.
- Extend manifest serialization near `scripts/build_dialogue_manifest.py:287-298`; do not move the game-facing canonical STRREF logic.

### Verification checklist

- Validate old state files with no narration annotations and retain their existing behavior.
- Round-trip a character-only line, narrator-only line, mixed line and silent dot node through state serialization.
- Confirm mixed segment concatenation reproduces the intended Polish string in order.

### Anti-pattern guards

- Do not make quote parsing a final classification or automatically approve guessed roles.
- Do not overwrite text in the source game TLK or the English mod TRA during classification.

## Phase 2: Suggest roles and review them in the interface

**How this serves the primary goal:** Let the project classify many lines efficiently while making uncertain or mixed assignments visible and correctable before generation.

### What to implement

- Show the inferred voice sequence on each dialogue card so the user can inspect the quote-based routing before generating.
- Add per-line role selection and a segment editor showing English source, Polish source, role per segment and assigned character. Support manual split/merge and speaker reassignment.
- Add a project-wide Narrator voice profile and allow a reviewed segment to use it. Keep current per-character profiles and their sample audition controls.
- Start with a human-reviewed pilot across companions and representative NPCs; use its correction rate to decide how much of the remaining 14,404 lines can safely use automated suggestions.

### Documentation and existing patterns

- Follow dialogue rendering and filtering patterns in `web/app.js` and `web/index.html`; preserve per-character filtering.
- Reuse current voice profile and sample API patterns in `app/server.py:836-1008`, but give narrator its own stable profile key rather than pretending it is a game NPC.

### Verification checklist

- Review examples with direct speech, unquoted speech, thoughts in quotes, quoted emphasis, narration-only, and mixed action-plus-dialogue.
- Confirm a role edit persists after reload and is visible in filters such as “unreviewed/mixed/narrator”.
- Confirm uncertain suggestions never enter bulk generation as approved decisions.

### Anti-pattern guards

- Do not assign everything inside quotation marks to a character without checking dialogue context.
- Do not classify all lines without a quote as narration.
- Do not use the single English-mod `speaker_id` as proof that every sentence in a STRREF is spoken by that character.

## Phase 3: Build clean, reusable voice references

**How this serves the primary goal:** Give every character and the narrator a stable, single-speaker reference that does not mix identities.

### What to implement

- Add a reference editor that can upload a clip or select an original line, trim start/end times, audition the crop and save it as the active profile reference.
- Optionally run local diarization and word alignment to suggest crop boundaries for genuinely multi-speaker source files; require the user to identify which diarization label is the narrator/character and approve every crop.
- Use one global narrator reference. Use one selected clean reference per character, preferably a 5–30 second single-speaker crop.
- VoxCPM2 in the installed local package requires audio input for generation. Upload the narrator's clean reference before generating its preview; the model cannot create the first narrator sample from text alone.
- Default to VoxCPM2 `reference_wav_path` for timbre cloning while targeting natural Polish. Offer an A/B audition against the higher-fidelity `prompt_wav_path` + exact `prompt_text` mode, because the latter conditions on every nuance of an English source and must be checked for unwanted English pronunciation transfer.

### Documentation and existing patterns

- Follow the installed `voxcpm==2.0.3` API signatures and official [VoxCPM usage guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html); inspect the local package before implementation in case it differs from current online docs.
- Use pyannote/WhisperX only as optional local suggestions; keep trim, audition and approval in the project UI.

### Verification checklist

- Audition every saved reference crop in isolation and confirm it contains one target voice, no other speaker, music or clipped phonemes.
- Generate the same Polish test phrase several times with the approved profile and compare timbre consistency and Polish pronunciation.
- Confirm replacing a reference changes future generation for that role without rewriting earlier accepted audio.

### Anti-pattern guards

- Do not feed a whole multi-speaker file as a character reference.
- Do not treat diarization labels as character identities or trust estimated timestamps without audition.
- Do not promise source separation can recover clean speech when voices overlap.

## Phase 4: Generate each segment and assemble one game WAV

**How this serves the primary goal:** Render narration and character speech with their own stable references, then preserve the game's existing one-resource-per-STRREF packaging model.

### What to implement

- For each eligible STRREF, generate its ordered segments one by one: narrator segments use the global narrator profile; character segments use the mapped character profile. Apply that profile's VoxCPM settings, defaulting to 30 inference steps and CFG 2.0.
- Save intermediate segment audio and metadata for audition/retry; assemble the final WAV with short configurable pauses at segment boundaries, consistent sample rate, and non-clipping loudness. Preserve the selected final WAV at the existing per-line path so package compilation still sees one audio file per canonical STRREF.
- Show segment playback and assembled playback. Rebuilding one segment must invalidate/reassemble only that STRREF's final audio.
- Continue using the canonical package ResRef alias logic, including the 8-character limit and collision checks.

### Documentation and existing patterns

- Follow generation serialization and file writing patterns in `app/server.py:232-248` and `app/server.py:1158-1185`.
- Follow the documented `VoxCPM.generate()` interface; use the model-reported `sample_rate` when writing output, as current code does.
- Preserve the TLK constraint documented by [IESDP](https://gibberlings3.github.io/iesdp/file_formats/ie_formats/tlk_v1.htm): one sound ResRef per final STRREF entry.

### Verification checklist

- Generate a mixed test line with narrator-before-character and character-before-narrator; confirm segment order and pauses in final WAV.
- Confirm character-only and narrator-only lines still create one WAV at the expected canonical path.
- Compile a package and verify each final ResRef resolves to one valid WAV, no alias collisions occur, and silent/empty nodes remain silent.
- Listen to the assembled sample and check Polish pronunciation, speaker attribution, transitions, levels and clipping.

### Anti-pattern guards

- Do not write separate ResRefs to a single TLK entry or change canonical game references for voice roles.
- Do not assume multiple generation calls can be concatenated without pauses, level matching and a final audition.
- Do not use ASR alone to certify that generated words match the approved Polish text.

## Phase 5: Verification and rollout

**How this serves the primary goal:** Catch role, reference, assembly and packaging mistakes before the new pipeline is used for bulk generation.

### Verification checklist

- Validate migrations, role/segment edits, narrator profile CRUD, manual crop ranges, generation jobs, retry behavior, and final package assembly.
- Exercise a representative pilot set: pure narrator, pure character, mixed narration/dialogue, quoted thought, unquoted speech, duplicate STRREF mapping, long ResRef alias and silent node.
- Compare output audio to the approved segment texts and listen to each pilot result; retain an audit report of role, reference, generation settings and ResRef per output.
- Only after pilot approval, enable batch generation for the remaining reviewed lines.

### Anti-pattern guards

- Do not run full-game generation before reference crops and role classifications are approved.
- Do not mark the feature complete solely because WAVs were produced; require listening and package-resolution checks.

## Deferred

- Fully automatic semantic speaker classification without manual review.
- Recovering clean voices from simultaneous overlapping speakers when no alternate reference exists.
- Fine-tuning a separate VoxCPM2 model/LoRA for narrator or characters; first prove reference-based cloning with the pilot.
