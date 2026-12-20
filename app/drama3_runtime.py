"""Persistent, isolated audio.cpp server adapter for Drama 3."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import queue
import socket
import subprocess
import tempfile
import threading
import urllib.request
from urllib.error import HTTPError, URLError
from pathlib import Path
from time import monotonic
from typing import Any

DRAMA3_REPOSITORY = "Jmica/Drama-3-GGUF"
DRAMA3_REVISION = "060acc8e5d9e5d16baf647c775dfe1a1438f5f35"
DRAMA3_RUNTIME_REVISION = "4faef969850e2dd485e717fe2159875b91cfa3dc"
DRAMA3_VARIANTS = {
    "q3": {"filename": "drama-3-backbone-8bit-experts-Q3_K_S.gguf", "sha256": "c3f86b7e831e05769f21561950d6604d48edda684aa123b7ca763314fc5a6223"},
    "q4": {"filename": "drama-3-backbone-8bit-experts-Q4_K_S.gguf", "sha256": "4ffc1028e0133497a551c5661a6b709639c4ac0da38b8d421ee51f52ab4b0574"},
}
DRAMA3_ENGINES = {"drama3-q3": "Drama 3 · Q3_K_S", "drama3-q4": "Drama 3 · Q4_K_S"}
DRAMA3_DEFAULTS = {"cpu_expert_layers_q3": 0, "cpu_expert_layers_q4": 4,
                   "disk_experts": False, "expert_cache_size": 8,
                   "context_length": 2048, "max_tokens": 1024,
                   "temperature": 1.0, "top_p": 0.9, "text_chunk_size": 128}
DRAMA3_CODEC_ENCODER_CHUNK_SAMPLES = 65_536
LOGGER = logging.getLogger(__name__)


def normalize_drama3_settings(values: dict[str, Any]) -> dict[str, Any]:
    legacy_setting = "cpu_expert_layers"
    accepted_settings = {*DRAMA3_DEFAULTS, legacy_setting}
    if not isinstance(values, dict) or set(values) - accepted_settings:
        raise ValueError("Nieznane ustawienie Drama 3.")
    supplied = {key: value for key, value in values.items() if key != legacy_setting}
    settings = {**DRAMA3_DEFAULTS, **supplied}
    if legacy_setting in values:
        legacy_value = values[legacy_setting]
        if legacy_value == 4:
            settings = {**settings, "cpu_expert_layers_q4": legacy_value}
        else:
            settings = {**settings, "cpu_expert_layers_q3": legacy_value,
                        "cpu_expert_layers_q4": legacy_value}
    for key, low, high in (("cpu_expert_layers_q3", 0, 40), ("cpu_expert_layers_q4", 0, 40),
                           ("context_length", 512, 8192),
                           ("max_tokens", 64, 4096), ("text_chunk_size", 32, 512),
                           ("expert_cache_size", 8, 256)):
        value = settings[key]
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"{key} musi być liczbą całkowitą z zakresu {low}–{high}.")
    if not isinstance(settings["disk_experts"], bool):
        raise ValueError("disk_experts musi mieć wartość logiczną.")
    if legacy_setting in values:
        settings = {**settings, legacy_setting: values[legacy_setting]}
    for key, low, high in (("temperature", 0, 2), ("top_p", 0.01, 1)):
        value = settings[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise ValueError(f"{key} musi mieścić się w zakresie {low}–{high}.")
    if settings["max_tokens"] >= settings["context_length"]:
        raise ValueError("Limit ramek musi być mniejszy od kontekstu.")
    return settings


def drama3_model_path(root: Path, variant: str) -> Path:
    if variant not in DRAMA3_VARIANTS:
        raise ValueError("Nieznany wariant Drama 3.")
    return root / "tts" / "drama3-gguf" / "v2" / variant / DRAMA3_VARIANTS[variant]["filename"]


def drama3_options(text: str, reference: Path, transcript: str,
                   settings: dict[str, Any] | None = None, engine_id: str = "drama3-q4") -> dict[str, Any]:
    if not text.strip() or not transcript.strip():
        raise ValueError("Drama 3 wymaga tekstu i potwierdzonej transkrypcji próbki.")
    if not reference.is_file():
        raise ValueError("Brak pliku referencyjnego Drama 3.")
    variant = {"drama3-q3": "q3", "drama3-q4": "q4"}.get(engine_id)
    if variant is None:
        raise ValueError("Nieznany wariant Drama 3.")
    config = normalize_drama3_settings(settings or {})
    cpu_expert_layers = config[f"cpu_expert_layers_{variant}"]
    config = {key: value for key, value in config.items()
              if key not in {"cpu_expert_layers_q3", "cpu_expert_layers_q4", "cpu_expert_layers"}}
    return {"text": text.strip(), "voice_ref": str(reference.resolve()),
            "reference_text": transcript.strip(),
            "options": {**config, "cpu_expert_layers": cpu_expert_layers,
                        "top_k": 4097, "text_chunk_mode": "tag_aware", "seed": 123}}


def verify_drama3_file(path: Path, variant: str, cancelled: threading.Event | None = None) -> bool:
    if variant not in DRAMA3_VARIANTS or not path.is_file() or path.is_symlink():
        return False
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024**2), b""):
            if cancelled is not None and cancelled.is_set():
                raise RuntimeError("Weryfikacja Drama 3 anulowana.")
            digest.update(chunk)
    return digest.hexdigest() == DRAMA3_VARIANTS[variant]["sha256"]


def drama3_status(root: Path, app_root: Path, variant: str) -> dict[str, Any]:
    path = drama3_model_path(root, variant)
    marker = path.with_suffix(".verified.json")
    state, size = ("incomplete" if path.with_suffix(".part").is_file() else "missing"), 0
    try:
        if path.is_file() and not path.is_symlink() and path.resolve() == path.absolute():
            import json
            stat = path.stat()
            size = stat.st_size
            state = "incomplete"
            proof = json.loads(marker.read_text(encoding="utf-8")) if marker.is_file() else {}
            if proof == {"sha256": DRAMA3_VARIANTS[variant]["sha256"], "size": size, "mtime_ns": stat.st_mtime_ns}:
                state = "ready"
    except (OSError, ValueError):
        state = "incomplete"
    return {"path": str(path), "state": state, "size_bytes": size, "revision": DRAMA3_REVISION,
            "runtime_ready": drama3_server_executable(app_root).is_file()}


def mark_drama3_verified(path: Path, variant: str) -> None:
    if not verify_drama3_file(path, variant):
        raise RuntimeError("Nieprawidłowa suma SHA-256 wag Drama 3.")
    _write_drama3_verification_marker(path, variant)


def _write_drama3_verification_marker(path: Path, variant: str) -> None:
    import json
    from app.atomic_files import replace_file_with_retry

    stat = path.stat()
    marker = path.with_suffix(".verified.json")
    temporary = marker.with_name(marker.name + "." + __import__("uuid").uuid4().hex + ".tmp")
    if marker.is_symlink() or marker.resolve() != marker.absolute():
        raise ValueError("Niebezpieczna ścieżka weryfikacji modelu.")
    temporary.write_text(json.dumps({"sha256": DRAMA3_VARIANTS[variant]["sha256"],
                                     "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}), encoding="utf-8")
    replace_file_with_retry(temporary, marker)


def install_drama3_weights(root: Path, variant: str, progress: Any, cancelled: threading.Event) -> None:
    path = drama3_model_path(root, variant).absolute()
    if path.resolve() != path or any(parent.is_symlink() for parent in (path, *path.parents)):
        raise ValueError("Katalog Drama 3 zawiera niedozwolone dowiązanie.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise RuntimeError("Plik modelu już istnieje. Sprawdź go lub usuń przed ponownym pobraniem.")
    partial = path.with_suffix(".part")
    if partial.is_symlink():
        raise ValueError("Niebezpieczna ścieżka pobierania.")
    url = f"https://huggingface.co/{DRAMA3_REPOSITORY}/resolve/{DRAMA3_REVISION}/{path.name}"
    offset = partial.stat().st_size if partial.exists() else 0
    request = urllib.request.Request(url, headers={"Range": f"bytes={offset}-"} if offset else {})
    with urllib.request.urlopen(request, timeout=60) as response:
        if offset and response.status != 206:
            raise RuntimeError("Serwer nie obsługuje wznowienia. Usuń niepełny plik po sprawdzeniu.")
        length = response.headers.get("Content-Length")
        total = offset + int(length) if length else None
        if offset:
            content_range = response.headers.get("Content-Range", "")
            if not content_range.startswith(f"bytes {offset}-"):
                raise RuntimeError("Serwer zwrócił nieprawidłowy zakres wznowienia.")
        import shutil
        if total and shutil.disk_usage(path.parent).free < total - offset + 512 * 1024**2:
            raise RuntimeError("Za mało miejsca na pobranie Drama 3.")
        with partial.open("ab" if offset else "wb") as stream:
            downloaded = offset
            last_report = 0.0
            while True:
                if cancelled.is_set():
                    raise RuntimeError("Pobieranie Drama 3 anulowano.")
                chunk = response.read(1024**2)
                if not chunk:
                    break
                stream.write(chunk)
                downloaded += len(chunk)
                if downloaded > 28 * 1024**3:
                    raise RuntimeError("Przekroczono limit rozmiaru Drama 3.")
                now = monotonic()
                if now - last_report >= 0.5 or downloaded == total:
                    progress({"stage": "downloading", "downloaded_bytes": downloaded, "total_bytes": total,
                              "current_file": path.name, "message": "Pobieram wagi Drama 3…"})
                    last_report = now
            if total is not None and downloaded != total:
                raise RuntimeError("Pobieranie przerwano. Plik .part zachowano do wznowienia.")
    progress({"stage": "verifying", "percent": 99, "message": "Sprawdzam SHA-256 wag Drama 3…"})
    if not verify_drama3_file(partial, variant, cancelled):
        raise RuntimeError("Suma SHA-256 pobranego pliku jest nieprawidłowa. Zachowano plik .part.")
    partial.replace(path)
    _write_drama3_verification_marker(path, variant)


def verify_manually_installed_drama3(root: Path, variant: str) -> None:
    path = drama3_model_path(root, variant).absolute()
    if path.resolve() != path:
        raise ValueError("Niebezpieczna ścieżka modelu.")
    mark_drama3_verified(path, variant)


def drama3_server_executable(root: Path) -> Path:
    return root / ".tools" / "audio-cpp" / "build" / "windows-cuda-release" / "bin" / "audiocpp_server.exe"


def drama3_session_settings(engine_id: str, settings: dict[str, Any] | None = None,
                            codec_chunk_samples: int = 0) -> dict[str, Any]:
    variant = {"drama3-q3": "q3", "drama3-q4": "q4"}.get(engine_id)
    if variant is None:
        raise ValueError("Nieznany wariant Drama 3.")
    normalized = normalize_drama3_settings(settings or {})
    session = {"cpu_expert_layers": normalized[f"cpu_expert_layers_{variant}"],
               "context_length": normalized["context_length"],
               "disk_experts": normalized["disk_experts"],
               "expert_cache_size": normalized["expert_cache_size"]}
    if codec_chunk_samples:
        session["codec_encoder_chunk_samples"] = codec_chunk_samples
    return session


class Drama3Adapter:
    """Own one persistent audio.cpp server for all requests using this variant."""
    sample_rate = 44100
    model_id = "drama3"
    startup_timeout_seconds = 1800
    request_timeout_seconds = 1800
    idle_unload_seconds = 300
    port_collision_retries = 2

    def __init__(self, root: Path, model: Path, engine_id: str,
                 on_idle_unload: Any = None) -> None:
        self.root, self.model, self.engine_id = root, model, engine_id
        self.executable = drama3_server_executable(root)
        self._server_lock = threading.RLock()
        self._process: subprocess.Popen | None = None
        self._server_directory: Path | None = None
        self._log_stream: Any = None
        self._url: str | None = None
        self._session: dict[str, int] | None = None
        self._minimum_context_lengths: dict[str, int] = {}
        self._idle_timer: threading.Timer | None = None
        self._idle_generation = 0
        self._on_idle_unload = on_idle_unload

    def count_tokens(self, text: str) -> int:
        return max(1, len(text.split()))

    def start(self, session: dict[str, int], progress: Any = None,
              cancel_event: threading.Event | None = None) -> None:
        with self._server_lock:
            self._cancel_idle_unload_locked()
            self._ensure_server_locked(session, progress, cancel_event)

    def _ensure_server_locked(self, session: dict[str, int], progress: Any,
                              cancel_event: threading.Event | None,
                              retry: int = 0) -> None:
        if self._process is not None and self._process.poll() is None and self._session == session:
            return
        self._stop_locked()
        if not self.executable.is_file():
            raise RuntimeError("Brak audiocpp_server.exe. Zbuduj runtime Drama 3 z poziomu aplikacji.")
        directory = Path(tempfile.mkdtemp(prefix="drama3-server-"))
        port = _available_loopback_port()
        config_path = directory / "server.json"
        variant = self.engine_id.rsplit("-", 1)[1]
        config = {
            "host": "127.0.0.1", "port": port, "backend": "cuda", "device": 0,
            "threads": 8, "lazy_load": False, "max_loaded_models": 1,
            "idle_unload_ms": 0,
            "models": [{
                "id": self.model_id, "family": "fish_drama3", "path": self.model.as_posix(),
                "task": "clon", "mode": "offline",
                "session_options": {f"fish_drama3.{key}": value for key, value in session.items()},
                "default_request_options": {"max_tokens": 1024, "temperature": 1.0,
                                            "top_p": 0.9, "top_k": 4097,
                                            "text_chunk_mode": "tag_aware", "text_chunk_size": 128},
            }],
        }
        config_path.write_text(json.dumps(config), encoding="utf-8")
        log_stream = (directory / "server.log").open("wb")
        command = [str(self.executable), "--config", str(config_path), "--no-ui"]
        try:
            process = subprocess.Popen(command, stdout=log_stream, stderr=subprocess.STDOUT,
                                       cwd=self.executable.parent, stdin=subprocess.DEVNULL,
                                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        except OSError as error:
            log_stream.close()
            import shutil
            shutil.rmtree(directory, ignore_errors=True)
            raise RuntimeError(f"Nie można uruchomić serwera audio.cpp: {error}") from error
        self._process, self._server_directory = process, directory
        self._log_stream, self._url, self._session = log_stream, f"http://127.0.0.1:{port}", dict(session)
        deadline = monotonic() + self.startup_timeout_seconds
        while monotonic() < deadline:
            if cancel_event is not None and cancel_event.is_set():
                self._stop_locked()
                raise RuntimeError("Uruchamianie Drama 3 anulowano.")
            if process.poll() is not None:
                detail = self._server_log_tail()
                self._stop_locked()
                if self._is_port_collision(detail) and retry < self.port_collision_retries:
                    self._ensure_server_locked(session, progress, cancel_event, retry + 1)
                    return
                raise RuntimeError(f"Serwer audio.cpp zakończył pracę podczas ładowania modelu: {detail}")
            if self._model_is_loaded():
                if progress:
                    progress(100, "Drama 3 załadowany i gotowy.")
                return
            if progress:
                progress(90, f"Uruchamiam serwer i ładuję Drama 3 {variant.upper()}…")
            threading.Event().wait(0.5)
        detail = self._server_log_tail()
        self._stop_locked()
        raise TimeoutError(f"Przekroczono limit ładowania Drama 3. {detail}")

    def _model_is_loaded(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self._url}/v1/models", timeout=2) as response:
                models = json.loads(response.read().decode("utf-8")).get("data", [])
            return any(model.get("id") == self.model_id and model.get("loaded") is True for model in models)
        except (OSError, ValueError, AttributeError):
            return False

    def _server_log_tail(self) -> str:
        if self._server_directory is None:
            return ""
        try:
            data = (self._server_directory / "server.log").read_bytes()[-8192:]
            return data.decode("utf-8", errors="replace").strip()
        except OSError:
            return ""

    def _server_log_offset(self) -> int:
        if self._server_directory is None:
            return 0
        try:
            return (self._server_directory / "server.log").stat().st_size
        except OSError:
            return 0

    def _server_log_since(self, offset: int) -> str:
        if self._server_directory is None:
            return ""
        try:
            with (self._server_directory / "server.log").open("rb") as stream:
                stream.seek(offset)
                return stream.read().decode("utf-8", errors="replace").strip()
        except OSError:
            return ""

    @staticmethod
    def _context_cache_key(reference: Path, reference_text: str, requested_context: int,
                           text: str, max_tokens: int) -> str:
        digest = hashlib.sha256()
        digest.update(str(requested_context).encode("ascii"))
        digest.update(b"\0")
        text_length_bucket = max(1, (len(text.split()) + 31) // 32)
        digest.update(f"{max_tokens}:{text_length_bucket}".encode("ascii"))
        digest.update(b"\0")
        digest.update(reference_text.encode("utf-8"))
        digest.update(b"\0")
        with reference.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _is_port_collision(detail: str) -> bool:
        normalized = detail.lower()
        return any(marker in normalized for marker in (
            "address already in use", "only one usage of each socket address", "eaddrinuse",
        ))

    def _cancel_idle_unload_locked(self) -> None:
        self._idle_generation += 1
        timer, self._idle_timer = self._idle_timer, None
        if timer is not None:
            timer.cancel()

    def schedule_idle_unload(self) -> None:
        with self._server_lock:
            self._cancel_idle_unload_locked()
            if self._process is None or self._process.poll() is not None:
                return
            generation = self._idle_generation
            timer = threading.Timer(self.idle_unload_seconds, self._unload_if_idle, args=(generation,))
            timer.daemon = True
            self._idle_timer = timer
            timer.start()

    def _unload_if_idle(self, generation: int) -> None:
        with self._server_lock:
            if generation != self._idle_generation:
                return
            self._idle_timer = None
            self._stop_locked()
        if self._on_idle_unload is not None:
            self._on_idle_unload(self)

    def _stop_locked(self) -> None:
        process, directory = self._process, self._server_directory
        self._process, self._server_directory = None, None
        self._url, self._session = None, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        if self._log_stream is not None:
            self._log_stream.close()
            self._log_stream = None
        if directory is not None:
            import shutil
            shutil.rmtree(directory, ignore_errors=True)

    def unload(self) -> None:
        with self._server_lock:
            self._cancel_idle_unload_locked()
            self._stop_locked()

    def is_running(self) -> bool:
        with self._server_lock:
            return self._process is not None and self._process.poll() is None

    def _post_speech(self, payload: dict[str, Any]) -> bytes:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(f"{self._url}/v1/audio/speech", data=body,
                                         headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.request_timeout_seconds) as response:
                return response.read()
        except HTTPError as error:
            response_body = error.read(8192).decode("utf-8", errors="replace")
            log = self._server_log_tail()
            raise RuntimeError(f"audio.cpp API zwróciło HTTP {error.code}: {response_body}\n{log}") from error
        except URLError as error:
            raise RuntimeError(f"Nie można połączyć się z serwerem audio.cpp: {error.reason}") from error

    def _request_with_cancel(self, payload: dict[str, Any],
                             cancel_event: threading.Event | None) -> bytes:
        result: queue.Queue = queue.Queue(maxsize=1)

        def send() -> None:
            try:
                result.put((True, self._post_speech(payload)))
            except Exception as error:
                result.put((False, error))

        threading.Thread(target=send, daemon=True, name="drama3-http-request").start()
        deadline = monotonic() + self.request_timeout_seconds
        while monotonic() < deadline:
            if cancel_event is not None and cancel_event.is_set():
                self.unload()
                raise RuntimeError("Generowanie Drama 3 anulowano.")
            try:
                succeeded, response = result.get(timeout=0.25)
                if succeeded:
                    return response
                raise response
            except queue.Empty:
                if self._process is None or self._process.poll() is not None:
                    raise RuntimeError(f"Serwer audio.cpp zakończył pracę: {self._server_log_tail()}")
        self.unload()
        raise TimeoutError("Przekroczono limit czasu żądania Drama 3.")

    def generate(self, *, text: str, voice_ref: str, reference_text: str,
                 options: dict[str, Any], cancel_event: threading.Event | None = None,
                 _context_cache_key: str | None = None) -> Any:
        import numpy
        import soundfile
        from scipy.signal import resample_poly
        from math import gcd

        with tempfile.TemporaryDirectory(prefix="drama3-") as directory:
            reference = Path(voice_ref)
            from app.drama3_reference import normalize_reference_tuning, read_tuned_reference
            tuning = normalize_reference_tuning(options.get("reference_tuning", {}))
            if any(tuning.values()):
                samples, rate = read_tuned_reference(reference, tuning)
                reference = Path(directory) / "tuned-reference.wav"
                soundfile.write(reference, samples, rate, subtype="PCM_16")
            with soundfile.SoundFile(reference) as source:
                if source.format not in {"WAV", "WAVEX"} or source.channels != 1 or source.samplerate != 44100 or source.subtype != "PCM_16":
                    from math import gcd
                    samples = source.read(dtype="float32", always_2d=True).mean(axis=1)
                    divisor = gcd(source.samplerate, 44100)
                    if source.samplerate != 44100:
                        samples = resample_poly(samples, 44100 // divisor, source.samplerate // divisor)
                    reference = Path(directory) / "reference.wav"
                    soundfile.write(reference, samples, 44100, subtype="PCM_16")
            context_key = _context_cache_key or self._context_cache_key(
                reference, reference_text, options["context_length"], text, options["max_tokens"]
            )
            with self._server_lock:
                minimum_context = self._minimum_context_lengths.get(context_key, 0)
            effective_context = max(options["context_length"], minimum_context)
            if effective_context != options["context_length"]:
                options = {**options, "context_length": effective_context}
            session = {"cpu_expert_layers": options["cpu_expert_layers"],
                       "context_length": effective_context,
                       "disk_experts": options["disk_experts"],
                       "expert_cache_size": options["expert_cache_size"]}
            codec_chunk_samples = options.get("codec_encoder_chunk_samples", 0)
            if codec_chunk_samples:
                session["codec_encoder_chunk_samples"] = codec_chunk_samples
            self.start(session, cancel_event=cancel_event)
            payload = {"model": self.model_id, "input": text, "voice_ref": reference.as_posix(),
                       "reference_text": reference_text, "seed": options["seed"],
                       "max_tokens": options["max_tokens"], "options": {
                           key: options[key] for key in ("temperature", "top_p", "top_k", "text_chunk_mode", "text_chunk_size")}}
            log_offset = self._server_log_offset()
            try:
                output = self._request_with_cancel(payload, cancel_event)
            except RuntimeError as error:
                detail = str(error)
                if "prompt plus max_tokens exceeds fish_drama3.context_length" in detail:
                    context = options["context_length"]
                    if context < 8192:
                        self.unload()
                        expanded_context = min(8192, context * 2)
                        with self._server_lock:
                            self._minimum_context_lengths = {
                                **self._minimum_context_lengths,
                                context_key: max(self._minimum_context_lengths.get(context_key, 0), expanded_context),
                            }
                        LOGGER.info(
                            "Drama 3 wymaga większego kontekstu: %s → %s; ponawiam tę kwestię.",
                            context,
                            expanded_context,
                        )
                        retry_options = {**options, "context_length": expanded_context}
                        return self.generate(text=text, voice_ref=voice_ref, reference_text=reference_text,
                                             options=retry_options, cancel_event=cancel_event,
                                             _context_cache_key=context_key)
                    raise RuntimeError("Drama 3 przekroczył maksymalny kontekst 8192. Skróć tekst lub próbkę referencyjną albo zmniejsz limit ramek.")
                codec_oom = "out of memory" in detail.lower() and "fish dac codec encode graph" in detail.lower()
                if codec_oom and not codec_chunk_samples:
                    reference_info = soundfile.info(reference)
                    chunk_threshold = DRAMA3_CODEC_ENCODER_CHUNK_SAMPLES + 16_384
                    if reference_info.frames > chunk_threshold:
                        self.unload()
                        retry_options = {**options, "codec_encoder_chunk_samples": DRAMA3_CODEC_ENCODER_CHUNK_SAMPLES}
                        return self.generate(text=text, voice_ref=voice_ref, reference_text=reference_text,
                                             options=retry_options, cancel_event=cancel_event)
                if codec_oom:
                    self.unload()
                    raise RuntimeError(
                        "Drama 3 zabrakło pamięci GPU podczas kodowania próbki referencyjnej. "
                        "Spróbuj krótszej próbki Hi‑Fi, zwolnij pamięć GPU lub zwiększ liczbę warstw ekspertów CPU. "
                        f"Szczegóły: {detail}"
                    )
                self.unload()
                raise RuntimeError(f"Drama 3 zakończył pracę błędem: {detail}") from error
            diagnostics = self._server_log_since(log_offset)
            if "max_tokens reached; audio may be incomplete" in diagnostics:
                raise RuntimeError("Drama 3 osiągnął limit ramek. Zwiększ limit lub skróć tekst przed ponowieniem.")
            audio, rate = soundfile.read(io.BytesIO(output), dtype="float32", always_2d=True)
            mono = numpy.mean(audio, axis=1)
            if rate != self.sample_rate:
                divisor = gcd(rate, self.sample_rate)
                mono = resample_poly(mono, self.sample_rate // divisor, rate // divisor)
            self.schedule_idle_unload()
            return mono


def _available_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])
