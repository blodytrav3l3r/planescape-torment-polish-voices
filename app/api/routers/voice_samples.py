"""Routes for activating and managing saved voice samples."""

from __future__ import annotations

import shutil
import uuid
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException, Request
from starlette.responses import StreamingResponse


@dataclass(frozen=True)
class VoiceSampleRouterDependencies:
    valid_profile_id: Callable[[str], bool]
    local_voice_import_lock: Callable[[], AbstractContextManager[None]]
    state_snapshot: Callable[[], dict[str, Any]]
    confirmed_sample_transcript: Callable[[dict[str, Any] | None], str]
    sample_directory: Callable[[], Path]
    voice_directory: Callable[[], Path]
    default_reference: Callable[..., dict[str, Any] | None]
    project_default_voice_controls: Callable[..., dict[str, Any]]
    voice_controls_for_speaker: Callable[[str, dict[str, Any] | None], dict[str, Any]]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    voice_profile_view: Callable[[str], dict[str, Any]]
    audio_response: Callable[[Path, str, Request], StreamingResponse]
    narrator_profile_id: Callable[[], str]
    speaker_name: Callable[[str], str]
    logger: Any


@dataclass(frozen=True)
class VoiceSampleRouteHandlers:
    dependencies: VoiceSampleRouterDependencies

    def activate_voice_sample(self, speaker_id: str, sample_id: str) -> dict[str, Any]:
        dependencies = self.dependencies
        if not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        with dependencies.local_voice_import_lock():
            state = dependencies.state_snapshot()
            sample = next((item for item in state["voice_samples"].get(speaker_id, []) if item["id"] == sample_id), None)
            transcript = dependencies.confirmed_sample_transcript(sample) if sample else ""
            if sample and (sample.get("origin") == "voice-design" or sample.get("source_kind") == "models/voices") and state.get("tts_engine") == "reverb" and not transcript:
                raise HTTPException(status_code=409, detail="Przed aktywacją dla Reverb odsłuchaj próbkę i potwierdź jej dokładną transkrypcję.")
            sample_folder = dependencies.sample_directory() / speaker_id
            source = (sample_folder / f"{sample_id}.wav").resolve()
            if not sample or source.parent != sample_folder.resolve() or not source.is_file():
                raise HTTPException(status_code=404, detail="Nie znaleziono wygenerowanej próbki.")
            voice_directory = dependencies.voice_directory()
            voice_directory.mkdir(parents=True, exist_ok=True)
            filename = f"{speaker_id}-{uuid.uuid4().hex[:10]}.wav"
            destination = voice_directory / filename
            try:
                shutil.copyfile(source, destination)
            except FileNotFoundError as error:
                raise HTTPException(status_code=404, detail="Próbka została już usunięta.") from error
            current = dependencies.state_snapshot()["voice_profiles"].get(speaker_id) or {
                "controls": dependencies.project_default_voice_controls(speaker_id)
            }
            profile = {
                "kind": "upload",
                "filename": filename,
                "transcript": transcript,
                "reference_language": sample.get("language", "pl"),
                "controls": dependencies.voice_controls_for_speaker(
                    speaker_id,
                    sample.get("controls", current.get("controls", dependencies.project_default_voice_controls(speaker_id))),
                ),
                "source_sample_id": sample_id,
            }
            dependencies.update_state(
                lambda latest: {**latest, "voice_profiles": {**latest["voice_profiles"], speaker_id: profile}}
            )
        return dependencies.voice_profile_view(speaker_id)

    def assign_voice_sample(self, speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        dependencies = self.dependencies
        if not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        source_speaker_id = payload.get("source_speaker_id")
        sample_id = payload.get("sample_id")
        if not isinstance(source_speaker_id, str) or not dependencies.valid_profile_id(source_speaker_id) or not isinstance(sample_id, str):
            raise HTTPException(status_code=400, detail="Wybierz próbkę z biblioteki głosów.")

        with dependencies.local_voice_import_lock():
            state = dependencies.state_snapshot()
            sample = next((item for item in state["voice_samples"].get(source_speaker_id, []) if item["id"] == sample_id), None)
            sample_directory = (dependencies.sample_directory() / source_speaker_id).resolve()
            sample_path = (sample_directory / f"{sample_id}.wav").resolve()
            if not sample or sample_path.parent != sample_directory or not sample_path.is_file():
                raise HTTPException(status_code=404, detail="Nie znaleziono próbki audio w bibliotece.")
            current_profile = state["voice_profiles"].get(speaker_id) or dependencies.default_reference(speaker_id, state) or {}
            transcript = dependencies.confirmed_sample_transcript(sample)
            if (sample.get("origin") == "voice-design" or sample.get("source_kind") == "models/voices") and state.get("tts_engine") == "reverb" and not transcript:
                raise HTTPException(status_code=409, detail="Przed przypisaniem dla Reverb odsłuchaj próbkę i potwierdź jej dokładną transkrypcję.")
            profile = {
                "kind": "upload",
                "filename": Path(sample.get("filename") or f"{sample_id}.wav").name,
                "transcript": transcript,
                "reference_language": sample.get("language", "pl"),
                "controls": dependencies.voice_controls_for_speaker(
                    speaker_id,
                    current_profile.get("controls", dependencies.project_default_voice_controls(speaker_id, state)),
                ),
                "source_sample_speaker_id": source_speaker_id,
                "source_sample_id": sample_id,
            }

            def assign(current: dict[str, Any]) -> dict[str, Any]:
                current_sample = next((item for item in current["voice_samples"].get(source_speaker_id, []) if item["id"] == sample_id), None)
                if not current_sample or not sample_path.is_file():
                    raise HTTPException(status_code=409, detail="Próbka została usunięta podczas przypisywania.")
                return {**current, "voice_profiles": {**current["voice_profiles"], speaker_id: profile}}

            dependencies.update_state(assign)
        return dependencies.voice_profile_view(speaker_id)

    def delete_voice_sample(self, speaker_id: str, sample_id: str) -> dict[str, Any]:
        dependencies = self.dependencies
        if not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        state = dependencies.state_snapshot()
        samples = state["voice_samples"].get(speaker_id, [])
        if not any(item["id"] == sample_id for item in samples):
            raise HTTPException(status_code=404, detail="Nie znaleziono próbki kandydackiej.")
        sample_directory = (dependencies.sample_directory() / speaker_id).resolve()
        audio_path = (dependencies.sample_directory() / speaker_id / f"{sample_id}.wav").resolve()
        if audio_path.parent != sample_directory:
            raise HTTPException(status_code=404, detail="Nie znaleziono próbki kandydackiej.")

        def remove_sample(current: dict[str, Any]) -> dict[str, Any]:
            current_samples = current["voice_samples"].get(speaker_id, [])
            if not any(item["id"] == sample_id for item in current_samples):
                raise HTTPException(status_code=404, detail="Nie znaleziono próbki kandydackiej.")
            using_speakers = [
                profile_speaker_id
                for profile_speaker_id, profile in current["voice_profiles"].items()
                if profile.get("source_sample_id") == sample_id
                and (
                    profile.get("source_sample_speaker_id") == speaker_id
                    or (profile.get("source_sample_speaker_id") is None and profile_speaker_id == speaker_id)
                )
            ]
            if using_speakers:
                labels = [dependencies.speaker_name(profile_speaker_id) for profile_speaker_id in using_speakers]
                raise HTTPException(status_code=409, detail="Próbka jest aktywnym głosem: " + ", ".join(labels) + ". Najpierw zmień przypisanie.")
            remaining = [item for item in current_samples if item["id"] != sample_id]
            profiles = {
                profile_speaker_id: {**profile, "hifi_prompt_sample_id": None}
                if profile_speaker_id == speaker_id and profile.get("hifi_prompt_sample_id") == sample_id
                else profile
                for profile_speaker_id, profile in current["voice_profiles"].items()
            }
            return {**current, "voice_profiles": profiles, "voice_samples": {**current["voice_samples"], speaker_id: remaining}}

        dependencies.update_state(remove_sample)
        cleanup_warning = None
        try:
            audio_path.unlink(missing_ok=True)
        except OSError as error:
            cleanup_warning = str(error)
            dependencies.logger.error("Usunięto próbkę %s ze stanu, ale nie udało się skasować audio: %s", sample_id, error)
        return {"deleted": True, "cleanup_warning": cleanup_warning}

    def voice_sample_audio(self, speaker_id: str, sample_id: str, request: Request) -> StreamingResponse:
        dependencies = self.dependencies
        if not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        sample = next((item for item in dependencies.state_snapshot()["voice_samples"].get(speaker_id, []) if item["id"] == sample_id), None)
        sample_directory = dependencies.sample_directory() / speaker_id
        path = (sample_directory / f"{sample_id}.wav").resolve()
        if not sample or path.parent != sample_directory.resolve():
            raise HTTPException(status_code=404, detail="Nie znaleziono próbki audio.")
        return dependencies.audio_response(path, "audio/wav", request)


def create_voice_sample_router(
    dependencies: VoiceSampleRouterDependencies,
) -> tuple[APIRouter, VoiceSampleRouteHandlers]:
    handlers = VoiceSampleRouteHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/voices/{speaker_id}/samples/{sample_id}/activate", handlers.activate_voice_sample, methods=["POST"], name="activate_voice_sample")
    router.add_api_route("/api/voices/{speaker_id}/samples/assign", handlers.assign_voice_sample, methods=["POST"], name="assign_voice_sample")
    router.add_api_route("/api/voices/{speaker_id}/samples/{sample_id}", handlers.delete_voice_sample, methods=["DELETE"], name="delete_voice_sample")
    router.add_api_route("/api/voices/{speaker_id}/samples/{sample_id}/audio", handlers.voice_sample_audio, methods=["GET"], name="voice_sample_audio")
    return router, handlers
