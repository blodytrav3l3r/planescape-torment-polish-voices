import json

from fastapi.testclient import TestClient
import pytest

from app import server


def _state():
    return {
        "selected_ids": [], "approved_ids": [], "voice_profiles": {}, "voice_samples": {},
        "local_voice_names": {}, "acting_directions": {}, "polish_text_overrides": {},
        "pronunciation_rules": [], "excluded_strrefs": [], "included_strrefs": [],
        "replace_original_strrefs": [], "tts_engine": "voxcpm2", "global_inference_steps": 30,
        "voice_quality_version": server.VOICE_QUALITY_VERSION,
        "audio_output_profile": server.DEFAULT_AUDIO_OUTPUT_PROFILE,
    }


def test_pronunciation_rules_replace_longest_phrase_without_cascading():
    rules = [
        {"id": "one", "term": "Ty", "spoken_as": "Taj", "speaker_id": None},
        {"id": "two", "term": "Ty! Cóż", "spoken_as": "Taj, cóż", "speaker_id": None},
        {"id": "three", "term": "Cóż", "spoken_as": "Kóż", "speaker_id": "deion"},
    ]

    result = server.apply_pronunciation_rules("Ty! Cóż, Deion.", rules, "deion")

    assert result == "Taj, cóż, Deion."


def test_character_rule_takes_precedence_over_project_rule():
    rules = [
        {"id": "project", "term": "Ty", "spoken_as": "Taj", "speaker_id": None},
        {"id": "character", "term": "Ty", "spoken_as": "Tai", "speaker_id": "dakkon"},
    ]

    assert server.apply_pronunciation_rules("Ty!", rules, "dakkon") == "Tai!"


def test_pronunciation_preview_reports_applied_rules_and_does_not_change_source_text(monkeypatch):
    line = server.LINE_BY_ID["dakkon-audio"]
    first_word = line["polish_text"].split()[0].strip('"\'.,!?')
    monkeypatch.setattr(server, "STATE", {**_state(), "pronunciation_rules": [
        {"id": "rule-1", "term": first_word, "spoken_as": "Taj", "speaker_id": None, "enabled": True},
    ]})

    result = server.pronunciation_preview(line["id"])

    assert result["source_text"] == line["polish_text"]
    assert "Taj" in result["speech_text"]
    assert result["applied_rules"] == ["rule-1"]


def test_tts_text_preview_removes_editorial_ellipsis_and_quotes_at_segment_edges():
    result = server.clean_target_tts_text("...'Najdroższy'.")

    assert result == "Najdroższy."


def test_pronunciation_rule_changes_signature_only_when_it_applies(monkeypatch):
    line = server.LINE_BY_ID["dakkon-audio"]
    state = _state()
    base = server.generation_signature(line, line["polish_text"], state)
    word = line["polish_text"].split()[0].strip('"\'.,!?')
    changed = {**state, "pronunciation_rules": [{"id": "rule", "term": word, "spoken_as": "Taj", "speaker_id": None}]}

    assert server.generation_signature(line, line["polish_text"], changed) != base


def test_generation_signature_skips_pronunciation_work_when_dictionary_is_empty(monkeypatch):
    line = server.LINE_BY_ID["dakkon-audio"]
    state = _state()
    expected_signature = server.generation_signature(
        line,
        line["polish_text"],
        {**state, "pronunciation_rules": [{"id": "unused", "term": "never-matches", "spoken_as": "unused", "speaker_id": None}]},
    )

    def fail_if_pronunciation_is_applied(*_args, **_kwargs):
        pytest.fail("An empty pronunciation dictionary cannot change TTS text")

    monkeypatch.setattr(server, "speech_text_for_speaker", fail_if_pronunciation_is_applied)

    signature = server.generation_signature(line, line["polish_text"], state)

    assert signature == expected_signature


def test_pronunciation_rules_survive_state_reload(monkeypatch, tmp_path):
    state_path = tmp_path / "state.json"
    saved = {**_state(), "pronunciation_rules": [{"id": "saved", "term": "Ty", "spoken_as": "Taj", "speaker_id": None}]}
    state_path.write_text(json.dumps(saved), encoding="utf-8")
    monkeypatch.setattr(server, "STATE_PATH", state_path)

    loaded = server.read_state()

    assert loaded["pronunciation_rules"] == saved["pronunciation_rules"]


def test_voxcpm_faithful_mode_uses_selected_verified_polish_prompt_sample():
    profile = {"transcript": "Original voice", "controls": {"mode": "faithful"}}

    options = server.generation_options(
        "Witaj, świecie.", profile, server.ROOT / "identity.wav",
        prompt_path=server.ROOT / "polish-hi-fi.wav", prompt_transcript="Witajcie.",
    )

    assert options["reference_wav_path"].endswith("identity.wav")
    assert options["prompt_wav_path"].endswith("polish-hi-fi.wav")
    assert options["prompt_text"] == "Witajcie."


def test_voxcpm_hifi_polish_sample_is_used_alongside_controlled_voice_reference():
    options = server.generation_options(
        "Ty! Cóż?", {"transcript": "Original voice", "controls": {"mode": "controlled", "style": "calm"}},
        server.ROOT / "identity.wav", prompt_path=server.ROOT / "polish-hi-fi.wav", prompt_transcript="Ty! Cóż?",
    )

    assert options["text"] == "Ty! Cóż?"
    assert options["reference_wav_path"].endswith("identity.wav")
    assert options["prompt_wav_path"].endswith("polish-hi-fi.wav")
    assert options["prompt_text"] == "Ty! Cóż?"


def test_hifi_prompt_sample_must_be_verified_polish_sample_for_same_character(monkeypatch, tmp_path):
    state = _state()
    polish_id = "a" * 32
    english_id = "b" * 32
    speaker_id = "dakkon"
    state["voice_samples"] = {speaker_id: [
        {"id": polish_id, "origin": "external", "language": "pl", "text": "Witaj.", "transcript": "Witaj.", "transcript_verified": True},
        {"id": english_id, "origin": "external", "language": "en", "text": "Hello.", "transcript": "Hello.", "transcript_verified": True},
    ]}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "samples")
    sample_path = server.VOICE_SAMPLE_DIR / speaker_id / f"{polish_id}.wav"
    sample_path.parent.mkdir(parents=True)
    sample_path.write_bytes(b"prompt")

    assert server.validate_hifi_prompt_sample(speaker_id, polish_id, state)["id"] == polish_id
    for selected_speaker, sample_id in ((speaker_id, english_id), ("circlez", polish_id), (speaker_id, "c" * 32)):
        try:
            server.validate_hifi_prompt_sample(selected_speaker, sample_id, state)
        except ValueError:
            continue
        raise AssertionError("An invalid Hi-Fi prompt sample must be rejected")


def test_hifi_selection_survives_restoring_default_voice_reference(monkeypatch, tmp_path):
    state = _state()
    sample_id = "a" * 32
    state["voice_profiles"] = {"dakkon": {"uses_default_reference": True, "hifi_prompt_sample_id": sample_id, "controls": {}}}
    state["voice_samples"] = {"dakkon": [{
        "id": sample_id, "origin": "external", "language": "pl", "text": "Witaj.",
        "transcript": "Witaj.", "transcript_verified": True,
    }]}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "samples")
    prompt = server.VOICE_SAMPLE_DIR / "dakkon" / f"{sample_id}.wav"
    prompt.parent.mkdir(parents=True)
    prompt.write_bytes(b"prompt")

    profile, _, _ = server.profile_reference("dakkon", state)

    assert profile["hifi_prompt_sample_id"] == sample_id
    assert server.hifi_prompt_reference("dakkon", profile, state)[0] == prompt


def test_audio_candidate_storage_does_not_change_active_audio_or_approval(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "VOICE_CANDIDATE_DIR", tmp_path / "candidates")
    line = server.LINE_BY_ID["dakkon-audio"]
    active_path = server.generated_path(line)
    active_path.parent.mkdir(parents=True)
    active_path.write_bytes(b"approved-audio")
    marker = server.audio_text_marker_path(line)
    marker.write_text('{"audio_storage":{"active_file":"' + active_path.name + '"}}', encoding="utf-8")
    monkeypatch.setattr(server, "STATE", {**_state(), "approved_ids": [line["id"]]})

    candidate = server.save_audio_candidate(line, b"candidate-audio", {"cfg_value": 2.0})

    assert candidate["id"]
    assert active_path.read_bytes() == b"approved-audio"
    assert server.active_generated_path(line).name == active_path.name
    assert line["id"] in server.state_snapshot()["approved_ids"]


def test_audio_candidate_respects_byte_quota(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "VOICE_CANDIDATE_DIR", tmp_path / "candidates")
    monkeypatch.setattr(server, "MAX_AUDIO_CANDIDATE_BYTES", 2)

    with pytest.raises(ValueError, match="limit miejsca"):
        server.save_audio_candidate(server.LINE_BY_ID["dakkon-audio"], b"123", {"cfg_value": 2.0})

    assert not list((tmp_path / "candidates").rglob("*.wav"))


def test_audio_candidate_rolls_back_partial_files_when_record_write_fails(monkeypatch, tmp_path):
    from pathlib import Path

    monkeypatch.setattr(server, "VOICE_CANDIDATE_DIR", tmp_path / "candidates")
    original_write_text = Path.write_text

    def write_then_fail(path, content, *args, **kwargs):
        original_write_text(path, content, *args, **kwargs)
        if path.suffix == ".json":
            raise OSError("simulated metadata write failure")
        return len(content)

    monkeypatch.setattr(Path, "write_text", write_then_fail)

    with pytest.raises(OSError, match="simulated metadata write failure"):
        server.save_audio_candidate(server.LINE_BY_ID["dakkon-audio"], b"candidate", {"cfg_value": 2.0})

    assert not list((tmp_path / "candidates").rglob("*.wav"))
    assert not list((tmp_path / "candidates").rglob("*.json"))


def test_audio_candidate_reader_rejects_symlinked_root(monkeypatch, tmp_path):
    from pathlib import Path

    root = tmp_path / "candidates"
    monkeypatch.setattr(server, "VOICE_CANDIDATE_DIR", root)
    original_is_symlink = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == root or original_is_symlink(path))

    assert server.audio_candidate_record("dakkon-audio", "a" * 32) is None


def test_project_polish_articulation_updates_profiles_without_changing_references(monkeypatch):
    state = {**_state(), "voice_profiles": {
        "dakkon": {"filename": "voice.wav", "hifi_prompt_sample_id": "a" * 32,
                   "controls": {"mode": "faithful", "accent": "source", "cfg_value": 2.4}},
    }}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "save_state", lambda value: setattr(server, "STATE", value))
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.put("/api/voice-settings/polish-articulation", headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 200
    profile = server.state_snapshot()["voice_profiles"]["dakkon"]
    assert profile["controls"]["mode"] == "controlled"
    assert profile["controls"]["accent"] == "polish"
    assert profile["controls"]["cfg_value"] == 2.4
    assert profile["filename"] == "voice.wav"
    assert profile["hifi_prompt_sample_id"] == "a" * 32
    assert server.project_default_voice_controls("circlez")["accent"] == "polish"


def test_rule_api_validates_and_persists_rules(monkeypatch):
    monkeypatch.setattr(server, "STATE", _state())
    monkeypatch.setattr(server, "save_state", lambda state: setattr(server, "STATE", state))
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.post("/api/pronunciation-rules", json={"term": "Ty! Coz", "spoken_as": "Taj, coz", "speaker_id": "dakkon"}, headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 201, response.text
    assert response.json()["term"] == "Ty! Coz"
    assert server.state_snapshot()["pronunciation_rules"][0]["speaker_id"] == "dakkon"


def test_hifi_setting_api_persists_only_verified_polish_sample(monkeypatch, tmp_path):
    state = _state()
    sample_id = "a" * 32
    state["voice_samples"] = {"dakkon": [{
        "id": sample_id, "origin": "external", "language": "pl", "text": "Witaj.",
        "transcript": "Witaj.", "transcript_verified": True,
    }]}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "samples")
    path = server.VOICE_SAMPLE_DIR / "dakkon" / f"{sample_id}.wav"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"prompt")
    monkeypatch.setattr(server, "save_state", lambda value: setattr(server, "STATE", value))
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    valid = client.put("/api/voices/dakkon/settings", json={"hifi_prompt_sample_id": sample_id}, headers={"Origin": "http://127.0.0.1:8765"})
    invalid = client.put("/api/voices/dakkon/settings", json={"hifi_prompt_sample_id": "missing"}, headers={"Origin": "http://127.0.0.1:8765"})

    assert valid.status_code == 200
    assert valid.json()["hifi_prompt_sample_id"] == sample_id
    assert invalid.status_code == 400


def test_explicit_candidate_promotion_preserves_old_audio_and_requires_review(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "VOICE_CANDIDATE_DIR", tmp_path / "candidates")
    line = server.LINE_BY_ID["dakkon-audio"]
    active_path = server.generated_path(line)
    active_path.parent.mkdir(parents=True)
    active_path.write_bytes(b"previous-approved-audio")
    server.write_audio_marker(line, {"audio_storage": {"active_file": active_path.name, "variants": []}})
    state = {**_state(), "approved_ids": [line["id"]]}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "save_state", lambda value: setattr(server, "STATE", value))
    candidate = server.save_audio_candidate(line, b"new-candidate-audio", {"cfg_value": 2.0})

    result = server.promote_audio_candidate(line["id"], candidate["id"])

    assert result["previous_audio_preserved"] is True
    assert result["approved"] is False
    assert active_path.read_bytes() == b"previous-approved-audio"
    assert server.active_generated_path(line).name != active_path.name
    assert line["id"] not in server.state_snapshot()["approved_ids"]


def test_candidate_api_generates_listenable_variants_without_touching_approved_audio(monkeypatch, tmp_path):
    import numpy as np

    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "VOICE_CANDIDATE_DIR", tmp_path / "candidates")
    state = {**_state(), "approved_ids": [line["id"]]}
    monkeypatch.setattr(server, "STATE", state)
    active_path = server.generated_path(line)
    active_path.parent.mkdir(parents=True)
    active_path.write_bytes(b"approved-audio")
    server.write_audio_marker(line, {"audio_storage": {"active_file": active_path.name, "variants": []}})

    class Model:
        engine_id = "voxcpm2"
        sample_rate = 24000

    monkeypatch.setattr(server, "load_selected_engine", lambda: Model())
    monkeypatch.setattr(server, "tracked_generate", lambda *args, **kwargs: np.full(2400, 0.1, dtype=np.float32))
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.post(
        f"/api/dialogues/{line['id']}/audio-candidates",
        json={"variants": [{"cfg_value": 1.5, "inference_timesteps": 10}, {"cfg_value": 2.5, "inference_timesteps": 20}]},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 201, response.text
    result = response.json()
    assert len(result["candidates"]) == 2
    assert result["active_audio_changed"] is False
    assert result["approved"] is True
    assert active_path.read_bytes() == b"approved-audio"
    assert server.active_generated_path(line).name == active_path.name
    assert line["id"] in server.state_snapshot()["approved_ids"]
    assert client.get(result["candidates"][0]["audio_url"]).status_code == 200
    deleted = client.delete(
        f"/api/dialogues/{line['id']}/audio-candidates/{result['candidates'][0]['id']}",
        headers={"Origin": "http://127.0.0.1:8765"},
    )
    assert deleted.status_code == 200
    remaining = client.get(f"/api/dialogues/{line['id']}/audio-candidates").json()["candidates"]
    assert len(remaining) == 1
    assert remaining[0]["id"] == result["candidates"][1]["id"]


def test_cfg_comparison_keeps_profile_inference_steps_when_not_explicit(monkeypatch, tmp_path):
    import numpy as np

    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "VOICE_CANDIDATE_DIR", tmp_path / "candidates")
    monkeypatch.setattr(server, "STATE", _state())
    profile = {"transcript": "Hello.", "controls": {"inference_steps": 17, "mode": "controlled"}}
    monkeypatch.setattr(server, "profile_reference", lambda *args: (profile, tmp_path / "reference.wav", {}))
    monkeypatch.setattr(server, "hifi_prompt_reference", lambda *args: (None, None))

    class Model:
        engine_id = "voxcpm2"
        sample_rate = 24000

    generated_options = []
    monkeypatch.setattr(server, "load_selected_engine", lambda: Model())
    monkeypatch.setattr(server, "tracked_generate", lambda _model, _kind, options: generated_options.append(options) or np.full(2400, 0.1, dtype=np.float32))
    response = TestClient(server.app, base_url="http://127.0.0.1:8765").post(
        f"/api/dialogues/{line['id']}/audio-candidates",
        json={"variants": [{"cfg_value": 1.5}, {"cfg_value": 2.5}]},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 201, response.text
    assert generated_options
    assert all(options["inference_timesteps"] == 17 for options in generated_options)


def test_candidate_created_during_settings_change_is_not_promotable(monkeypatch, tmp_path):
    import numpy as np
    from fastapi import HTTPException

    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "VOICE_CANDIDATE_DIR", tmp_path / "candidates")
    original_state = _state()
    monkeypatch.setattr(server, "STATE", original_state)

    class Model:
        engine_id = "voxcpm2"
        sample_rate = 24000

    def generate(*args, **kwargs):
        server.STATE = {**server.STATE, "pronunciation_rules": [{"id": "new", "term": "Mówię", "spoken_as": "Taj", "speaker_id": None}]}
        return np.full(2400, 0.1, dtype=np.float32)

    monkeypatch.setattr(server, "load_selected_engine", lambda: Model())
    monkeypatch.setattr(server, "tracked_generate", generate)
    response = TestClient(server.app, base_url="http://127.0.0.1:8765").post(
        f"/api/dialogues/{line['id']}/audio-candidates",
        json={"variants": [{"cfg_value": 1.5}, {"cfg_value": 2.5}]},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 201
    with pytest.raises(HTTPException) as error:
        server.promote_audio_candidate(line["id"], response.json()["candidates"][0]["id"])
    assert error.value.status_code == 409
