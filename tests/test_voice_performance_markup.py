import pytest

from app import acting_cues
from app.acting_cues import acting_cues_for_segments
from app import server
from app.voice_markup import INLINE_VOICE_STYLES, parse_inline_voice_styles, strip_inline_voice_styles
from app.voice_segments import split_voice_segments


def test_inline_style_markup_splits_speech_into_neutral_and_whispered_spans():
    spans = parse_inline_voice_styles('Powiedz <szept>to ciszej</szept> teraz.')

    assert spans == [
        {"text": "Powiedz ", "style": None},
        {"text": "to ciszej", "style": "szept"},
        {"text": " teraz.", "style": None},
    ]


def test_sibilant_marker_splits_the_span_and_keeps_the_spoken_words():
    text = "Powiedział <syk>zostań tutaj</syk>."

    assert parse_inline_voice_styles(text) == [
        {"text": "Powiedział ", "style": None},
        {"text": "zostań tutaj.", "style": "syk"},
    ]
    assert strip_inline_voice_styles(text) == "Powiedział zostań tutaj."


def test_reluctant_and_disgusted_inline_styles_have_distinct_instructions():
    reluctant = INLINE_VOICE_STYLES["niechętnie"]
    disgusted = INLINE_VOICE_STYLES["obrzydliwie"]

    assert "with reluctance" in reluctant
    assert "restrained disgust" in disgusted


def test_inline_style_markup_rejects_unknown_tags_instead_of_exporting_them():
    with pytest.raises(ValueError, match="Nieznany znacznik"):
        parse_inline_voice_styles("Powiedz <nieznany>to</nieznany>.")


def test_game_action_tags_inside_note_do_not_break_voice_processing(monkeypatch):
    monkeypatch.setattr(server, "voice_profile_signature", lambda *_args: None)
    line = {
        "id": "read-note-64267",
        "strref": 64267,
        "speaker_id": "narrator",
        "canonical_speaker_id": "narrator",
        "english_text": "You read a note.",
    }
    text = "Czytasz notatkę.\n\n^NNOTE: <READSTUFF>^-"
    state = {"voice_profiles": {}, "acting_directions": {}, "tts_engine": "voxcpm2"}

    signature = server.generation_signature(line, text, state)
    segments = server.line_synthesis_segments(line, text, "voxcpm2")

    assert signature
    assert server.clean_tts_text(segments[0]["text"]) == "Czytasz notatkę."
    assert strip_inline_voice_styles(text) == text


def test_generation_signature_reuses_prepared_voice_segments(monkeypatch):
    original = server.line_voice_segments
    calls = 0

    def counted_segments(line, text):
        nonlocal calls
        calls += 1
        return original(line, text)

    monkeypatch.setattr(server, "line_voice_segments", counted_segments)
    monkeypatch.setattr(server, "voice_profile_signature", lambda *_args: None)
    line = {
        "id": "signature-segments",
        "strref": 1,
        "speaker_id": "narrator",
        "canonical_speaker_id": "narrator",
        "english_text": "A narrator speaks.",
    }
    state = {"voice_profiles": {}, "acting_directions": {}, "tts_engine": "voxcpm2"}

    server.generation_signature(line, "Narrator mówi.", state)

    assert calls == 1


def test_voice_segmentation_reuses_exact_text_and_returns_independent_segments(monkeypatch):
    server._cached_voice_segments.cache_clear()
    original = server.split_voice_segments
    calls = []

    def counted_split(text, speaker_id):
        calls.append((text, speaker_id))
        return original(text, speaker_id)

    monkeypatch.setattr(server, "split_voice_segments", counted_split)
    line = {"speaker_id": "deion", "canonical_speaker_id": "deion"}
    text = 'Deion mówi: „Zostań tutaj.”'

    first = server.line_voice_segments(line, text)
    second = server.line_voice_segments(line, text)
    second[0]["text"] = "zmieniony tekst"
    third = server.line_voice_segments(line, text)
    server.line_voice_segments(line, text + " Naprawdę.")

    assert calls == [(text, "deion"), (text + " Naprawdę.", "deion")]
    assert first[0]["text"] == "Deion mówi:"
    assert third[0]["text"] == "Deion mówi:"
    assert first is not third
    assert first[0] is not third[0]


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
        "label": "Automatyczna wskazówka z narracji EN",
        "intent": "neutral",
        "delivery": "whisper",
        "custom_instruction": "",
    }


def test_uniform_polish_roles_skip_english_cue_analysis(monkeypatch):
    segments = [
        {"role": "character", "speaker_id": "ignus", "text": "Powiedz to."},
        {"role": "character", "speaker_id": "ignus", "text": "Teraz."},
    ]

    def fail_if_english_is_split(*_args, **_kwargs):
        pytest.fail("English narration cannot add a cue without mixed Polish roles")

    monkeypatch.setattr(acting_cues, "split_voice_segments", fail_if_english_is_split)

    assert acting_cues_for_segments("Ignus whispers, 'go now.'", segments, "ignus") == [None, None]


@pytest.mark.parametrize(
    "english_text",
    [
        'Ignus enters the room and says, "Stay back."',
        'Someone whispers, "Stay back."',
    ],
)
def test_english_cue_analysis_skips_segmenting_without_named_cue_candidate(monkeypatch, english_text):
    segments = [
        {"role": "narrator", "speaker_id": None, "text": "Ignus wchodzi."},
        {"role": "character", "speaker_id": "ignus", "text": "Zostań."},
    ]

    def fail_if_english_is_split(*_args, **_kwargs):
        pytest.fail("English text without both a cue and the target speaker cannot add acting cues")

    monkeypatch.setattr(acting_cues, "split_voice_segments", fail_if_english_is_split)

    assert acting_cues_for_segments(english_text, segments, "ignus", "Ignus") == [None, None]


def test_speaker_name_pattern_is_reused_between_cue_checks():
    acting_cues._speaker_name_pattern.cache_clear()
    segments = split_voice_segments('Ignus mówi: „Pamiętam.”', "ignus")

    acting_cues_for_segments('Ignus leans close and whispers, "I remember."', segments, "ignus", "Ignus")
    first_hits = acting_cues._speaker_name_pattern.cache_info().hits
    acting_cues_for_segments('Ignus leans close and whispers, "I remember."', segments, "ignus", "Ignus")
    second_hits = acting_cues._speaker_name_pattern.cache_info().hits

    assert second_hits > first_hits


def test_vhailor_italic_dialogue_routes_to_character_without_changing_other_speakers():
    line = {"speaker_id": "vhail", "canonical_speaker_id": "vhail"}
    text = "Wreszcie z hełmu dobywa się głos: *Stan drzewa nie ma dla mnie znaczenia.*"

    segments = server.line_voice_segments(line, text)
    other_speaker_segments = server.line_voice_segments({"speaker_id": "ignus"}, text)
    narration_with_emphasis = server.line_voice_segments(
        line,
        "Vhailor podnosi topór i po prostu *czeka*.",
    )
    speech_cue = server.line_voice_segments(line, "Vhailor szepcze *nie.* i odchodzi.")
    emphasized_word = server.line_voice_segments(line, "Vhailor patrzy przed siebie. *nie.* i odchodzi.")
    emphasized_title = server.line_voice_segments(line, "Na ścianie widnieje *Miecz Sprawiedliwości*.")
    emphasized_sentence = server.line_voice_segments(
        line,
        "Vhailor patrzy przed siebie. *Nigdy.* Wydawał się niezłomny.",
    )
    emphasized_title_sentence = server.line_voice_segments(
        line,
        "Vhailor podniósł miecz. *Miecz Sprawiedliwości.* Potem odszedł.",
    )
    emphasized_outer_title = server.line_voice_segments(line, "*Miecz Sprawiedliwości.*")
    double_star_dialogue = server.line_voice_segments(
        line,
        "**Stan drzewa nie ma dla mnie znaczenia.**",
    )
    separated_dialogue = server.line_voice_segments(
        line,
        "*Pamiętam.* Oczy Vhailora błyszczą. *Moja pamięć jest trudna do ogarnięcia.*",
    )

    assert [(segment["role"], segment.get("speaker_id")) for segment in segments] == [
        ("narrator", None), ("character", "vhail"),
    ]
    assert segments[1]["text"] == "Stan drzewa nie ma dla mnie znaczenia."
    assert [(segment["role"], segment.get("speaker_id")) for segment in other_speaker_segments] == [
        ("narrator", None),
    ]
    assert [(segment["role"], segment.get("speaker_id")) for segment in narration_with_emphasis] == [
        ("narrator", None),
    ]
    assert [(segment["role"], segment.get("speaker_id")) for segment in speech_cue] == [
        ("narrator", None), ("character", "vhail"), ("narrator", None),
    ]
    assert [(segment["role"], segment.get("speaker_id")) for segment in emphasized_word] == [
        ("narrator", None),
    ]
    assert [(segment["role"], segment.get("speaker_id")) for segment in emphasized_title] == [
        ("narrator", None),
    ]
    assert [(segment["role"], segment.get("speaker_id")) for segment in emphasized_sentence] == [
        ("narrator", None),
    ]
    assert [(segment["role"], segment.get("speaker_id")) for segment in emphasized_title_sentence] == [
        ("narrator", None),
    ]
    assert [(segment["role"], segment.get("speaker_id")) for segment in emphasized_outer_title] == [
        ("narrator", None),
    ]
    assert [(segment["role"], segment.get("speaker_id")) for segment in double_star_dialogue] == [
        ("character", "vhail"),
    ]
    assert double_star_dialogue[0]["text"] == "Stan drzewa nie ma dla mnie znaczenia."
    assert [(segment["role"], segment.get("speaker_id")) for segment in separated_dialogue] == [
        ("character", "vhail"), ("narrator", None), ("character", "vhail"),
    ]
    assert "*Stan drzewa nie ma dla mnie znaczenia.*" in text


def test_automatic_cues_capture_explicit_emotion_and_hiss_for_the_named_speaker():
    english = 'Ignus, furious and trembling, hisses, "I remember."'
    polish = 'Ignus, wściekły i drżący, syczy: „Pamiętam.”'
    segments = split_voice_segments(polish, "ignus")

    cues = acting_cues_for_segments(english, segments, "ignus", "Ignus")

    assert cues[1]["intent"] == "angry"
    assert cues[1]["delivery"] == "hiss"
    assert "hissing delivery" in server.acting_instruction(cues[1])


@pytest.mark.parametrize(
    ("english", "expected_intent"),
    [
        ('Ignus looks terrified and says, "Stay back."', "afraid"),
        ('Ignus, heartbroken, whispers, "I remember."', "sad"),
        ('Ignus answers sarcastically, "Of course."', "ironic"),
        ('Ignus speaks tenderly: "You are safe."', "tender"),
        ('Ignus reluctantly says, "Fine."', "reluctant"),
        ('Ignus speaks with revulsion: "Get away."', "disgusted"),
    ],
)
def test_explicit_narration_maps_emotion_to_character_segment(english, expected_intent):
    segments = split_voice_segments('Ignus mówi: „Zostań.”', "ignus")

    cues = acting_cues_for_segments(english, segments, "ignus", "Ignus")

    assert cues[1]["intent"] == expected_intent


def test_automatic_cue_does_not_assign_another_characters_delivery():
    english = 'Morte shouts, "Stay back."'
    segments = split_voice_segments('Ignus mówi: „Zostań.”', "ignus")

    cues = acting_cues_for_segments(english, segments, "ignus", "Ignus")

    assert cues[1] is None


def test_automatic_emotion_cue_does_not_apply_to_a_different_named_actor():
    english = 'Ignus watches as Morte shouts, "Stay back."'
    segments = split_voice_segments('Ignus mówi: „Zostań.”', "ignus")

    cues = acting_cues_for_segments(english, segments, "ignus", "Ignus")

    assert cues[1] is None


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


def test_sibilant_markup_generates_a_controlled_hiss_instruction():
    line = {
        "id": "inline-demo",
        "speaker_id": "dakkon",
        "speaker_name": "Dakkon",
        "canonical_speaker_id": "dakkon",
        "english_text": 'Dakkon says, "Stay."',
    }
    state = {"voice_profiles": {}, "acting_directions": {}, "tts_engine": "voxcpm2"}
    segments = server.line_synthesis_segments(line, '"<syk>Zostań.</syk>"', "voxcpm2")
    sibilant = next(segment for segment in segments if segment["inline_style"] == "syk")
    profile = {"controls": {**server.DEFAULT_VOICE_CONTROLS, "mode": "controlled"}}
    options = server.generation_options(
        sibilant["text"], profile, server.Path("reference.wav"),
        performance_instruction=sibilant["inline_instruction"],
    )

    assert "hissing delivery" in options["text"]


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


def test_inline_instruction_changes_generation_signature(monkeypatch):
    line = next(item for item in server.LINES if item["id"] == "dakkon-audio")
    state = server.state_snapshot()
    text = '"<syk>Zostań.</syk>"'
    initial_signature = server.generation_signature(line, text, state)
    monkeypatch.setattr(server, "INLINE_VOICE_STYLES", {**server.INLINE_VOICE_STYLES, "syk": "Use a softer hiss."})

    changed_signature = server.generation_signature(line, text, state)

    assert changed_signature != initial_signature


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
