"""Copy every active character voice reference into that character's library.

Run with ``--apply`` to materialize the references. The script keeps a timestamped
studio-state backup and validates the full next state before switching profiles.
"""

from __future__ import annotations

import argparse
import copy
import io
import shutil
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import game_voices, server


def speaker_names() -> dict[str, str]:
    names = {speaker_id: item["speaker_name"] for speaker_id, item in server.CHARACTER_BY_ID.items()}
    names[server.NARRATOR_PROFILE_ID] = "Narrator"
    names[server.NAMELESS_PROFILE_ID] = "Bezimienny"
    return names


def profile_to_library_entry(
    speaker_id: str,
    name: str,
    profile: dict[str, Any],
    transcript: str | None,
    sample_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    language = profile.get("reference_language", "en")
    is_trimmed = bool(profile.get("trim_accepted_by_user"))
    source_kind = str(profile.get("kind", "missing"))
    source_label = str(profile.get("game_resref") or profile.get("filename") or profile.get("line_id") or source_kind)
    sample_name = f"{name} · domyślna próbka" + (" · wycięty fragment" if is_trimmed else "")
    sample = {
        "id": sample_id,
        "name": sample_name[:120],
        "text": str(transcript or profile.get("transcript", "")),
        "language": language,
        "origin": "active-reference",
        "source_kind": source_kind,
        "source_label": source_label[:180],
        "trimmed_fragment": is_trimmed,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "controls": copy.deepcopy(profile.get("controls", server.project_default_voice_controls(speaker_id))),
    }
    kept = {
        key: copy.deepcopy(value)
        for key, value in profile.items()
        if key not in {
            "kind", "line_id", "filename", "game_resref", "source_line_id",
            "source_sample_id", "source_sample_speaker_id", "uses_default_reference",
            "drama3_reference_tuning", "drama3_reference_gender", "drama3_settings",
        }
    }
    next_profile = {
        **kept,
        "kind": "upload",
        "reference_language": language,
        "transcript": str(transcript or profile.get("transcript", "")),
        "source_sample_id": sample_id,
        "source_sample_speaker_id": speaker_id,
        "controls": copy.deepcopy(profile.get("controls", server.project_default_voice_controls(speaker_id))),
    }
    return sample, next_profile


def active_audio(profile: dict[str, Any], reference_path: Path) -> bytes:
    if profile.get("kind") == "game_pl":
        data = game_voices.wav(server.GAME_ROOT_AT_START, str(profile["game_resref"]))
    else:
        data = reference_path.read_bytes()
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return data
    audio, rate = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    output = io.BytesIO()
    sf.write(output, audio, rate, format="WAV", subtype="PCM_16")
    return output.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Copy active references and make them the default library samples.")
    args = parser.parse_args()

    state = server.state_snapshot()
    names = speaker_names()
    prepared: list[tuple[str, dict[str, Any], dict[str, Any], bytes, Path]] = []
    skipped: list[str] = []
    failures: list[str] = []

    for speaker_id, name in names.items():
        profile, reference_path, transcript = server.profile_reference(speaker_id, state)
        if not profile or not reference_path or not reference_path.is_file():
            failures.append(f"{speaker_id}: brak aktywnej próbki audio")
            continue
        current = state.get("voice_profiles", {}).get(speaker_id, {})
        sample_id = current.get("source_sample_id")
        sample_owner = current.get("source_sample_speaker_id") or speaker_id
        existing = next((item for item in state.get("voice_samples", {}).get(sample_owner, []) if item.get("id") == sample_id), None)
        sample_path = server.VOICE_SAMPLE_DIR / sample_owner / f"{sample_id}.wav" if sample_id else None
        if sample_owner == speaker_id and existing and sample_path and sample_path.is_file():
            skipped.append(speaker_id)
            continue
        try:
            data = active_audio(profile, reference_path)
            if not data or not data.startswith(b"RIFF") or data[8:12] != b"WAVE":
                raise ValueError("źródło nie jest poprawnym WAV")
            new_id = uuid.uuid4().hex
            sample, next_profile = profile_to_library_entry(speaker_id, name, profile, transcript, new_id)
            prepared.append((speaker_id, sample, next_profile, data, reference_path))
        except Exception as error:
            failures.append(f"{speaker_id}: {error}")

    print(f"Do skopiowania: {len(prepared)}; już w bibliotece: {len(skipped)}; błędy: {len(failures)}")
    for speaker_id, _sample, _profile, data, source in prepared[:12]:
        print(f"  {speaker_id}: {len(data):,} B <- {source}")
    if len(prepared) > 12:
        print(f"  ... oraz {len(prepared) - 12} kolejnych")
    for failure in failures[:40]:
        print(f"BŁĄD {failure}")
    if len(failures) > 40:
        print(f"... oraz {len(failures) - 40} kolejnych błędów")
    if failures:
        return 2
    if not args.apply:
        print("Tryb podglądu. Uruchom ponownie z --apply, aby zapisać katalog.")
        return 0

    backup = server.STATE_PATH.with_name(
        f"studio-state.before-active-samples-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    )
    shutil.copy2(server.STATE_PATH, backup)
    created_paths: list[Path] = []
    try:
        next_state = copy.deepcopy(state)
        next_profiles = dict(next_state.get("voice_profiles", {}))
        next_samples = {speaker: list(items) for speaker, items in next_state.get("voice_samples", {}).items()}
        for speaker_id, sample, profile, data, _source in prepared:
            folder = server.VOICE_SAMPLE_DIR / speaker_id
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / f"{sample['id']}.wav"
            target.write_bytes(data)
            created_paths.append(target)
            next_samples[speaker_id] = [*next_samples.get(speaker_id, []), sample]
            next_profiles[speaker_id] = profile
        next_state["voice_samples"] = next_samples
        next_state["voice_profiles"] = next_profiles
        if not server.valid_persisted_state_shape(next_state):
            raise ValueError("Nowy stan nie przeszedł walidacji aplikacji.")
        server.update_state(lambda _current: next_state)
    except Exception:
        for path in created_paths:
            path.unlink(missing_ok=True)
        raise

    print(f"Zapisano {len(prepared)} próbek. Kopia stanu: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
