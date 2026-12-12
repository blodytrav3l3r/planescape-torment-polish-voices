"""Atomic filesystem helpers shared by the API and worker processes."""

from __future__ import annotations

import errno
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

_REPLACE_RETRY_DELAYS = (0.05, 0.1, 0.2, 0.4, 0.8)


def _is_windows_lock_contention(error: OSError) -> bool:
    winerror = getattr(error, "winerror", None)
    return winerror == 33 or (winerror is None and error.errno == errno.EACCES)


@contextmanager
def interprocess_file_lock(lock_path: Path) -> Iterator[None]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as handle:
        acquired = False
        try:
            if os.name == "nt":
                import msvcrt

                if os.fstat(handle.fileno()).st_size == 0:
                    handle.write(b"\0")
                    handle.flush()
                while not acquired:
                    try:
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        acquired = True
                    except OSError as error:
                        if not _is_windows_lock_contention(error):
                            raise
                        time.sleep(0.05)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                acquired = True
            yield
        finally:
            if acquired:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def replace_file_with_retry(source: Path, destination: Path) -> None:
    """Retry brief Windows file locks without removing the previous file."""
    for attempt, delay in enumerate((*_REPLACE_RETRY_DELAYS, None)):
        try:
            os.replace(source, destination)
            return
        except PermissionError as error:
            is_transient = error.errno in {errno.EACCES, errno.EBUSY, errno.EPERM} or getattr(error, "winerror", None) in {5, 32, 33}
            if not is_transient or delay is None:
                raise
            time.sleep(delay)
