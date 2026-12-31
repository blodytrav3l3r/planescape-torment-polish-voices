"""Bulk review domain operations and their bounded in-memory job queue."""

from __future__ import annotations

from concurrent.futures import Executor
from contextlib import AbstractContextManager
from dataclasses import dataclass
import logging
from threading import RLock
from typing import Any, Callable
import uuid

from fastapi import HTTPException


@dataclass(frozen=True)
class AudioReviewDependencies:
    line_by_id: Callable[[], dict[str, dict[str, Any]]]
    lines: Callable[[], list[dict[str, Any]]]
    lines_by_character: Callable[[], dict[str, list[dict[str, Any]]]]
    state_snapshot: Callable[[], dict[str, Any]]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    job_lock: Callable[[], AbstractContextManager[None]]
    line_job_status: Callable[[], dict[str, str]]
    has_saved_audio: Callable[[dict[str, Any], dict[str, Any]], bool]
    legacy_model_audio: Callable[[dict[str, Any], str, dict[str, Any]], Any]
    review_model_audio: Callable[[dict[str, Any], bool, dict[str, Any]], None]
    jobs_lock: Callable[[], RLock]
    jobs: Callable[[], dict[str, dict[str, Any]]]
    executor: Callable[[], Executor]
    history_limit: int
    logger: logging.Logger


class AudioReviewService:
    def __init__(self, dependencies: AudioReviewDependencies):
        self.dependencies = dependencies

    def candidate_lines(self, payload: dict[str, Any], state: dict[str, Any]) -> list[dict[str, Any]]:
        d = self.dependencies
        line_by_id, lines, by_character = d.line_by_id(), d.lines(), d.lines_by_character()
        scope = payload.get("scope")
        if scope == "selected":
            candidate_ids = set(state["selected_ids"])
        elif scope == "ids":
            raw_ids = payload.get("line_ids")
            if not isinstance(raw_ids, list) or not raw_ids or len(raw_ids) > 20000 or any(not isinstance(value, str) or value not in line_by_id for value in raw_ids):
                raise HTTPException(status_code=400, detail="Lista kwestii do zatwierdzenia jest nieprawidłowa.")
            candidate_ids = set(raw_ids)
        elif scope == "all":
            candidate_ids = {line["id"] for line in lines}
        elif scope == "speaker":
            speaker_id = payload.get("speaker_id")
            if not isinstance(speaker_id, str) or speaker_id not in by_character:
                raise HTTPException(status_code=400, detail="Nieprawidłowa postać do zatwierdzenia.")
            candidate_ids = {line["id"] for line in by_character[speaker_id]}
        elif scope == "group":
            group_id = payload.get("group_id")
            if not isinstance(group_id, str) or group_id not in {"companions", "key_npcs", "side_npcs", "minor_npcs"}:
                raise HTTPException(status_code=400, detail="Nieprawidłowa grupa do zatwierdzenia.")
            candidate_ids = {line["id"] for line in lines if line["group_id"] == group_id}
        else:
            raise HTTPException(status_code=400, detail="Wybierz zaznaczone kwestie, postać albo grupę.")
        if not candidate_ids:
            raise HTTPException(status_code=400, detail="Nie ma zaznaczonych kwestii do sprawdzenia.")
        return [line_by_id[line_id] for line_id in candidate_ids if line_id in line_by_id]

    def perform_bulk_review(
        self,
        candidate_lines: list[dict[str, Any]],
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
        state: dict[str, Any] | None = None,
    ) -> dict[str, int]:
        d = self.dependencies
        line_by_id = d.line_by_id()
        candidate_count = len(candidate_lines)
        candidate_ids = {line["id"] for line in candidate_lines}
        with d.job_lock():
            current = d.state_snapshot()
            if state is not None and current.get("tts_engine", "voxcpm2") != state.get("tts_engine", "voxcpm2"):
                raise HTTPException(status_code=409, detail="Silnik TTS zmienił się przed rozpoczęciem akceptacji. Odśwież listę i ponów próbę.")
            before = set(current["approved_ids"])
            eligible_ids: set[str] = set()
            check_interval = max(1, candidate_count // 100)
            for index, line in enumerate(candidate_lines, start=1):
                if (line["id"] not in current["approved_ids"]
                    and d.line_job_status().get(line["id"]) not in {"queued", "generating"}
                    and d.has_saved_audio(line, current)):
                    eligible_ids.add(line["id"])
                if progress_callback and (index % check_interval == 0 or index == candidate_count):
                    progress_callback({"phase": "checking", "processed": index, "total": candidate_count,
                        "eligible_total": len(eligible_ids), "approved": 0, "failed": 0,
                        "progress": min(30, round(index * 30 / max(1, candidate_count)))})
            eligible_lines = [line for line in candidate_lines if line["id"] in eligible_ids]
            approve_interval = max(1, len(eligible_lines) // 100)
            reviewed_ids: set[str] = set()
            failed_count = 0
            for index, line in enumerate(eligible_lines, start=1):
                try:
                    d.review_model_audio(line, True, current)
                    reviewed_ids.add(line["id"])
                except Exception:
                    failed_count += 1
                    d.logger.exception("Nie udało się zapisać zatwierdzenia audio dla StrRef %s.", line["strref"])
                if progress_callback and (index % approve_interval == 0 or index == len(eligible_lines)):
                    progress_callback({"phase": "approving", "processed": index, "total": candidate_count,
                        "eligible_total": len(eligible_lines), "approved": len(reviewed_ids), "failed": failed_count,
                        "progress": min(99, 30 + round(index * 69 / max(1, len(eligible_lines))))})

            def approve_scope(current_state: dict[str, Any]) -> dict[str, Any]:
                valid_ids = {line_id for line_id in reviewed_ids
                    if line_id in line_by_id and d.has_saved_audio(line_by_id[line_id], current_state)}
                legacy = {line_id for line_id in valid_ids
                    if d.legacy_model_audio(line_by_id[line_id], current_state.get("tts_engine", "voxcpm2"), current_state)}
                return {**current_state,
                    "approved_ids": sorted(set(current_state["approved_ids"]) | valid_ids),
                    "legacy_approved_ids": sorted(set(current_state.get("legacy_approved_ids", [])) | legacy)}

            updated = d.update_state(approve_scope)
        after = set(updated["approved_ids"])
        approved_count = len((after - before) & candidate_ids)
        result = {"approved": approved_count, "skipped": max(0, candidate_count - approved_count - failed_count), "requested": candidate_count}
        if failed_count:
            result["failed"] = failed_count
        return result

    def start_bulk_job(self, candidate_lines: list[dict[str, Any]], state: dict[str, Any] | None = None) -> dict[str, str]:
        d = self.dependencies
        operation_id = uuid.uuid4().hex
        job = {"operation_id": operation_id, "status": "queued", "phase": "checking",
            "processed": 0, "total": len(candidate_lines), "eligible_total": 0,
            "approved": 0, "failed": 0, "progress": 0}
        with d.job_lock():
            current = d.state_snapshot()
            if state is not None and current.get("tts_engine", "voxcpm2") != state.get("tts_engine", "voxcpm2"):
                raise HTTPException(status_code=409, detail="Silnik TTS zmienił się przed dodaniem akceptacji do kolejki. Odśwież listę i ponów próbę.")
            generation_state = state or current
            jobs = d.jobs()
            with d.jobs_lock():
                if any(item["status"] in {"queued", "running"} for item in jobs.values()):
                    raise HTTPException(status_code=409, detail="Trwa już zbiorcze zatwierdzanie nagrań.")
                jobs[operation_id] = job
                terminal = [key for key, item in jobs.items() if item["status"] in {"completed", "failed"}]
                for old_id in terminal[:-d.history_limit]:
                    jobs.pop(old_id, None)
        d.executor().submit(self.run_bulk_job, operation_id, candidate_lines, generation_state)
        return {"operation_id": operation_id, "status": "queued"}

    def run_bulk_job(self, operation_id: str, candidate_lines: list[dict[str, Any]], state: dict[str, Any]) -> None:
        self.update_job(operation_id, status="running")
        try:
            result = self.perform_bulk_review(candidate_lines,
                progress_callback=lambda progress: self.update_job(operation_id, **progress), state=state)
        except Exception as error:
            self.dependencies.logger.exception("Zbiorowe zatwierdzanie nagrań nie powiodło się (%s).", operation_id)
            self.update_job(operation_id, status="failed", error=str(error))
            return
        self.update_job(operation_id, status="completed", phase="completed", processed=result["requested"],
            eligible_total=result["approved"] + result.get("failed", 0), approved=result["approved"],
            failed=result.get("failed", 0), progress=100, result=result)

    def update_job(self, operation_id: str, **changes: Any) -> None:
        d = self.dependencies
        jobs = d.jobs()
        with d.jobs_lock():
            current = jobs.get(operation_id)
            if current is not None:
                jobs[operation_id] = {**current, **changes}

    def job_snapshot(self, operation_id: str) -> dict[str, Any] | None:
        d = self.dependencies
        jobs = d.jobs()
        with d.jobs_lock():
            job = jobs.get(operation_id)
            return dict(job) if job is not None else None
