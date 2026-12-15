# Implementation plan: voice design and management

**Status:** Implemented in the working tree at the time of writing, without a commit.
**Application reviewed:** 12 December 2026.
**Scope:** Designing candidate voice samples from descriptions and managing them in existing Voice Library views. This document does not change dialogue synthesis behavior.

## 1. Product goal and decisions

Users can describe a new voice, generate several candidate WAV samples, listen, compare, and explicitly activate a sample for a character or the Narrator. Candidates also appear in the global library and can be assigned to another character.

**Dialogues are generated from the active WAV file.** The description is used only to generate and save a voice sample. Direct dialogue generation from descriptions is outside the design. A candidate does not change the active profile, existing recordings, or approvals on its own.

Voice Design without a reference is available only for VoxCPM2. Reverb-TTS still requires an active WAV and an exact transcript. If a candidate will be used by Reverb, show its transcript and allow correction.

## Implementation

- Added a separate sample design endpoint that passes an English description as a VoxCPM2 prefix and Polish sample text without `reference_wav_path`. It uses the selected character's quality settings without saving or changing them.
- When Reverb is selected, the application temporarily loads VoxCPM2, shows waiting, releasing, loading, generation, and restoration stages, then restores the previous engine state. The dialogue engine selection remains unchanged.
- The candidate WAV, description, VoxCPM2 version 2.0.3, and quality snapshot appear in the existing character and project sample lists. The sample is not activated automatically.
- The Voice Design card supports playback, transcript correction, and explicit confirmation. Activation or assignment for Reverb is blocked until confirmation. Confirmation also updates profiles already using the sample.
- Compatibility with older sample records was preserved. Verification covered five API tests. The optional browser test was skipped in this environment. No sample generated on the target CUDA hardware was auditioned.

Manual audio acceptance on the target CUDA card remains: generate a sample, listen, confirm its transcript, activate it, and check a dialogue generated from the active WAV.

## 2. Application state before implementation

| Area | State at the time | Remaining work |
|---|---|---|
| Active character references | Search, group/source filtering, pagination, and page jump existed. | Preserve this panel for active references. |
| Character and global samples | Import, generation from active WAV, playback, activation, assignment, and protected deletion existed. | Add Voice Design origin, description, and metadata to existing cards. |
| Design without WAV | Missing; sample form required a reference. | Add for VoxCPM2 after checking version 2.0.3. |
| Polish game voices | Available in a separate library panel. | Preserve the existing workflow. |
| Synthesis profiles and reference WAV | Active profiles drove dialogue generation, and signatures detected differences. | Keep WAV as required input for each line. |
| Older accepted audio | Remained approved despite signature differences; compatibility was a separate status. | Avoid automatically revoking or deleting it on design or activation. |
| UI localization | Polish/English mechanism existed. | Add Voice Design labels, states, and messages in both languages. |

### Voice Library interface

`#voiceLibraryView` in `web/index.html` already contains several panels:

1. **Active character references** — browse current references, search, filter by group and source, paginate, and jump to a page.
2. **Polish game dubbing** — separate source recording list.
3. **Shared project samples** — global sample browsing, search, and assignment to a character.
4. **Selected character samples** — active voice, sample generation/import, playback, sample list, and management actions.

Place voice design in the selected character sample creation section. Candidates appear in that character's existing list and automatically in the global library. Do not create a fifth tab or another profile system.

Design without a reference must work for a character without an active voice. Replace the active sample player with a No active voice message in that case. Other actions requiring an active WAV remain disabled.

### Backend and data

- `app/server.py` already has sample generation/preview, import, playback, activation, assignment, and deletion endpoints.
- `profile_reference()` resolves the active profile file. Normal synthesis uses that reference.
- `generation_options()` and `engine_generation_options()` require a reference file. The sample generation endpoint also currently requires a profile with audio.
- Samples already share the `voice_samples` data library. Assigning a sample across characters uses its ID without copying the WAV.
- The profile and generation signature depend on the active reference. Changing the active WAV identifies differences from previous generation.
- Persisted state is strictly validated. Sample `origin` currently allows `external` and `active-reference`. New metadata requires backward-compatible validation.
- `requirements-lock.txt` pins `voxcpm==2.0.3`. Verify the reference-free API on that version before implementation.

Ordinary WAV-based sample generation, import, global and per-character lists, assignment, and activation already exist. The planned work adds Voice Design and clear metadata management to those features.

## 3. Target user workflow

1. Select a character or the Narrator and open **Selected character samples**.
2. Enter a voice description and sample text under **Design a new voice**, and select design settings if supported. The description is separate from active profile timbre/style settings.
3. Explain that VoxCPM2 generates a WAV without a reference and does not change the current voice.
4. Generate one candidate. Its WAV appears in the character list with description, text, engine, date, and settings. The active state remains unchanged.
5. Listen to candidates in the existing list. Create another variant and compare cards as needed.
6. Explicitly activate the chosen candidate for this character. The global library can assign the same sample to another profile without reimporting the WAV.
7. Subsequent lines use the active profile WAV. Reverb requires a verified transcript. Existing files remain available and are not automatically regenerated.

## 4. Planned work

### A. Technical VoxCPM2 prototype without a reference

Before implementation, run a small isolated prototype on pinned `voxcpm==2.0.3` and target CUDA hardware. Confirm the description field name and format, required and optional parameters, audio output, seed/variation support, text length limits, and error behavior.

Do not assume the latest documentation matches the pinned API. If 2.0.3 does not support this mode reliably, stop the feature rollout and make a separate dependency-upgrade decision.

### B. Separate Voice Design generation path

- Add an explicit validated Voice Design sample mode.
- Require VoxCPM2 and reject reference-free generation in Reverb-TTS.
- Keep `reference_wav_path` required for normal dialogue synthesis. Do not make the general adapter permit dialogue generation without a WAV.
- Reuse model lifecycle, GPU/generation locks, progress reporting, and engine shutdown. Generate variants one at a time.
- Validate description and text types, lengths, empty values, allowed parameters, and optional seed on the server. Set description limits after checking the model API.
- Write WAV atomically and clean up orphan files if metadata persistence fails. Design does not activate a profile reference.

### C. Sample record and existing data compatibility

Extend the sample record only with necessary validated optional fields, such as

- Origin: import, copy of active reference WAV, or Voice Design.
- Voice Design description and model version/engine.
- Spoken sample text, language, and transcript for possible Reverb use.
- Design settings and seed if actually supported.
- Creation metadata and candidate status.

Finalize field names and schema after the prototype. Preserve historical records without the new fields. Do not use `VOICE_QUALITY_VERSION` as a sample schema version. Quality migrations are a separate mechanism.

### D. UI in the existing library

- Add the description and design action to the existing per-character sample creation area. Separate it visually and in wording from Generate from active WAV and Upload sample.
- Preserve the four-panel hierarchy. Character references, Polish game audio, global samples, and character samples remain distinct areas.
- Show origin, description, sample text, engine/variant, date, playback, and active status on sample cards. Avoid duplicating the same fields in successive views.
- Distinguish inactive candidates, active references, and samples assigned from another character. Show the assignment target and file owner.
- Generation or import alone must not change the active voice. Activation remains explicit through the existing endpoint and flow.
- Use existing PL/EN i18n for waiting, generation, ready, errors, missing active WAV, unsupported engine, and transcript review states.
- Reuse existing deletion protection for samples used by profiles. Add Set active using the current pattern.

### E. Activation, sharing, and existing audio

- Reuse `activate_voice_sample()` and `assign_voice_sample()`. Do not introduce a separate active voice model.
- Activation changes the reference for future generation and does not regenerate lines.
- Preserve approved files. Users may have accepted older recordings despite a different signature. Designing or activating a WAV must not delete them or silently revoke approval.
- Treat current/stale signature compatibility separately from listening approval. Explain both statuses in the UI when a profile change affects package reports.
- Define behavior for profile changes during generation. A job must use one explicit reference snapshot and cannot silently switch WAV mid-batch. Prefer a message or deferred change, or clearly state that the current job uses its prior profile.
- Preserve deletion protection for WAVs used by active or shared profiles.

## 5. UX decisions before implementation

1. **Description scope:** Is the description only a text instruction or should the UI expose separate advanced model fields? Check the pinned API first and avoid controls for unverified parameters.
2. **Sample text language:** The sample generator targets Polish. Default to Polish text for Polish dialogues, while allowing descriptions in a language accepted by the model. Separate fields and labels.
3. **Transcript:** Reverb requires a confirmed transcript for a Voice Design sample. The text sent to VoxCPM2 can suggest it but is not a verified record of the audio.
4. **Variant count:** Do not automatically generate parallel batches. Users create successive variants on demand. Consider storage limits or bulk cleanup only from actual usage.
5. **Repeatability:** Show whether the model accepts a seed. Do not promise identical results unless the pinned engine guarantees them.

## 6. Risks and safeguards

| Risk | Safeguard |
|---|---|
| Pinned VoxCPM2 lacks the mode or differs from latest docs | Prototype and make a go/no-go decision on version `2.0.3` before changing the backend. |
| Dialogues accidentally run without WAV | Use a separate Voice Design path and input type. General dialogue synthesis retains required `reference_wav_path`. |
| Reverb receives an unverified transcript | Block Reverb generation without a transcript and request listening and confirmation. |
| Candidate disappears after restart or leaves an orphan WAV | Optional state fields, atomic audio writes, rollback and cleanup on state failure. |
| Sample changes make accepted audio appear defective | Separate pipeline signature from user approval. Preserve and display older approved audio. |
| Assignment changes a sample used by a running job | Snapshot references and define an explicit profile-change policy during generation. |
| Design description overwrites active voice settings | Separate fields, sections, and design metadata storage. |
| Parallel trials exhaust GPU memory or destabilize model state | Shared generation lock, sequential operation, one variant per request. |
| Global list becomes crowded | Reuse search and filtering. Add origin/engine filters only when scale warrants them. |

## 7. Stages and acceptance criteria

| Stage | Scope | Acceptance | Difficulty |
|---|---|---|---:|
| 0. Engine spike and product contract | Verify Voice Design API on pinned VoxCPM2 2.0.3, parameters, limits, WAV output, and seed behavior. Agree on older approved audio status. | Working reference-free prototype on target hardware or documented blocker/dependency upgrade need. | 5/10 |
| 1. Separate backend path | Add explicit VoxCPM2 sample-only mode using existing locks and lifecycle. Preserve dialogue and Reverb requirements. | Candidate generated without reference profile; normal dialogue still requires active WAV; Reverb rejects Voice Design. | 6/10 |
| 2. Persistent candidate | Validate optional metadata and new origin; atomically save WAV and state; preserve old data compatibility. | Candidate and metadata survive restart; old records load; errors leave no broken visible sample. | 4/10 |
| 3. Existing UI panels | Add design form and candidate cards to character and global lists with PL/EN. | New users can distinguish design, reference-based TTS, import, and active reference. | 4/10 |
| 4. Listening, comparison, activation | Create successive variants and use existing playback, activation, and assignment paths. | No automatic activation; activation affects future generation without deleting or correcting old recordings. | 3/10 |
| 5. Generation and package consistency | Handle active WAV snapshots, older approvals, and UI messages on profile change. | A running job uses one WAV. Older approved audio retains approval and is separately marked for current-signature compatibility. | 5/10 |
| 6. Tests and release | Add engine-stub tests and UI/API/state regressions. Listen to samples and dialogues on CUDA. | CI requires no GPU; manual acceptance confirms the entire description-to-active-WAV dialogue flow. | 4/10 |

**Implementation priority** 0 → 1 → 2 → 3 → 4 → 5 → 6. Stage 5 preserves the prior user decision: approved old recordings remain accepted until the user changes or rejects them.

## 8. Integration locations

- **Engine:** `app/tts_engines.py` — VoxCPM2 adapter and versioned Voice Design contract. Reverb retains its reference-based workflow.
- **Synthesis options:** `generation_options()` / `engine_generation_options()` in `app/server.py` — keep dialogue references required and add a separate sample path.
- **Sample endpoint:** `generate_voice_sample()` and existing import/activate/assign/delete operations in `app/server.py` — reuse library and safeguards.
- **State:** `valid_persisted_state_shape()`, `voice_samples` loading/migration, and file writes — optional explicitly validated fields; separate schema and audio quality versions.
- **Active reference:** `profile_reference()`, `voice_profile_signature()`, `generation_signature()`, and generation state snapshot — dialogue input remains the active WAV path.
- **UI:** `#voiceLibraryView`, `#voicePatternLibrary`, `#voiceSampleLibrary`, and `#voiceSamplesGlobalLibrary` in `web/index.html`; rendering and actions in `web/app.js`; existing PL/EN translations.
- **Tests:** Voice API and signature tests, persisted state validation, and UI tests. New CI tests must not require model downloads or GPU.

## 9. Minimum verification before release

- Pinned VoxCPM2 generates a design WAV without `reference_wav_path`.
- Design needs no active WAV; normal dialogue synthesis still requires one.
- Reverb does not offer Voice Design and still requires WAV and a correct transcript.
- A new candidate does not change the active profile, approved IDs, generated lines, or voice settings.
- Candidate, description, source, text, and settings survive restart. Old state formats still load.
- Creating more variants does not start concurrent model operations.
- Candidates can be played in character and global libraries. Assignment to another character avoids unnecessary WAV copies.
- Activation affects future generation and leaves existing recordings intact.
- Older accepted files remain approved even when their generation signature differs from the current profile.
- Samples used by active or shared profiles cannot be deleted.
- Activation during generation follows the explicit snapshot policy and leaves no ambiguity about the source.
- An integration test confirms dialogue uses the activated WAV, not the design description.

## 10. Outside scope

- Dialogue generation directly from voice descriptions.
- Replacing existing profiles, active references, sample lists, game audio, or sample sharing.
- Automatic activation of candidates.
- Automatic regeneration, deletion, or revocation of existing approvals after activating a new WAV.
- Parallel bulk generation of variants.
- Changes to Reverb-TTS or its transcript requirements.

## Technical sources

- [VoxCPM 2 Usage Guide — Voice Design, reference audio, and samples](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
- [VoxCPM 2 model guide](https://voxcpm.readthedocs.io/en/latest/models/voxcpm2.html)
- [VoxCPM releases](https://github.com/OpenBMB/VoxCPM/releases)
