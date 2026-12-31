"""Project-wide TTS and audio output settings."""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException


@dataclass(frozen=True)
class ProjectSettingsDependencies:
    state_snapshot: Callable[[], dict[str, Any]]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    job_lock: Callable[[], AbstractContextManager[None]]
    project_jobs_active: Callable[[], bool]
    audio_conversion_active: Callable[[], bool]
    generation_active: Callable[[], bool]
    generation_lock: Callable[[], Any]
    normalize_audio_output_profile: Callable[[Any], dict[str, str]]
    default_audio_output_profile: dict[str, str]
    default_global_inference_steps: int
    voice_quality_version: int
    normalized_voice_controls: Callable[..., dict[str, Any]]


@dataclass(frozen=True)
class ProjectSettingsHandlers:
    dependencies: ProjectSettingsDependencies

    def get_voice_quality(self) -> dict[str, int]:
        state = self.dependencies.state_snapshot()
        return {"inference_steps": state.get("global_inference_steps", self.dependencies.default_global_inference_steps)}

    def get_audio_output_settings(self) -> dict[str, str]:
        dependencies = self.dependencies
        state = dependencies.state_snapshot()
        return dependencies.normalize_audio_output_profile(
            state.get("audio_output_profile", dependencies.default_audio_output_profile),
        )

    def audio_output_conversion_active(self) -> bool:
        return self.dependencies.audio_conversion_active()

    def set_audio_output_settings(self, payload: Any = Body(...)) -> dict[str, str]:
        dependencies = self.dependencies
        try:
            profile = dependencies.normalize_audio_output_profile(payload)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        with dependencies.job_lock():
            if dependencies.project_jobs_active() or dependencies.audio_conversion_active():
                raise HTTPException(status_code=409, detail="Nie można zmienić domyślnej jakości podczas generowania, konwersji lub kompilacji.")
            dependencies.update_state(lambda current: {**current, "audio_output_profile": profile})
        return profile

    def set_voice_quality(self, payload: dict[str, Any] = Body(...)) -> dict[str, int]:
        dependencies = self.dependencies
        inference_steps = payload.get("inference_steps")
        if isinstance(inference_steps, bool) or not isinstance(inference_steps, int) or not 4 <= inference_steps <= 50:
            raise HTTPException(status_code=400, detail="Globalna liczba kroków musi mieścić się w zakresie 4–50.")

        def apply_quality(state: dict[str, Any]) -> dict[str, Any]:
            profiles = {
                speaker_id: {
                    **profile,
                    "controls": {
                        **dependencies.normalized_voice_controls({}, profile.get("controls")),
                        "inference_steps": inference_steps,
                    },
                }
                for speaker_id, profile in state["voice_profiles"].items()
            }
            return {
                **state,
                "voice_profiles": profiles,
                "global_inference_steps": inference_steps,
                "voice_quality_version": dependencies.voice_quality_version,
            }

        with dependencies.job_lock():
            if dependencies.generation_active():
                raise HTTPException(status_code=409, detail="Nie można zmienić jakości projektu podczas generowania.")
            updated = dependencies.update_state(apply_quality)
        return {"inference_steps": updated["global_inference_steps"]}

    def set_polish_articulation(self) -> dict[str, Any]:
        dependencies = self.dependencies

        def apply_articulation(state: dict[str, Any]) -> dict[str, Any]:
            profiles = {
                speaker_id: {
                    **profile,
                    "controls": {
                        **dependencies.normalized_voice_controls({}, profile.get("controls")),
                        "mode": "controlled", "accent": "polish",
                    },
                }
                for speaker_id, profile in state["voice_profiles"].items()
            }
            return {**state, "voice_profiles": profiles}

        with dependencies.job_lock():
            if dependencies.generation_active():
                raise HTTPException(status_code=409, detail="Nie można zmienić artykulacji podczas generowania.")
            generation_lock = dependencies.generation_lock()
            if not generation_lock.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Silnik audio jest zajęty. Spróbuj po zakończeniu syntezy.")
            try:
                updated = dependencies.update_state(apply_articulation)
            finally:
                generation_lock.release()
        return {"updated_profiles": len(updated["voice_profiles"]), "mode": "controlled", "accent": "polish"}


def create_project_settings_router(
    dependencies: ProjectSettingsDependencies,
) -> tuple[APIRouter, ProjectSettingsHandlers]:
    handlers = ProjectSettingsHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/voice-settings/quality", handlers.get_voice_quality, methods=["GET"], name="get_project_voice_quality")
    router.add_api_route("/api/voice-settings/quality", handlers.set_voice_quality, methods=["PUT"], name="set_project_voice_quality")
    router.add_api_route("/api/voice-settings/polish-articulation", handlers.set_polish_articulation, methods=["PUT"], name="set_project_polish_articulation")
    router.add_api_route("/api/audio/settings", handlers.get_audio_output_settings, methods=["GET"], name="audio_output_settings")
    router.add_api_route("/api/audio/settings", handlers.set_audio_output_settings, methods=["PUT"], name="update_audio_output_settings")
    return router, handlers
