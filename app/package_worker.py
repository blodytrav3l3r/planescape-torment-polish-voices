"""Isolated process entry point for mod package builds."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from app.atomic_files import interprocess_file_lock, replace_file_with_retry

PACKAGE_WORKER_EVENT_LIMIT = 80


def persist_worker_pid(job_id: str, jobs_dir: Path | None = None) -> bool:
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        return False
    jobs_dir = jobs_dir or Path(__file__).resolve().parents[1] / "generated" / "packages" / ".jobs"
    job_path = jobs_dir / f"{job_id}.json"
    with interprocess_file_lock(job_path.with_suffix(".lock")):
        try:
            job = json.loads(job_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return False
        if not isinstance(job, dict) or job.get("state") not in {"queued", "cancelling"}:
            return False

        events = list(job.get("events", []))
        event_count = int(job.get("event_count", 0)) + 1
        events.append({
            "id": event_count,
            "time": datetime.now().astimezone().strftime("%H:%M:%S"),
            "level": "info",
            "message": "Proces kompilacji uruchomiony; wczytuję moduły i dane projektu.",
        })
        updated_job = {
            **job,
            "state": "cancelling" if job.get("state") == "cancelling" else "running",
            "stage": "starting",
            "worker_pid": os.getpid(),
            "event_count": event_count,
            "events": events[-PACKAGE_WORKER_EVENT_LIMIT:],
        }
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", newline="\n", dir=jobs_dir,
                prefix=f".{job_id}.", suffix=".tmp", delete=False,
            ) as handle:
                temporary_path = Path(handle.name)
                json.dump(updated_job, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            replace_file_with_retry(temporary_path, job_path)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()
    return True


def main() -> int:
    if len(sys.argv) != 2:
        return 2
    job_id = sys.argv[1]
    # Record the process before importing server modules, which may take a while
    # when the local manifest and project data are large.
    if not persist_worker_pid(job_id):
        return 2

    from app import server

    job = server.read_package_job(job_id)
    is_starting = job and job.get("state") == "running" and job.get("stage") == "starting"
    if not job or (job.get("state") not in {"queued", "cancelling"} and not is_starting):
        return 2
    with server.JOB_LOCK:
        worker_job = {**job, "worker_pid": os.getpid()}
        server.PACKAGE_JOBS[job_id] = worker_job
        server.persist_package_job(worker_job)
    server.build_package_archive(job_id)
    return 0 if server.PACKAGE_JOBS[job_id].get("state") == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
