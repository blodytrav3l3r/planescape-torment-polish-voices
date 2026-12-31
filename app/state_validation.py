"""Validation rules for persisted Voice Studio state."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Callable, Collection


@dataclass(frozen=True)
class StateValidationDependencies:
    tts_engines: Collection[str]
    default_global_inference_steps: int
    default_audio_output_profile: dict[str, Any]
    known_voice_ids: Collection[str]
    acting_intents: Collection[str]
    acting_deliveries: Collection[str]
    max_acting_instruction: int
    normalize_audio_output_profile: Callable[[Any], Any]
    normalize_drama3_settings: Callable[[Any], Any]
    normalize_w4a8_resource_settings: Callable[[Any], Any]
    normalize_reference_tuning: Callable[[Any], Any]
    normalize_reference_gender: Callable[[Any], Any]


def valid_voice_controls_shape(controls: Any) -> bool:
    if not isinstance(controls, dict):
        return False
    enum_values = {"mode": ("controlled", "faithful"), "accent": ("polish", "source"), "pitch": ("natural", "lower", "higher")}
    if any(key in controls and (not isinstance(controls[key], str) or controls[key] not in values) for key, values in enum_values.items()):
        return False
    if any(key in controls and (not isinstance(controls[key], str) or len(controls[key]) > 240) for key in ("timbre", "style")):
        return False
    integer_ranges = {"inference_steps": (4, 50), "retry_badcase_max_times": (0, 5), "reverb_steps": (1, 32)}
    if any(key in controls and (isinstance(controls[key], bool) or not isinstance(controls[key], int) or not low <= controls[key] <= high) for key, (low, high) in integer_ranges.items()):
        return False
    number_ranges = {"cfg_value": (1.0, 3.0), "retry_badcase_ratio_threshold": (1.0, 20.0), "reverb_speed": (0.7, 1.3)}
    if any(key in controls and (isinstance(controls[key], bool) or not isinstance(controls[key], (int, float)) or not math.isfinite(controls[key]) or not low <= controls[key] <= high) for key, (low, high) in number_ranges.items()):
        return False
    return all(key not in controls or isinstance(controls[key], bool) for key in ("normalize", "retry_badcase", "reverb_remasking"))


def valid_voice_design_sample_shape(sample: dict[str, Any], max_description: int, max_sample_text: int) -> bool:
    description = sample.get("description")
    spoken_text = sample.get("spoken_text")
    transcript = sample.get("transcript")
    return (
        isinstance(description, str) and 0 < len(description.strip()) <= max_description
        and isinstance(spoken_text, str) and 0 < len(spoken_text.strip()) <= max_sample_text
        and isinstance(transcript, str) and len(transcript) <= 4000
        and isinstance(sample.get("transcript_verified"), bool)
        and sample.get("model_id") == "openbmb/VoxCPM2"
        and isinstance(sample.get("model_version"), str) and bool(sample["model_version"])
        and sample.get("engine_id") == "voxcpm2"
        and sample.get("language") == "pl"
        and (not sample["transcript_verified"] or bool(transcript.strip()))
    )


def valid_sigil_content_state_key(key: Any) -> bool:
    return isinstance(key, str) and (key.isdigit() or bool(re.fullmatch(r"pst-ee:[a-f0-9]{16}:\d+", key)))


def valid_persisted_state_shape(
    state: Any,
    dependencies: StateValidationDependencies,
    max_description: int,
    max_sample_text: int,
) -> bool:
    if not isinstance(state, dict):
        return False
    expected_types = {
        "selected_ids": list,
        "approved_ids": list,
        "legacy_approved_ids": list,
        "legacy_audio_engine": str,
        "voice_profiles": dict,
        "drama3_reference_tuning": dict,
        "drama3_reference_gender": dict,
        "voice_samples": dict,
        "local_voice_names": dict,
        "acting_directions": dict,
        "polish_text_overrides": dict,
        "revoiced_categories": dict,
        "sigil_categories": dict,
        "sigil_text_overrides": dict,
        "sigil_voice_routes": dict,
        "sigil_acting_directions": dict,
        "sigil_active_catalog_samples": dict,
        "revoiced_voice_routes": dict,
        "pronunciation_rules": list,
        "excluded_strrefs": list,
        "included_strrefs": list,
        "replace_original_strrefs": list,
        "tts_engine": str,
        "global_inference_steps": int,
        "voice_quality_version": int,
        "audio_output_profile": dict,
        "w4a8_resource_settings": dict,
        "nameless_response_overrides": dict,
        "nameless_voice_assignments": dict,
    }
    if any(key in state and not isinstance(state[key], expected_type) for key, expected_type in expected_types.items()):
        return False
    if state.get("tts_engine", "voxcpm2") not in dependencies.tts_engines:
        return False
    if "legacy_audio_engine" in state and state["legacy_audio_engine"] not in dependencies.tts_engines:
        return False
    global_steps = state.get("global_inference_steps", dependencies.default_global_inference_steps)
    if isinstance(global_steps, bool) or not isinstance(global_steps, int) or not 4 <= global_steps <= 50:
        return False
    quality_version = state.get("voice_quality_version", 1)
    if isinstance(quality_version, bool) or not isinstance(quality_version, int) or quality_version not in {1, 2, 3, 4, 5, 6, 7}:
        return False
    try:
        dependencies.normalize_audio_output_profile(state.get("audio_output_profile", dependencies.default_audio_output_profile))
        dependencies.normalize_drama3_settings(state.get("drama3_settings", {}))
        dependencies.normalize_w4a8_resource_settings(state.get("w4a8_resource_settings", {}))
        for tuning in state.get("drama3_reference_tuning", {}).values():
            dependencies.normalize_reference_tuning(tuning)
        for gender in state.get("drama3_reference_gender", {}).values():
            dependencies.normalize_reference_gender(gender)
    except ValueError:
        return False
    for key in ("selected_ids", "approved_ids"):
        if not all(isinstance(line_id, str) for line_id in state.get(key, [])):
            return False
    for key in ("excluded_strrefs", "included_strrefs", "replace_original_strrefs"):
        if not all(isinstance(value, (int, str)) and not isinstance(value, bool) and str(value).isdigit() for value in state.get(key, [])):
            return False
    categories = state.get("revoiced_categories", {})
    allowed_revoiced_categories = {"restored_dialogue", "examine", "journal", "quest", "biography", "bestiary", "character_help", "item", "spell", "other", "unclassified"}
    if any(not isinstance(key, str) or not key.isdigit() or not isinstance(value, str) or value not in allowed_revoiced_categories for key, value in categories.items()):
        return False
    voice_routes = state.get("revoiced_voice_routes", {})
    if any(not isinstance(key, str) or not key.isdigit() or not isinstance(value, str) or value not in dependencies.known_voice_ids for key, value in voice_routes.items()):
        return False
    sigil_categories = state.get("sigil_categories", {})
    allowed_sigil_categories = {"journal", "quest", "examine", "biography", "bestiary", "character_help", "item", "spell", "other", "unclassified"}
    if any(not valid_sigil_content_state_key(key) or not isinstance(value, str) or value not in allowed_sigil_categories for key, value in sigil_categories.items()):
        return False
    sigil_text_overrides = state.get("sigil_text_overrides", {})
    if any(not valid_sigil_content_state_key(key) or not isinstance(value, str) for key, value in sigil_text_overrides.items()):
        return False
    sigil_voice_routes = state.get("sigil_voice_routes", {})
    if any(not valid_sigil_content_state_key(key) or not isinstance(value, str) or value not in dependencies.known_voice_ids for key, value in sigil_voice_routes.items()):
        return False
    sigil_active_samples = state.get("sigil_active_catalog_samples", {})
    if any(not valid_sigil_content_state_key(key) or not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{32}", value) for key, value in sigil_active_samples.items()):
        return False
    for rule in state.get("pronunciation_rules", []):
        if (
            not isinstance(rule, dict)
            or not isinstance(rule.get("id"), str)
            or not isinstance(rule.get("term"), str)
            or not isinstance(rule.get("spoken_as"), str)
            or not rule["id"] or not rule["term"].strip() or not rule["spoken_as"].strip()
            or (rule.get("speaker_id") is not None and not isinstance(rule.get("speaker_id"), str))
            or ("enabled" in rule and not isinstance(rule["enabled"], bool))
        ):
            return False
    if not all(isinstance(key, str) and isinstance(value, str) for key, value in state.get("polish_text_overrides", {}).items()):
        return False
    if not all(str(key).isdigit() and isinstance(value, bool) for key, value in state.get("nameless_response_overrides", {}).items()):
        return False
    if not all(str(key).isdigit() and isinstance(value, str) for key, value in state.get("nameless_voice_assignments", {}).items()):
        return False
    if not all(
        isinstance(filename, str)
        and re.fullmatch(r"[A-Za-z0-9._-]{1,180}\.wav", filename, re.IGNORECASE)
        and isinstance(name, str)
        and 0 < len(name.strip()) <= 120
        for filename, name in state.get("local_voice_names", {}).items()
    ):
        return False
    for line_id, directions in state.get("acting_directions", {}).items():
        if not isinstance(line_id, str) or not isinstance(directions, dict):
            return False
        for segment_index, direction in directions.items():
            if (
                not isinstance(segment_index, str)
                or not segment_index.isdigit()
                or not isinstance(direction, dict)
                or not isinstance(direction.get("intent", "neutral"), str)
                or direction.get("intent", "neutral") not in dependencies.acting_intents
                or not isinstance(direction.get("delivery", "neutral"), str)
                or direction.get("delivery", "neutral") not in dependencies.acting_deliveries
                or not isinstance(direction.get("role"), str)
                or direction.get("role") not in {"narrator", "character"}
                or not isinstance(direction.get("speaker_id"), str)
                or not isinstance(direction.get("segment_hash"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", direction.get("segment_hash", ""))
                or not isinstance(direction.get("custom_instruction", ""), str)
                or len(direction.get("custom_instruction", "")) > dependencies.max_acting_instruction
            ):
                return False
    for strref, direction in state.get("sigil_acting_directions", {}).items():
        if (
            not valid_sigil_content_state_key(strref)
            or not isinstance(direction, dict)
            or not isinstance(direction.get("speaker_id"), str)
            or direction.get("speaker_id") not in dependencies.known_voice_ids
            or not isinstance(direction.get("text_sha256"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", direction.get("text_sha256", ""))
            or not isinstance(direction.get("intent", "neutral"), str)
            or direction.get("intent", "neutral") not in dependencies.acting_intents
            or not isinstance(direction.get("delivery", "neutral"), str)
            or direction.get("delivery", "neutral") not in dependencies.acting_deliveries
            or not isinstance(direction.get("custom_instruction", ""), str)
            or len(direction.get("custom_instruction", "")) > dependencies.max_acting_instruction
        ):
            return False
    if not all(
        isinstance(speaker_id, str)
        and isinstance(profile, dict)
        and isinstance(profile.get("kind"), str)
        and profile.get("kind") in ("mod", "upload", "missing", "game_pl")
        and (profile["kind"] != "game_pl" or isinstance(profile.get("game_resref"), str))
        and ("trim_accepted_by_user" not in profile or isinstance(profile["trim_accepted_by_user"], bool))
        and ("reference_confirmed_by_user" not in profile or isinstance(profile["reference_confirmed_by_user"], bool))
        and ("uses_default_reference" not in profile or isinstance(profile["uses_default_reference"], bool))
        and ("reference_language" not in profile or (isinstance(profile["reference_language"], str) and profile["reference_language"] in {"en", "pl", "de", "fr", "es", "it", "pt"}))
        and all(isinstance(profile[key], str) for key in ("line_id", "filename", "transcript", "source_line_id", "source_sample_id", "source_sample_speaker_id") if key in profile)
        and ("controls" not in profile or valid_voice_controls_shape(profile["controls"]))
        for speaker_id, profile in state.get("voice_profiles", {}).items()
    ):
        return False
    return all(
        isinstance(speaker_id, str)
        and isinstance(samples, list)
        and all(
            isinstance(sample, dict)
            and isinstance(sample.get("id"), str)
            and isinstance(sample.get("text"), str)
            and ("name" not in sample or isinstance(sample["name"], str) and len(sample["name"]) <= 120)
            and ("origin" not in sample or sample["origin"] in {"external", "active-reference", "voice-design"})
            and ("filename" not in sample or isinstance(sample["filename"], str))
            and ("created_at" not in sample or isinstance(sample["created_at"], str))
            and ("preview" not in sample or isinstance(sample["preview"], bool))
            and ("approved" not in sample or isinstance(sample["approved"], bool))
            and ("controls" not in sample or valid_voice_controls_shape(sample["controls"]))
            and all(isinstance(sample.get(key), str) for key in ("description", "spoken_text", "transcript") if key in sample)
            and ("transcript_verified" not in sample or isinstance(sample["transcript_verified"], bool))
            and all(isinstance(sample.get(key), str) for key in ("model_id", "model_version") if key in sample)
            and (sample.get("origin") != "voice-design" or valid_voice_design_sample_shape(sample, max_description, max_sample_text))
            for sample in samples
        )
        for speaker_id, samples in state.get("voice_samples", {}).items()
    )
