"""Local voice-file library routes and file identity rules."""

from __future__ import annotations

import copy
import re
import uuid
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import soundfile as sf
from fastapi import APIRouter, Body, HTTPException, Request
from starlette.responses import StreamingResponse


@dataclass(frozen=True)
class LocalVoiceFileDependencies:
    voice_directory: Callable[[], Path]
    sample_directory: Callable[[], Path]
    voice_samples_lock: Callable[[], AbstractContextManager[None]]
    state_lock: Callable[[], AbstractContextManager[None]]
    state_snapshot: Callable[[], dict[str, Any]]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    save_state: Callable[[dict[str, Any]], None]
    valid_profile_id: Callable[[str], bool]
    character_by_id: Callable[[], dict[str, dict[str, Any]]]
    narrator_profile_id: Callable[[], str]
    project_default_voice_controls: Callable[..., dict[str, Any]]
    voice_controls_for_speaker: Callable[[str, dict[str, Any] | None], dict[str, Any]]
    audio_response: Callable[[Path, str, Request], StreamingResponse]
    max_upload_bytes: int
    max_import_bytes: int
    logger: Any


@dataclass(frozen=True)
class LocalVoiceFileRouteHandlers:
    dependencies: LocalVoiceFileDependencies

    def owner(self, filename: str) -> tuple[str | None, str | None]:
        dependencies = self.dependencies
        characters = dependencies.character_by_id()
        narrator_id = dependencies.narrator_profile_id()
        speaker_ids = sorted([narrator_id, *characters], key=len, reverse=True)
        speaker_id = next((candidate for candidate in speaker_ids if filename.startswith(candidate + "-")), None)
        if not speaker_id:
            return None, None
        name = "Narrator" if speaker_id == narrator_id else characters[speaker_id]["speaker_name"]
        return speaker_id, name

    def path(self, filename: str) -> Path:
        if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,180}\.wav", filename, re.IGNORECASE):
            raise HTTPException(status_code=404, detail="Nie znaleziono lokalnego pliku głosu.")
        voice_directory = self.dependencies.voice_directory()
        resolved_directory = voice_directory.resolve()
        candidate = voice_directory / filename
        if candidate.is_symlink():
            raise HTTPException(status_code=404, detail="Nie znaleziono lokalnego pliku głosu.")
        resolved = candidate.resolve()
        if resolved.parent != resolved_directory or not resolved.is_file():
            raise HTTPException(status_code=404, detail="Nie znaleziono lokalnego pliku głosu.")
        return resolved

    @staticmethod
    def filename_key(filename: Any) -> str:
        return Path(filename).name.casefold() if isinstance(filename, str) and filename else ""

    def active_files(self, state: dict[str, Any]) -> dict[str, list[str]]:
        dependencies = self.dependencies
        narrator_id = dependencies.narrator_profile_id()
        characters = dependencies.character_by_id()
        sample_source_files = {
            (speaker_id, sample.get("id")): self.filename_key(sample["source_filename"])
            for speaker_id, samples in state.get("voice_samples", {}).items()
            for sample in samples
            if sample.get("source_kind") == "models/voices" and isinstance(sample.get("source_filename"), str) and sample.get("source_filename")
        }
        active_by_filename: dict[str, set[str]] = {}
        for speaker_id, profile in state.get("voice_profiles", {}).items():
            filename = self.filename_key(profile.get("filename")) if profile.get("kind") == "upload" else None
            if filename:
                active_by_filename.setdefault(filename, set()).add(speaker_id)
            sample_id = profile.get("source_sample_id")
            source_speaker_id = profile.get("source_sample_speaker_id") or speaker_id
            source_filename = sample_source_files.get((source_speaker_id, sample_id)) if sample_id else None
            if source_filename:
                active_by_filename.setdefault(source_filename, set()).add(speaker_id)
        return {
            filename: sorted(
                "Narrator" if speaker_id == narrator_id else characters.get(speaker_id, {}).get("speaker_name", speaker_id)
                for speaker_id in speaker_ids
            )
            for filename, speaker_ids in active_by_filename.items()
        }

    def files(self, state: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        dependencies = self.dependencies
        voice_directory = dependencies.voice_directory()
        if not voice_directory.is_dir():
            return []
        current_state = state if state is not None else dependencies.state_snapshot()
        local_names = current_state.get("local_voice_names", {})
        active_files = self.active_files(current_state)
        imported_names = {
            self.filename_key(sample.get("source_filename"))
            for samples in current_state.get("voice_samples", {}).values()
            for sample in samples
            if sample.get("source_kind") == "models/voices"
        }
        files = []
        for path in voice_directory.iterdir():
            if path.suffix.lower() != ".wav" or path.is_symlink() or not path.is_file() or not re.fullmatch(r"[A-Za-z0-9._-]{1,180}\.wav", path.name, re.IGNORECASE):
                continue
            filename = path.name
            speaker_id, speaker_name = self.owner(filename)
            try:
                resolved = self.path(filename)
                size_bytes = resolved.stat().st_size
                with sf.SoundFile(resolved) as audio:
                    duration = audio.frames / audio.samplerate if audio.samplerate else None
            except (OSError, RuntimeError, ValueError, HTTPException):
                size_bytes = path.stat().st_size
                duration = None
            files.append({
                "filename": filename,
                "display_name": local_names.get(filename, ""),
                "speaker_id": speaker_id,
                "speaker_name": speaker_name,
                "active_for": active_files.get(filename.casefold(), []),
                "size_bytes": size_bytes,
                "duration_seconds": duration,
                "imported": filename.casefold() in imported_names,
                "audio_url": f"/api/voice-library/local-files/{filename}/audio",
            })
        return sorted(files, key=lambda item: (item["speaker_name"] or "", item["filename"].casefold()))

    def normalize_wav(self, source_path: Path, temporary_path: Path) -> None:
        if source_path.stat().st_size > self.dependencies.max_upload_bytes:
            raise ValueError("Próbka głosu przekracza limit 50 MB.")
        with sf.SoundFile(source_path) as source:
            if source.frames <= 0 or not 8000 <= source.samplerate <= 96000 or not 1 <= source.channels <= 2 or source.frames / source.samplerate > 600:
                raise ValueError("Nieprawidłowa długość albo częstotliwość próbki.")
            expected_frames = source.frames
            sample_rate = source.samplerate
            channel_count = source.channels
        frames_written = 0
        with sf.SoundFile(source_path) as source, sf.SoundFile(temporary_path, mode="w", samplerate=sample_rate, channels=channel_count, format="WAV", subtype="PCM_16") as normalized:
            while True:
                chunk = source.read(65536, dtype="float32", always_2d=True)
                if not len(chunk):
                    break
                normalized.write(chunk)
                frames_written += len(chunk)
        if frames_written != expected_frames:
            raise ValueError("Nie udało się odczytać całego audio.")

    def store_sample(self, filename: str, speaker_id: str, state: dict[str, Any]) -> dict[str, Any]:
        dependencies = self.dependencies
        sample_id = uuid.uuid4().hex
        sample_directory = dependencies.sample_directory() / speaker_id
        sample_directory.mkdir(parents=True, exist_ok=True)
        destination = sample_directory / f"{sample_id}.wav"
        temporary = sample_directory / f".{sample_id}.tmp.wav"
        try:
            self.normalize_wav(self.path(filename), temporary)
            temporary.replace(destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        profile = state.get("voice_profiles", {}).get(speaker_id) or {
            "controls": dependencies.project_default_voice_controls(speaker_id)
        }
        sample = {
            "id": sample_id,
            "name": state.get("local_voice_names", {}).get(filename) or Path(filename).stem[:120],
            "text": "",
            "language": "en",
            "origin": "external",
            "filename": filename,
            "source_filename": filename,
            "source_kind": "models/voices",
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "controls": dependencies.voice_controls_for_speaker(
                speaker_id,
                profile.get("controls", dependencies.project_default_voice_controls(speaker_id)),
            ),
        }
        try:
            def append_local_sample(current: dict[str, Any]) -> dict[str, Any]:
                owner_samples = current.get("voice_samples", {}).get(speaker_id, [])
                if any(item.get("source_kind") == "models/voices" and self.filename_key(item.get("source_filename")) == filename.casefold() for item in owner_samples):
                    return current
                return {**current, "voice_samples": {**current.get("voice_samples", {}), speaker_id: [*owner_samples, sample]}}

            dependencies.update_state(append_local_sample)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return sample

    def list_local_voice_files(self) -> dict[str, Any]:
        files = self.files()
        return {"files": files, "total": len(files)}

    def rename_local_voice_file(self, filename: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120 or any(ord(char) < 32 for char in name):
            raise HTTPException(status_code=400, detail="Nazwa głosu musi mieć od 1 do 120 znaków.")
        display_name = name.strip()
        with self.dependencies.voice_samples_lock():
            self.path(filename)

            def update_name(current: dict[str, Any]) -> dict[str, Any]:
                samples = {
                    speaker_id: [
                        {**sample, "name": display_name}
                        if sample.get("source_kind") == "models/voices" and self.filename_key(sample.get("source_filename")) == filename.casefold()
                        else sample
                        for sample in items
                    ]
                    for speaker_id, items in current.get("voice_samples", {}).items()
                }
                return {
                    **current,
                    "local_voice_names": {**current.get("local_voice_names", {}), filename: display_name},
                    "voice_samples": samples,
                }

            self.dependencies.update_state(update_name)
        return {"filename": filename, "display_name": display_name}

    def delete_local_voice_file(self, filename: str) -> dict[str, Any]:
        dependencies = self.dependencies
        with dependencies.voice_samples_lock(), dependencies.state_lock():
            path = self.path(filename)
            current = copy.deepcopy(dependencies.state_snapshot())
            active_owners = self.active_files(current).get(filename.casefold(), [])
            if active_owners:
                raise HTTPException(status_code=409, detail="Głos jest aktywny dla: " + ", ".join(active_owners) + ". Najpierw zmień aktywny głos.")
            imported_copy = any(
                sample.get("source_kind") == "models/voices" and self.filename_key(sample.get("source_filename")) == filename.casefold()
                for samples in current.get("voice_samples", {}).values()
                for sample in samples
            )
            tombstone = path.with_name(f".{filename}.{uuid.uuid4().hex}.deleting")
            try:
                path.rename(tombstone)
            except OSError as error:
                raise HTTPException(status_code=409, detail="Nie można teraz usunąć pliku. Zamknij odtwarzanie i ponów próbę.") from error
            local_names = {key: value for key, value in current.get("local_voice_names", {}).items() if key != filename}
            voice_samples = {
                speaker_id: [
                    {**sample, "source_filename": ""}
                    if sample.get("source_kind") == "models/voices" and self.filename_key(sample.get("source_filename")) == filename.casefold()
                    else sample
                    for sample in samples
                ]
                for speaker_id, samples in current.get("voice_samples", {}).items()
            }
            try:
                dependencies.save_state({**current, "local_voice_names": local_names, "voice_samples": voice_samples})
            except Exception:
                tombstone.rename(path)
                raise
            try:
                tombstone.unlink()
            except OSError as error:
                dependencies.logger.error("Nie udało się trwale usunąć lokalnego głosu %s: %s", filename, error)
                try:
                    tombstone.rename(path)
                    dependencies.save_state(current)
                except OSError as rollback_error:
                    dependencies.logger.error("Nie udało się przywrócić lokalnego głosu %s: %s", filename, rollback_error)
                raise HTTPException(status_code=500, detail="Nie udało się trwale usunąć pliku głosu.") from error
        return {"deleted": True, "imported_copy_preserved": imported_copy}

    def local_voice_file_audio(self, filename: str, request: Request) -> StreamingResponse:
        path = self.path(filename)
        if path.suffix.lower() != ".wav":
            raise HTTPException(status_code=404, detail="Nie znaleziono lokalnego pliku głosu.")
        return self.dependencies.audio_response(path, "audio/wav", request)

    def import_local_voice_files(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        with self.dependencies.voice_samples_lock():
            return self._import_local_voice_files(payload)

    def _import_local_voice_files(self, payload: dict[str, Any]) -> dict[str, Any]:
        dependencies = self.dependencies
        filenames = payload.get("filenames")
        if not isinstance(filenames, list) or not filenames or len(filenames) > 100 or any(not isinstance(item, str) for item in filenames):
            raise HTTPException(status_code=400, detail="Wybierz od 1 do 100 lokalnych plików WAV.")
        unique_names = list(dict.fromkeys(filenames))
        catalog_items = []
        estimated_output_bytes = 0
        for filename in unique_names:
            path = self.path(filename)
            speaker_id, speaker_name = self.owner(filename)
            if not speaker_id or not dependencies.valid_profile_id(speaker_id):
                raise HTTPException(status_code=409, detail=f"Nie można ustalić postaci dla pliku {filename}.")
            item_error = ""
            estimated_bytes = 0
            try:
                if path.stat().st_size > dependencies.max_upload_bytes:
                    raise ValueError("Próbka głosu przekracza limit 50 MB.")
                metadata = sf.info(path)
                if metadata.frames <= 0 or not 8000 <= metadata.samplerate <= 96000 or not 1 <= metadata.channels <= 2 or metadata.frames / metadata.samplerate > 600:
                    raise ValueError("Nieprawidłowa długość albo częstotliwość próbki.")
                estimated_bytes = metadata.frames * metadata.channels * 2 + 4096
            except (OSError, RuntimeError, ValueError) as error:
                item_error = str(error) or "Plik nie jest poprawnym audio WAV."
            estimated_output_bytes += estimated_bytes
            catalog_items.append((filename, speaker_id, speaker_name, item_error))
        if estimated_output_bytes > dependencies.max_import_bytes:
            raise HTTPException(status_code=413, detail="Przewidywany łączny rozmiar kopii WAV przekracza limit importu 500 MB.")
        state = dependencies.state_snapshot()
        existing = {
            self.filename_key(sample.get("source_filename"))
            for samples in state.get("voice_samples", {}).values()
            for sample in samples
            if sample.get("source_kind") == "models/voices"
        }
        results: list[dict[str, Any]] = []
        for filename, speaker_id, speaker_name, item_error in catalog_items:
            filename_key = filename.casefold()
            if filename_key in existing:
                results.append({"filename": filename, "speaker_id": speaker_id, "already_imported": True})
                continue
            if item_error:
                results.append({"filename": filename, "speaker_id": speaker_id, "error": item_error})
                continue
            try:
                sample = self.store_sample(filename, speaker_id, state)
                existing.add(filename_key)
                results.append({
                    "filename": filename,
                    "speaker_id": speaker_id,
                    "speaker_name": speaker_name,
                    "sample": {**sample, "audio_url": f"/api/voices/{speaker_id}/samples/{sample['id']}/audio"},
                })
            except (OSError, RuntimeError, ValueError) as error:
                results.append({"filename": filename, "speaker_id": speaker_id, "error": str(error) or "Nie udało się dodać próbki."})
        return {
            "items": results,
            "added": sum("sample" in item for item in results),
            "already_imported": sum(item.get("already_imported", False) for item in results),
            "failed": sum("error" in item for item in results),
        }


def create_local_voice_file_router(
    dependencies: LocalVoiceFileDependencies,
) -> tuple[APIRouter, LocalVoiceFileRouteHandlers]:
    handlers = LocalVoiceFileRouteHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/voice-library/local-files", handlers.list_local_voice_files, methods=["GET"], name="list_local_voice_files")
    router.add_api_route("/api/voice-library/local-files/{filename}/name", handlers.rename_local_voice_file, methods=["PUT"], name="rename_local_voice_file")
    router.add_api_route("/api/voice-library/local-files/{filename}", handlers.delete_local_voice_file, methods=["DELETE"], name="delete_local_voice_file")
    router.add_api_route("/api/voice-library/local-files/{filename}/audio", handlers.local_voice_file_audio, methods=["GET"], name="local_voice_file_audio")
    router.add_api_route("/api/voice-library/local-files/import", handlers.import_local_voice_files, methods=["POST"], name="import_local_voice_files")
    return router, handlers
