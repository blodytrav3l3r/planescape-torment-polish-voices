"""One observable, cancellable installation job for managed local models."""

from __future__ import annotations

import copy
import threading
import uuid
from collections.abc import Callable
from typing import Any


InstallProgress = dict[str, Any]
ModelInstaller = Callable[[str, Callable[[InstallProgress], None], threading.Event], None]
ACTIVE_INSTALL_STATES = frozenset({"preparing", "installing_runtime", "metadata", "downloading", "verifying", "cancelling"})
SUPPORTED_MODELS = frozenset({"voxcpm2", "reverb", "omnivoice", "whisper", "drama3-q3", "drama3-q4"})


class LocalModelInstallManager:
    """Serializes model installs and exposes immutable progress snapshots."""

    def __init__(self, installer: ModelInstaller):
        self._installer = installer
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._job: dict[str, Any] = self._empty_job()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._job)

    def start(self, model_id: str) -> dict[str, Any]:
        if model_id not in SUPPORTED_MODELS:
            raise ValueError("Nieznany model lokalny.")
        with self._lock:
            if self._job["status"] in ACTIVE_INSTALL_STATES:
                return {"accepted": False, "job": copy.deepcopy(self._job)}
            self._cancel = threading.Event()
            self._job = {
                **self._empty_job(),
                "id": uuid.uuid4().hex,
                "model_id": model_id,
                "status": "preparing",
                "stage": "preparing",
                "message": "Przygotowuję instalację…",
            }
            self._thread = threading.Thread(target=self._run, args=(model_id, self._cancel), daemon=True, name=f"install-{model_id}")
            self._thread.start()
            return {"accepted": True, "job": copy.deepcopy(self._job)}

    def cancel(self, model_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            if self._job["status"] not in ACTIVE_INSTALL_STATES or (model_id and self._job["model_id"] != model_id):
                return {"accepted": False, "job": copy.deepcopy(self._job)}
            if self._job["status"] != "cancelling":
                self._job = {**self._job, "status": "cancelling", "stage": "cancelling", "message": "Anuluję instalację…"}
                self._cancel.set()
            return {"accepted": True, "job": copy.deepcopy(self._job)}

    def _run(self, model_id: str, cancelled: threading.Event) -> None:
        try:
            self._installer(model_id, lambda progress: self._update(model_id, progress), cancelled)
            if cancelled.is_set():
                raise RuntimeError("Instalację anulowano.")
            with self._lock:
                self._job = {**self._job, "status": "complete", "stage": "complete", "progress": 100, "message": "Model jest zainstalowany i gotowy do sprawdzenia."}
        except Exception as error:
            with self._lock:
                was_cancelled = cancelled.is_set()
                self._job = {
                    **self._job,
                    "status": "cancelled" if was_cancelled else "error",
                    "stage": "cancelled" if was_cancelled else "error",
                    "message": "Instalację anulowano; pobrane fragmenty można wznowić." if was_cancelled else "Instalacja modelu nie powiodła się.",
                    "error": None if was_cancelled else str(error)[:800],
                }

    def _update(self, model_id: str, progress: InstallProgress) -> None:
        with self._lock:
            if self._job["model_id"] != model_id:
                return
            total = progress.get("total_bytes")
            downloaded = max(0, int(progress.get("downloaded_bytes") or 0))
            percent = progress.get("percent")
            if percent is None and total:
                percent = round(downloaded / total * 100)
            if percent is not None:
                percent = max(0, min(99, int(percent)))
            self._job = {
                **self._job,
                **progress,
                "status": progress.get("status") or progress.get("stage") or "downloading",
                "stage": progress.get("stage") or self._job["stage"],
                "downloaded_bytes": downloaded,
                "total_bytes": int(total) if total else None,
                "progress": percent,
                "current_file": str(progress.get("current_file") or ""),
                "message": str(progress.get("message") or "Pobieranie plików modelu…"),
            }

    @staticmethod
    def _empty_job() -> dict[str, Any]:
        return {
            "id": None,
            "model_id": None,
            "status": "idle",
            "stage": "idle",
            "progress": 0,
            "downloaded_bytes": 0,
            "total_bytes": None,
            "current_file": "",
            "message": "",
            "error": None,
        }
