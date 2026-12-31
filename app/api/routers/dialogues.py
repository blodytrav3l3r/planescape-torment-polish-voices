"""Read-only dialogue catalogue routes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from app.dialogue_query import DialogueQueryDependencies, query_dialogues


@dataclass(frozen=True)
class DialogueRouterDependencies:
    state_snapshot: Callable[[], dict[str, Any]]
    excluded_strrefs: Callable[[dict[str, Any], set[int]], set[int]]
    query_dependencies: Callable[[], DialogueQueryDependencies]
    query_dialogues: Callable[..., Any]
    model_audio_storage_root: Callable[[], Path]
    read_model_audio: Callable[..., tuple[dict[str, Any], Path | None]]
    hybrid_record_items: Callable[[dict[str, Any]], dict[str, Any]]
    line_view: Callable[..., dict[str, Any]]


@dataclass(frozen=True)
class DialogueRouteHandlers:
    dependencies: DialogueRouterDependencies

    def dialogues(
        self,
        speaker_id: str | None = None,
        group_id: str | None = None,
        q: str = "",
        missing_only: bool = False,
        dubbing: str | None = None,
        hide_polish_audio: bool = False,
        long_resref_only: bool = False,
        audio_status: str | None = None,
        voice_structure: str | None = None,
        page: int = Query(1, ge=1),
        page_size: int = Query(35, ge=1, le=500),
        background_tasks: BackgroundTasks = None,  # type: ignore[assignment]
    ) -> dict[str, Any]:
        dependencies = self.dependencies
        normalized_query = q.strip().casefold()
        strref_match = re.fullmatch(r"(?:strref\s*[:#]?\s*)?(\d+)", normalized_query)
        search_strref = int(strref_match.group(1)) if strref_match else None
        if search_strref is not None:
            normalized_query = ""
        state = dependencies.state_snapshot()
        replacement_strrefs = {int(value) for value in state.get("replace_original_strrefs", [])}
        excluded = dependencies.excluded_strrefs(state, replacement_strrefs)
        if audio_status not in {None, "review", "approved"}:
            raise HTTPException(status_code=400, detail="Nieznany filtr statusu audio.")
        if dubbing not in {None, "original", "protected", "override", "none"}:
            raise HTTPException(status_code=400, detail="Nieznany filtr oryginalnego dubbingu.")
        if voice_structure not in {None, "", "mixed", "narrator", "character"}:
            raise HTTPException(status_code=400, detail="Nieznany filtr struktury głosów.")
        result = dependencies.query_dialogues(
            speaker_id=speaker_id,
            group_id=group_id,
            query=normalized_query,
            strref=search_strref,
            missing_only=missing_only,
            dubbing=dubbing,
            hide_polish_audio=hide_polish_audio,
            long_resref_only=long_resref_only,
            audio_status=audio_status,
            voice_structure=voice_structure,
            page=page,
            page_size=page_size,
            state=state,
            replacement_strrefs=replacement_strrefs,
            excluded_strrefs=excluded,
            dependencies=dependencies.query_dependencies(),
            background_tasks=background_tasks,
        )
        engine = state.get("tts_engine", "voxcpm2")
        model_root = dependencies.model_audio_storage_root()
        model_audio_records = {
            line["id"]: dependencies.read_model_audio(line, engine, model_root=model_root)
            for line in result.items
        }
        hybrid_records = dependencies.hybrid_record_items(state)
        return {
            "items": [
                dependencies.line_view(line, state, hybrid_records, model_audio_records, excluded, replacement_strrefs)
                for line in result.items
            ],
            "page": result.page,
            "page_size": result.page_size,
            "total": result.total,
            "pages": result.pages,
        }


def create_dialogue_router(
    dependencies: DialogueRouterDependencies,
) -> tuple[APIRouter, DialogueRouteHandlers]:
    handlers = DialogueRouteHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/dialogues", handlers.dialogues, methods=["GET"], name="dialogues")
    return router, handlers
