"""Validation helpers for bulk dialogue selection filters."""

from __future__ import annotations

from collections.abc import Collection, Callable
from typing import Any

from fastapi import HTTPException


VALID_GROUPS = frozenset({"companions", "key_npcs", "side_npcs", "minor_npcs", "silent"})
VALID_AUDIO_STATUSES = frozenset({"review", "approved"})
VALID_DUBBING_FILTERS = frozenset({"original", "protected", "override", "none"})
VALID_VOICE_STRUCTURES = frozenset({"mixed", "narrator", "character"})


def validated_dialogue_selection_filters(
    payload: dict[str, Any],
    character_ids: Collection[str],
) -> dict[str, Any]:
    """Validate and normalize filters shared by bulk selection routes."""
    filters = {
        "speaker_id": payload.get("speaker_id", ""),
        "group_id": payload.get("group_id", ""),
        "q": payload.get("q", ""),
        "missing_only": payload.get("missing_only", False),
        "hide_polish_audio": payload.get("hide_polish_audio", False),
        "long_resref_only": payload.get("long_resref_only", False),
        "audio_status": payload.get("audio_status", ""),
        "dubbing": payload.get("dubbing", ""),
        "voice_structure": payload.get("voice_structure", ""),
    }
    string_fields = ("speaker_id", "group_id", "q", "audio_status", "dubbing", "voice_structure")
    if any(not isinstance(filters[key], str) for key in string_fields):
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry zaznaczania.")
    if filters["speaker_id"] and filters["speaker_id"] not in character_ids:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    if filters["group_id"] and filters["group_id"] not in VALID_GROUPS:
        raise HTTPException(status_code=400, detail="Nieznana grupa postaci.")
    if len(filters["q"]) > 500:
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry zaznaczania.")
    if any(not isinstance(filters[key], bool) for key in ("missing_only", "hide_polish_audio", "long_resref_only")):
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry zaznaczania.")

    normalized = {
        **filters,
        "audio_status": filters["audio_status"] or None,
        "dubbing": filters["dubbing"] or None,
        "voice_structure": filters["voice_structure"] or None,
    }
    if normalized["audio_status"] not in {None, *VALID_AUDIO_STATUSES}:
        raise HTTPException(status_code=400, detail="Nieznany filtr statusu audio.")
    if normalized["dubbing"] not in {None, *VALID_DUBBING_FILTERS}:
        raise HTTPException(status_code=400, detail="Nieznany filtr oryginalnego dubbingu.")
    if normalized["voice_structure"] not in {None, *VALID_VOICE_STRUCTURES}:
        raise HTTPException(status_code=400, detail="Nieznany filtr struktury głosów.")
    return normalized


def validated_dubbing_bulk_filters(
    payload: dict[str, Any],
    character_ids: Collection[str],
) -> dict[str, Any]:
    filters = {
        "replace_original": payload.get("replace_original"),
        "speaker_id": payload.get("speaker_id", ""),
        "group_id": payload.get("group_id", ""),
        "query": payload.get("q", ""),
        "missing_only": payload.get("missing_only", False),
        "hide_polish_audio": payload.get("hide_polish_audio", False),
        "long_resref_only": payload.get("long_resref_only", False),
        "audio_status": payload.get("audio_status", ""),
        "dubbing": payload.get("dubbing", ""),
        "voice_structure": payload.get("voice_structure", ""),
    }
    if not isinstance(filters["replace_original"], bool):
        raise HTTPException(status_code=400, detail="Nieprawidłowe ustawienie zastępowania oryginalnego dubbingu.")
    if not isinstance(filters["speaker_id"], str) or not isinstance(filters["group_id"], str):
        raise HTTPException(status_code=400, detail="Nieprawidłowy zakres aktualizacji dubbingu.")
    if filters["speaker_id"] and filters["speaker_id"] not in character_ids:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    if filters["group_id"] and filters["group_id"] not in VALID_GROUPS:
        raise HTTPException(status_code=400, detail="Nieznana grupa postaci.")
    if not isinstance(filters["query"], str) or len(filters["query"]) > 500:
        raise HTTPException(status_code=400, detail="Nieprawidłowy tekst wyszukiwania.")
    boolean_fields = ("missing_only", "hide_polish_audio", "long_resref_only")
    if any(not isinstance(filters[key], bool) for key in boolean_fields):
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry aktualizacji dubbingu.")
    string_fields = ("audio_status", "dubbing", "voice_structure")
    if any(filters[key] is not None and not isinstance(filters[key], str) for key in string_fields):
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry aktualizacji dubbingu.")
    normalized = {**filters, **{key: filters[key] or None for key in string_fields}}
    if normalized["audio_status"] not in {None, *VALID_AUDIO_STATUSES}:
        raise HTTPException(status_code=400, detail="Nieznany filtr statusu audio.")
    if normalized["dubbing"] not in {None, *VALID_DUBBING_FILTERS}:
        raise HTTPException(status_code=400, detail="Nieznany filtr oryginalnego dubbingu.")
    if normalized["voice_structure"] not in {None, *VALID_VOICE_STRUCTURES}:
        raise HTTPException(status_code=400, detail="Nieznany filtr struktury głosów.")
    return normalized


def filtered_original_dubbing_lines(
    filters: dict[str, Any],
    state: dict[str, Any],
    replacement_strrefs: set[int],
    *,
    line_count: int,
    original_strrefs: Collection[int],
    query_dialogues: Callable[..., Any],
    query_dependencies: Callable[[], Any],
    excluded_strrefs: Callable[[dict[str, Any], set[int]], set[int]],
) -> list[dict[str, Any]]:
    result = query_dialogues(
        speaker_id=filters["speaker_id"] or None,
        group_id=filters["group_id"] or None,
        query=filters["query"].strip().casefold(),
        missing_only=filters["missing_only"],
        dubbing=filters["dubbing"],
        hide_polish_audio=filters["hide_polish_audio"],
        long_resref_only=filters["long_resref_only"],
        audio_status=filters["audio_status"],
        voice_structure=filters["voice_structure"],
        page=1,
        page_size=max(1, line_count),
        state=state,
        replacement_strrefs=replacement_strrefs,
        excluded_strrefs=excluded_strrefs(state, replacement_strrefs),
        dependencies=query_dependencies(),
    )
    return [line for line in result.items if line["strref"] in original_strrefs]
