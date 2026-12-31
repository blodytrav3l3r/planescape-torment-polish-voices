"""Local game and model directory configuration routes."""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException


@dataclass(frozen=True)
class LocationRouterDependencies:
    job_lock: Callable[[], AbstractContextManager[None]]
    project_jobs_active: Callable[[], bool]
    model_install_active: Callable[[], bool]
    game_root: Callable[[], Path]
    pending_game_root: Callable[[], Path]
    set_pending_game_root: Callable[[Path], None]
    game_language: Callable[[], str]
    validate_game_root: Callable[[Any], Path]
    write_game_root: Callable[[Path], None]
    model_root: Callable[[], Path]
    pending_models_root: Callable[[], Path]
    set_pending_models_root: Callable[[Path], None]
    validate_models_root: Callable[[Any], Path]
    write_models_root: Callable[[Path], None]


@dataclass(frozen=True)
class LocationRouteHandlers:
    dependencies: LocationRouterDependencies

    def get_game_location(self) -> dict[str, Any]:
        dependencies = self.dependencies
        with dependencies.job_lock():
            tasks_active = dependencies.project_jobs_active()
        pending_root = dependencies.pending_game_root()
        active_root = dependencies.game_root()
        return {
            "game_root": str(pending_root),
            "active_root": str(active_root),
            "restart_required": pending_root != active_root,
            "tasks_active": tasks_active,
            "language": dependencies.game_language(),
        }

    def validate_game_location(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        dependencies = self.dependencies
        with dependencies.job_lock():
            if dependencies.project_jobs_active():
                raise HTTPException(status_code=409, detail="Sprawdź lokalizację po zakończeniu generowania i kompilacji paczki.")
        game_root = dependencies.validate_game_root(payload.get("game_root"))
        language = dependencies.game_language()
        with dependencies.job_lock():
            tasks_active = dependencies.project_jobs_active()
        return {
            "game_root": str(game_root),
            "tlk_path": str(game_root / "lang" / language / "dialog.tlk"),
            "message": "Katalog gry jest poprawny.",
            "tasks_active": tasks_active,
        }

    def save_game_location(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        dependencies = self.dependencies
        with dependencies.job_lock():
            if dependencies.project_jobs_active():
                raise HTTPException(status_code=409, detail="Zapisz lokalizację po zakończeniu generowania i kompilacji paczki.")
        game_root = dependencies.validate_game_root(payload.get("game_root"))
        with dependencies.job_lock():
            if dependencies.project_jobs_active():
                raise HTTPException(status_code=409, detail="Zapisz lokalizację po zakończeniu generowania i kompilacji paczki.")
            dependencies.write_game_root(game_root)
            dependencies.set_pending_game_root(game_root)
            pending_root = dependencies.pending_game_root()
            active_root = dependencies.game_root()
            return {
                "game_root": str(pending_root),
                "active_root": str(active_root),
                "restart_required": pending_root != active_root,
            }

    def get_models_location(self) -> dict[str, Any]:
        dependencies = self.dependencies
        with dependencies.job_lock():
            tasks_active = dependencies.project_jobs_active()
        active_root = dependencies.model_root().resolve()
        pending_root = dependencies.pending_models_root().resolve()
        return {
            "active_root": str(active_root),
            "models_root": str(pending_root),
            "restart_required": pending_root != active_root,
            "tasks_active": tasks_active,
        }

    def validate_models_location(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        dependencies = self.dependencies
        with dependencies.job_lock():
            if dependencies.project_jobs_active():
                raise HTTPException(status_code=409, detail="Sprawdź lokalizację po zakończeniu bieżących zadań.")
        models_root = dependencies.validate_models_root(payload.get("models_root"))
        return {"models_root": str(models_root), "writable": True}

    def save_models_location(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        dependencies = self.dependencies
        with dependencies.job_lock():
            if dependencies.project_jobs_active():
                raise HTTPException(status_code=409, detail="Zapisz lokalizację po zakończeniu bieżących zadań.")
            if dependencies.model_install_active():
                raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji modelu.")
        models_root = dependencies.validate_models_root(payload.get("models_root"))
        with dependencies.job_lock():
            if dependencies.project_jobs_active():
                raise HTTPException(status_code=409, detail="Zapisz lokalizację po zakończeniu bieżących zadań.")
            dependencies.write_models_root(models_root)
            dependencies.set_pending_models_root(models_root)
            active_root = dependencies.model_root().resolve()
            pending_root = dependencies.pending_models_root()
            return {
                "active_root": str(active_root),
                "models_root": str(pending_root),
                "restart_required": pending_root.resolve() != active_root,
            }


def create_location_router(
    dependencies: LocationRouterDependencies,
) -> tuple[APIRouter, LocationRouteHandlers]:
    handlers = LocationRouteHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/config/game", handlers.get_game_location, methods=["GET"], name="get_game_location")
    router.add_api_route("/api/config/game/validate", handlers.validate_game_location, methods=["POST"], name="validate_game_location")
    router.add_api_route("/api/config/game", handlers.save_game_location, methods=["PUT"], name="save_game_location")
    router.add_api_route("/api/config/models", handlers.get_models_location, methods=["GET"], name="get_models_location")
    router.add_api_route("/api/config/models/validate", handlers.validate_models_location, methods=["POST"], name="validate_models_location")
    router.add_api_route("/api/config/models", handlers.save_models_location, methods=["PUT"], name="save_models_location")
    return router, handlers
