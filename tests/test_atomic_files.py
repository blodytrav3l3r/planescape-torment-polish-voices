import errno
import json
import os
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from app import atomic_files
from app import package_worker


def test_atomic_replace_retries_a_transient_windows_access_denied(monkeypatch, tmp_path):
    source = tmp_path / "job.tmp"
    destination = tmp_path / "job.json"
    source.write_text("new", encoding="utf-8")
    destination.write_text("old", encoding="utf-8")
    real_replace = os.replace
    attempts = 0

    def replace_with_transient_lock(source_path, destination_path):
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            error = PermissionError(errno.EACCES, "Access denied")
            error.winerror = 5
            raise error
        real_replace(source_path, destination_path)

    monkeypatch.setattr(atomic_files.os, "replace", replace_with_transient_lock)
    monkeypatch.setattr(atomic_files.time, "sleep", lambda _delay: None)

    atomic_files.replace_file_with_retry(source, destination)

    assert attempts == 3
    assert destination.read_text(encoding="utf-8") == "new"
    assert not source.exists()


def test_atomic_replace_keeps_previous_file_when_access_is_denied(monkeypatch, tmp_path):
    source = tmp_path / "job.tmp"
    destination = tmp_path / "job.json"
    source.write_text("new", encoding="utf-8")
    destination.write_text("old", encoding="utf-8")
    attempts = 0

    def deny_replace(_source_path, _destination_path):
        nonlocal attempts
        attempts += 1
        error = PermissionError(errno.EACCES, "Access denied")
        error.winerror = 5
        raise error

    monkeypatch.setattr(atomic_files.os, "replace", deny_replace)
    monkeypatch.setattr(atomic_files.time, "sleep", lambda _delay: None)

    with pytest.raises(PermissionError):
        atomic_files.replace_file_with_retry(source, destination)

    assert attempts == 6
    assert destination.read_text(encoding="utf-8") == "old"


def test_windows_interprocess_lock_retries_only_lock_contention(monkeypatch):
    contention = OSError(errno.EACCES, "Lock is held")
    permanent = OSError(errno.EACCES, "Access denied")
    permanent.winerror = 5

    assert atomic_files._is_windows_lock_contention(contention)
    assert not atomic_files._is_windows_lock_contention(permanent)


def test_package_worker_records_startup_phase_before_loading_server(monkeypatch, tmp_path):
    job_id = "a" * 32
    jobs_dir = tmp_path / ".jobs"
    jobs_dir.mkdir()
    job_path = jobs_dir / f"{job_id}.json"
    job_path.write_text(json.dumps({
        "id": job_id,
        "state": "queued",
        "stage": "queued",
        "event_count": 1,
        "events": [{"id": 1, "message": "Kolejka"}],
    }), encoding="utf-8")
    monkeypatch.setattr(package_worker.os, "getpid", lambda: 12345)

    assert package_worker.persist_worker_pid(job_id, jobs_dir)

    updated = json.loads(job_path.read_text(encoding="utf-8"))
    assert updated["state"] == "running"
    assert updated["stage"] == "starting"
    assert updated["worker_pid"] == 12345
    assert updated["events"][-1]["id"] == 2
    assert "wczytuję moduły" in updated["events"][-1]["message"].lower()


def test_package_worker_continues_after_persisting_starting_state(monkeypatch):
    job_id = "b" * 32
    job = {"id": job_id, "state": "running", "stage": "starting"}
    jobs = {}
    called = []

    def build_package_archive(build_id):
        called.append(build_id)
        jobs[build_id] = {"state": "completed"}

    fake_server = SimpleNamespace(
        read_package_job=lambda _job_id: job,
        JOB_LOCK=nullcontext(),
        PACKAGE_JOBS=jobs,
        persist_package_job=lambda _job: None,
        build_package_archive=build_package_archive,
    )
    monkeypatch.setattr(package_worker, "persist_worker_pid", lambda _job_id: True)
    monkeypatch.setattr(package_worker.sys, "argv", ["app.package_worker", job_id])
    monkeypatch.setitem(sys.modules, "app.server", fake_server)
    monkeypatch.setattr(sys.modules["app"], "server", fake_server, raising=False)

    assert package_worker.main() == 0
    assert called == [job_id]
