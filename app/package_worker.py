"""Isolated process entry point for mod package builds."""

from __future__ import annotations

import os
import json
import re
import sys
import tempfile
from pathlib import Path


def persist_worker_pid(job_id: str) -> bool:
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        return False
    jobs_dir = Path(__file__).resolve().parents[1] / "generated" / "packages" / ".jobs"
    job_path = jobs_dir / f"{job_id}.json"
    try:
        job = json.loads(job_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    if not isinstance(job, dict) or job.get("state") not in {"queued", "cancelling"}:
        return False

    updated_job = {**job, "worker_pid": os.getpid()}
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
        os.replace(temporary_path, job_path)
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
    if not job or job.get("state") not in {"queued", "cancelling"}:
        return 2
    with server.JOB_LOCK:
        worker_job = {**job, "worker_pid": os.getpid()}
        server.PACKAGE_JOBS[job_id] = worker_job
        server.persist_package_job(worker_job)
    server.build_package_archive(job_id)
    return 0 if server.PACKAGE_JOBS[job_id].get("state") == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
