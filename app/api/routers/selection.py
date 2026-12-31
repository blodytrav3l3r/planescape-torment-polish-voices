"""Bulk dialogue selection endpoints."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException

from app.dialogue_selection import validated_dialogue_selection_filters


@dataclass(frozen=True)
class SelectionDependencies:
    characters: Callable[[], dict[str, dict[str, Any]]]
    lines: Callable[[], list[dict[str, Any]]]
    lines_by_character: Callable[[], dict[str, list[dict[str, Any]]]]
    line_by_id: Callable[[], dict[str, dict[str, Any]]]
    canonical_lines: Callable[[str], list[dict[str, Any]]]
    line_selectable: Callable[[dict[str, Any], dict[str, Any]], bool]
    has_saved_audio: Callable[[dict[str, Any], dict[str, Any]], bool]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    state_snapshot: Callable[[], dict[str, Any]]
    query_dialogues: Callable[..., Any]
    query_dependencies: Callable[[], Any]
    excluded_strrefs: Callable[[dict[str, Any], set[int] | None], set[int]]
    original_sounds: Callable[[], dict[int, Any]]
    line_voice_structure: Callable[[dict[str, Any], dict[str, Any]], str]
    effective_polish_text: Callable[[dict[str, Any], dict[str, Any]], str]
    has_polish_text: Callable[[str], bool]
    is_silent_strref: Callable[[dict[str, Any], dict[str, Any]], bool]


@dataclass(frozen=True)
class SelectionHandlers:
    dependencies: SelectionDependencies

    def update_selection(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        d = self.dependencies
        ids = payload.get("ids")
        selected = payload.get("selected")
        speaker_id = payload.get("speaker_id")
        characters = d.characters()
        lines_by_character = d.lines_by_character()
        line_by_id = d.line_by_id()
        if not isinstance(selected, bool):
            raise HTTPException(status_code=400, detail="Wymagane jest pole selected (bool).")
        if isinstance(speaker_id, str):
            if speaker_id not in characters:
                raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
            target_ids = [line["id"] for line in lines_by_character[speaker_id]]
            candidate_ids = [line["id"] for line in d.canonical_lines(speaker_id)]
            affected_speakers = {speaker_id}
        else:
            if not isinstance(ids, list):
                raise HTTPException(status_code=400, detail="Wymagane jest pole ids (lista) albo speaker_id.")
            if any(line_id not in line_by_id for line_id in ids):
                raise HTTPException(status_code=400, detail="Lista zawiera nieznany identyfikator dialogu.")
            target_ids = list(dict.fromkeys(ids))
            candidate_ids = target_ids
            affected_speakers = {line_by_id[line_id]["speaker_id"] for line_id in target_ids}

        def transform(current: dict[str, Any]) -> dict[str, Any]:
            selected_ids = set(current["selected_ids"])
            selectable_ids = {line_id for line_id in candidate_ids if d.line_selectable(line_by_id[line_id], current)}
            selected_ids.difference_update(target_ids) if not selected else selected_ids.update(selectable_ids)
            return {**current, "selected_ids": sorted(selected_ids)}

        updated = d.update_state(transform)
        selectable_ids = {line_id for line_id in candidate_ids if d.line_selectable(line_by_id[line_id], updated)}
        summary = {}
        for affected_speaker in affected_speakers:
            package_lines = d.canonical_lines(affected_speaker)
            character_lines = lines_by_character[affected_speaker]
            summary[affected_speaker] = {
                "package_total": len(package_lines),
                "package_selectable": sum(d.line_selectable(line, updated) for line in package_lines),
                "package_selected": sum(line["id"] in updated["selected_ids"] for line in package_lines),
                "character_selected": sum(line["id"] in updated["selected_ids"] for line in character_lines),
            }
        return {"selected": len(updated["selected_ids"]), "skipped": len(candidate_ids) - len(selectable_ids) if selected else 0, "character_selection": summary}

    def select_filtered_dialogues(self, payload: dict[str, Any] = Body(...)) -> dict[str, int]:
        d = self.dependencies
        if not isinstance(payload.get("selected"), bool):
            raise HTTPException(status_code=400, detail="Wymagane jest pole selected (bool).")
        lines = d.lines()
        line_by_id = d.line_by_id()
        filters = validated_dialogue_selection_filters(payload, d.characters())
        state = d.state_snapshot()
        replacements = {int(value) for value in state.get("replace_original_strrefs", [])}
        result = d.query_dialogues(
            speaker_id=filters["speaker_id"] or None,
            group_id=filters["group_id"] or None,
            query=filters["q"].strip().casefold(),
            missing_only=filters["missing_only"], dubbing=filters["dubbing"],
            hide_polish_audio=filters["hide_polish_audio"],
            long_resref_only=filters["long_resref_only"], audio_status=filters["audio_status"],
            voice_structure=filters["voice_structure"], page=1, page_size=max(1, len(lines)), state=state,
            replacement_strrefs=replacements,
            excluded_strrefs=d.excluded_strrefs(state, replacements),
            dependencies=d.query_dependencies(),
        )
        target_ids = {line["id"] for line in result.items}
        actionable_ids = {
            line_id for line_id in target_ids
            if d.line_selectable(line_by_id[line_id], state) or d.has_saved_audio(line_by_id[line_id], state)
        }

        def transform(current: dict[str, Any]) -> dict[str, Any]:
            existing = set(current["selected_ids"])
            result_ids = existing | actionable_ids if payload["selected"] else existing - target_ids
            return {**current, "selected_ids": sorted(result_ids)}

        updated = d.update_state(transform)
        return {
            "selected": len(updated["selected_ids"]), "matched": len(target_ids),
            "selected_in_scope": len(actionable_ids & set(updated["selected_ids"])),
            "skipped": len(target_ids - actionable_ids) if payload["selected"] else 0,
        }

    def select_dialogues_without_audio(self, payload: dict[str, Any] = Body(...)) -> dict[str, int]:
        d = self.dependencies
        speaker_id, group_id = payload.get("speaker_id", ""), payload.get("group_id", "")
        query, missing_only = payload.get("q", ""), payload.get("missing_only", False)
        long_only, audio_status = payload.get("long_resref_only", False), payload.get("audio_status", "")
        dubbing, voice_structure = payload.get("dubbing", ""), payload.get("voice_structure", "")
        if not isinstance(speaker_id, str) or not isinstance(group_id, str):
            raise HTTPException(status_code=400, detail="Nieprawidłowy zakres zaznaczania.")
        speaker_id, group_id = speaker_id or None, group_id or None
        if speaker_id and speaker_id not in d.characters():
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        if group_id and group_id not in {"companions", "key_npcs", "side_npcs", "minor_npcs"}:
            raise HTTPException(status_code=400, detail="Nieznana grupa postaci.")
        if not isinstance(query, str) or len(query) > 500 or not isinstance(missing_only, bool) or not isinstance(long_only, bool):
            raise HTTPException(status_code=400, detail="Nieprawidłowe filtry zaznaczania.")
        if not isinstance(audio_status, str) or (audio_status and audio_status not in {"review", "approved"}):
            raise HTTPException(status_code=400, detail="Nieznany filtr statusu audio.")
        if not isinstance(dubbing, str) or dubbing not in {"", "original", "protected", "override", "none"}:
            raise HTTPException(status_code=400, detail="Nieznany filtr oryginalnego dubbingu.")
        if not isinstance(voice_structure, str) or voice_structure not in {"", "mixed", "narrator", "character"}:
            raise HTTPException(status_code=400, detail="Nieznany filtr struktury głosów.")
        if audio_status:
            return {"selected": len(d.state_snapshot()["selected_ids"]), "matched": 0}

        normalized_query = query.strip().casefold()
        lines, line_by_id = d.lines(), d.line_by_id()
        original_sounds = d.original_sounds()

        def candidates(current: dict[str, Any]) -> list[dict[str, Any]]:
            excluded = d.excluded_strrefs(current, None)
            return [line for line in lines
                if (not speaker_id or line["speaker_id"] == speaker_id)
                and (not group_id or line["group_id"] == group_id)
                and (not long_only or len(str(line.get("resref") or "")) > 8)
                and (not voice_structure or d.line_voice_structure(line, current) == voice_structure)
                and (not dubbing or (dubbing == "original" and line["strref"] in original_sounds)
                    or (dubbing == "protected" and line["strref"] in original_sounds and line["strref"] in excluded)
                    or (dubbing == "override" and line["strref"] in original_sounds and line["strref"] not in excluded)
                    or (dubbing == "none" and line["strref"] not in original_sounds))
                and (not missing_only or (not d.has_polish_text(d.effective_polish_text(line, current))
                    and not d.is_silent_strref(line, current) and line["strref"] not in excluded))
                and (not normalized_query or normalized_query in line["english_text"].casefold()
                    or normalized_query in d.effective_polish_text(line, current).casefold()
                    or normalized_query in str(line["strref"]) or normalized_query in line["speaker_name"].casefold())]

        def selectable(current: dict[str, Any]) -> list[dict[str, Any]]:
            return [line for line in candidates(current)
                if not d.has_saved_audio(line, current) and d.line_selectable(line, current)]

        def transform(current: dict[str, Any]) -> dict[str, Any]:
            target = {line["id"] for line in candidates(current)}
            selected_ids = {line["id"] for line in selectable(current)}
            return {**current, "selected_ids": sorted(set(current["selected_ids"]) - target | selected_ids)}

        updated = d.update_state(transform)
        return {"selected": len(updated["selected_ids"]), "matched": len(selectable(updated))}

    def clear_selection(self) -> dict[str, int]:
        updated = self.dependencies.update_state(lambda state: {**state, "selected_ids": []})
        return {"selected": len(updated["selected_ids"])}


def create_selection_router(dependencies: SelectionDependencies) -> tuple[APIRouter, SelectionHandlers]:
    handlers = SelectionHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/selection", handlers.update_selection, methods=["PUT"], name="update_selection")
    router.add_api_route("/api/selection/filtered", handlers.select_filtered_dialogues, methods=["PUT"], name="select_filtered_dialogues")
    router.add_api_route("/api/selection/without-audio", handlers.select_dialogues_without_audio, methods=["PUT"], name="select_dialogues_without_audio")
    router.add_api_route("/api/selection", handlers.clear_selection, methods=["DELETE"], name="clear_selection")
    return router, handlers
