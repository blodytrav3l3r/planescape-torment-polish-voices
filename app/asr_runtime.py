"""Manage installation and lifecycle of the local Whisper model."""

from __future__ import annotations

import importlib.util
import shutil
import threading
from pathlib import Path
from typing import Any, Callable

from app.atomic_files import interprocess_file_lock
from app.hybrid_dubbing import LocalWhisperTranscriber, model_directory_status
from app.local_models import remove_managed_model_directory

MODEL_REPOSITORY = "openai/whisper-large-v3-turbo"
MODEL_REVISION = "41f01f3fe87f28c78e2fbf8b568835947dd65ed9"
MODEL_APPROX_BYTES = 1_620_000_000
MODEL_FILES = (
    "config.json", "generation_config.json", "preprocessor_config.json",
    "model.safetensors", "normalizer.json", "special_tokens_map.json",
    "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt",
)


def download_whisper_model(
    model_path: Path,
    progress: Callable[[dict[str, Any]], None],
    cancelled: threading.Event,
) -> None:
    """Download only the pinned model files to the configured local directory."""
    from huggingface_hub import hf_hub_download
    from tqdm.auto import tqdm

    model_path.mkdir(parents=True, exist_ok=True)
    downloaded = 0
    current_name = ""

    class ProgressBar(tqdm):
        def __init__(self, *args: Any, **kwargs: Any):
            nonlocal current_name, downloaded
            current_name = str(kwargs.get("desc") or "plik modelu")
            super().__init__(*args, **kwargs)
            downloaded += int(self.n)
            report()

        def update(self, n: int = 1) -> Any:
            nonlocal downloaded
            if cancelled.is_set():
                raise RuntimeError("Pobieranie modelu anulowano.")
            result = super().update(n)
            downloaded += int(n)
            report(self.total)
            return result

    def report(file_total: int | None = None) -> None:
        progress({
            "downloaded_bytes": downloaded,
            "total_bytes": MODEL_APPROX_BYTES,
            "percent": min(99, round(downloaded / MODEL_APPROX_BYTES * 100)),
            "current_file": current_name,
            "file_total_bytes": file_total,
        })

    for filename in MODEL_FILES:
        if cancelled.is_set():
            raise RuntimeError("Pobieranie modelu anulowano.")
        hf_hub_download(
            repo_id=MODEL_REPOSITORY,
            filename=filename,
            revision=MODEL_REVISION,
            local_dir=str(model_path),
            tqdm_class=ProgressBar,
        )
    progress({"downloaded_bytes": MODEL_APPROX_BYTES, "total_bytes": MODEL_APPROX_BYTES, "percent": 100, "current_file": "Gotowe"})


class AsrModelRuntime:
    """Thread-safe state manager for model download, load, use, and unload."""

    def __init__(
        self,
        model_path: Path,
        *,
        download_fn: Callable[[Path, Callable[[dict[str, Any]], None], threading.Event], None] = download_whisper_model,
        transcriber_factory: Callable[[Path], LocalWhisperTranscriber] = LocalWhisperTranscriber,
        operation_lock: threading.Lock | threading.RLock | None = None,
    ):
        self.model_path = model_path.expanduser().resolve()
        self.download_fn = download_fn
        self.transcriber_factory = transcriber_factory
        self.operation_lock = operation_lock or threading.RLock()
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._transcriber: LocalWhisperTranscriber | None = None
        self._active_transcriptions = 0
        self._state = "downloaded" if model_directory_status(self.model_path)["ready"] else "missing"
        self._error: str | None = None
        self._progress: dict[str, Any] = {"downloaded_bytes": 0, "total_bytes": MODEL_APPROX_BYTES, "percent": 0, "current_file": ""}

    def status(self) -> dict[str, Any]:
        with self._lock:
            disk = shutil.disk_usage(self._existing_parent())
            dependencies_ready = all(importlib.util.find_spec(name) is not None for name in ("torch", "transformers", "huggingface_hub", "safetensors"))
            installed = model_directory_status(self.model_path)
            state = self._state
            if state == "missing" and installed["ready"]:
                state = "downloaded"
            return {
                "state": state,
                "ready": installed["ready"],
                "loaded": self._transcriber is not None and self._transcriber._pipeline is not None,
                "device": self._device_name(),
                "model_id": MODEL_REPOSITORY,
                "revision": MODEL_REVISION,
                "path": str(self.model_path),
                "approximate_bytes": MODEL_APPROX_BYTES,
                "free_bytes": disk.free,
                "dependencies_ready": dependencies_ready,
                "missing_dependencies": [] if dependencies_ready else [name for name in ("torch", "transformers", "huggingface_hub", "safetensors") if importlib.util.find_spec(name) is None],
                "model_files": installed,
                "progress": dict(self._progress),
                "error": self._error,
            }

    def start_download(self) -> dict[str, Any]:
        with self._lock:
            if self._busy():
                return {"accepted": False, "state": self._state}
            if model_directory_status(self.model_path)["ready"]:
                self._state = "downloaded"
                return {"accepted": False, "state": self._state}
            if not all(importlib.util.find_spec(name) is not None for name in ("huggingface_hub", "tqdm")):
                self._state = "error"
                self._error = "Brakuje pakietu huggingface_hub lub tqdm. Uruchom ponownie instalator zależności aplikacji."
                return {"accepted": False, "state": self._state}
            disk_path = self._existing_parent()
            if shutil.disk_usage(disk_path).free < MODEL_APPROX_BYTES + 512 * 1024 * 1024:
                self._state = "error"
                self._error = "Za mało wolnego miejsca. Pobranie wymaga około 1,62 GB i dodatkowego marginesu."
                return {"accepted": False, "state": self._state}
            self._cancel = threading.Event()
            self._error = None
            self._progress = {"downloaded_bytes": 0, "total_bytes": MODEL_APPROX_BYTES, "percent": 0, "current_file": "Przygotowuję pobieranie"}
            self._state = "downloading"
            self._start_worker("whisper-download", self._download_worker)
            return {"accepted": True, "state": self._state}

    def cancel_download(self) -> dict[str, Any]:
        with self._lock:
            if self._state != "downloading":
                return {"accepted": False, "state": self._state}
            self._cancel.set()
            self._state = "cancelling"
            return {"accepted": True, "state": self._state}

    def start_load(self) -> dict[str, Any]:
        with self._lock:
            if self._busy():
                return {"accepted": False, "state": self._state}
            if self._transcriber is not None and self._transcriber._pipeline is not None:
                self._state = "loaded"
                return {"accepted": False, "state": self._state}
            if not model_directory_status(self.model_path)["ready"]:
                return {"accepted": False, "state": "missing"}
            if not all(importlib.util.find_spec(name) is not None for name in ("torch", "transformers", "safetensors")):
                self._state = "error"
                self._error = "Brakuje zależności modelu Whisper. Uruchom ponownie instalator zależności aplikacji."
                return {"accepted": False, "state": self._state}
            self._error = None
            self._state = "loading"
            self._start_worker("whisper-load", self._load_worker)
            return {"accepted": True, "state": self._state}

    def unload(self) -> dict[str, Any]:
        with self._lock:
            if self._busy() or self._active_transcriptions:
                return {"accepted": False, "state": self._state}
            if self._transcriber is None:
                self._state = "downloaded" if model_directory_status(self.model_path)["ready"] else "missing"
                return {"accepted": False, "state": self._state}
            self._state = "unloading"
            self._start_worker("whisper-unload", self._unload_worker)
            return {"accepted": True, "state": self._state}

    def delete_managed_model(self, expected_path: Path) -> int:
        """Remove only the configured managed model while excluding concurrent loads/transcriptions."""
        with self._lock:
            if self._busy() or self._active_transcriptions or self._transcriber is not None:
                raise RuntimeError("Whisper musi być bezczynny i wyładowany przed usunięciem wag.")
            removed_bytes = remove_managed_model_directory(self.model_path, expected_path)
            self._state = "missing"
            self._error = None
            self._progress = {"downloaded_bytes": 0, "total_bytes": MODEL_APPROX_BYTES, "percent": 0, "current_file": ""}
            return removed_bytes

    def _get_or_load_transcriber(self) -> LocalWhisperTranscriber:
        with self._lock:
            if self._state in {"downloading", "cancelling", "loading", "unloading", "error"}:
                raise RuntimeError("Model Whisper jest teraz " + self._state + ". Poczekaj na zakończenie tej operacji.")
            current = self._transcriber
        if current is None or current._pipeline is None:
            with self._lock:
                if self._state in {"downloading", "cancelling", "loading", "unloading", "error"}:
                    raise RuntimeError("Model Whisper jest teraz " + self._state + ". Poczekaj na zakończenie tej operacji.")
                self._state = "loading"
                self._error = None
            try:
                current = self.transcriber_factory(self.model_path)
                with self.operation_lock:
                    current.load()
                with self._lock:
                    self._transcriber = current
                    self._state = "loaded"
            except Exception as error:
                cleanup_error = None
                if current is not None:
                    try:
                        current.close()
                    except Exception as close_error:
                        cleanup_error = str(close_error)
                with self._lock:
                    self._state = "error"
                    self._error = (str(error) + ("; zwalnianie pamięci: " + cleanup_error if cleanup_error else ""))[:800]
                raise
        return current

    def transcribe(self, wav_bytes: bytes, progress_callback: Callable[[str], None] | None = None) -> dict[str, Any]:
        transcriber = self._get_or_load_transcriber()
        with self._lock:
            if self._state in {"unloading", "downloading", "cancelling", "error"}:
                raise RuntimeError("Model Whisper jest teraz " + self._state + ". Poczekaj na zakończenie tej operacji.")
            self._active_transcriptions += 1
            self._state = "transcribing"
        try:
            with self.operation_lock:
                return transcriber.transcribe(wav_bytes, progress_callback=progress_callback)
        finally:
            with self._lock:
                self._active_transcriptions = max(0, self._active_transcriptions - 1)
                if self._state == "transcribing" and self._active_transcriptions == 0:
                    self._state = "loaded"

    def _device_name(self) -> str | None:
        torch_module = self._transcriber._torch_module if self._transcriber else None
        if torch_module is None:
            return None
        try:
            return "CUDA · " + str(torch_module.cuda.get_device_name(0)) if torch_module.cuda.is_available() else "CPU"
        except Exception:
            return "CUDA" if torch_module.cuda.is_available() else "CPU"

    def wait_for_idle(self, timeout: float = 3.0) -> None:
        thread = self._thread
        if thread:
            thread.join(timeout)

    def _busy(self) -> bool:
        return self._state in {"downloading", "cancelling", "loading", "transcribing", "unloading"}

    def _existing_parent(self) -> Path:
        path = self.model_path
        while not path.exists() and path.parent != path:
            path = path.parent
        return path

    def _start_worker(self, name: str, target: Callable[[], None]) -> None:
        self._thread = threading.Thread(target=target, daemon=True, name=name)
        self._thread.start()

    def _download_worker(self) -> None:
        try:
            lock_path = self.model_path.with_name(self.model_path.name + ".install.lock")
            with interprocess_file_lock(lock_path):
                if self._cancel.is_set():
                    raise RuntimeError("Pobieranie modelu anulowano.")
                if model_directory_status(self.model_path)["ready"]:
                    with self._lock:
                        self._state = "downloaded"
                        self._progress = {**self._progress, "percent": 100, "current_file": "Model już jest zainstalowany"}
                    return
                free_bytes = shutil.disk_usage(self._existing_parent()).free
                if free_bytes < MODEL_APPROX_BYTES + 512 * 1024 * 1024:
                    raise RuntimeError("Za mało wolnego miejsca po uzyskaniu blokady pobierania. Potrzeba około 1,62 GB i dodatkowego marginesu.")
                self.download_fn(self.model_path, self._update_progress, self._cancel)
                if not model_directory_status(self.model_path)["ready"]:
                    raise RuntimeError("Pobieranie się zakończyło, ale brakuje wymaganych plików modelu.")
            with self._lock:
                self._state = "downloaded"
                self._progress = {**self._progress, "percent": 100, "current_file": "Model gotowy"}
        except Exception as error:
            with self._lock:
                self._state = "cancelled" if self._cancel.is_set() else "error"
                self._error = None if self._cancel.is_set() else str(error)[:800]

    def _load_worker(self) -> None:
        transcriber = None
        try:
            transcriber = self.transcriber_factory(self.model_path)
            with self.operation_lock:
                transcriber.load()
            with self._lock:
                self._transcriber = transcriber
                self._state = "loaded"
        except Exception as error:
            cleanup_error = None
            if transcriber is not None:
                try:
                    transcriber.close()
                except Exception as close_error:
                    cleanup_error = str(close_error)
            with self._lock:
                self._state = "error"
                self._error = (str(error) + ("; zwalnianie pamięci: " + cleanup_error if cleanup_error else ""))[:800]

    def _unload_worker(self) -> None:
        try:
            with self.operation_lock:
                with self._lock:
                    transcriber = self._transcriber
                    self._transcriber = None
                if transcriber:
                    transcriber.close()
            with self._lock:
                self._state = "downloaded" if model_directory_status(self.model_path)["ready"] else "missing"
        except Exception as error:
            with self._lock:
                self._state = "error"
                self._error = str(error)[:800]

    def _update_progress(self, progress: dict[str, Any]) -> None:
        with self._lock:
            self._progress = {**self._progress, **progress}
