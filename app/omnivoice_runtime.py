"""Synchronous adapter for the isolated OmniVoice worker process."""

from __future__ import annotations

import base64
import json
import os
import queue
import subprocess
import sys
import threading
from time import monotonic
from pathlib import Path
from typing import Any


class OmniVoiceWorker:
    REQUEST_TIMEOUT_SECONDS = 600

    def __init__(self, repo_root: Path, model_dir: Path, venv_python: Path, adapter_path: Path | None = None, adapter_root: Path | None = None) -> None:
        self.repo_root = repo_root.resolve()
        self.model_dir = model_dir.resolve()
        self.venv_python = venv_python.resolve()
        self.adapter_path = adapter_path.resolve() if adapter_path is not None else None
        self.adapter_root = adapter_root.resolve() if adapter_root is not None else None
        if self.adapter_path is not None and (self.adapter_root is None or self.adapter_path.parent != self.adapter_root):
            raise ValueError("Adapter OmniVoice musi znajdować się bezpośrednio w zarządzanym katalogu adapterów.")
        self.process: subprocess.Popen[str] | None = None
        self.sample_rate = 24000
        self._lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def _request(self, payload: dict[str, Any], cancel_event: threading.Event | None = None) -> dict[str, Any]:
        with self._lock:
            if self.process is None or self.process.poll() is not None:
                raise RuntimeError("Proces OmniVoice nie działa. Wczytaj model ponownie.")
            process = self.process
            if process.stdin is None or process.stdout is None:
                raise RuntimeError("Kanały komunikacji procesu OmniVoice nie są dostępne.")
            process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            process.stdin.flush()
            responses: queue.Queue[str | Exception] = queue.Queue(maxsize=1)

            def read_response() -> None:
                try:
                    responses.put(process.stdout.readline())
                except Exception as error:
                    responses.put(error)

            threading.Thread(target=read_response, daemon=True, name="omnivoice-ipc-reader").start()
            deadline = monotonic() + self.REQUEST_TIMEOUT_SECONDS
            raw = ""
            while not raw:
                if cancel_event is not None and cancel_event.is_set():
                    self._terminate_process(process)
                    raise RuntimeError("Generowanie OmniVoice anulowano; proces modelu został zatrzymany.")
                remaining = deadline - monotonic()
                if remaining <= 0:
                    self._terminate_process(process)
                    raise TimeoutError("OmniVoice nie odpowiedział w ciągu 10 minut; proces modelu został zatrzymany.")
                try:
                    response = responses.get(timeout=min(0.25, remaining))
                except queue.Empty:
                    continue
                if isinstance(response, BaseException):
                    raise RuntimeError("Nie udało się odczytać odpowiedzi workera OmniVoice.") from response
                if not response:
                    self.process = None
                    raise RuntimeError("Proces OmniVoice zakończył się bez odpowiedzi.")
                raw = response
            result = json.loads(raw)
            if not result.get("ok"):
                raise RuntimeError(str(result.get("error") or "Błąd workera OmniVoice."))
            return result

    def _terminate_process(self, process: subprocess.Popen[str]) -> None:
        if self.process is process:
            self.process = None
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)

    def load(self) -> dict[str, Any]:
        if self.loaded:
            return {"device": "cuda:0", "sample_rate": self.sample_rate}
        if not self.venv_python.is_file():
            raise RuntimeError(f"Brak środowiska OmniVoice: {self.venv_python}")
        environment = {
            **os.environ,
            "HF_HOME": os.environ.get("HF_HOME", str(self.model_dir.parents[2] / "cache" / "huggingface")),
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "USE_HUB_KERNELS": "NO",
            "PST_OMNIVOICE_MODEL_DIR": str(self.model_dir),
            "PST_OMNIVOICE_ADAPTERS_DIR": str(self.adapter_root) if self.adapter_root is not None else "",
        }
        self.process = subprocess.Popen(
            [str(self.venv_python), "-m", "app.omnivoice_worker"],
            cwd=self.repo_root,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
            env=environment,
        )
        try:
            return self._request({"operation": "load", "adapter_path": str(self.adapter_path) if self.adapter_path else None})
        except Exception:
            self.close()
            raise

    def generate(self, cancel_event: threading.Event | None = None, **options: Any) -> bytes:
        result = self._request({"operation": "generate", **options}, cancel_event)
        return base64.b64decode(result["audio_wav"], validate=True)

    def count_tokens(self, text: str) -> int:
        result = self._request({"operation": "count_tokens", "text": text})
        return int(result["tokens"])

    def close(self) -> None:
        process, self.process = self.process, None
        if process is None:
            return
        try:
            if process.poll() is None and process.stdin is not None:
                process.stdin.write('{"operation":"shutdown"}\n')
                process.stdin.flush()
                process.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
            process.wait(timeout=5)


class OmniVoiceAdapter:
    engine_id = "omnivoice"
    sample_rate = 24000

    def __init__(self, worker: OmniVoiceWorker) -> None:
        self._worker = worker

    @property
    def loaded(self) -> bool:
        return self._worker.loaded

    def generate(self, cancel_event: threading.Event | None = None, **options: Any) -> Any:
        import io
        import soundfile as sf

        audio, rate = sf.read(io.BytesIO(self._worker.generate(cancel_event=cancel_event, **options)), dtype="float32")
        if int(rate) != self.sample_rate:
            raise RuntimeError(f"Nieoczekiwana częstotliwość OmniVoice: {rate} Hz.")
        return audio

    def count_tokens(self, text: str) -> int:
        return self._worker.count_tokens(text)

    def prepare_voice(self, path: Path, transcript: str, language: str) -> dict[str, str]:
        normalized = transcript.strip()
        if not normalized:
            raise ValueError("OmniVoice wymaga zatwierdzonej transkrypcji próbki referencyjnej.")
        return {"reference_audio": str(path.resolve()), "reference_text": normalized, "language": language}

    def unload(self) -> None:
        self._worker.close()
