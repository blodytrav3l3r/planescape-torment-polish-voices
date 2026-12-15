# Plan: change the game location from the interface

## Main goal

Users can select another Planescape: Torment EE installation in the studio, validate it, and safely apply the change after current jobs finish. Active generation, approved audio, voice state, and the current manifest remain intact.

## State at the time of planning

- The game path is stored in the private, Git-ignored `config/local.toml`, under `[game].root`.
- `scripts/setup_local_config.ps1` checks `lang/<language>/dialog.tlk` at startup. `scripts/run_voice_studio.ps1` then rebuilds the manifest and starts the server.
- `app/server.py` loads configuration, the manifest, and dialogue indexes when the process starts. Editing the configuration file does not reload the running server.
- Manifest building uses the Polish TLK and KEY/BIFF/DLG indexes. The builder accepts `config_path` and `output_path`, allowing a candidate to be checked using temporary files without overwriting the active manifest.
- The application tracks active generation and package build jobs. Changing the path must not interrupt or restart these jobs.

## Existing project patterns

- Path and TLK marker validation: `scripts/setup_local_config.ps1` (`Resolve-ConfiguredPath`, `Read-ValidPath`).
- Configuration loading and path resolution: `scripts/build_dialogue_manifest.py` (`load_config`, `configured_path`).
- Candidate manifest building: `scripts/build_dialogue_manifest.py` (`build_manifest(config_path, output_path)`). Always supply a temporary `output_path` during validation.
- Job protection: `app/server.py` (`ACTIVE_GENERATION_STATES`, `JOBS`, `PACKAGE_JOBS`, `GENERATION_LOCK`) and existing generation and packaging endpoints.
- View integration and UI translation: `web/index.html`, `web/app.js`, and the existing PL/EN mechanism.
- Privacy: `config/local.toml` is excluded by `.gitignore`. Do not expose the game path in logs, public reports, or telemetry.

## Implementation phases

### Phase 0 — contract and safety invariants

**Purpose** Establish the boundaries before the interface can write local configuration.

- Confirm the exact generation and package build states and configuration format during implementation. At the time of planning, no project settings endpoint exists.
- Establish the invariants: no automatic restarts, no rebuilding the active manifest, and no changes to `generated/audio`, `studio-state.json`, voice profiles, samples, or game data.
- Keep all path operations local. The API is available only through loopback under the existing application trust model.

### Phase 1 — location settings screen

**Purpose** Allow users to change the game directory from the studio without editing TOML manually.

- Add a Game location section to application settings with the current path, an edit field, Check and Apply after jobs finish buttons, and Cancel.
- Show the file expected by the validator, such as `lang/pl_PL/dialog.tlk`, and validation status. Display the path locally without appending it to logs.
- Add Polish and English strings through the existing i18n system.
- For the first version, accept a pasted or typed full path. Browser folder pickers do not expose the local directory path to the application for security reasons.

### Phase 2 — safe candidate validation

**Purpose** Detect an incorrect directory before saving it, so the next startup does not fail.

- Add local endpoints to read the current path and validate a new path. Accept only a string path, normalize it, and explicitly reject missing directories, TLK files, or essential game resources.
- Check the game structure and read TLK/KEY first. Build a trial manifest in a local temporary directory using a copy of the configuration with only `game.root` changed.
- Show the trial results: dialogue and character counts, resource index availability, and specific errors. Leave the main `config/local.toml` and manifest unchanged in this phase.
- Restrict the endpoint to the existing local trust boundary. Do not allow changes to other TOML fields or return arbitrary file contents.

### Phase 3 — deferred application and job protection

**Purpose** Keep the change from interfering with audio or jobs using the currently loaded data.

- During generation or package building, allow form editing but block expensive validation I/O and saving. Explain that the change can be applied after all jobs finish.
- After jobs finish, validate the candidate again, require explicit confirmation, back up the existing `local.toml`, and write the new file atomically.
- Do not reload `MOD_ROOT`, `MANIFEST`, dialogue indexes, or the model in the running process. Explain that the new path takes effect after a manual studio restart.
- On restart, rebuild the manifest through the standard launcher. Back up the existing manifest before replacement and provide a clear error and rollback if building fails.
- Do not move or delete generated audio, approvals, translations, references, or models. If the new game has a different number or set of StrRefs, warn about possible incompatibility before applying the change.

### Phase 4 — tests and safe rollout

**Purpose** Confirm that the setting handles valid and invalid paths without losing existing data.

- Backend tests: read the current location, valid directory, missing directory/TLK/KEY, spaces and diacritics in paths, write failures, and preservation of the old configuration after failure.
- Job safety tests: validation and saving must not restart or stop generation or compilation. Applying the change remains unavailable until jobs finish.
- Builder integration test: the trial manifest goes only to a temporary directory, and the active manifest and audio remain unchanged. A restart test confirms use of the new path and restoration of the previous configuration.
- Manually verify the UI in both languages, including waiting for jobs and restart required messages. Perform tests and rollout only after the current generation finishes.

## Risks and safeguards

| Risk | Safeguard |
| --- | --- |
| Invalid or incomplete game installation | Validate TLK and resources and build a trial manifest before saving. |
| New installation has different dialogue data | Show the difference in the summary, retain a backup of the old manifest, and require confirmation. |
| Change during long generation | Do not restart, reload, or save settings until generation and compilation are idle. |
| Loss of local recordings or approvals | Change only `game.root`; leave audio and state directories untouched. |
| Disclosure of a private path | Keep it in ignored `config/local.toml` and out of public logs and reports. |

## Outside the scope of this change

- Automatic detection of Steam/GOG installations.
- Selecting the game language or mod source in the same form.
- Switching games dynamically without a restart.
- Moving generated audio, models, samples, or state to the new installation.
- Implementing the plan at the time it was written. This document recorded the plan without changing code, local configuration, the manifest, server, or audio files.
