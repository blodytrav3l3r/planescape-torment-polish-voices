"""Resumable, byte-reported downloads from public Hugging Face model repos."""

from __future__ import annotations

import threading
from collections.abc import Callable
from fnmatch import fnmatchcase
from hashlib import sha256
from pathlib import Path
from pathlib import PurePosixPath
import shutil
from typing import Any
import uuid

MODEL_DOWNLOAD_LIMITS = {
    "openbmb/VoxCPM2": 7 * 1024**3,
    "software-mansion/Reverb-TTS": 4 * 1024**3,
    "eustlb/higgs-audio-v2-tokenizer": 2 * 1024**3,
    "k2-fsa/OmniVoice": 4 * 1024**3,
    "openai/whisper-large-v3-turbo": 3 * 1024**3,
}
MODEL_DOWNLOAD_MAX_FILES = 128
MODEL_DOWNLOAD_DISK_MARGIN = 512 * 1024**2


def model_repository_lock_path(cache_root: Path, repository: str) -> Path:
    """Return the stable interprocess lock path shared by cache downloads and deletion."""
    digest = sha256(repository.encode("utf-8")).hexdigest()
    return cache_root.expanduser().resolve() / ".app-locks" / f"{digest}.lock"

def download_hub_repository(
    repository: str,
    cache_root: Path,
    progress: Callable[[dict[str, Any]], None],
    cancelled: threading.Event,
    *,
    revision: str | None = None,
    destination: Path | None = None,
    allowed_files: tuple[str, ...] | None = None,
    allowed_patterns: tuple[str, ...] | None = None,
    required_files: tuple[str, ...] = (),
    api_factory: Callable[[], Any] | None = None,
    file_downloader: Callable[..., str] | None = None,
    max_total_bytes: int | None = None,
    max_files: int = MODEL_DOWNLOAD_MAX_FILES,
    disk_margin_bytes: int = MODEL_DOWNLOAD_DISK_MARGIN,
) -> str:
    """Resolve repository sizes, then download each file into HF's shared cache."""
    if destination is None:
        from app.local_models import validate_hub_cache_root

        cache_root = validate_hub_cache_root(cache_root)
    if max_total_bytes is None:
        max_total_bytes = MODEL_DOWNLOAD_LIMITS.get(repository)
    if not max_total_bytes or max_total_bytes <= 0:
        raise ValueError("Nie skonfigurowano limitu dla repozytorium modelu.")
    if destination is None:
        from app.atomic_files import interprocess_file_lock

        with interprocess_file_lock(model_repository_lock_path(cache_root, repository)):
            return _download_hub_repository(
                repository, cache_root, progress, cancelled, revision=revision,
                destination=destination, allowed_files=allowed_files, api_factory=api_factory,
                allowed_patterns=allowed_patterns, required_files=required_files,
                file_downloader=file_downloader, max_total_bytes=max_total_bytes,
                max_files=max_files, disk_margin_bytes=disk_margin_bytes,
            )
    return _download_hub_repository(
        repository, cache_root, progress, cancelled, revision=revision,
        destination=destination, allowed_files=allowed_files, api_factory=api_factory,
        allowed_patterns=allowed_patterns, required_files=required_files,
        file_downloader=file_downloader, max_total_bytes=max_total_bytes,
        max_files=max_files, disk_margin_bytes=disk_margin_bytes,
    )


def _download_hub_repository(
    repository: str,
    cache_root: Path,
    progress: Callable[[dict[str, Any]], None],
    cancelled: threading.Event,
    *,
    revision: str | None,
    destination: Path | None,
    allowed_files: tuple[str, ...] | None,
    allowed_patterns: tuple[str, ...] | None,
    required_files: tuple[str, ...],
    api_factory: Callable[[], Any] | None,
    file_downloader: Callable[..., str] | None,
    max_total_bytes: int,
    max_files: int,
    disk_margin_bytes: int,
) -> str:
    if api_factory is None:
        from huggingface_hub import HfApi

        api_factory = HfApi
    if file_downloader is None:
        from huggingface_hub import hf_hub_download

        file_downloader = hf_hub_download
    from tqdm.auto import tqdm

    progress({"stage": "metadata", "downloaded_bytes": 0, "total_bytes": None, "percent": None, "current_file": "", "message": "Pobieram listę plików i ich rozmiary…"})
    metadata = api_factory().model_info(repository, revision=revision, files_metadata=True)
    if cancelled.is_set():
        raise RuntimeError("Pobieranie modelu anulowano.")
    siblings = tuple(getattr(metadata, "siblings", ()) or ())
    if not siblings:
        raise RuntimeError(f"Repozytorium {repository} nie zawiera plików do pobrania.")
    resolved_revision = str(getattr(metadata, "sha", "") or revision or "main")
    normalized_revision = resolved_revision.lower()
    if len(normalized_revision) != 40 or any(character not in "0123456789abcdef" for character in normalized_revision):
        raise RuntimeError("Serwer modeli nie zwrócił prawidłowej, przypiętej rewizji SHA.")
    resolved_revision = normalized_revision
    file_names = [str(item.rfilename) for item in siblings]
    if allowed_files is not None:
        missing = set(allowed_files).difference(file_names)
        if missing:
            raise RuntimeError("Brakuje wymaganych plików w repozytorium: " + ", ".join(sorted(missing)))
        file_names = [name for name in allowed_files if name in file_names]
    if allowed_patterns is not None:
        file_names = [name for name in file_names if any(fnmatchcase(name, pattern) for pattern in allowed_patterns)]
    if not file_names:
        raise RuntimeError(f"Nie znaleziono plików pasujących do konfiguracji pobierania repozytorium {repository}.")
    missing_required = set(required_files).difference(file_names)
    if missing_required:
        raise RuntimeError("Brakuje wymaganych plików modelu: " + ", ".join(sorted(missing_required)))
    if len(file_names) > max_files:
        raise RuntimeError(f"Repozytorium zawiera zbyt wiele plików (limit {max_files}).")
    for name in file_names:
        path = PurePosixPath(name)
        if not name or "\\" in name or "\0" in name or path.is_absolute() or any(part in {"", ".", ".."} for part in name.split("/")):
            raise RuntimeError(f"Repozytorium zawiera niebezpieczną ścieżkę pliku: {name!r}.")
    sibling_sizes = {str(item.rfilename): (int(item.size) if item.size is not None else None) for item in siblings}
    if any(size is not None and size < 0 for size in sibling_sizes.values()):
        raise RuntimeError("Repozytorium zgłosiło nieprawidłowy rozmiar pliku.")
    sizes = {name: sibling_sizes[name] for name in file_names}
    total_bytes = sum(size for size in sizes.values() if size is not None) if all(size is not None for size in sizes.values()) else None
    known_bytes = sum(size for size in sizes.values() if size is not None)
    if known_bytes > max_total_bytes:
        raise RuntimeError(f"Rozmiar repozytorium przekracza limit pobierania {max_total_bytes} bajtów.")
    destination_root = destination or cache_root
    disk_path = destination_root.expanduser().resolve()
    while not disk_path.exists() and disk_path.parent != disk_path:
        disk_path = disk_path.parent
    required_bytes = (total_bytes if total_bytes is not None else known_bytes) + max(0, disk_margin_bytes)
    if shutil.disk_usage(disk_path).free < required_bytes:
        raise RuntimeError("Za mało wolnego miejsca na pobranie modelu i bezpieczny margines.")
    completed: dict[str, int] = {}
    total_files = len(sizes)
    completed_files: set[str] = set()

    def report(filename: str, byte_total: int | None) -> None:
        downloaded = sum(completed.values())
        percentage = round(downloaded / total_bytes * 100) if total_bytes else None
        progress({
            "stage": "downloading",
            "downloaded_bytes": downloaded,
            "total_bytes": total_bytes,
            "percent": min(99, percentage) if percentage is not None else None,
            "current_file": filename,
            "completed_files": len(completed_files),
            "total_files": total_files,
            "file_total_bytes": byte_total,
            "message": f"Pobieram {filename}…",
        })

    for filename, file_size in sizes.items():
        if cancelled.is_set():
            raise RuntimeError("Pobieranie modelu anulowano.")
        if file_size is not None and file_size > max_total_bytes:
            raise RuntimeError(f"Plik {filename} przekracza limit pobierania modelu.")

        def check_limits(downloaded_for_file: int) -> int:
            previous = completed.get(filename, 0)
            current = max(previous, downloaded_for_file)
            observed = sum(value for name, value in completed.items() if name != filename) + current
            if observed > max_total_bytes:
                raise RuntimeError("Pobrane dane przekroczyły skonfigurowany limit rozmiaru modelu.")
            if shutil.disk_usage(disk_path).free < max(0, disk_margin_bytes):
                raise RuntimeError("Pobieranie zatrzymano, aby zachować bezpieczny margines wolnego miejsca.")
            completed[filename] = current
            return observed

        class ProgressBar(tqdm):
            def __init__(self, *args: Any, **kwargs: Any):
                self._filename = filename
                super().__init__(*args, **kwargs)
                check_limits(int(self.n))
                report(self._filename, int(self.total) if self.total is not None else file_size)

            def update(self, n: int = 1) -> Any:
                if cancelled.is_set():
                    raise RuntimeError("Pobieranie modelu anulowano.")
                result = super().update(n)
                check_limits(int(self.n))
                report(self._filename, int(self.total) if self.total is not None else file_size)
                return result

        file_arguments = {"repo_id": repository, "filename": filename, "revision": resolved_revision, "tqdm_class": ProgressBar}
        file_arguments["local_dir" if destination else "cache_dir"] = str(destination or cache_root)
        file_downloader(**file_arguments)
        if cancelled.is_set():
            raise RuntimeError("Pobieranie modelu anulowano.")
        completed[filename] = max(completed.get(filename, 0), file_size or 0)
        completed_files.add(filename)
        report(filename, file_size)
    if cancelled.is_set():
        raise RuntimeError("Pobieranie modelu anulowano.")
    if revision and revision != resolved_revision and destination is None:
        _write_cache_ref(cache_root, repository, revision, resolved_revision)
    progress({
        "stage": "verifying",
        "downloaded_bytes": sum(completed.values()),
        "total_bytes": total_bytes,
        "percent": 99 if total_bytes else None,
        "current_file": "Sprawdzam pobrane pliki…",
        "total_files": total_files,
        "message": "Sprawdzam kompletność pobranego modelu…",
    })
    return resolved_revision


def _write_cache_ref(cache_root: Path, repository: str, revision: str, commit: str) -> None:
    if "/" in revision or "\\" in revision or revision in {".", ".."}:
        raise RuntimeError("Niebezpieczna nazwa rewizji modelu.")
    repo_dir = cache_root.expanduser().absolute() / ("models--" + repository.replace("/", "--"))
    refs_dir = repo_dir / "refs"
    from app.local_models import _has_redirect

    if _has_redirect(repo_dir) or _has_redirect(refs_dir):
        raise RuntimeError("Katalog cache modelu zawiera niedozwolone dowiązanie.")
    refs_dir.mkdir(parents=True, exist_ok=True)
    target = refs_dir / revision
    if _has_redirect(target):
        raise RuntimeError("Wskaźnik rewizji modelu jest niedozwolonym dowiązaniem.")
    temporary = refs_dir / f".{revision}.{uuid.uuid4().hex}.tmp"
    from app.atomic_files import replace_file_with_retry
    try:
        temporary.write_text(commit, encoding="utf-8")
        replace_file_with_retry(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
