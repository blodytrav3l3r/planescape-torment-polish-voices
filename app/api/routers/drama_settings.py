"""Drama3 per-speaker reference and runtime resource settings routes."""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Callable
import io
import subprocess

import soundfile as sf
from fastapi import APIRouter, Body, HTTPException, Response


@dataclass(frozen=True)
class DramaSettingsDependencies:
    valid_profile_id: Callable[[str], bool]
    state_snapshot: Callable[[], dict[str, Any]]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    normalize_reference_tuning: Callable[[Any], dict[str, float]]
    normalize_reference_gender: Callable[[Any], dict[str, str]]
    effective_reference_tuning: Callable[[Any, Any], dict[str, Any]]
    preview_lock: Callable[[], Lock]
    profile_reference: Callable[[str, dict[str, Any]], tuple[Any, Path | None, Any]]
    drama3_reference: Callable[[str, dict[str, Any], dict[str, Any]], tuple[Path | None, str]]
    synthesis_reference: Callable[[dict[str, Any], Path], AbstractContextManager[Path]]
    read_tuned_reference: Callable[[Path, dict[str, Any]], tuple[Any, int]]
    normalize_drama3_settings: Callable[[Any], dict[str, Any]]
    normalize_w4a8_resource_settings: Callable[[Any], dict[str, Any]]
    job_lock: Callable[[], AbstractContextManager[None]]
    generation_active: Callable[[], bool]
    generation_lock: Callable[[], Lock]
    current_model: Callable[[], Any]
    drama3_adapter_type: type
    w4a8_adapter_type: type
    w4a8_engine_id: str
    set_model_status: Callable[..., None]
    release_model: Callable[[], None]
    install_w4a8_disk_patch: Callable[[Path], None]
    project_root: Path


@dataclass(frozen=True)
class DramaSettingsHandlers:
    dependencies: DramaSettingsDependencies

    def get_reference_tuning(self, speaker_id: str) -> dict[str, float]:
        d = self.dependencies
        if not d.valid_profile_id(speaker_id):
            raise HTTPException(404, "Nie znaleziono postaci.")
        stored = d.state_snapshot().get("drama3_reference_tuning", {}).get(speaker_id, {})
        return d.normalize_reference_tuning(stored)

    def save_reference_tuning(self, speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, float]:
        d = self.dependencies
        if not d.valid_profile_id(speaker_id):
            raise HTTPException(404, "Nie znaleziono postaci.")
        try:
            tuning = d.normalize_reference_tuning(payload)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        d.update_state(lambda current: {**current, "drama3_reference_tuning": {
            **current.get("drama3_reference_tuning", {}), speaker_id: tuning}})
        return tuning

    def get_reference_gender(self, speaker_id: str) -> dict[str, str]:
        d = self.dependencies
        if not d.valid_profile_id(speaker_id):
            raise HTTPException(404, "Nie znaleziono postaci.")
        stored = d.state_snapshot().get("drama3_reference_gender", {}).get(speaker_id, {})
        return d.normalize_reference_gender(stored)

    def save_reference_gender(self, speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, str]:
        d = self.dependencies
        if not d.valid_profile_id(speaker_id):
            raise HTTPException(404, "Nie znaleziono postaci.")
        try:
            gender = d.normalize_reference_gender(payload)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        d.update_state(lambda current: {**current, "drama3_reference_gender": {
            **current.get("drama3_reference_gender", {}), speaker_id: gender}})
        return gender

    def preview_reference_tuning(self, speaker_id: str, payload: dict[str, Any] = Body(...)) -> Response:
        d = self.dependencies
        if not d.valid_profile_id(speaker_id):
            raise HTTPException(404, "Nie znaleziono postaci.")
        preview_lock = d.preview_lock()
        if not preview_lock.acquire(blocking=False):
            raise HTTPException(409, "Trwa podgląd próbki. Najnowszy podgląd zostanie ponowiony automatycznie.")
        try:
            raw_tuning = payload.get("tuning", payload)
            raw_gender = payload.get("gender", {}) if "tuning" in payload else d.state_snapshot().get("drama3_reference_gender", {}).get(speaker_id, {})
            tuning = d.effective_reference_tuning(raw_tuning, raw_gender)
            state = d.state_snapshot()
            profile, reference, _ = d.profile_reference(speaker_id, state)
            if not profile or not reference:
                raise HTTPException(404, "Brak próbki referencyjnej.")
            prompt, _ = d.drama3_reference(speaker_id, profile, state)
            profile_for_synthesis = {"kind": "upload"} if prompt else profile
            with d.synthesis_reference(profile_for_synthesis, prompt or reference) as path:
                samples, rate = d.read_tuned_reference(path, tuning)
            output = io.BytesIO()
            sf.write(output, samples, rate, format="WAV", subtype="PCM_16")
            return Response(output.getvalue(), media_type="audio/wav", headers={"Cache-Control": "no-store"})
        except (ValueError, RuntimeError, OSError) as error:
            raise HTTPException(400, str(error)) from error
        finally:
            preview_lock.release()

    def get_drama3_settings(self) -> dict[str, Any]:
        return self.dependencies.normalize_drama3_settings(
            self.dependencies.state_snapshot().get("drama3_settings", {}),
        )

    def update_drama3_settings(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        d = self.dependencies
        try:
            settings = d.normalize_drama3_settings(payload)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        with d.job_lock():
            generation_lock = d.generation_lock()
            if d.generation_active() or not generation_lock.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Poczekaj na zakończenie syntezy.")
            try:
                previous = d.normalize_drama3_settings(d.state_snapshot().get("drama3_settings", {}))
                model = d.current_model()
                if settings != previous and isinstance(model, d.drama3_adapter_type):
                    engine = model.engine_id
                    d.set_model_status("unloading", engine_id=engine)
                    d.release_model()
                    d.set_model_status("unloaded", engine_id=engine, loaded_at=None, device=None, last_error=None)
                d.update_state(lambda current: {**current, "drama3_settings": settings})
            finally:
                generation_lock.release()
        return settings

    @staticmethod
    def w4a8_resource_settings_response(settings: dict[str, Any]) -> dict[str, Any]:
        return {
            **settings,
            "ram_budget_enforced": False,
            "ram_budget_message": "Budżet RAM jest celem informacyjnym. Wyłączenie pinowania pozwala systemowi stronicować pamięć, ale cały bank ekspertów nadal jest ładowany do RAM; nie ma twardego limitu ani cache'u RAM.",
            "disk_cache_enforced": settings["storage_mode"] == "disk_cache",
            "disk_cache_message": "Tryb dyskowy używa odczytu ekspertów z pliku i ograniczonego cache'u RAM; system może dodatkowo buforować odczyty.",
            "vram_cache_message": "VRAM określa limit cache ekspertów w runtime, nie całkowity limit użycia GPU.",
        }

    def get_w4a8_resource_settings(self) -> dict[str, Any]:
        d = self.dependencies
        settings = d.normalize_w4a8_resource_settings(d.state_snapshot().get("w4a8_resource_settings", {}))
        return self.w4a8_resource_settings_response(settings)

    def update_w4a8_resource_settings(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        d = self.dependencies
        try:
            settings = d.normalize_w4a8_resource_settings(payload)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        with d.job_lock():
            generation_lock = d.generation_lock()
            if d.generation_active() or not generation_lock.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Poczekaj na zakończenie syntezy.")
            try:
                previous = d.normalize_w4a8_resource_settings(d.state_snapshot().get("w4a8_resource_settings", {}))
                model = d.current_model()
                if settings != previous and isinstance(model, d.w4a8_adapter_type):
                    d.set_model_status("unloading", engine_id=d.w4a8_engine_id)
                    d.release_model()
                    d.set_model_status("unloaded", engine_id=d.w4a8_engine_id, loaded_at=None, device=None, last_error=None)
                if settings["storage_mode"] == "disk_cache" or settings["parallel_lines"] > 1:
                    try:
                        d.install_w4a8_disk_patch(d.project_root)
                    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                        raise HTTPException(status_code=409, detail=f"Nie można przygotować rozszerzeń W4A8: {error}") from error
                d.update_state(lambda current: {**current, "w4a8_resource_settings": settings})
            finally:
                generation_lock.release()
        return self.w4a8_resource_settings_response(settings)


def create_drama_settings_router(dependencies: DramaSettingsDependencies) -> tuple[APIRouter, DramaSettingsHandlers]:
    handlers = DramaSettingsHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/voices/{speaker_id}/drama3-reference-tuning", handlers.get_reference_tuning, methods=["GET"], name="get_drama3_reference_tuning")
    router.add_api_route("/api/voices/{speaker_id}/drama3-reference-tuning", handlers.save_reference_tuning, methods=["PUT"], name="save_drama3_reference_tuning")
    router.add_api_route("/api/voices/{speaker_id}/drama3-reference-gender", handlers.get_reference_gender, methods=["GET"], name="get_drama3_reference_gender")
    router.add_api_route("/api/voices/{speaker_id}/drama3-reference-gender", handlers.save_reference_gender, methods=["PUT"], name="save_drama3_reference_gender")
    router.add_api_route("/api/voices/{speaker_id}/drama3-reference-tuning/preview", handlers.preview_reference_tuning, methods=["POST"], name="preview_drama3_reference_tuning")
    router.add_api_route("/api/drama3/settings", handlers.get_drama3_settings, methods=["GET"], name="get_drama3_settings")
    router.add_api_route("/api/drama3/settings", handlers.update_drama3_settings, methods=["PUT"], name="update_drama3_settings")
    router.add_api_route("/api/drama3/w4a8/resources", handlers.get_w4a8_resource_settings, methods=["GET"], name="get_w4a8_resource_settings")
    router.add_api_route("/api/drama3/w4a8/resources", handlers.update_w4a8_resource_settings, methods=["PUT"], name="update_w4a8_resource_settings")
    return router, handlers
