"""Routes for browsing and previewing original game voice recordings."""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
import logging
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Response

from app import game_voice_library, game_voice_mapping, game_voices, hybrid_dubbing


@dataclass(frozen=True)
class GameVoiceRouterDependencies:
    game_root: Callable[[], Path]
    characters: Callable[[], list[dict[str, Any]]]
    valid_profile_id: Callable[[str], bool]
    asr_runtime: Callable[[], Any]
    logger: logging.Logger
    audio_errors: Callable[[], AbstractContextManager[None]]


@dataclass(frozen=True)
class GameVoiceRouteHandlers:
    dependencies: GameVoiceRouterDependencies

    def list_game_voices(
        self,
        query: str = "",
        offset: int = 0,
        limit: int = 60,
        speaker_id: str = "",
        scope: str = "all",
        owner: str = "",
        evidence: str = "",
        quality: str = "",
    ) -> dict[str, Any]:
        if not 1 <= limit <= 200 or offset < 0 or len(query) > 500 or len(owner) > 500:
            raise HTTPException(400, "Nieprawidłowy zakres wyszukiwania.")
        if evidence and evidence not in game_voice_library.EVIDENCE_ORDER:
            raise HTTPException(400, "Nieprawidłowe źródło przypisania.")
        if quality and quality not in game_voice_library.QUALITY_ORDER:
            raise HTTPException(400, "Nieprawidłowa ocena nagrania.")
        if scope not in ("all", "confirmed", "probable") or (scope != "all" and not speaker_id):
            raise HTTPException(400, "Wybierz postać i rodzaj nagrań.")
        if speaker_id and not self.dependencies.valid_profile_id(speaker_id):
            raise HTTPException(404, "Nie znaleziono postaci.")
        with self.dependencies.audio_errors():
            root = self.dependencies.game_root()
            items = game_voices.catalog(root)
            owners = game_voice_mapping.assignments(root, self.dependencies.characters())
            lengths = game_voice_library.durations(root)
            return game_voice_library.page(
                items,
                owners,
                lengths,
                speaker_id,
                scope,
                query,
                offset,
                limit,
                owner_name=owner,
                source=evidence,
                rating=quality,
            )

    def game_voice_audio(self, resref: str) -> Response:
        with self.dependencies.audio_errors():
            audio = game_voices.wav(self.dependencies.game_root(), resref)
        return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    def suggest_game_voice_transcript(self, resref: str) -> dict[str, Any]:
        with self.dependencies.audio_errors():
            audio = game_voices.wav(self.dependencies.game_root(), resref)
        if len(audio) > hybrid_dubbing.MAX_SOURCE_AUDIO_BYTES:
            raise HTTPException(413, "Nagranie przekracza limit lokalnego Whispera.")
        runtime = self.dependencies.asr_runtime()
        if not runtime.status().get("ready"):
            raise HTTPException(409, "Zainstaluj lokalny Whisper w zakładce Dubbing hybrydowy.")
        try:
            result = runtime.transcribe(audio)
        except Exception as error:
            self.dependencies.logger.exception("Whisper nie rozpoznał nagrania %s.", resref)
            raise HTTPException(500, "Nie udało się rozpoznać nagrania lokalnym Whisperem.") from error
        text = str(result.get("text", "")).strip()
        if not text:
            raise HTTPException(422, "Whisper nie rozpoznał słów. Wpisz transkrypcję ręcznie.")
        return {"text": text, "language": "pl", "confirmed": False, "source": "local-whisper"}


def create_game_voice_router(
    dependencies: GameVoiceRouterDependencies,
) -> tuple[APIRouter, GameVoiceRouteHandlers]:
    handlers = GameVoiceRouteHandlers(dependencies)
    router = APIRouter(prefix="/api/game-voices")
    router.add_api_route("", handlers.list_game_voices, methods=["GET"], name="list_game_voices")
    router.add_api_route(
        "/{resref}/audio", handlers.game_voice_audio, methods=["GET"], name="game_voice_audio",
    )
    router.add_api_route(
        "/{resref}/transcript/suggest",
        handlers.suggest_game_voice_transcript,
        methods=["POST"],
        name="suggest_game_voice_transcript",
    )
    return router, handlers
