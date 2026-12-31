"""Streaming and version-management routes for generated dialogue audio."""

from __future__ import annotations

import re
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException, Request
from starlette.responses import StreamingResponse


@dataclass(frozen=True)
class ModelAudioDependencies:
    line_by_id: Callable[[], dict[str, dict[str, Any]]]
    mod_root: Callable[[], Path]
    model_audio_catalog: Callable[[], dict[str, Any]]
    engines: Callable[[], dict[str, str]]
    read_model_audio: Callable[..., tuple[dict[str, Any], Path | None]]
    model_audio_record_path: Callable[[dict[str, Any], str], Path]
    legacy_model_audio: Callable[[dict[str, Any], str, dict[str, Any]], Path | None]
    state_snapshot: Callable[[], dict[str, Any]]
    job_lock: Callable[[], AbstractContextManager[None]]
    project_jobs_active: Callable[[], bool]
    split_model_source: Callable[[str], tuple[str, str | None]]
    write_model_audio_record: Callable[[Path, dict[str, Any]], None]
    invalidate_model_audio_catalog: Callable[[], None]
    invalidate_project_audio_status: Callable[[set[str]], None]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    active_audio: Callable[[dict[str, Any], dict[str, Any]], Path | None]
    audio_response: Callable[[Path, str, Request], StreamingResponse]
    logger: Any


@dataclass(frozen=True)
class ModelAudioRouteHandlers:
    dependencies: ModelAudioDependencies

    def original_audio(self, line_id: str, request: Request) -> StreamingResponse:
        dependencies = self.dependencies
        line = dependencies.line_by_id().get(line_id)
        if not line or not line["original_audio"]:
            raise HTTPException(status_code=404, detail="Ta kwestia nie ma oryginalnego nagrania.")
        root = dependencies.mod_root().resolve()
        path = (root / line["original_audio"]).resolve()
        if not path.is_relative_to(root):
            raise HTTPException(status_code=400, detail="Nieprawidłowa ścieżka audio.")
        return dependencies.audio_response(path, "audio/ogg", request)

    def get_model_versions(self) -> dict[str, Any]:
        return {"models": self.dependencies.model_audio_catalog()}

    def list_model_audio(self, line_id: str) -> dict[str, Any]:
        dependencies = self.dependencies
        line = dependencies.line_by_id().get(line_id)
        if not line:
            raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
        recordings = []
        state = dependencies.state_snapshot()
        for engine, label in dependencies.engines().items():
            record, path = dependencies.read_model_audio(line, engine)
            if path:
                base = dependencies.model_audio_record_path(line, engine)
                versions = []
                for entry in base.parent.glob(base.stem + ".run-*.json"):
                    version = entry.stem.rsplit(".run-", 1)[-1]
                    item, audio = dependencies.read_model_audio(line, engine, version)
                    if audio:
                        versions.append({
                            "version": version,
                            "approved": item.get("approved") is True,
                            "created_at": item.get("created_at"),
                            "audio_url": f"/api/dialogues/{line_id}/model-audio/{engine}?version={version}",
                        })
                versions.sort(key=lambda item: item.get("created_at") or 0, reverse=True)
                recordings.append({
                    "engine": engine, "label": label, "approved": record.get("approved") is True,
                    "version": record.get("version"), "versions": versions,
                    "audio_url": f"/api/dialogues/{line_id}/model-audio/{engine}",
                })
            elif dependencies.legacy_model_audio(line, engine, state):
                recordings.append({
                    "engine": engine, "label": label,
                    "approved": line_id in state.get("legacy_approved_ids", []),
                    "version": None, "versions": [],
                    "audio_url": f"/api/dialogues/{line_id}/model-audio/{engine}",
                })
        return {"recordings": recordings}

    def play_model_audio(
        self, line_id: str, engine: str, request: Request, version: str | None = None,
    ) -> StreamingResponse:
        dependencies = self.dependencies
        line = dependencies.line_by_id().get(line_id)
        if not line or engine not in dependencies.engines():
            raise HTTPException(status_code=404, detail="Nie znaleziono nagrania.")
        _, path = dependencies.read_model_audio(line, engine, version)
        if not path and version is None:
            path = dependencies.legacy_model_audio(line, engine, dependencies.state_snapshot())
        if not path:
            raise HTTPException(status_code=404, detail="Brak nagrania wybranego modelu.")
        media_types = {".wav": "audio/wav", ".flac": "audio/flac", ".ogg": "audio/ogg"}
        return dependencies.audio_response(path, media_types[path.suffix.lower()], request)

    def delete_model_audio_version(self, line_id: str, engine: str, version: str) -> dict[str, Any]:
        dependencies = self.dependencies
        line = dependencies.line_by_id().get(line_id)
        if not line or engine not in dependencies.engines() or not re.fullmatch(r"[a-f0-9]{32}", version):
            raise HTTPException(status_code=400, detail="Nieprawidłowa wersja nagrania.")
        with dependencies.job_lock():
            if dependencies.project_jobs_active():
                raise HTTPException(status_code=409, detail="Poczekaj na zakończenie bieżącej operacji.")
            record, path = dependencies.read_model_audio(line, engine, version)
            if not path:
                raise HTTPException(status_code=404, detail="Nie znaleziono wersji nagrania.")
            if record.get("approved"):
                raise HTTPException(status_code=409, detail="Najpierw cofnij zatwierdzenie wersji.")
            state = dependencies.state_snapshot()
            source = state.get("package_audio_source", "active")
            if source != "active" and dependencies.split_model_source(source) == (engine, version):
                raise HTTPException(status_code=409, detail="Ta wersja jest wybrana do paczki moda. Zmień źródło przed usunięciem.")
            base = dependencies.model_audio_record_path(line, engine)
            current, _ = dependencies.read_model_audio(line, engine)
            if current.get("version") == version:
                replacement = self._replacement_version(base, line, engine, version)
                if replacement:
                    dependencies.write_model_audio_record(base, replacement)
                else:
                    base.unlink(missing_ok=True)
                    dependencies.invalidate_model_audio_catalog()
                if dependencies.state_snapshot().get("tts_engine") == engine:
                    dependencies.update_state(lambda current_state: {
                        **current_state,
                        "approved_ids": sorted(
                            (set(current_state["approved_ids"]) | {line_id})
                            if replacement and replacement.get("approved")
                            else (set(current_state["approved_ids"]) - {line_id})
                        ),
                    })
            base.with_name(base.stem + ".run-" + version + ".json").unlink()
            dependencies.invalidate_project_audio_status({line_id})
            try:
                path.unlink()
            except OSError as error:
                dependencies.logger.warning("Nie udało się usunąć osieroconego pliku %s: %s", path, error)
                return {"deleted": True, "cleanup_warning": "Nie udało się usunąć pliku audio z dysku."}
        return {"deleted": True}

    def _replacement_version(
        self, base: Path, line: dict[str, Any], engine: str, deleted_version: str,
    ) -> dict[str, Any] | None:
        dependencies = self.dependencies
        alternatives = []
        for entry in base.parent.glob(base.stem + ".run-*.json"):
            other_version = entry.stem.rsplit(".run-", 1)[-1]
            other, audio = dependencies.read_model_audio(line, engine, other_version)
            if other_version != deleted_version and audio:
                alternatives.append(other)
        return max(alternatives, key=lambda item: item.get("created_at") or 0) if alternatives else None

    def review_versioned_model_audio(
        self, line_id: str, engine: str, payload: dict[str, Any] = Body(...),
    ) -> dict[str, Any]:
        dependencies = self.dependencies
        line = dependencies.line_by_id().get(line_id)
        version = payload.get("version")
        approved = payload.get("approved")
        if not line or engine not in dependencies.engines() or not isinstance(version, str) or not re.fullmatch(r"[a-f0-9]{32}", version) or not isinstance(approved, bool):
            raise HTTPException(status_code=400, detail="Nieprawidłowa wersja nagrania lub zatwierdzenie.")
        with dependencies.job_lock():
            if dependencies.project_jobs_active():
                raise HTTPException(status_code=409, detail="Poczekaj na zakończenie bieżącej operacji.")
            record, path = dependencies.read_model_audio(line, engine, version)
            if not path:
                raise HTTPException(status_code=404, detail="Nie znaleziono wersji nagrania.")
            base = dependencies.model_audio_record_path(line, engine)
            updated = {**record, "approved": approved}
            dependencies.write_model_audio_record(base.with_name(base.stem + ".run-" + version + ".json"), updated)
            latest, _ = dependencies.read_model_audio(line, engine)
            if latest.get("version") == version:
                dependencies.write_model_audio_record(base, updated)
                if dependencies.state_snapshot().get("tts_engine") == engine:
                    dependencies.update_state(lambda current: {
                        **current,
                        "approved_ids": sorted(
                            (set(current["approved_ids"]) | {line_id}) if approved
                            else (set(current["approved_ids"]) - {line_id})
                        ),
                    })
            dependencies.invalidate_project_audio_status({line_id})
        return {"approved": approved, "version": version}

    def generated_audio(self, line_id: str, request: Request) -> StreamingResponse:
        dependencies = self.dependencies
        line = dependencies.line_by_id().get(line_id)
        if not line:
            raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
        path = dependencies.active_audio(line, dependencies.state_snapshot())
        if not path:
            raise HTTPException(status_code=404, detail="Polskie nagranie nie zostało jeszcze wygenerowane.")
        media_types = {".wav": "audio/wav", ".flac": "audio/flac", ".ogg": "audio/ogg"}
        return dependencies.audio_response(path, media_types.get(path.suffix.lower(), "application/octet-stream"), request)


def create_model_audio_router(
    dependencies: ModelAudioDependencies,
) -> tuple[APIRouter, ModelAudioRouteHandlers]:
    handlers = ModelAudioRouteHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/media/original/{line_id}", handlers.original_audio, methods=["GET"], name="original_audio")
    router.add_api_route("/api/audio/model-versions", handlers.get_model_versions, methods=["GET"], name="get_model_versions")
    router.add_api_route("/api/dialogues/{line_id}/model-audio", handlers.list_model_audio, methods=["GET"], name="list_model_audio")
    router.add_api_route("/api/dialogues/{line_id}/model-audio/{engine}", handlers.play_model_audio, methods=["GET"], name="play_model_audio")
    router.add_api_route("/api/dialogues/{line_id}/model-audio/{engine}/versions/{version}", handlers.delete_model_audio_version, methods=["DELETE"], name="delete_model_audio_version")
    router.add_api_route("/api/dialogues/{line_id}/model-audio/{engine}/review", handlers.review_versioned_model_audio, methods=["PUT"], name="review_versioned_model_audio")
    router.add_api_route("/api/media/generated/{line_id}", handlers.generated_audio, methods=["GET"], name="generated_audio")
    return router, handlers
