"""Local, isolated audio.cpp CLI adapter for the experimental Drama 3 pilot."""
from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
import threading
import urllib.request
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
DRAMA3_DEFAULTS = {"cpu_expert_layers": 4, "context_length": 2048, "max_tokens": 1024,
                   "temperature": 1.0, "top_p": 0.9, "text_chunk_size": 128}
DRAMA3_CODEC_ENCODER_CHUNK_SAMPLES = 65_536


def normalize_drama3_settings(values: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(values, dict) or set(values) - set(DRAMA3_DEFAULTS):
        raise ValueError("Nieznane ustawienie Drama 3.")
    settings = {**DRAMA3_DEFAULTS, **values}
    for key, low, high in (("cpu_expert_layers", 0, 40), ("context_length", 512, 8192),
                           ("max_tokens", 64, 4096), ("text_chunk_size", 32, 512)):
        value = settings[key]
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"{key} musi być liczbą całkowitą z zakresu {low}–{high}.")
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


def drama3_options(text: str, reference: Path, transcript: str, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    if not text.strip() or not transcript.strip():
        raise ValueError("Drama 3 wymaga tekstu i potwierdzonej transkrypcji próbki.")
    if not reference.is_file():
        raise ValueError("Brak pliku referencyjnego Drama 3.")
    config = normalize_drama3_settings(settings or {})
    return {"text": text.strip(), "voice_ref": str(reference.resolve()),
            "reference_text": transcript.strip(),
            "options": {**config, "top_k": 4097, "text_chunk_mode": "tag_aware", "seed": 123}}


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
            "runtime_ready": drama3_executable(app_root).is_file()}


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


def drama3_executable(root: Path) -> Path:
    return root / ".tools" / "audio-cpp" / "build" / "windows-cuda-release" / "bin" / "audiocpp_cli.exe"


class Drama3Adapter:
    """Run only the app-managed executable; each take owns its process and temp files."""
    sample_rate = 44100

    def __init__(self, root: Path, model: Path, engine_id: str) -> None:
        self.root, self.model, self.engine_id = root, model, engine_id
        self.executable = drama3_executable(root)

    def count_tokens(self, text: str) -> int:
        return max(1, len(text.split()))

    def generate(self, *, text: str, voice_ref: str, reference_text: str,
                 options: dict[str, Any], cancel_event: threading.Event | None = None) -> Any:
        import numpy
        import soundfile
        from scipy.signal import resample_poly
        from math import gcd

        with tempfile.TemporaryDirectory(prefix="drama3-") as directory:
            output = Path(directory) / "speech.wav"
            log = Path(directory) / "runtime.log"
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
            command = [str(self.executable), "--task", "clon", "--family", "fish_drama3",
                       "--backend", "cuda", "--mode", "offline", "--model", str(self.model),
                       "--text", text, "--voice-ref", str(reference), "--request-option",
                       "reference_text=" + reference_text, "--seed", str(options["seed"]),
                       "--max-tokens", str(options["max_tokens"]), "--threads", "8",
                       "--session-option", f"fish_drama3.cpu_expert_layers={options['cpu_expert_layers']}",
                       "--session-option", f"fish_drama3.context_length={options['context_length']}"]
            codec_chunk_samples = options.get("codec_encoder_chunk_samples", 0)
            if codec_chunk_samples:
                command.extend(["--session-option", f"fish_drama3.codec_encoder_chunk_samples={codec_chunk_samples}"])
            command.extend(["--out", str(output)])
            for key in ("temperature", "top_p", "top_k", "text_chunk_mode", "text_chunk_size"):
                command.extend(["--request-option", f"{key}={options[key]}"])
            if os.name == "nt" and len(subprocess.list2cmdline(command).encode("utf-16-le")) // 2 >= 32000:
                raise ValueError("Tekst lub transkrypcja przekracza limit argumentów Windows. Skróć fragment.")
            with log.open("wb") as stream:
                process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT,
                                           cwd=self.executable.parent, stdin=subprocess.DEVNULL,
                                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                try:
                    deadline = monotonic() + 1800
                    while process.poll() is None:
                        if cancel_event is not None and cancel_event.wait(0.25):
                            raise RuntimeError("Generowanie Drama 3 anulowano.")
                        if cancel_event is None:
                            threading.Event().wait(0.25)
                        if monotonic() > deadline:
                            raise TimeoutError("Przekroczono limit czasu Drama 3.")
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=10)
            if process.returncode or not output.is_file():
                with log.open("rb") as stream:
                    stream.seek(max(0, log.stat().st_size - 4000))
                    detail = stream.read().decode("utf-8", errors="replace")
                if "prompt plus max_tokens exceeds fish_drama3.context_length" in detail:
                    context = options["context_length"]
                    if context < 8192:
                        retry_options = {**options, "context_length": min(8192, context * 2)}
                        return self.generate(text=text, voice_ref=voice_ref, reference_text=reference_text,
                                             options=retry_options, cancel_event=cancel_event)
                    raise RuntimeError("Drama 3 przekroczył maksymalny kontekst 8192. Skróć tekst lub próbkę referencyjną albo zmniejsz limit ramek.")
                codec_oom = "out of memory" in detail.lower() and "fish dac codec encode graph" in detail.lower()
                if codec_oom and not codec_chunk_samples:
                    reference_info = soundfile.info(reference)
                    chunk_threshold = DRAMA3_CODEC_ENCODER_CHUNK_SAMPLES + 16_384
                    if reference_info.frames > chunk_threshold:
                        retry_options = {**options, "codec_encoder_chunk_samples": DRAMA3_CODEC_ENCODER_CHUNK_SAMPLES}
                        return self.generate(text=text, voice_ref=voice_ref, reference_text=reference_text,
                                             options=retry_options, cancel_event=cancel_event)
                if codec_oom:
                    raise RuntimeError(
                        "Drama 3 zabrakło pamięci GPU podczas kodowania próbki referencyjnej. "
                        "Spróbuj krótszej próbki Hi‑Fi, zwolnij pamięć GPU lub zwiększ liczbę warstw ekspertów CPU. "
                        f"Szczegóły: {detail}"
                    )
                raise RuntimeError(f"Drama 3 zakończył pracę błędem ({process.returncode}): {detail}")
            with log.open("rb") as stream:
                stream.seek(max(0, log.stat().st_size - 65536))
                diagnostics = stream.read().decode("utf-8", errors="replace")
            if "max_tokens reached; audio may be incomplete" in diagnostics:
                raise RuntimeError("Drama 3 osiągnął limit ramek. Zwiększ limit lub skróć tekst przed ponowieniem.")
            audio, rate = soundfile.read(output, dtype="float32", always_2d=True)
            mono = numpy.mean(audio, axis=1)
            if rate != self.sample_rate:
                divisor = gcd(rate, self.sample_rate)
                mono = resample_poly(mono, self.sample_rate // divisor, rate // divisor)
            return mono
