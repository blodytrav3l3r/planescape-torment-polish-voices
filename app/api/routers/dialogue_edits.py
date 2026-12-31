"""Editing endpoints for dialogue performance directions."""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException


@dataclass(frozen=True)
class DialogueEditDependencies:
    line_by_id: Callable[[], dict[str, dict[str, Any]]]
    lines: Callable[[], list[dict[str, Any]]]
    state_snapshot: Callable[[], dict[str, Any]]
    job_lock: Callable[[], AbstractContextManager[None]]
    project_jobs_active: Callable[[], bool]
    original_sounds: Callable[[], dict[int, Any]]
    project_excluded_strrefs: set[int]
    has_polish_text: Callable[[str], bool]
    parse_inline_voice_styles: Callable[[str], Any]
    validated_dubbing_filters: Callable[[dict[str, Any]], dict[str, Any]]
    filtered_dubbing_lines: Callable[[dict[str, Any], dict[str, Any], set[int]], list[dict[str, Any]]]
    voice_segments: Callable[[dict[str, Any], str], list[dict[str, Any]]]
    effective_text: Callable[[dict[str, Any], dict[str, Any]], str]
    text_hash: Callable[[str], str]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    line_view: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]
    acting_intents: frozenset[str]
    acting_deliveries: frozenset[str]
    max_instruction: int
    narrator_profile_id: str


@dataclass(frozen=True)
class DialogueEditHandlers:
    dependencies: DialogueEditDependencies

    def set_dubbing_protection(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        d = self.dependencies
        filters = d.validated_dubbing_filters(payload)
        replacing = filters["replace_original"]
        with d.job_lock():
            if d.project_jobs_active():
                raise HTTPException(status_code=409, detail="Nie można zmienić ochrony dubbingu podczas aktywnego zadania.")
            state = d.state_snapshot()
            replacement_strrefs = {int(value) for value in state.get("replace_original_strrefs", [])}
            targets = d.filtered_dubbing_lines(filters, state, replacement_strrefs)
            target_strrefs = {line["strref"] for line in targets}
            changed = {strref for strref in target_strrefs if (strref in replacement_strrefs) != replacing}
            affected = {line["id"] for line in d.lines() if line["strref"] in changed}

            def transform(current: dict[str, Any]) -> dict[str, Any]:
                replacements = {int(value) for value in current.get("replace_original_strrefs", [])}
                if replacing:
                    replacements.update(changed)
                else:
                    replacements.difference_update(changed)
                return {
                    **current,
                    "replace_original_strrefs": sorted(replacements),
                    "selected_ids": [line_id for line_id in current["selected_ids"] if line_id not in affected],
                    "approved_ids": [line_id for line_id in current["approved_ids"] if line_id not in affected],
                }

            updated = d.update_state(transform)
        return {"updated": len(changed), "matched": len(targets), "replace_original": replacing, "selected": len(updated["selected_ids"])}

    def update_translation(self, line_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        d = self.dependencies
        line = d.line_by_id().get(line_id)
        if not line:
            raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
        if "replace_original" in payload:
            return self._replace_original_dubbing(line, payload["replace_original"])
        if isinstance(payload.get("text"), str):
            updated = self._save_translation(line, payload["text"])
        elif isinstance(payload.get("excluded"), bool):
            updated = self._set_line_excluded(line, payload["excluded"])
        else:
            raise HTTPException(status_code=400, detail="Wymagane jest pole text albo excluded.")
        return d.line_view(line, updated)

    def _replace_original_dubbing(self, line: dict[str, Any], replacing: Any) -> dict[str, Any]:
        d = self.dependencies
        if not isinstance(replacing, bool) or line["strref"] not in d.original_sounds():
            raise HTTPException(status_code=400, detail="Nieprawidłowe ustawienie zastępowania oryginalnego dubbingu.")
        line_by_id = d.line_by_id()
        with d.job_lock():
            if d.project_jobs_active():
                raise HTTPException(status_code=409, detail="Nie można zmienić ochrony dubbingu podczas aktywnego zadania.")

            def transform(current: dict[str, Any]) -> dict[str, Any]:
                replacements = {int(value) for value in current.get("replace_original_strrefs", [])}
                (replacements.add if replacing else replacements.discard)(line["strref"])
                selected = [item_id for item_id in current["selected_ids"] if line_by_id[item_id]["strref"] != line["strref"]]
                approved = [item_id for item_id in current["approved_ids"] if line_by_id[item_id]["strref"] != line["strref"]]
                return {**current, "replace_original_strrefs": sorted(replacements), "selected_ids": selected, "approved_ids": approved}

            updated = d.update_state(transform)
        return d.line_view(line, updated)

    def _save_translation(self, line: dict[str, Any], raw_text: str) -> dict[str, Any]:
        d = self.dependencies
        text = raw_text.strip()
        if len(text) > 4000 or not d.has_polish_text(text):
            raise HTTPException(status_code=400, detail="Wpisz poprawny polski tekst (maksymalnie 4000 znaków).")
        try:
            for segment in d.voice_segments(line, text):
                d.parse_inline_voice_styles(segment["text"])
        except ValueError as error:
            raise HTTPException(status_code=400, detail=f"Popraw znaczniki wykonania: {error}") from error

        def transform(current: dict[str, Any]) -> dict[str, Any]:
            affected = {item["id"] for item in d.lines() if item["strref"] == line["strref"]}
            included = {int(value) for value in current.get("included_strrefs", [])}
            if line["strref"] in d.project_excluded_strrefs:
                included.add(line["strref"])
            return {**current,
                "polish_text_overrides": {**current["polish_text_overrides"], str(line["strref"]): text},
                "legacy_approved_ids": [item_id for item_id in current.get("legacy_approved_ids", []) if item_id not in affected],
                "acting_directions": {key: value for key, value in current.get("acting_directions", {}).items() if key not in affected},
                "excluded_strrefs": [value for value in current["excluded_strrefs"] if int(value) != line["strref"]],
                "included_strrefs": sorted(included),
                "approved_ids": [item_id for item_id in current["approved_ids"] if item_id not in affected]}

        return d.update_state(transform)

    def _set_line_excluded(self, line: dict[str, Any], should_exclude: bool) -> dict[str, Any]:
        d = self.dependencies
        line_by_id = d.line_by_id()

        def transform(current: dict[str, Any]) -> dict[str, Any]:
            excluded, included = set(map(int, current.get("excluded_strrefs", []))), set(map(int, current.get("included_strrefs", [])))
            if should_exclude:
                excluded.add(line["strref"])
                included.discard(line["strref"])
            else:
                excluded.discard(line["strref"])
                if line["strref"] in d.project_excluded_strrefs:
                    included.add(line["strref"])
            selected = [item_id for item_id in current["selected_ids"] if line_by_id[item_id]["strref"] != line["strref"]]
            return {**current, "excluded_strrefs": sorted(excluded), "included_strrefs": sorted(included), "selected_ids": selected}

        return d.update_state(transform)

    def update_acting_direction(self, line_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        d = self.dependencies
        line = d.line_by_id().get(line_id)
        if not line:
            raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
        segment_index = payload.get("segment_index")
        if isinstance(segment_index, bool) or not isinstance(segment_index, int) or segment_index < 0:
            raise HTTPException(status_code=400, detail="Nieprawidłowy numer segmentu.")
        intent, delivery = payload.get("intent", "neutral"), payload.get("delivery", "neutral")
        custom = payload.get("custom_instruction", "")
        if not isinstance(intent, str) or intent not in d.acting_intents:
            raise HTTPException(status_code=400, detail="Nieznana intencja wypowiedzi.")
        if not isinstance(delivery, str) or delivery not in d.acting_deliveries:
            raise HTTPException(status_code=400, detail="Nieznany sposób mówienia.")
        if not isinstance(custom, str) or len(custom) > d.max_instruction:
            raise HTTPException(status_code=400, detail=f"Własna instrukcja może mieć maksymalnie {d.max_instruction} znaków.")
        state = d.state_snapshot()
        segments = d.voice_segments(line, d.effective_text(line, state))
        if segment_index >= len(segments):
            raise HTTPException(status_code=400, detail="Ten segment nie istnieje w aktualnym tekście.")
        segment = segments[segment_index]
        direction = {
            "role": segment["role"], "speaker_id": segment.get("speaker_id", d.narrator_profile_id),
            "segment_hash": d.text_hash(segment["text"]), "intent": intent, "delivery": delivery,
            "custom_instruction": custom.strip(),
        }
        key = str(segment_index)
        remove = intent == "neutral" and delivery == "neutral" and not direction["custom_instruction"]

        def transform(current: dict[str, Any]) -> dict[str, Any]:
            line_directions = {**current.get("acting_directions", {}).get(line_id, {})}
            if remove:
                line_directions.pop(key, None)
            else:
                line_directions[key] = direction
            all_directions = {**current.get("acting_directions", {})}
            if line_directions:
                all_directions[line_id] = line_directions
            else:
                all_directions.pop(line_id, None)
            return {**current, "acting_directions": all_directions}

        return d.line_view(line, d.update_state(transform))


def create_dialogue_edit_router(dependencies: DialogueEditDependencies) -> tuple[APIRouter, DialogueEditHandlers]:
    handlers = DialogueEditHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/dialogues/dubbing-protection", handlers.set_dubbing_protection, methods=["PUT"], name="set_dialogue_dubbing_protection")
    router.add_api_route("/api/dialogues/{line_id}/translation", handlers.update_translation, methods=["PUT"], name="update_translation")
    router.add_api_route("/api/dialogues/{line_id}/acting-direction", handlers.update_acting_direction, methods=["PUT"], name="update_acting_direction")
    return router, handlers
