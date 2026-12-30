"""Build cached per-line audio status without depending on the API server."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable


AudioStatus = dict[str, bool]
AudioStatusCacheEntry = tuple[tuple[Any, ...], AudioStatus]


@dataclass(frozen=True)
class AudioStatusDependencies:
    selected_model_records_for_lines: Callable[..., dict[str, tuple[dict[str, Any], Path | None]]]
    line_voice_segments: Callable[..., list[dict[str, Any]]]
    effective_polish_text: Callable[..., str]
    profile_signature_snapshot: Callable[..., dict[str, dict[str, Any] | None]]
    generated_audio_marker_inventory: Callable[..., dict[Path, dict[str, os.stat_result]]]
    warm_audio_marker_cache: Callable[..., None]
    read_audio_marker_from_inventory: Callable[..., dict[str, Any]]
    generated_audio_file_inventory: Callable[..., dict[Path, dict[str, tuple[Path, os.stat_result]]]]
    active_generated_path_from_inventory: Callable[..., Path | None]
    active_generated_path: Callable[..., Path | None]
    generated_path: Callable[..., Path]
    read_audio_marker: Callable[..., dict[str, Any]]
    is_silent_strref: Callable[..., bool]
    generation_signature: Callable[..., str]
    generated_audio_is_current: Callable[..., bool]
    has_saved_generated_audio: Callable[..., bool]
    current_generated_audio: Callable[..., bool]
    narrator_profile_id: str
    inventory_line_threshold: int


@dataclass(frozen=True)
class _BuildContext:
    state: dict[str, Any]
    requested_lines: list[dict[str, Any]]
    selected_engine: str
    legacy_allowed: bool
    model_records: dict[str, tuple[dict[str, Any], Path | None]] | None
    segments_by_line: dict[str, tuple[str, list[dict[str, Any]]]]
    profile_signatures: dict[str, dict[str, Any] | None]
    use_file_inventories: bool
    generated_audio_inventory: dict[Path, dict[str, tuple[Path, os.stat_result]]] | None = None
    marker_metadata_inventory: dict[Path, dict[str, os.stat_result]] | None = None


def build_project_audio_status_index(
    state: dict[str, Any],
    requested_lines: list[dict[str, Any]],
    *,
    cached_entries: dict[str, AudioStatusCacheEntry],
    dependencies: AudioStatusDependencies,
    progress_callback: Callable[[int, int], None] | None = None,
    summary_only: bool = False,
) -> tuple[dict[str, AudioStatus], dict[str, AudioStatusCacheEntry]]:
    progress_total = len(requested_lines)
    progress_batch = max(1, progress_total // 100)
    if progress_callback:
        progress_callback(0, progress_total)
    context = _prepare_build_context(
        state, requested_lines, progress_total, progress_batch, dependencies, progress_callback, summary_only,
    )
    next_entries = {**cached_entries}
    indexed_entries = []
    for index, line in enumerate(requested_lines, start=1):
        status, cache_update, context = _build_line_status(
            line, context, cached_entries, dependencies, summary_only,
        )
        indexed_entries.append((line["id"], status))
        if cache_update is not None:
            next_entries[line["id"]] = cache_update
        if progress_callback and (index % progress_batch == 0 or index == progress_total):
            profile_progress_end = round(progress_total * 0.25)
            progress_callback(
                profile_progress_end + round(index * (progress_total - profile_progress_end) / max(1, progress_total)),
                progress_total,
            )
    return dict(indexed_entries), next_entries


def _prepare_build_context(
    state: dict[str, Any],
    requested_lines: list[dict[str, Any]],
    progress_total: int,
    progress_batch: int,
    dependencies: AudioStatusDependencies,
    progress_callback: Callable[[int, int], None] | None,
    summary_only: bool,
) -> _BuildContext:
    model_progress_end = round(progress_total * 0.15)
    preparation_progress = round(progress_total * 0.25)
    selected_engine = state.get("tts_engine", "voxcpm2")
    legacy_allowed = state.get("legacy_audio_engine", selected_engine) == selected_engine
    model_records = None
    if not legacy_allowed:
        model_records = dependencies.selected_model_records_for_lines(
            requested_lines,
            selected_engine,
            **({"progress_callback": lambda completed, total: progress_callback(
                round(completed * model_progress_end / max(1, total)), progress_total,
            )} if progress_callback else {}),
        )
    if legacy_allowed:
        lines_needing_profiles = requested_lines
    else:
        lines_needing_profiles = []
        for line in requested_lines:
            record, model_path = (model_records or {}).get(line["id"], ({}, None))
            if model_path is not None and (not summary_only or record.get("approved") is not True):
                lines_needing_profiles.append(line)
    segments_by_line: dict[str, tuple[str, list[dict[str, Any]]]] = {}
    requested_speakers = set()
    segment_progress_start = model_progress_end if not legacy_allowed else 0
    for index, line in enumerate(lines_needing_profiles, start=1):
        effective_text = dependencies.effective_polish_text(line, state)
        segments = dependencies.line_voice_segments(line, effective_text)
        segments_by_line[line["id"]] = (effective_text, segments)
        requested_speakers.update(segment.get("speaker_id", dependencies.narrator_profile_id) for segment in segments)
        if progress_callback and (index % progress_batch == 0 or index == len(lines_needing_profiles)):
            segmentProgress = segment_progress_start + round(
                index * (preparation_progress - segment_progress_start) / max(1, len(lines_needing_profiles)),
            )
            progress_callback(segmentProgress, progress_total)
    profile_progress_end = round(progress_total * 0.40)
    profile_signatures = dependencies.profile_signature_snapshot(
        requested_speakers,
        state,
        progress_callback=lambda completed, total: progress_callback(
            preparation_progress + round(completed * (profile_progress_end - preparation_progress) / max(1, total)),
            progress_total,
        ) if progress_callback else None,
    ) if requested_speakers else {}
    return _BuildContext(
        state=state,
        requested_lines=requested_lines,
        selected_engine=selected_engine,
        legacy_allowed=legacy_allowed,
        model_records=model_records,
        segments_by_line=segments_by_line,
        profile_signatures=profile_signatures,
        use_file_inventories=legacy_allowed and len(requested_lines) > dependencies.inventory_line_threshold,
    )


def _build_line_status(
    line: dict[str, Any],
    context: _BuildContext,
    cached_entries: dict[str, AudioStatusCacheEntry],
    dependencies: AudioStatusDependencies,
    summary_only: bool,
) -> tuple[AudioStatus, AudioStatusCacheEntry | None, _BuildContext]:
    state = context.state
    record = (context.model_records or {}).get(line["id"], ({}, None))
    if not context.legacy_allowed and record[1] is None:
        line_key = (context.selected_engine, state.get("legacy_audio_engine", context.selected_engine), "no-selected-model-audio")
        cached_entry = cached_entries.get(line["id"])
        status = cached_entry[1] if cached_entry and cached_entry[0] == line_key else _empty_status()
        cache_update = None if cached_entry and cached_entry[0] == line_key else (line_key, status)
        return status, cache_update, context
    if summary_only and not context.legacy_allowed and record[0].get("approved") is True:
        saved = not dependencies.is_silent_strref(line, state) and record[1].is_file()
        return {"saved": saved, "current": False, "approved": saved}, None, context
    text, segments = context.segments_by_line[line["id"]]
    speaker_ids = sorted({segment.get("speaker_id", dependencies.narrator_profile_id) for segment in segments})
    line_profiles = {speaker_id: context.profile_signatures.get(speaker_id) for speaker_id in speaker_ids}
    line_key = _line_cache_key(line, text, line_profiles, context, dependencies)
    cached_entry = cached_entries.get(line["id"])
    if cached_entry and cached_entry[0] == line_key:
        return cached_entry[1], None, context
    status, next_context = _calculate_line_status(line, text, segments, context, dependencies)
    return status, (line_key, status), next_context


def _line_cache_key(
    line: dict[str, Any],
    text: str,
    line_profiles: dict[str, dict[str, Any] | None],
    context: _BuildContext,
    dependencies: AudioStatusDependencies,
) -> tuple[Any, ...]:
    state = context.state
    return (
        context.selected_engine,
        text,
        json.dumps(line_profiles, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        json.dumps(state.get("acting_directions", {}).get(line["id"], {}), ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        line["speaker_id"],
        line.get("canonical_speaker_id"),
        line["strref"],
        state.get("legacy_audio_engine", context.selected_engine),
        line["id"] in state.get("approved_ids", ()),
        line["id"] in state.get("legacy_approved_ids", ()),
        # These callables are stable within the process and match the original cache key contract.
        dependencies.has_saved_generated_audio,
        dependencies.current_generated_audio,
    )


def _calculate_line_status(
    line: dict[str, Any],
    text: str,
    segments: list[dict[str, Any]],
    context: _BuildContext,
    dependencies: AudioStatusDependencies,
) -> tuple[AudioStatus, _BuildContext]:
    context, record, model_path, marker_data, audio_path = _resolve_line_audio(line, context, dependencies)
    state = context.state
    if model_path is not None:
        audio_exists = model_path.is_file()
    elif context.use_file_inventories:
        inventory_entry = (
            context.generated_audio_inventory.get(dependencies.generated_path(line).parent, {}).get(
                os.path.normcase(audio_path.name),
            ) if audio_path is not None and context.generated_audio_inventory is not None else None
        )
        audio_exists = inventory_entry is not None and inventory_entry[0] == audio_path
    else:
        audio_exists = audio_path is not None and audio_path.is_file()
    saved = not dependencies.is_silent_strref(line, state) and audio_exists
    current = False
    if saved and model_path:
        current = record.get("generation_sha256") == dependencies.generation_signature(
            line, text, state, context.profile_signatures, segments,
        )
    elif saved and context.legacy_allowed and audio_path is not None:
        current = dependencies.generated_audio_is_current(
            line, text, state, context.profile_signatures,
            active_audio_path=audio_path,
            active_audio_is_verified=context.use_file_inventories,
            marker_data=marker_data,
            voice_segments=segments,
        )
    approved = record.get("approved") is True if model_path else line["id"] in state["approved_ids"]
    return {"saved": saved, "current": current, "approved": saved and approved}, context


def _resolve_line_audio(
    line: dict[str, Any],
    context: _BuildContext,
    dependencies: AudioStatusDependencies,
) -> tuple[_BuildContext, dict[str, Any], Path | None, dict[str, Any], Path | None]:
    model_records = context.model_records
    if model_records is None:
        model_records = dependencies.selected_model_records_for_lines(
            context.requested_lines, context.selected_engine,
        )
        context = replace(context, model_records=model_records)
    record, model_path = model_records.get(line["id"], ({}, None))
    if not context.legacy_allowed:
        return context, record, model_path, {}, model_path
    if context.use_file_inventories:
        marker_inventory = context.marker_metadata_inventory
        if marker_inventory is None:
            marker_inventory = dependencies.generated_audio_marker_inventory(context.requested_lines)
            dependencies.warm_audio_marker_cache(marker_inventory)
            context = replace(context, marker_metadata_inventory=marker_inventory)
        marker_data = dependencies.read_audio_marker_from_inventory(line, marker_inventory, copy_result=False)
    else:
        marker_data = dependencies.read_audio_marker(line)
    if context.use_file_inventories:
        audio_inventory = context.generated_audio_inventory
        if audio_inventory is None:
            audio_inventory = dependencies.generated_audio_file_inventory(context.requested_lines)
            context = replace(context, generated_audio_inventory=audio_inventory)
        legacy_path = dependencies.active_generated_path_from_inventory(
            line, marker_data, audio_inventory, verify_current_files=False,
        )
    else:
        legacy_path = dependencies.active_generated_path(
            line, marker_data, resolved_parent=dependencies.generated_path(line).parent.resolve(),
        )
    audio_path = model_path or (legacy_path if not marker_data.get("model_audio") else None)
    return context, record, model_path, marker_data, audio_path


def _empty_status() -> AudioStatus:
    return {"saved": False, "current": False, "approved": False}
