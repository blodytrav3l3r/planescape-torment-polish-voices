"""Pure filtering, searching, and pagination for the dialogue endpoint."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Collection, Mapping, Sequence


@dataclass(frozen=True)
class DialogueQueryDependencies:
    lines: Sequence[dict[str, Any]]
    lines_by_character: Mapping[str, Sequence[dict[str, Any]]]
    lines_by_group: Mapping[str, Sequence[dict[str, Any]]]
    original_sounds: Collection[int]
    search_index: Mapping[str, tuple[str, str, str, str]]
    project_audio_status_index: Callable[[dict[str, Any], Sequence[dict[str, Any]]], dict[str, dict[str, Any]]]
    is_silent_strref: Callable[[dict[str, Any], dict[str, Any]], bool]
    line_voice_structure: Callable[[dict[str, Any], dict[str, Any]], str]
    effective_polish_text: Callable[[dict[str, Any], dict[str, Any]], str]
    has_polish_text: Callable[[str], bool]
    dialogue_search_matches: Callable[[str, dict[str, str], Any], list[dict[str, Any]] | None]


@dataclass(frozen=True)
class DialoguePage:
    items: tuple[dict[str, Any], ...]
    page: int
    page_size: int
    total: int
    pages: int


def query_dialogues(
    *,
    speaker_id: str | None,
    group_id: str | None,
    query: str,
    strref: int | None = None,
    missing_only: bool,
    dubbing: str | None,
    hide_polish_audio: bool,
    long_resref_only: bool,
    audio_status: str | None,
    voice_structure: str | None,
    page: int,
    page_size: int,
    state: dict[str, Any],
    replacement_strrefs: set[int],
    excluded_strrefs: set[int],
    dependencies: DialogueQueryDependencies,
    background_tasks: Any = None,
) -> DialoguePage:
    candidate_lines = [
        line for line in _candidate_lines(speaker_id, group_id, dependencies)
        if dependencies.has_polish_text(dependencies.effective_polish_text(line, state))
    ]
    statuses = _audio_statuses(audio_status, hide_polish_audio, state, candidate_lines, dependencies)
    filtered = _filter_group(candidate_lines, group_id, state, dependencies)
    filtered = _filter_dubbing(filtered, dubbing, replacement_strrefs, dependencies.original_sounds)
    filtered = _filter_status(filtered, audio_status, hide_polish_audio, statuses)
    filtered = _filter_remaining(
        filtered, long_resref_only, voice_structure, missing_only, state,
        replacement_strrefs, excluded_strrefs, dependencies,
    )
    if strref is not None:
        filtered = [line for line in filtered if line["strref"] == strref]
    if query:
        filtered = _filter_query(filtered, query, state, background_tasks, dependencies)
    total = len(filtered)
    start = (page - 1) * page_size
    return DialoguePage(
        items=tuple(filtered[start:start + page_size]), page=page, page_size=page_size,
        total=total, pages=max(1, (total + page_size - 1) // page_size),
    )


def _candidate_lines(
    speaker_id: str | None, group_id: str | None, dependencies: DialogueQueryDependencies,
) -> Sequence[dict[str, Any]]:
    if speaker_id:
        return dependencies.lines_by_character.get(speaker_id, ())
    if group_id == "silent":
        return dependencies.lines
    if group_id:
        return dependencies.lines_by_group.get(group_id, ())
    return dependencies.lines


def _audio_statuses(
    audio_status: str | None, hide_polish_audio: bool, state: dict[str, Any],
    lines: Sequence[dict[str, Any]], dependencies: DialogueQueryDependencies,
) -> dict[str, dict[str, Any]]:
    if audio_status in {"review", "approved"} or hide_polish_audio:
        return dependencies.project_audio_status_index(state, lines)
    return {}


def _filter_group(
    lines: Sequence[dict[str, Any]], group_id: str | None, state: dict[str, Any],
    dependencies: DialogueQueryDependencies,
) -> list[dict[str, Any]]:
    if group_id == "silent":
        return [line for line in lines if dependencies.is_silent_strref(line, state)]
    if group_id:
        return [line for line in lines if line["group_id"] == group_id]
    return lines if isinstance(lines, list) else list(lines)


def _filter_dubbing(
    lines: list[dict[str, Any]], dubbing: str | None, replacement_strrefs: set[int],
    original_sounds: Collection[int],
) -> list[dict[str, Any]]:
    if dubbing == "original":
        return [line for line in lines if line["strref"] in original_sounds]
    if dubbing == "protected":
        return [line for line in lines if line["strref"] in original_sounds and line["strref"] not in replacement_strrefs]
    if dubbing == "override":
        return [line for line in lines if line["strref"] in original_sounds and line["strref"] in replacement_strrefs]
    if dubbing == "none":
        return [line for line in lines if line["strref"] not in original_sounds]
    return lines


def _filter_status(
    lines: list[dict[str, Any]], audio_status: str | None, hide_polish_audio: bool,
    statuses: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    if audio_status == "review":
        lines = [line for line in lines if statuses[line["id"]]["saved"] and not statuses[line["id"]].get("approved", False)]
    elif audio_status == "approved":
        lines = [line for line in lines if statuses[line["id"]].get("approved", False)]
    if hide_polish_audio:
        lines = [line for line in lines if not statuses[line["id"]]["saved"]]
    return lines


def _filter_remaining(
    lines: list[dict[str, Any]], long_resref_only: bool, voice_structure: str | None,
    missing_only: bool, state: dict[str, Any], replacement_strrefs: set[int],
    excluded_strrefs: set[int], dependencies: DialogueQueryDependencies,
) -> list[dict[str, Any]]:
    if long_resref_only:
        lines = [line for line in lines if len(str(line.get("resref") or "")) > 8]
    if voice_structure:
        lines = [line for line in lines if dependencies.line_voice_structure(line, state) == voice_structure]
    if missing_only:
        lines = [
            line for line in lines
            if not dependencies.has_polish_text(dependencies.effective_polish_text(line, state))
            and not dependencies.is_silent_strref(line, state)
            and line["strref"] not in excluded_strrefs
        ]
    return lines


def _filter_query(
    lines: list[dict[str, Any]], query: str, state: dict[str, Any], background_tasks: Any,
    dependencies: DialogueQueryDependencies,
) -> list[dict[str, Any]]:
    overrides = {key: value.casefold() for key, value in state["polish_text_overrides"].items()}
    matching_lines = dependencies.dialogue_search_matches(query, overrides, background_tasks)
    if matching_lines is None:
        return [
            line for line in lines
            if query in dependencies.search_index[line["id"]][0]
            or query in overrides.get(str(line["strref"]), dependencies.search_index[line["id"]][1])
            or query in dependencies.search_index[line["id"]][2]
            or query in dependencies.search_index[line["id"]][3]
        ]
    if lines is dependencies.lines:
        return matching_lines
    matching_ids = {line["id"] for line in matching_lines}
    return [line for line in lines if line["id"] in matching_ids]
