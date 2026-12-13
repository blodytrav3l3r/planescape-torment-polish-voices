import pytest

from app.acting_cues import acting_cues_for_segments
from app import server
from app.voice_markup import parse_inline_voice_styles, strip_inline_voice_styles
from app.voice_segments import split_voice_segments


def test_inline_style_markup_splits_speech_into_neutral_and_whispered_spans():
    spans = parse_inline_voice_styles('Powiedz <szept>to ciszej</szept> teraz.')

    assert spans == [
        {"text": "Powiedz ", "style": None},
        {"text": "to ciszej", "style": "szept"},
        {"text": " teraz.", "style": None},
    ]


def test_inline_style_markup_is_removed_from_export_text():
    assert strip_inline_voice_styles('Powiedz <szept>to ciszej</szept> teraz.') == "Powiedz to ciszej teraz."


def test_inline_style_markup_rejects_empty_spans():
    with pytest.raises(ValueError, match="nie może być pusty"):
        parse_inline_voice_styles("<szept></szept>")


def test_clear_english_narration_cue_is_approved_for_matching_character_segment():
    english = 'Ignus leans close and whispers, "I remember."'
    polish = 'Ignus pochyla się i szepcze: „Pamiętam.”'
    segments = split_voice_segments(polish, "ignus")

    cues = acting_cues_for_segments(english, segments, "ignus")

    assert cues[1] == {
        "label": "Szept w narracji EN",
        "intent": "neutral",
        "delivery": "whisper",
        "custom_instruction": "",
    }


def test_ambiguous_or_misaligned_english_context_does_not_infer_a_cue():
    english = 'Ignus grins and laughs. "I remember."'
    polish = 'Ignus się uśmiecha. „Pamiętam.”'
    segments = split_voice_segments(polish, "ignus")

    assert acting_cues_for_segments(english, segments, "ignus") == [None, None]


def test_negated_english_voice_cue_is_not_approved_automatically():
    english = 'Ignus does not whisper, "I remember."'
    polish = 'Ignus nie szepcze: „Pamiętam.”'
    segments = split_voice_segments(polish, "ignus")

    assert acting_cues_for_segments(english, segments, "ignus") == [None, None]


@pytest.mark.parametrize("narration", ["wasn't whispering", "isn't shouting", "weren’t screaming"])
def test_contracted_negation_does_not_trigger_english_voice_cue(narration):
    english = f'Ignus {narration}, "I remember."'
    polish = 'Ignus mówi: „Pamiętam.”'
    segments = split_voice_segments(polish, "ignus")

    assert acting_cues_for_segments(english, segments, "ignus") == [None, None]


def test_synthesis_splits_inline_whisper_and_uses_approved_english_cue_by_default():
    line = {
        "id": "inline-demo",
        "speaker_id": "dakkon",
        "speaker_name": "Dakkon",
        "canonical_speaker_id": "dakkon",
        "english_text": 'Dakkon leans close and whispers, "I remember."',
    }

    segments = server.line_synthesis_segments(
        line,
        'Dakkon pochyla się i szepcze: "Pamiętam <szept>to dobrze</szept>."',
        "voxcpm2",
    )

    character_segments = [segment for segment in segments if segment["role"] == "character"]
    source_direction = server.applicable_acting_direction(character_segments[0], {"acting_directions": {}})
    assert any(segment["inline_style"] == "szept" and segment["text"].startswith("to dobrze") for segment in character_segments)
    assert source_direction["delivery"] == "whisper"


def test_inline_style_markers_are_rejected_for_reverb():
    line = {
        "id": "inline-demo",
        "speaker_id": "dakkon",
        "speaker_name": "Dakkon",
        "canonical_speaker_id": "dakkon",
        "english_text": '"A line."',
    }

    with pytest.raises(RuntimeError, match="VoxCPM2"):
        server.line_synthesis_segments(line, '"<szept>Linia.</szept>"', "reverb")


def test_package_text_removes_inline_style_markers_but_keeps_spoken_words():
    line = {"id": "inline-demo", "strref": 1, "polish_text": "Tekst bazowy."}
    state = {"polish_text_overrides": {"1": "Powiedz <szept>to ciszej</szept> teraz."}}

    assert server.package_polish_text(line, state) == "Powiedz to ciszej teraz."


def test_translation_api_rejects_unpaired_style_markers(monkeypatch, tmp_path):
    line = next(item for item in server.LINES if item["id"] == "dakkon-audio")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "studio-state.json")
    monkeypatch.setattr(server, "STATE", {
        "selected_ids": [], "approved_ids": [], "voice_profiles": {}, "voice_samples": {},
        "acting_directions": {}, "polish_text_overrides": {}, "excluded_strrefs": [],
        "included_strrefs": [], "replace_original_strrefs": [], "tts_engine": "voxcpm2",
        "global_inference_steps": server.DEFAULT_GLOBAL_INFERENCE_STEPS,
        "voice_quality_version": server.VOICE_QUALITY_VERSION,
        "audio_output_profile": server.DEFAULT_AUDIO_OUTPUT_PROFILE,
    })

    with pytest.raises(server.HTTPException) as error:
        server.update_translation(line["id"], {"text": '"Mówię <szept>cicho."'})

    assert error.value.status_code == 400
    assert "znacznik" in error.value.detail.lower()


def test_automatic_narration_cues_only_change_controlled_voxcpm_signatures(monkeypatch):
    monkeypatch.setattr(server, "voice_profile_signature", lambda *_args: None)
    line = {
        "id": "signature-demo",
        "speaker_id": "dakkon",
        "speaker_name": "Dakkon",
        "canonical_speaker_id": "dakkon",
        "english_text": 'Dakkon whispers, "I remember."',
    }
    translation = 'Szepcze: "Pamiętam."'
    state = {"voice_profiles": {}, "acting_directions": {}, "tts_engine": "voxcpm2"}
    reverb_state = {**state, "tts_engine": "reverb"}
    without_cue = {**line, "english_text": 'Dakkon says, "I remember."'}

    assert server.generation_signature(line, translation, state) != server.generation_signature(without_cue, translation, state)
    assert server.generation_signature(line, translation, reverb_state) == server.generation_signature(without_cue, translation, reverb_state)


@pytest.mark.parametrize(
    "text",
    [
        "Niedomknięte <szept>znaczniki",
        "Zamknięcie bez otwarcia</szept>",
        "<szept>Nie można <krzyk>nakładać</krzyk></szept>",
    ],
)
def test_inline_style_markup_rejects_malformed_or_nested_tags(text):
    with pytest.raises(ValueError):
        parse_inline_voice_styles(text)
