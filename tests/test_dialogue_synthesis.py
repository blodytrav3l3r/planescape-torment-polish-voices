from pathlib import Path
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest

from app.dialogue_synthesis import DialogueSynthesisDependencies, render_dialogue_line


def test_render_dialogue_line_inserts_pause_only_when_speaker_changes():
    segments = [
        {"speaker_id": "dakkon", "role": "character", "text": "Witaj."},
        {"speaker_id": "dakkon", "role": "character", "text": "Jak się masz?"},
        {"speaker_id": "narrator", "role": "narrator", "text": "Milknie."},
    ]
    generated = iter(([1.0, 2.0], [3.0], [4.0, 5.0]))
    observed_options = []
    dependencies = _dependencies(
        tracked_generate=lambda _model, _category, options, _job_id, _event: _next_audio(generated, observed_options, options),
    )

    result = render_dialogue_line(
        {"id": "line-1"}, segments, SimpleNamespace(sample_rate=10), "voxcpm2", {},
        "job-1", Event(), dependencies,
    )

    assert result.sample_rate == 10
    assert result.audio.tolist() == [1.0, 2.0, 3.0, 0.0, 0.0, 4.0, 5.0]
    assert len(observed_options) == 3


def test_render_dialogue_line_selects_drama_reference_and_rejects_short_audio():
    calls = []
    dependencies = _dependencies(
        drama3_engines=frozenset({"drama3-q4_k_s"}),
        drama3_reference=lambda speaker, profile, _state: calls.append(("drama", speaker)) or (Path("drama.wav"), "tekst"),
        tracked_generate=lambda *_args: np.array([0.0]),
    )

    with pytest.raises(RuntimeError, match="zbyt krótki segment"):
        render_dialogue_line(
            {"id": "line-1"}, [{"speaker_id": "dakkon", "role": "character", "text": "Witaj."}],
            SimpleNamespace(sample_rate=1000), "drama3-q4_k_s", {}, "job-1", Event(), dependencies,
        )

    assert calls == [("drama", "dakkon")]


def test_render_dialogue_line_stops_before_generating_after_cancellation():
    generated = []
    checks = iter((False, True))

    def raise_if_cancelled():
        if next(checks):
            raise RuntimeError("cancelled")

    dependencies = _dependencies(
        raise_if_cancelled=raise_if_cancelled,
        tracked_generate=lambda *_args: generated.append(True) or np.array([1.0, 2.0]),
    )

    with pytest.raises(RuntimeError, match="cancelled"):
        render_dialogue_line(
            {"id": "line-1"}, [
                {"speaker_id": "dakkon", "role": "character", "text": "Raz."},
                {"speaker_id": "dakkon", "role": "character", "text": "Dwa."},
            ], SimpleNamespace(sample_rate=10), "voxcpm2", {}, "job-1", Event(), dependencies,
        )

    assert generated == [True]


def _next_audio(generated, observed_options, options):
    observed_options.append(options)
    return np.asarray(next(generated), dtype=np.float32)


def _dependencies(**overrides):
    values = {
        "profile_reference": lambda speaker, _state: ({"kind": "upload", "controls": {"mode": "controlled"}}, Path(f"{speaker}.wav"), None),
        "game_reference": lambda _key, archive: archive,
        "applicable_acting_direction": lambda _segment, _state: None,
        "normalized_voice_controls": lambda _payload, controls: controls,
        "acting_instruction": lambda _direction: "",
        "drama3_reference": lambda _speaker, _profile, _state: (None, None),
        "hifi_prompt_reference": lambda _speaker, _profile, _state: (None, None),
        "speech_text_for_speaker": lambda text, _speaker, _state: text,
        "engine_generation_options": lambda _engine, _model, text, _profile, _reference, **_kwargs: {"text": text},
        "tracked_generate": lambda *_args: np.array([1.0, 2.0]),
        "finish_generated_audio": lambda audio, _sample_rate: audio,
        "raise_if_cancelled": lambda: None,
        "drama3_engines": frozenset(),
        "narrator_profile_id": "narrator",
    }
    values.update(overrides)
    return DialogueSynthesisDependencies(**values)
