"""Read-only character and roster routes."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import APIRouter, Request
from starlette.responses import StreamingResponse


@dataclass(frozen=True)
class CharacterRouterDependencies:
    characters_data: Callable[[], list[dict[str, Any]]]
    character_roster_data: Callable[[], dict[str, Any]]
    stream_progress_response: Callable[[Request, Callable[[], Any], str], StreamingResponse]
    game_root: Callable[[], Any]
    characters: Callable[[], list[dict[str, Any]]]
    voice_assignments: Callable[[Any, list[dict[str, Any]]], dict[str, dict[str, Any]]]
    logger: Any


@dataclass(frozen=True)
class CharacterRouteHandlers:
    dependencies: CharacterRouterDependencies

    def characters(self) -> list[dict[str, Any]]:
        return self.dependencies.characters_data()

    def character_localized_names(self) -> dict[str, dict[str, str]]:
        dependencies = self.dependencies
        characters = dependencies.characters()
        characters_by_id = {character["speaker_id"]: character for character in characters}
        try:
            assignments = dependencies.voice_assignments(dependencies.game_root(), characters)
        except (OSError, ValueError, struct.error) as error:
            dependencies.logger.warning("Nie udało się odczytać polskich nazw postaci z danych gry: %s", error)
            return {"names": {}}
        names_by_speaker: dict[str, set[str]] = {}
        for assignment in assignments.values():
            speaker_id = assignment.get("speaker_id")
            localized_name = assignment.get("speaker_name")
            if speaker_id not in characters_by_id or not isinstance(localized_name, str) or not localized_name.strip():
                continue
            names_by_speaker.setdefault(speaker_id, set()).add(" ".join(localized_name.split()))
        localized_names = {
            speaker_id: next(iter(names))
            for speaker_id, names in names_by_speaker.items()
            if len(names) == 1
            and next(iter(names)).casefold() != str(characters_by_id[speaker_id].get("speaker_name", "")).casefold()
        }
        return {"names": localized_names}

    def character_roster(self) -> dict[str, Any]:
        return self.dependencies.character_roster_data()

    def character_roster_with_progress(self, request: Request) -> StreamingResponse:
        return self.dependencies.stream_progress_response(
            request,
            self.dependencies.character_roster_data,
            "startup-character-roster",
        )

    def characters_with_progress(self, request: Request) -> StreamingResponse:
        return self.dependencies.stream_progress_response(
            request,
            self.dependencies.characters_data,
            "startup-characters",
        )


def create_character_router(
    dependencies: CharacterRouterDependencies,
) -> tuple[APIRouter, CharacterRouteHandlers]:
    handlers = CharacterRouteHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/characters", handlers.characters, methods=["GET"], name="characters")
    router.add_api_route("/api/characters/localized-names", handlers.character_localized_names, methods=["GET"], name="character_localized_names")
    router.add_api_route("/api/characters/roster", handlers.character_roster, methods=["GET"], name="character_roster")
    router.add_api_route("/api/characters/roster/progress", handlers.character_roster_with_progress, methods=["GET"], name="character_roster_with_progress")
    router.add_api_route("/api/characters/progress", handlers.characters_with_progress, methods=["GET"], name="characters_with_progress")
    return router, handlers
