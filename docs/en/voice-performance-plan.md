# Plan: performance and quality of Polish dubbing

**Status:** MVP work is in progress. Per-segment acting direction, default hints from English narration, and style tags for text fragments are implemented. TTS variants and later stages remain to be implemented. Engines and model weights are unchanged.
**Scope:** Control individual lines' delivery, select reference samples, compare performances, and check pronunciation.
**Rule:** Without additional user settings, generation behaves exactly as before.

## Goal

Make Polish lines sound natural, clear, and emotionally appropriate while preserving recognizable character timbre. Let users specify intent, safely compare performances, and retain the best.

More inference steps or a new slider alone do not guarantee realism. Results depend mainly on reference quality, engine-specific controls, Polish text, and listening review.

## Current state

- **VoxCPM2:** Profiles have tone, timbre, and style settings. The application builds a control instruction for controlled mode. Faithful mode passes reference WAV and transcript to preserve delivery. Acting instructions are not guaranteed in this mode. Default instructions also include pronunciation and timbre preservation.
- **Reverb-TTS:** Polish synthesis uses a sample and exact source transcript. The application exposes steps, speed, and remasking. The model has no independent emotion or style control. Reference performance and recording conditions affect output.
- **Voice Library:** Stores per-character and global samples with activation, playback, and descriptions/transcripts for Voice Design. Samples do not yet have formal emotion labels or emotion-based selection among references.
- **Dialogues:** Cards show text and audio. Lines may be split into Narrator and character segments. Protected dubbing is a separate source and requires explicit permission for AI replacement.
- **Text:** The application cleans input text, and Reverb normalizes text and transcripts by default. Existing annotations, samples, and profiles have no project proper-name pronunciation dictionary at this stage.

| Feature | State | Plan |
|---|---|---|
| Voice Design without WAV | Available for VoxCPM2; a separate plan covers candidate samples. | Avoid duplication. |
| Narrator / quoted character segments | Existing line segmentation determines them. | Add controls for specific segments, including repeated segments of the same character. |
| Quality and style profiles | Available per character. | Keep as defaults and define precedence for line-specific instructions. |
| Audio versions | Audio Library manages converted file versions. | Keep TTS performance candidates distinct from conversion versions. |
| Approval and signature compatibility | User approval is separate from compatibility with the current profile. Older approved files may remain package eligible. | Preserve this behavior and show when approved audio used earlier settings. |

## Design decisions

1. Keep models, weights, dependency versions, and default synthesis behavior unchanged.
2. Acting direction is generation metadata attached to a line segment. It does not modify Polish dialogue text or mod files.
3. Use text emotion controls for VoxCPM2 controlled mode. In faithful mode, explain that preserving reference performance takes priority.
4. For Reverb, choose a reference with a similar performance. Do not send unsupported emotion instructions.
5. No emotion selection preserves existing behavior and defaults.
6. Generate variants sequentially and only on request. No result silently overwrites active or approved audio.
7. Protected dubbing remains excluded from generation until the user explicitly enables replacement for the line.
8. Alternate Reverb samples, pronunciation dictionaries, and automatic signal analysis are outside the initial MVP. Each belongs to a later, separately measured stage.

## Planned changes

### 1. Acting direction on dialogue cards

Add a collapsible Voice performance panel to the dialogue card containing

- Intent: neutral, joyful, sad, angry, frightened, ironic.
- Delivery: whisper, raised voice, calm, firm.
- An optional short custom instruction with a length limit.
- A clear preview of the segment and character affected.
- A reset to neutral/default delivery.

Bind values to stable segment identity: line ID, role/speaker, and segment order. When Polish text or quotation boundaries change, flag old instructions for review or reset them under the migration rules. Never silently apply them to another fragment.

The first version uses short tested instruction templates without many intensity or tempo sliders. Users may override them with a short description. Avoid long, conflicting prompts.

Per-line instructions supplement the profile. For controlled mode, assemble the base character instruction, selected intent, then the short custom instruction. Neutral adds no new control text. Validate lengths and reject empty or conflicting fields. In faithful mode, explain that reference performance takes priority and emotion control is not guaranteed.

For cards with Narrator and character speech, each instruction applies to one speech segment. AI generation of both segments remains the current choice. The plan does not otherwise change audio splitting or assembly.

Hints from English narration may apply automatically only for unambiguous nearby delivery verbs such as “whispers”, “shouts”, or “hisses”, and only when English and Polish narrator/character roles agree. They are enabled by default, with manual segment settings taking precedence. Ambiguous descriptions such as laughter alone do not map to emotions.

In VoxCPM2 controlled mode, users can mark a Polish text fragment with paired tags such as `<szept>fragment</szept>`. The application synthesizes differently styled fragments separately and joins the audio. These tags are local metadata and do not enter `.tra` text. They do not work in Reverb or faithful mode. Remove them or return to a supported mode when changing engines.

### 2. Reference selection by emotion

Extend the sample library with optional descriptive performance labels such as neutral, angry, calm, or frightened. A label is not automatic emotion recognition.

- Keep one active base voice per character.
- Allow an additional sample to be assigned as an alternate reference for an intent without changing the base voice.
- For Reverb, show the required language and exact transcript of the selected reference. Confirmation remains mandatory.
- For VoxCPM2, the sample preserves voice identity while text instructions guide delivery.
- Without a labeled sample, Reverb uses the current active reference.
- Do not automatically change voices using an emotion classifier. Keep the selection visible and editable.

### 3. Audio variants and selection

Add Create TTS variants for comparison to selected lines, defaulting to two with a configurable safe limit. Generate sequentially, without parallel requests. Reverb receives an explicit saved seed per variant. VoxCPM2 uses a seed only if the pinned API supports it.

- Place variant players side by side with the same text, character, and emotion label.
- Let users retain a version or reject it.
- Before UI work, inspect active audio marker contracts. TTS candidates need their own explicit lifecycle, distinct from WAV/OGG conversion versions. Add a separate dialogue version record if the existing data model cannot distinguish candidates from active audio.
- Only an explicit action makes a result current. The previous file remains available for restoration.
- Package readiness checks only the explicitly selected current file. Listening candidates never enter the package automatically.
- Show progress for each attempt and allow stopping further variants without losing completed ones.

### 4. Project pronunciation dictionary

Add a separate panel in voice settings with pairs of dialogue text and synthesis spelling. It applies only to text sent to synthesis.

- Support proper names, given names, abbreviations, and difficult inflections.
- Preview text before and after applying rules.
- Apply the dictionary consistently to previews, single lines, and batch generation.
- Avoid automatic Polish IPA conversion or phonetic rewriting of all dialogue.
- Dictionary changes alter signatures for future files without revoking or deleting existing approved audio. Cards and package reports separately indicate that an approved file uses an older dictionary version. Preserve manual approval semantics for older signatures.

### 5. Reference and output quality checks

When adding references, the library should recommend one speaker, clean speech without music, exact transcripts for Reverb, and no long silences or clipping. For Reverb, start with a clean 3–10 second fragment. Longer references are not automatically better.

After generation, show a listening checklist

- Is pronunciation correct?
- Does emotion fit the context?
- Is the character still recognizable?
- Are words joined or cut, or are there noise and unnatural pauses?

Optional technical analysis can detect clipping, edge silence, and unusual duration. These measurements do not evaluate emotion or word accuracy. ASR may later assist review but cannot replace listening and approval.

## Data and compatibility

Define a versioned metadata shape before implementation. Each generated version requires

- Segment/StrRef and target character.
- Engine and existing quality parameters.
- Reference sample version and its language/transcript if used by the engine.
- Selected intent/instruction, pronunciation dictionary, and seed if supported.
- Date, listening status, and explicit user selection.

The backend contract should define the segment key and text hash, validated instruction fields, selected reference, candidate ID, state transitions from candidate through retained to selected/rejected, and the fields' impact on `generation_signature()`. Changes to Polish text, segmentation, direction, references, or dictionary create a new signature. Signature compatibility cannot overwrite approval status.

Do not store second-long WAV dumps in JSON. Preserve existing permission boundaries, local audio directories, active sample protection, and data contracts. Changed instructions, references, or dictionary create a different signature for new generations without revoking previous manual approval.

## Implementation stages and acceptance criteria

### Implementation progress

- **Stage 1 (part of MVP):** Complete — intent, delivery, and short instruction settings are attached to line segments. They work in VoxCPM2 controlled mode, have a separate generation signature, and leave active files and manual approvals unchanged. Unambiguous English narration hints are enabled by default. Paired `<szept>…</szept>` and other style tags mark text fragments. Tags are removed during package building.
- **Remaining Stage 1 work:** UX review and representative line tests, including narrator/character listening and faithful-mode checks.
- **Stages 2–5:** Pending at the time of this plan.

**MVP for initial acceptance:** Stages 0–2 cover per-segment VoxCPM2 controlled instructions, signatures, and TTS variants for manual comparison. Stages 3–5 are later independent work and do not block the MVP.

| Stage | Work | Acceptance criterion |
|---|---|---|
| 0. Acceptance set | Collect 30–50 representative lines across Narrator, character, and mixed segments, including short/long lines, questions, and emotions. Record references and baseline settings. | Compare the same text and reference before and after; record pronunciation, naturalness, emotion, and similarity scores. |
| 1. **VoxCPM2 MVP** | Develop short instructions and optional controls per segment in controlled mode. Include segment key, validation, `generation_signature()`, PL/EN UI, and text/quotation changes. | Defaults preserve previous output behavior. Settings affect only the intended segment. Signature changes preserve manual approval. Faithful and protected dubbing retain current rules. |
| 2. **TTS variants** | Add sequential variants, seeds, progress, interruption, and explicit selection. Define a separate candidate record if conversion versions are unsuitable. | Candidates do not overwrite active files or enter packages. Failure or interruption preserves saved candidates. Selection is reversible. |
| 3. Alternate Reverb references | Add sample labels and alternate reference pointers per intent/segment. Check ownership, language, and confirmed transcript. | Base profile remains unchanged. Fallback to the base reference is explicit. Reverb cannot generate from unconfirmed samples. |
| 4. Pronunciation dictionary | Add project rules, preview, scope, deterministic ordering, and test generation. | Rules affect TTS text only, do not loop or cascade, and do not alter package text. Older approved audio is marked as having an older signature and remains approved. |
| 5. Listening and rollout | Add a review checklist. Limit possible automatic indicators to technical audio problems and treat them as hints. Roll out to selected characters in stages. | Comparison of the same lines confirms improvement without degrading pronunciation or identity. If it does not, the feature can be disabled without data loss. |

## Quality verification

Rate each pilot result separately from 1 to 5 for

1. Naturalness.
2. Emotional fit with context.
3. Intelligibility and pronunciation.
4. Character similarity.
5. Consistency of loudness and pauses.

Listen in random order and, where possible, without knowing which version used the new setting. Count an improvement only when emotion or naturalness increases without reducing pronunciation or similarity. Report generation time separately. Longer runtime does not establish better quality.

## Integration locations

- `line_voice_segments()` in `app/server.py`: reuse Narrator and character roles. Stable keys must distinguish repeated segments of the same character in one line.
- `voice_instruction()`, `generation_options()`, and `engine_generation_options()` in `app/server.py`: attach per-segment controls only to VoxCPM2 controlled mode. Preserve Reverb and faithful options.
- `generation_signature()` and job snapshot: include segment text, acting direction, reference, and pronunciation dictionary. A running job uses one settings snapshot.
- Persistent voice state: store instructions and references as validated metadata. Confirm an alternate sample exists and is available for the character.
- `web/index.html` / `web/app.js`: place a collapsible panel beside the relevant dialogue segment. Filtering and saving must not reload the whole list.
- Audio Library: represent TTS candidates, active files, and conversion variants separately. The package builder reads only explicitly selected dialogue files.
- Tests use engine stubs and local state, without downloads, CUDA, or actual synthesis in CI.

## Risks and safeguards

| Risk | Safeguard |
|---|---|
| Emotion prompts change VoxCPM2 timbre or pronunciation | Short presets, A/B with the same WAV, unchanged defaults, quick neutral reset. |
| Faithful mode does not apply style controls | Explain that faithful reference reproduction has priority in this mode. |
| Reverb does not respond to emotional UI text | Use reference selection as control. Avoid unsupported API instructions. |
| Too many variants slow or overload the server | Limit sequential queues, avoid automatic bulk variants, and allow interruption. |
| Alternate sample selection overwrites the base voice | Separate base and emotional references. Always show the active state. |
| Dictionary changes meaning or enters the package | Preview, synthesis-only scope, and package text compatibility tests. |
| Technical metrics create false confidence | Label metrics as hints. Assess emotion, accent, and accuracy by listening. |

## Outside scope

- Model training/fine-tuning, engine replacement, weight updates, or license changes.
- Automatic emotion recognition and voice changes without user consent.
- Reverb emotion generation from text prompts alone.
- Phonetic conversion of all Polish dialogue.
- Automatic regeneration or deletion of approved recordings.
- Automatic overwriting of active references or current audio files.
- Training or using an emotion classifier to choose performances independently.

## Sources and project materials

- [Reverb-TTS: limitations, languages, and text preparation](https://huggingface.co/software-mansion/Reverb-TTS)
- [Reverb-TTS: generation and sampler API](https://github.com/software-mansion-labs/Reverb-TTS/blob/main/reverb_tts/tts.py)
- [VoxCPM2: controlled cloning and style control](https://huggingface.co/openbmb/VoxCPM2)
- [VoxCPM2 control research](research-voxcpm-voice-controls.md)
- [VoxCPM2 pronunciation and quality research](research-voxcpm-pronunciation-quality.md)
- [Voice Design and sample library plan](voice-design-plan.md)
