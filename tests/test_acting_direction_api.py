from copy import deepcopy

import pytest
from fastapi import HTTPException

from app import server


def reset_state(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "studio-state.json")
    monkeypatch.setattr(server, "STATE", {
        "selected_ids": [], "approved_ids": [], "voice_profiles": {}, "voice_samples": {},
        "acting_directions": {}, "polish_text_overrides": {}, "excluded_strrefs": [],
        "included_strrefs": [], "replace_original_strrefs": [], "tts_engine": "voxcpm2",
        "global_inference_steps": server.DEFAULT_GLOBAL_INFERENCE_STEPS,
        "voice_quality_version": server.VOICE_QUALITY_VERSION,
        "audio_output_profile": server.DEFAULT_AUDIO_OUTPUT_PROFILE,
    })
    monkeypatch.setattr(server, "PROJECT_POLISH_TEXT_OVERRIDES", {})
    monkeypatch.setattr(server, "PROJECT_EXCLUDED_STRREFS", set())
    monkeypatch.setattr(server, "PROJECT_SILENT_STRREFS", set())


def test_acting_direction_is_applied_only_to_target_voxcpm_segment():
    direction = {"intent": "sad", "delivery": "calm", "custom_instruction": "Speak slowly."}
    profile = {"controls": {**server.DEFAULT_VOICE_CONTROLS, "mode": "controlled"}}

    options = server.generation_options("Wróć.", profile, server.Path("reference.wav"), performance_instruction=server.acting_instruction(direction))
    faithful = server.generation_options(
        "Wróć.", {"controls": {**server.DEFAULT_VOICE_CONTROLS, "mode": "faithful"}, "transcript": "Próbka."},
        server.Path("reference.wav"), performance_instruction=server.acting_instruction(direction),
    )

    assert "Convey quiet sadness" in options["text"]
    assert "Speak calmly" in options["text"]
    assert "Speak slowly." in options["text"]
    assert faithful["text"] == "Wróć."


@pytest.mark.parametrize(
    ("intent", "delivery", "instruction"),
    [
        ("tender", "hiss", "gentle tenderness"),
        ("disgusted", "trembling", "restrained disgust"),
        ("reluctant", "neutral", "reluctance without contempt"),
        ("curious", "breathy", "natural curiosity"),
        ("determined", "slow", "deliberate phrasing"),
        ("happy", "laughing", "light smile or chuckle"),
        ("sad", "crying", "Sound tearful"),
        ("neutral", "quick", "brisk but clearly intelligible"),
    ],
)
def test_extended_acting_controls_create_bounded_style_instructions(intent, delivery, instruction):
    result = server.acting_instruction({"intent": intent, "delivery": delivery})

    assert instruction in result


def test_direction_changes_signature_only_when_active_for_controlled_voxcpm(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = next(item for item in server.LINES if item["id"] == "dakkon-audio")
    state = server.state_snapshot()
    segment = server.line_voice_segments(line, line["polish_text"])[0]
    default_signature = server.generation_signature(line, line["polish_text"], state)
    directed = deepcopy(state)
    directed["acting_directions"] = {line["id"]: {"0": {
        "role": segment["role"], "speaker_id": segment.get("speaker_id", server.NARRATOR_PROFILE_ID),
        "segment_hash": server.text_hash(segment["text"]),
        "intent": "happy", "delivery": "neutral", "custom_instruction": "",
    }}}

    assert server.generation_signature(line, line["polish_text"], directed) != default_signature
    reverb = {**directed, "tts_engine": "reverb"}
    assert server.generation_signature(line, line["polish_text"], reverb) == default_signature


def test_long_synthesis_chunks_keep_the_parent_segment_direction():
    line = next(item for item in server.LINES if item["id"] == "dakkon-audio")
    text = " ".join(["Dakkon mówi bardzo długo."] * 80)
    voice_segment = server.line_voice_segments(line, text)[0]
    state = server.state_snapshot()
    state["acting_directions"] = {line["id"]: {"0": {
        "role": voice_segment["role"], "speaker_id": voice_segment.get("speaker_id", server.NARRATOR_PROFILE_ID),
        "segment_hash": server.text_hash(voice_segment["text"]),
        "intent": "happy", "delivery": "neutral", "custom_instruction": "",
    }}}

    chunks = server.line_synthesis_segments(line, text, "voxcpm2")

    assert len(chunks) > 1
    assert all(server.applicable_acting_direction(chunk, state)["intent"] == "happy" for chunk in chunks)


def test_acting_direction_endpoint_validates_segment_and_persists(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = next(item for item in server.LINES if item["id"] == "dakkon-audio")
    segment = server.line_voice_segments(line, line["polish_text"])[0]

    response = server.update_acting_direction(line["id"], {
        "segment_index": 0, "intent": "ironic", "delivery": "firm", "custom_instruction": "Dry, restrained.",
    })

    stored = server.state_snapshot()["acting_directions"][line["id"]]["0"]
    assert response["voice_segments"][0]["acting_direction"] == stored
    assert stored["role"] == segment["role"]
    assert stored["speaker_id"] == segment.get("speaker_id", server.NARRATOR_PROFILE_ID)
    with pytest.raises(HTTPException) as error:
        server.update_acting_direction(line["id"], {"segment_index": 99})
    assert error.value.status_code == 400


def test_acting_direction_endpoint_accepts_first_class_hiss(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = next(item for item in server.LINES if item["id"] == "dakkon-audio")

    response = server.update_acting_direction(line["id"], {
        "segment_index": 0, "intent": "tender", "delivery": "hiss",
    })

    direction = response["voice_segments"][0]["acting_direction"]
    assert direction["intent"] == "tender"
    assert direction["delivery"] == "hiss"


def test_translation_edit_clears_segment_directions_for_all_strref_occurrences(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = server.LINES[0]
    matching_lines = [item for item in server.LINES if item["strref"] == line["strref"]]
    state = server.state_snapshot()
    state["acting_directions"] = {
        item["id"]: {"0": {"role": "character", "speaker_id": item["speaker_id"], "segment_hash": "0" * 64, "intent": "angry", "delivery": "neutral", "custom_instruction": ""}}
        for item in matching_lines
    }
    monkeypatch.setattr(server, "STATE", state)

    server.update_translation(line["id"], {"text": "Nowy tekst dialogu."})

    assert not set(item["id"] for item in matching_lines) & set(server.state_snapshot()["acting_directions"])
