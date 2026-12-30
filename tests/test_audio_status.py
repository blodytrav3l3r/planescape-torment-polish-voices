from unittest.mock import Mock

from app.audio_status import AudioStatusDependencies, build_project_audio_status_index


def test_status_builder_caches_missing_audio_for_nonselected_engine():
    line = {
        "id": "line-1",
        "speaker_id": "dakkon",
        "strref": 1,
        "polish_text": "Witaj.",
    }
    state = {
        "tts_engine": "voxcpm2",
        "legacy_audio_engine": "reverb",
    }
    unused = Mock(side_effect=AssertionError("unexpected status dependency call"))
    dependencies = AudioStatusDependencies(
        selected_model_records_for_lines=lambda _lines, _engine: {"line-1": ({}, None)},
        line_voice_segments=unused,
        effective_polish_text=unused,
        profile_signature_snapshot=unused,
        generated_audio_marker_inventory=unused,
        warm_audio_marker_cache=unused,
        read_audio_marker_from_inventory=unused,
        generated_audio_file_inventory=unused,
        active_generated_path_from_inventory=unused,
        active_generated_path=unused,
        generated_path=unused,
        read_audio_marker=unused,
        is_silent_strref=unused,
        generation_signature=unused,
        generated_audio_is_current=unused,
        has_saved_generated_audio=unused,
        current_generated_audio=unused,
        narrator_profile_id="narrator",
        inventory_line_threshold=64,
    )

    statuses, next_entries = build_project_audio_status_index(
        state,
        [line],
        cached_entries={},
        dependencies=dependencies,
    )

    assert statuses == {"line-1": {"saved": False, "current": False, "approved": False}}
    assert next_entries["line-1"] == (
        ("voxcpm2", "reverb", "no-selected-model-audio"),
        {"saved": False, "current": False, "approved": False},
    )


def test_status_builder_reuses_effective_text_when_calculating_status(tmp_path):
    audio_path = tmp_path / "line-1.wav"
    audio_path.write_bytes(b"audio")
    line = {
        "id": "line-1",
        "speaker_id": "dakkon",
        "strref": 1,
        "polish_text": "Witaj.",
    }
    state = {"tts_engine": "voxcpm2", "legacy_audio_engine": "reverb", "approved_ids": []}
    effective_text = Mock(return_value="Witaj.")
    dependencies = AudioStatusDependencies(
        selected_model_records_for_lines=lambda _lines, _engine: {
            "line-1": ({"generation_sha256": "signature", "approved": True}, audio_path),
        },
        line_voice_segments=lambda _line, _text: [{"speaker_id": "dakkon", "role": "character", "text": "Witaj."}],
        effective_polish_text=effective_text,
        profile_signature_snapshot=lambda _speakers, _state, progress_callback=None: {},
        generated_audio_marker_inventory=lambda _lines: {},
        warm_audio_marker_cache=lambda _inventory: None,
        read_audio_marker_from_inventory=lambda *_args, **_kwargs: {},
        generated_audio_file_inventory=lambda _lines: {},
        active_generated_path_from_inventory=lambda *_args, **_kwargs: None,
        active_generated_path=lambda *_args, **_kwargs: audio_path,
        generated_path=lambda _line: audio_path,
        read_audio_marker=lambda _line: {},
        is_silent_strref=lambda _line, _state: False,
        generation_signature=lambda *_args: "signature",
        generated_audio_is_current=lambda *_args, **_kwargs: True,
        has_saved_generated_audio=lambda *_args: True,
        current_generated_audio=lambda *_args: True,
        narrator_profile_id="narrator",
        inventory_line_threshold=64,
    )

    statuses, _next_entries = build_project_audio_status_index(
        state,
        [line],
        cached_entries={},
        dependencies=dependencies,
    )

    assert statuses == {"line-1": {"saved": True, "current": True, "approved": True}}
    effective_text.assert_called_once_with(line, state)


def test_summary_status_skips_current_audio_work_for_approved_model_lines(tmp_path):
    audio_path = tmp_path / "line-1.wav"
    audio_path.write_bytes(b"audio")
    line = {"id": "line-1", "speaker_id": "dakkon", "strref": 1, "polish_text": "Witaj."}
    state = {"tts_engine": "drama3-w4a8", "legacy_audio_engine": "voxcpm2", "approved_ids": []}
    unused = Mock(side_effect=AssertionError("approved audio does not need TTS freshness work for summary counts"))
    dependencies = AudioStatusDependencies(
        selected_model_records_for_lines=lambda _lines, _engine: {
            "line-1": ({"approved": True, "generation_sha256": "signature"}, audio_path),
        },
        line_voice_segments=unused,
        effective_polish_text=unused,
        profile_signature_snapshot=unused,
        generated_audio_marker_inventory=unused,
        warm_audio_marker_cache=unused,
        read_audio_marker_from_inventory=unused,
        generated_audio_file_inventory=unused,
        active_generated_path_from_inventory=unused,
        active_generated_path=unused,
        generated_path=unused,
        read_audio_marker=unused,
        is_silent_strref=lambda *_args: False,
        generation_signature=unused,
        generated_audio_is_current=unused,
        has_saved_generated_audio=unused,
        current_generated_audio=unused,
        narrator_profile_id="narrator",
        inventory_line_threshold=64,
    )

    statuses, _next_entries = build_project_audio_status_index(
        state,
        [line],
        cached_entries={},
        dependencies=dependencies,
        summary_only=True,
    )

    assert statuses == {"line-1": {"saved": True, "current": False, "approved": True}}
