import hashlib
import json
from copy import deepcopy

from app import server


def test_voice_profile_signature_tracks_selected_sample_identity():
    base_state = deepcopy(server.state_snapshot())
    base_state["voice_profiles"]["dakkon"] = {
        "kind": "upload",
        "filename": "missing-sample.wav",
        "transcript": "Test sample",
        "source_sample_speaker_id": "circlez",
        "source_sample_id": "sample-123",
    }
    changed_state = deepcopy(base_state)
    changed_state["voice_profiles"]["dakkon"]["source_sample_id"] = "sample-456"

    profile_signature = server.voice_profile_signature("dakkon", base_state)
    line = next(item for item in server.LINES if item["id"] == "dakkon-audio")
    initial_generation = server.generation_signature(line, line["polish_text"], base_state)
    changed_generation = server.generation_signature(line, line["polish_text"], changed_state)

    assert profile_signature["source_sample_speaker_id"] == "circlez"
    assert profile_signature["source_sample_id"] == "sample-123"
    assert changed_generation != initial_generation


def test_saving_active_reference_to_library_does_not_change_signature():
    state = deepcopy(server.state_snapshot())
    state["voice_profiles"]["dakkon"] = {
        "kind": "upload",
        "filename": "existing-reference.wav",
        "transcript": "Test sample",
        "source_sample_id": "sample-123",
    }
    state["voice_samples"]["dakkon"] = [{
        "id": "sample-123",
        "origin": "active-reference",
        "filename": "existing-reference.wav",
    }]

    signature = server.voice_profile_signature("dakkon", state)

    assert "source_sample_id" not in signature


def test_audio_with_legacy_profile_signature_remains_current(monkeypatch, tmp_path):
    line = next(item for item in server.LINES if item["id"] == "dakkon-audio")
    state = server.state_snapshot()
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)

    text = server.effective_polish_text(line, state)
    segments = server.line_voice_segments(line, text)
    speaker_ids = sorted({segment.get("speaker_id", server.NARRATOR_PROFILE_ID) for segment in segments})
    profiles = {}
    for speaker_id in speaker_ids:
        profile = server.voice_profile_signature(speaker_id, state)
        profiles[speaker_id] = {
            key: value
            for key, value in profile.items()
            if key not in {"source_sample_id", "source_sample_speaker_id"}
        } if profile else None
    legacy_payload = {
        "pipeline": server.VOICE_PIPELINE_VERSION,
        "text": text,
        "segments": segments,
        "profiles": profiles,
    }
    legacy_signature = hashlib.sha256(
        json.dumps(legacy_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    audio_path = server.generated_path(line)
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    audio_path.write_bytes(b"existing audio")
    server.audio_text_marker_path(line).write_text(
        json.dumps({"generation_sha256": legacy_signature}),
        encoding="utf-8",
    )

    assert server.generated_audio_is_current(line, text, state)
