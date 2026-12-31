"""Sigil catalog API routes."""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException


@dataclass(frozen=True)
class SigilDependencies:
    lines: Callable[[], list[dict[str, Any]]]
    original_strrefs: Callable[[], set[int]]
    state_snapshot: Callable[[], dict[str, Any]]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    job_lock: Callable[[], AbstractContextManager[None]]
    project_jobs_active: Callable[[], bool]


@dataclass(frozen=True)
class SigilHandlers:
    dependencies: SigilDependencies

    def set_dubbing_protection(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        d = self.dependencies
        raw_strrefs, replacing = payload.get("strrefs"), payload.get("replace_original")
        if not isinstance(raw_strrefs, list) or not 1 <= len(raw_strrefs) <= 20000:
            raise HTTPException(status_code=400, detail="Wybierz od 1 do 20 000 wpisów katalogu.")
        if any(type(strref) is not int or strref < 0 for strref in raw_strrefs) or not isinstance(replacing, bool):
            raise HTTPException(status_code=400, detail="Zaznaczenie zawiera nieprawidłowy wpis albo decyzję dubbingu.")
        lines, original = d.lines(), d.original_strrefs()
        known_line_strrefs = {int(line["strref"]) for line in lines}
        targets = set(raw_strrefs) & original & known_line_strrefs
        with d.job_lock():
            if d.project_jobs_active():
                raise HTTPException(status_code=409, detail="Nie można zmienić ochrony dubbingu podczas aktywnego zadania.")
            current = {int(value) for value in d.state_snapshot().get("replace_original_strrefs", [])}
            changed = {strref for strref in targets if (strref in current) != replacing}
            affected = {line["id"] for line in lines if line["strref"] in changed}

            def transform(state: dict[str, Any]) -> dict[str, Any]:
                replacements = {int(value) for value in state.get("replace_original_strrefs", [])}
                if replacing:
                    replacements.update(changed)
                else:
                    replacements.difference_update(changed)
                return {
                    **state,
                    "replace_original_strrefs": sorted(replacements),
                    "selected_ids": [line_id for line_id in state["selected_ids"] if line_id not in affected],
                    "approved_ids": [line_id for line_id in state["approved_ids"] if line_id not in affected],
                }

            updated = d.update_state(transform)
        return {"updated": len(changed), "matched": len(targets), "replace_original": replacing, "selected": len(updated["selected_ids"])}


def create_sigil_router(dependencies: SigilDependencies) -> tuple[APIRouter, SigilHandlers]:
    handlers = SigilHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/sigil/catalog/dubbing-protection", handlers.set_dubbing_protection, methods=["PUT"], name="set_sigil_dubbing_protection")
    return router, handlers
