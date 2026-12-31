"""Review endpoints for generated dialogue audio."""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import JSONResponse


@dataclass(frozen=True)
class ReviewDependencies:
    line_by_id: Callable[[], dict[str, dict[str, Any]]]
    lines_by_character: Callable[[], dict[str, list[dict[str, Any]]]]
    job_status: Callable[[], dict[str, str]]
    job_lock: Callable[[], AbstractContextManager[None]]
    state_snapshot: Callable[[], dict[str, Any]]
    has_saved_audio: Callable[[dict[str, Any], dict[str, Any]], bool]
    legacy_model_audio: Callable[[dict[str, Any], str, dict[str, Any]], Any]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    review_model_audio: Callable[[dict[str, Any], bool, dict[str, Any]], None]
    current_audio: Callable[[dict[str, Any], dict[str, Any]], Any]
    counts_for_lines: Callable[[list[dict[str, Any]], dict[str, Any]], dict[str, Any]]
    line_status: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]
    review_candidates: Callable[[dict[str, Any], dict[str, Any]], list[dict[str, Any]]]
    start_bulk_job: Callable[[list[dict[str, Any]], dict[str, Any]], dict[str, Any]]
    perform_bulk_review: Callable[..., dict[str, int]]
    bulk_job: Callable[[str], dict[str, Any] | None]


@dataclass(frozen=True)
class ReviewHandlers:
    dependencies: ReviewDependencies

    def review_line(self, line_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        d = self.dependencies
        line_by_id = d.line_by_id()
        if line_id not in line_by_id or not isinstance(payload.get("approved"), bool):
            raise HTTPException(status_code=400, detail="Nieprawidłowa kwestia albo brak pola approved.")
        line, approved = line_by_id[line_id], payload["approved"]
        with d.job_lock():
            state = d.state_snapshot()
            if approved and d.job_status().get(line_id) in {"queued", "generating"}:
                raise HTTPException(status_code=409, detail="Kwestia jest właśnie generowana. Zatwierdź ją po zakończeniu i odsłuchu.")
            if approved and not d.has_saved_audio(line, state):
                raise HTTPException(status_code=409, detail="Nie ma zapisanego pliku WAV do zatwierdzenia.")

            def transform(current: dict[str, Any]) -> dict[str, Any]:
                approved_ids = set(current["approved_ids"])
                approved_ids.add(line_id) if approved else approved_ids.discard(line_id)
                legacy_ids = set(current.get("legacy_approved_ids", []))
                if d.legacy_model_audio(line, current.get("tts_engine", "voxcpm2"), current):
                    legacy_ids.add(line_id) if approved else legacy_ids.discard(line_id)
                return {**current, "approved_ids": sorted(approved_ids), "legacy_approved_ids": sorted(legacy_ids)}

            updated = d.update_state(transform)
            approved_now = line_id in updated["approved_ids"]
            d.review_model_audio(line, approved_now, updated)
        saved = d.has_saved_audio(line, updated)
        current_audio = d.current_audio(line, updated)
        before_approved, after_approved = saved and line_id in state["approved_ids"], saved and approved_now
        ready_before, ready_after = current_audio or before_approved, current_audio or after_approved
        return {
            "approved": approved_now,
            "speaker_id": line["speaker_id"],
            "status": d.line_status(line, updated),
            "audio_counts": d.counts_for_lines(d.lines_by_character()[line["speaker_id"]], updated),
            "summary_delta": {
                "approved": int(after_approved) - int(before_approved),
                "generated": int(ready_after) - int(ready_before),
                "completed": int(ready_after) - int(ready_before),
                "to_review": int(saved and not after_approved) - int(saved and not before_approved),
                "group_id": line["group_id"],
            },
        }

    def review_lines_bulk(self, payload: dict[str, Any] = Body(...)) -> Any:
        if not isinstance(payload.get("track_progress", False), bool):
            raise HTTPException(status_code=400, detail="Nieprawidłowy tryb raportowania postępu.")
        state = self.dependencies.state_snapshot()
        lines = self.dependencies.review_candidates(payload, state)
        if payload.get("track_progress", False):
            return JSONResponse(self.dependencies.start_bulk_job(lines, state), status_code=202)
        return self.dependencies.perform_bulk_review(lines, state=state)

    def get_bulk_job(self, operation_id: str) -> dict[str, Any]:
        job = self.dependencies.bulk_job(operation_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania zatwierdzania nagrań.")
        return dict(job)


def create_review_router(dependencies: ReviewDependencies) -> tuple[APIRouter, ReviewHandlers]:
    handlers = ReviewHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/review/{line_id}", handlers.review_line, methods=["PUT"], name="review_line")
    router.add_api_route("/api/review/bulk", handlers.review_lines_bulk, methods=["POST"], name="review_lines_bulk")
    router.add_api_route("/api/review/bulk/{operation_id}", handlers.get_bulk_job, methods=["GET"], name="get_review_bulk_job")
    return router, handlers
