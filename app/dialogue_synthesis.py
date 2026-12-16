"""Render dialogue segments into one finished audio line."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Any, Callable


@dataclass(frozen=True)
class DialogueSynthesisDependencies:
    profile_reference: Callable[..., tuple[dict[str, Any] | None, Path | None, str | None]]
    game_reference: Callable[..., Path]
    applicable_acting_direction: Callable[..., dict[str, Any] | None]
    normalized_voice_controls: Callable[..., dict[str, Any]]
    acting_instruction: Callable[..., str]
    drama3_reference: Callable[..., tuple[Path | None, str | None]]
    hifi_prompt_reference: Callable[..., tuple[Path | None, str | None]]
    speech_text_for_speaker: Callable[..., str]
    engine_generation_options: Callable[..., dict[str, Any]]
    tracked_generate: Callable[..., Any]
    finish_generated_audio: Callable[..., Any]
    raise_if_cancelled: Callable[[], None]
    drama3_engines: frozenset[str]
    narrator_profile_id: str


@dataclass(frozen=True)
class RenderedDialogueLine:
    audio: Any
    sample_rate: int


def render_dialogue_line(
    line: dict[str, Any],
    segments: list[dict[str, Any]],
    model: Any,
    engine_id: str,
    state: dict[str, Any],
    job_id: str,
    cancel_event: Event,
    dependencies: DialogueSynthesisDependencies,
) -> RenderedDialogueLine:
    import numpy

    sample_rate = model.sample_rate
    role_pause = numpy.zeros(round(sample_rate * 0.18), dtype=numpy.float32)
    audio_parts = []
    previous_speaker = None
    for segment in segments:
        dependencies.raise_if_cancelled()
        speaker_id = segment.get("speaker_id", dependencies.narrator_profile_id)
        rendered_audio = _render_segment(segment, speaker_id, model, engine_id, state, job_id, cancel_event, dependencies)
        if previous_speaker is not None and previous_speaker != speaker_id:
            audio_parts.append(role_pause)
        audio_parts.append(rendered_audio)
        previous_speaker = speaker_id
    if not audio_parts:
        raise RuntimeError("Kwestia nie zawiera segmentu do wygenerowania.")
    return RenderedDialogueLine(
        audio=dependencies.finish_generated_audio(numpy.concatenate(audio_parts), sample_rate),
        sample_rate=sample_rate,
    )


def _render_segment(
    segment: dict[str, Any],
    speaker_id: str,
    model: Any,
    engine_id: str,
    state: dict[str, Any],
    job_id: str,
    cancel_event: Event,
    dependencies: DialogueSynthesisDependencies,
) -> Any:
    import numpy

    profile, reference_path, _ = dependencies.profile_reference(speaker_id, state)
    if not reference_path:
        message = "Brak próbki głosu dla narratora." if speaker_id == dependencies.narrator_profile_id else "Brak próbki głosu dla postaci."
        raise RuntimeError(message)
    if profile and profile.get("kind") == "game_pl":
        reference_path = dependencies.game_reference(profile["game_resref"], reference_path)
    direction = dependencies.applicable_acting_direction(segment, state)
    controls = dependencies.normalized_voice_controls({}, profile.get("controls") if profile else None)
    inline_instruction = segment.get("inline_instruction", "")
    if inline_instruction and (engine_id != "voxcpm2" or controls["mode"] != "controlled"):
        raise RuntimeError("Znaczniki ekspresji fragmentu wymagają VoxCPM2 w trybie kontrolowanym.")
    performance_instruction = _performance_instruction(engine_id, controls, direction, inline_instruction, dependencies)
    if engine_id in dependencies.drama3_engines:
        prompt_path, prompt_transcript = dependencies.drama3_reference(speaker_id, profile or {}, state)
    else:
        prompt_path, prompt_transcript = dependencies.hifi_prompt_reference(speaker_id, profile or {}, state)
    speech_text = dependencies.speech_text_for_speaker(segment["text"], speaker_id, state)
    options = dependencies.engine_generation_options(
        engine_id,
        model,
        speech_text,
        {**(profile or {}), "drama3_settings": state.get("drama3_settings", {})},
        reference_path,
        performance_instruction=performance_instruction,
        prompt_path=prompt_path,
        prompt_transcript=prompt_transcript,
    )
    rendered = dependencies.tracked_generate(model, "dialogue", options, job_id, cancel_event)
    rendered_audio = numpy.asarray(rendered, dtype=numpy.float32).reshape(-1)
    if rendered_audio.size < round(model.sample_rate * 0.1):
        raise RuntimeError("Silnik zwrócił pusty lub zbyt krótki segment audio (poniżej 0,1 s).")
    return rendered_audio


def _performance_instruction(
    engine_id: str,
    controls: dict[str, Any],
    direction: dict[str, Any] | None,
    inline_instruction: str,
    dependencies: DialogueSynthesisDependencies,
) -> str:
    if engine_id != "voxcpm2" or controls["mode"] != "controlled":
        return ""
    return " ".join(filter(None, (
        dependencies.acting_instruction(direction),
        inline_instruction,
    )))
