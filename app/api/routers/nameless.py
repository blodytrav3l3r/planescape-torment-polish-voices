"""Read and query routes for Nameless One dialogue and audio."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, HTTPException


VALID_STATUSES = frozenset({"all", "missing", "has_audio", "outdated", "review", "approved", "uncertain"})
VALID_STRUCTURES = frozenset({"all", "mixed", "narration", "quoted"})
VALID_ASSIGNMENTS = frozenset({"all", "unassigned", "assigned"})


@dataclass(frozen=True)
class NamelessReadDependencies:
    filtered_responses: Callable[..., list[dict[str, Any]]]
    audio_file_entries: Callable[[int, str], list[dict[str, Any]]]
    state_snapshot: Callable[[], dict[str, Any]]
    response_is_eligible: Callable[[dict[str, Any], dict[str, Any]], bool]
    ogg_is_current: Callable[[Path], bool]
    record_path: Callable[[int, str], Path]
    samples: Callable[[Path], list[dict[str, Any]]]
    game_root: Callable[[], Path]
    summary: Callable[[], dict[str, Any]]


@dataclass(frozen=True)
class NamelessReadHandlers:
    dependencies: NamelessReadDependencies

    @staticmethod
    def _validate_filters(status: str, structure: str, assignment: str) -> None:
        if status not in VALID_STATUSES or structure not in VALID_STRUCTURES or assignment not in VALID_ASSIGNMENTS:
            raise HTTPException(400, "Nieprawidłowe filtry odpowiedzi.")

    def list_responses(
        self,
        query: str = "",
        speaker: str = "",
        dialogue: str = "",
        status: str = "all",
        structure: str = "all",
        assignment: str = "all",
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        if offset < 0 or not 1 <= limit <= 100:
            raise HTTPException(400, "Nieprawidłowe filtry odpowiedzi.")
        self._validate_filters(status, structure, assignment)
        d = self.dependencies
        filtered = d.filtered_responses(query, speaker, dialogue, status, structure, assignment)
        page = filtered[offset:offset + limit]
        items = [{**row, "versions": [
            {**version, "files": d.audio_file_entries(row["strref"], version["id"])}
            for version in row["versions"]
        ]} for row in page]
        return {"total": len(filtered), "items": items, "active_engine": d.state_snapshot().get("tts_engine", "voxcpm2")}

    def get_response(self, strref: int) -> dict[str, Any]:
        d = self.dependencies
        if strref < 0:
            raise HTTPException(404, "Nie znaleziono odpowiedzi.")
        rows = d.filtered_responses("", "", "", "all", "all", "all", only_strref=strref)
        row = next((item for item in rows if int(item["strref"]) == strref), None)
        if row is None:
            raise HTTPException(404, "Nie znaleziono odpowiedzi.")
        return {**row, "versions": [
            {**version, "files": d.audio_file_entries(strref, version["id"])}
            for version in row["versions"]
        ]}

    def list_selectable_refs(
        self, query: str = "", speaker: str = "", dialogue: str = "", status: str = "all",
        structure: str = "all", assignment: str = "all",
    ) -> dict[str, Any]:
        self._validate_filters(status, structure, assignment)
        d = self.dependencies
        rows = d.filtered_responses(query, speaker, dialogue, status, structure, assignment)
        state = d.state_snapshot()
        refs = [row["strref"] for row in rows if d.response_is_eligible(row, state)]
        return {"total": len(rows), "selectable_total": len(refs), "refs": refs}

    def list_audio_files(
        self, query: str = "", speaker: str = "", dialogue: str = "", status: str = "all",
        structure: str = "all", assignment: str = "all", format: str = "all",
    ) -> dict[str, Any]:
        self._validate_filters(status, structure, assignment)
        if format not in {"all", "has_ogg", "missing_ogg"}:
            raise HTTPException(400, "Nieprawidłowe filtry odpowiedzi.")
        d = self.dependencies
        rows = d.filtered_responses(query, speaker, dialogue, status, structure, assignment)
        items = []
        for row in rows:
            for version in row.get("versions", []):
                has_ogg = d.ogg_is_current(d.record_path(row["strref"], version["id"]))
                if (format == "has_ogg" and not has_ogg) or (format == "missing_ogg" and has_ogg):
                    continue
                items.append({"strref": row["strref"], "version": version["id"],
                    "engine": version.get("engine", ""), "current": version.get("current", False),
                    "approved": version.get("approved", False), "has_ogg": has_ogg})
        return {"total": len(items), "items": items, "active_engine": d.state_snapshot().get("tts_engine", "voxcpm2")}

    def list_samples(self) -> dict[str, Any]:
        d = self.dependencies
        try:
            return {"items": [{**sample, "audio_url": f"/api/game-voices/{sample['id']}/audio"}
                for sample in d.samples(d.game_root())]}
        except (OSError, ValueError, struct.error) as error:
            raise HTTPException(503, "Nie można odczytać głosu Bezimiennego.") from error

    def get_summary(self) -> dict[str, Any]:
        return {key: value for key, value in self.dependencies.summary().items() if not key.startswith("_")}


def create_nameless_read_router(dependencies: NamelessReadDependencies) -> tuple[APIRouter, NamelessReadHandlers]:
    handlers = NamelessReadHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/nameless/responses", handlers.list_responses, methods=["GET"], name="list_nameless_responses")
    router.add_api_route("/api/nameless/responses/{strref}", handlers.get_response, methods=["GET"], name="get_nameless_response")
    router.add_api_route("/api/nameless/selectable-refs", handlers.list_selectable_refs, methods=["GET"], name="list_selectable_nameless_refs")
    router.add_api_route("/api/nameless/audio-files", handlers.list_audio_files, methods=["GET"], name="list_filtered_nameless_audio_files")
    router.add_api_route("/api/nameless/samples", handlers.list_samples, methods=["GET"], name="list_nameless_samples")
    router.add_api_route("/api/nameless/summary", handlers.get_summary, methods=["GET"], name="nameless_summary")
    return router, handlers
