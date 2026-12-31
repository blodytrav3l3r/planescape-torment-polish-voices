"""Routes for assigning an original game recording as a character reference."""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException

from app import game_voices, player_responses


@dataclass(frozen=True)
class VoiceReferenceRouterDependencies:
    game_root: Callable[[], Path]
    nameless_profile_id: Callable[[], str]
    valid_profile_id: Callable[[str], bool]
    default_reference: Callable[[str, dict[str, Any]], dict[str, Any] | None]
    voice_controls_for_speaker: Callable[[str, dict[str, Any] | None], dict[str, Any]]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    audio_errors: Callable[[], AbstractContextManager[None]]


@dataclass(frozen=True)
class VoiceReferenceRouteHandlers:
    dependencies: VoiceReferenceRouterDependencies

    def activate_game_voice(self, speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, bool]:
        dependencies = self.dependencies
        if not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(404, "Nie znaleziono postaci.")
        key = payload.get("id")
        transcript = payload.get("transcript", "")
        if not isinstance(transcript, str) or len(transcript) > 4000 or not isinstance(key, str):
            raise HTTPException(400, "Sprawdź identyfikator i transkrypcję nagrania.")
        root = dependencies.game_root()
        if speaker_id == dependencies.nameless_profile_id() and key not in {
            sample["id"] for sample in player_responses.nameless_samples(root)
        }:
            raise HTTPException(400, "Wybierz próbkę z slotów Bezimiennego lub wgraj własny plik.")
        with dependencies.audio_errors():
            if not any(item["id"] == key for item in game_voices.catalog(root)):
                raise HTTPException(404, "Brak nagrania w polskim archiwum gry.")
            game_voices.wav(root, key)

        def transform(state: dict[str, Any]) -> dict[str, Any]:
            current = state["voice_profiles"].get(speaker_id) or dependencies.default_reference(speaker_id, state) or {}
            profile = {
                "kind": "game_pl",
                "source": "game_pl",
                "game_resref": key,
                "label": key,
                "reference_language": "pl",
                "transcript": transcript.strip(),
                **{
                    name: current[name]
                    for name in ("hifi_prompt_sample_id", "pronunciation_enabled")
                    if name in current
                },
                **(
                    {"reference_confirmed_by_user": True}
                    if current.get("reference_confirmed_by_user")
                    and current.get("kind") == "game_pl"
                    and current.get("game_resref") == key
                    else {}
                ),
                "controls": dependencies.voice_controls_for_speaker(speaker_id, current.get("controls")),
            }
            return {**state, "voice_profiles": {**state["voice_profiles"], speaker_id: profile}}

        dependencies.update_state(transform)
        return {"ok": True}


def create_voice_reference_router(
    dependencies: VoiceReferenceRouterDependencies,
) -> tuple[APIRouter, VoiceReferenceRouteHandlers]:
    handlers = VoiceReferenceRouteHandlers(dependencies)
    router = APIRouter()
    router.add_api_route(
        "/api/voices/{speaker_id}/game-reference",
        handlers.activate_game_voice,
        methods=["POST"],
        name="activate_game_voice",
    )
    return router, handlers


@dataclass(frozen=True)
class ProfileReferenceRouterDependencies:
    valid_profile_id: Callable[[str], bool]
    narrator_profile_id: Callable[[], str]
    state_snapshot: Callable[[], dict[str, Any]]
    default_reference: Callable[..., dict[str, Any] | None]
    reference_language: Callable[[dict[str, Any], str], str]
    normalized_voice_controls: Callable[[dict[str, Any], dict[str, Any] | None], dict[str, Any]]
    voice_controls_for_speaker: Callable[[str, dict[str, Any] | None], dict[str, Any]]
    line_by_id: Callable[[Any], dict[str, Any] | None]
    voice_directory: Callable[[], Path]
    local_voice_import_lock: Callable[[], AbstractContextManager[None]]
    voice_local_file: Callable[[str], Path]
    profile_reference: Callable[[str, dict[str, Any]], tuple[dict[str, Any] | None, Path | None, Any]]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    voice_profile_view: Callable[..., dict[str, Any]]


@dataclass(frozen=True)
class ProfileReferenceRouteHandlers:
    dependencies: ProfileReferenceRouterDependencies

    def set_voice_reference(self, speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        dependencies = self.dependencies
        if not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        line_id = payload.get("line_id")
        narrator_id = dependencies.narrator_profile_id()
        current_profile = dependencies.state_snapshot()["voice_profiles"].get(speaker_id) or dependencies.default_reference(speaker_id) or {}
        source_language = dependencies.reference_language(payload, current_profile.get("reference_language", "en"))
        if speaker_id == narrator_id and not line_id and not payload.get("filename"):
            transcript = str(payload.get("transcript", "")).strip()
            if len(transcript) > 4000:
                raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
            profile = {
                "kind": "missing",
                "transcript": transcript,
                "reference_language": source_language,
                "controls": dependencies.voice_controls_for_speaker(
                    speaker_id,
                    dependencies.normalized_voice_controls(payload, current_profile.get("controls")),
                ),
            }
        elif line_id:
            line = dependencies.line_by_id(line_id)
            if not line or (speaker_id != narrator_id and line["speaker_id"] != speaker_id) or not line["original_audio"]:
                message = "Wybierz nagranie moda z oryginalnym audio." if speaker_id == narrator_id else "Próbka musi należeć do tej postaci i mieć oryginalne audio."
                raise HTTPException(status_code=400, detail=message)
            transcript = str(payload.get("transcript", line["english_text"])).strip()
            if len(transcript) > 4000:
                raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
            profile = {"kind": "mod", "line_id": line_id, "transcript": transcript, "reference_language": "en"}
        else:
            filename = Path(str(payload.get("filename", ""))).name
            uploaded_path = (dependencies.voice_directory() / filename).resolve()
            if uploaded_path.parent != dependencies.voice_directory().resolve() or not uploaded_path.is_file():
                raise HTTPException(status_code=400, detail="Nie znaleziono wgranego pliku próbki.")
            transcript = str(payload.get("transcript", "")).strip()
            if len(transcript) > 4000:
                raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
            profile = {"kind": "upload", "filename": filename, "transcript": transcript, "reference_language": source_language}

        if not (speaker_id == narrator_id and profile.get("kind") == "missing"):
            current_profile = dependencies.state_snapshot()["voice_profiles"].get(speaker_id) or dependencies.default_reference(speaker_id) or {}
            profile["controls"] = dependencies.voice_controls_for_speaker(
                speaker_id,
                dependencies.normalized_voice_controls(payload, current_profile.get("controls")),
            )
            reference_keys = ("kind", "game_resref", "line_id", "filename", "source_line_id")
            if current_profile.get("reference_confirmed_by_user") and all(profile.get(key) == current_profile.get(key) for key in reference_keys):
                profile["reference_confirmed_by_user"] = True

        def transform(state: dict[str, Any]) -> dict[str, Any]:
            return {**state, "voice_profiles": {**state["voice_profiles"], speaker_id: profile}}

        with dependencies.local_voice_import_lock():
            if profile.get("kind") == "upload" and profile.get("filename"):
                if Path(profile["filename"]).suffix.casefold() == ".wav":
                    dependencies.voice_local_file(profile["filename"])
                else:
                    uploaded_path = (dependencies.voice_directory() / profile["filename"]).resolve()
                    if uploaded_path.parent != dependencies.voice_directory().resolve() or not uploaded_path.is_file():
                        raise HTTPException(status_code=400, detail="Nie znaleziono wgranego pliku próbki.")
            dependencies.update_state(transform)
        return dependencies.voice_profile_view(speaker_id, include_audio_counts=True)

    def confirm_voice_reference(self, speaker_id: str) -> dict[str, Any]:
        dependencies = self.dependencies
        if not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono profilu głosu.")
        state = dependencies.state_snapshot()
        profile, path, _ = dependencies.profile_reference(speaker_id, state)
        if not profile or profile.get("kind") == "missing" or not path:
            raise HTTPException(status_code=409, detail="Najpierw wybierz dostępną próbkę głosu i odsłuchaj ją.")
        identity_keys = ("kind", "game_resref", "line_id", "filename", "source_line_id", "source_start_seconds", "source_end_seconds")
        identity = tuple(profile.get(key) for key in identity_keys)

        def transform(current: dict[str, Any]) -> dict[str, Any]:
            profiles = current.get("voice_profiles", {})
            latest = profiles.get(speaker_id) or dependencies.default_reference(speaker_id, current) or {}
            if tuple(latest.get(key) for key in identity_keys) != identity:
                raise HTTPException(status_code=409, detail="Próbka zmieniła się. Odsłuchaj i potwierdź aktualną próbkę.")
            return {**current, "voice_profiles": {**profiles, speaker_id: {**latest, "reference_confirmed_by_user": True}}}

        dependencies.update_state(transform)
        return dependencies.voice_profile_view(speaker_id)

    def reset_voice_reference(self, speaker_id: str) -> dict[str, Any]:
        dependencies = self.dependencies
        if not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        state = dependencies.state_snapshot()
        default_profile = dependencies.default_reference(speaker_id, state)
        if not default_profile:
            raise HTTPException(status_code=409, detail="Ta postać nie ma domyślnego wzorca, do którego można wrócić.")

        def restore_default(current: dict[str, Any]) -> dict[str, Any]:
            latest_profile = current["voice_profiles"].get(speaker_id)
            if not latest_profile or latest_profile.get("uses_default_reference"):
                return current
            latest_default = dependencies.default_reference(speaker_id, current)
            if not latest_default:
                raise HTTPException(status_code=409, detail="Ta postać nie ma domyślnego wzorca, do którego można wrócić.")
            controls = dependencies.voice_controls_for_speaker(speaker_id, latest_profile.get("controls", latest_default.get("controls")))
            restored_profile = {**latest_default, "controls": controls, "uses_default_reference": True}
            return {**current, "voice_profiles": {**current["voice_profiles"], speaker_id: restored_profile}}

        dependencies.update_state(restore_default)
        return dependencies.voice_profile_view(speaker_id)


def create_profile_reference_router(
    dependencies: ProfileReferenceRouterDependencies,
) -> tuple[APIRouter, ProfileReferenceRouteHandlers]:
    handlers = ProfileReferenceRouteHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/voices/{speaker_id}/reference", handlers.set_voice_reference, methods=["PUT"], name="set_voice_reference")
    router.add_api_route("/api/voices/{speaker_id}/reference/confirm", handlers.confirm_voice_reference, methods=["POST"], name="confirm_voice_reference")
    router.add_api_route("/api/voices/{speaker_id}/reference", handlers.reset_voice_reference, methods=["DELETE"], name="reset_voice_reference")
    return router, handlers
