"""Resolve the managed model store and migrate app-owned Hub snapshots safely."""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any, Iterable, Mapping

from app.atomic_files import interprocess_file_lock

HUGGINGFACE_REPOSITORIES = ("openbmb/VoxCPM2", "software-mansion/Reverb-TTS")


def resolve_models_root(
    project_root: Path,
    config: Mapping[str, Any],
    config_dir: Path,
    environ: Mapping[str, str] | None = None,
) -> Path:
    environment = os.environ if environ is None else environ
    override = environment.get("PST_MODELS_ROOT", "").strip()
    configured = override or config.get("paths", {}).get("models") or (project_root / "models")
    path = Path(str(configured)).expanduser()
    base = config_dir if not override and not path.is_absolute() and config.get("paths", {}).get("models") else None
    resolved = (base / path).resolve() if base is not None else path.resolve()
    return resolved


def validate_models_root_directory(path_value: Any, project_root: Path) -> Path:
    if not isinstance(path_value, str) or not path_value.strip():
        raise ValueError("Podaj pełną ścieżkę do katalogu modeli.")
    requested = Path(path_value.strip()).expanduser()
    if not requested.is_absolute():
        raise ValueError("Ścieżka katalogu modeli musi być bezwzględna.")
    try:
        resolved = requested.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise ValueError("Wybrany katalog modeli nie istnieje lub jest niedostępny.") from error
    if not resolved.is_dir():
        raise ValueError("Wybrana ścieżka nie jest katalogiem.")
    project = project_root.resolve()
    if resolved == project or project.is_relative_to(resolved):
        raise ValueError("Wybierz osobny katalog modeli, a nie katalog główny aplikacji lub dysku nadrzędnego.")
    if any(candidate.is_symlink() for candidate in (requested.absolute(), *requested.absolute().parents)):
        raise ValueError("Katalog modeli nie może być dowiązaniem symbolicznym.")
    probe: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".pst-model-write-check-", dir=resolved, delete=False) as handle:
            probe = Path(handle.name)
            handle.write(b"ok")
        probe.unlink()
    except OSError as error:
        if probe is not None:
            probe.unlink(missing_ok=True)
        raise ValueError("Nie można zapisywać w wybranym katalogu modeli.") from error
    return resolved


def huggingface_home(models_root: Path) -> Path:
    return models_root.expanduser().resolve() / "cache" / "huggingface"


def huggingface_cache_directory(models_root: Path, environ: Mapping[str, str] | None = None) -> Path:
    environment = os.environ if environ is None else environ
    configured_home = environment.get("HF_HOME", "").strip()
    home = Path(configured_home).expanduser() if configured_home else huggingface_home(models_root)
    return home.resolve() / "hub"


def migrate_huggingface_repositories(source_homes: Path | Iterable[Path], destination_home: Path) -> list[str]:
    homes = [source_homes] if isinstance(source_homes, Path) else list(source_homes)
    sources = [home.expanduser().resolve() / "hub" for home in homes]
    destination = destination_home.expanduser().resolve() / "hub"
    if all(source == destination for source in sources):
        return []
    for home in homes:
        _reject_redirects_between(home.expanduser().absolute(), home.expanduser().absolute() / "hub")
    _reject_redirects_between(destination_home.expanduser().absolute(), destination_home.expanduser().absolute() / "hub")
    migrated: list[str] = []
    lock_path = destination.parent / ".model-cache-migration.lock"
    with interprocess_file_lock(lock_path):
        for repository in HUGGINGFACE_REPOSITORIES:
            name = "models--" + repository.replace("/", "--")
            destination_repo = destination / name
            source_repo = _best_hub_source(sources, destination_repo, repository)
            if source_repo is None:
                continue
            if source_repo.is_symlink() or _is_unexpected_redirect(source_repo) or not source_repo.is_dir():
                raise ValueError(f"Nieprawidłowy katalog cache modelu: {source_repo}")
            if destination_repo.exists():
                if destination_repo.is_symlink() or _is_unexpected_redirect(destination_repo):
                    raise ValueError(f"Nieprawidłowy katalog docelowy cache modelu: {destination_repo}")
                _cache_manifest(destination_repo)
                if _is_complete_hub_model(destination_repo, repository) or not _is_complete_hub_model(source_repo, repository):
                    continue
                backup = _unique_incomplete_backup(destination_repo)
                _copy_hub_repository(source_repo, destination_repo, repository, publish=False)
                try:
                    os.replace(destination_repo, backup)
                    os.replace(destination / f".{name}.migration", destination_repo)
                except Exception:
                    if backup.exists():
                        os.replace(backup, destination_repo)
                    staging = destination / f".{name}.migration"
                    if staging.exists():
                        _remove_safe_staging(staging, destination, name)
                    raise
                logging.warning("Zachowano niekompletny cache modelu jako kopię awaryjną: %s", backup)
                migrated.append(repository)
                continue
            destination.mkdir(parents=True, exist_ok=True)
            _reject_redirects_between(destination_home.expanduser().absolute(), destination)
            _copy_hub_repository(source_repo, destination_repo, repository)
            migrated.append(repository)
    return migrated


def _best_hub_source(sources: list[Path], destination_repo: Path, repository: str) -> Path | None:
    candidates = [source / destination_repo.name for source in sources if (source / destination_repo.name) != destination_repo]
    available: list[Path] = []
    for candidate in candidates:
        if candidate.is_symlink() or _is_unexpected_redirect(candidate):
            raise ValueError(f"Nieprawidłowy katalog cache modelu: {candidate}")
        if not candidate.is_dir():
            continue
        _cache_manifest(candidate)
        available.append(candidate)
    candidates = available
    if len(candidates) < 2:
        return candidates[0] if candidates else None
    from app.local_models import inspect_hub_model

    def completeness(path: Path) -> tuple[bool, int, int]:
        status = inspect_hub_model(path.parent, repository)
        return bool(status["ready"]), len(status["revisions"]), int(status["size_bytes"])

    return max(candidates, key=completeness)


def _is_complete_hub_model(repository_path: Path, repository: str) -> bool:
    from app.local_models import inspect_hub_model

    report = inspect_hub_model(repository_path.parent, repository)
    return bool(report["ready"])


def _copy_hub_repository(source_repo: Path, destination_repo: Path, repository: str, *, publish: bool = True) -> None:
    destination = destination_repo.parent
    name = destination_repo.name
    staging = destination / f".{name}.migration"
    if staging.exists():
        _remove_safe_staging(staging, destination, name)
    try:
        shutil.copytree(source_repo, staging, symlinks=True)
        if _cache_manifest(source_repo, verify_hashes=True) != _cache_manifest(staging, verify_hashes=True):
            raise OSError(f"Kontrola kopii modelu nie powiodła się: {repository}")
        if publish:
            os.replace(staging, destination_repo)
    except Exception:
        if staging.exists():
            _remove_safe_staging(staging, destination, name)
        raise


def _unique_incomplete_backup(destination_repo: Path) -> Path:
    backup = destination_repo.with_name(f".{destination_repo.name}.incomplete-backup-{uuid.uuid4().hex}")
    if backup.exists() or backup.is_symlink() or _is_unexpected_redirect(backup):
        raise FileExistsError(f"Ścieżka kopii awaryjnej już istnieje: {backup}")
    return backup


def migrate_managed_model_directory(source_path: Path, destination_path: Path) -> bool:
    source = source_path.expanduser().absolute()
    destination = destination_path.expanduser().absolute()
    if source.resolve(strict=False) == destination.resolve(strict=False) or not source.exists():
        return False
    if source.is_symlink() or _is_unexpected_redirect(source) or not source.is_dir():
        raise ValueError(f"Nieprawidłowy katalog źródłowy modelu: {source}")
    _cache_manifest(source)
    destination_parent = destination.parent
    _reject_redirects_between(destination_parent, destination_parent)
    with interprocess_file_lock(destination_parent / ".model-directory-migration.lock"):
        if destination.exists():
            if destination.is_symlink() or _is_unexpected_redirect(destination):
                raise ValueError(f"Nieprawidłowy katalog docelowy modelu: {destination}")
            return False
        destination_parent.mkdir(parents=True, exist_ok=True)
        _reject_redirects_between(destination_parent, destination_parent)
        staging = destination_parent / f".{destination.name}.migration"
        if staging.exists():
            _remove_safe_staging(staging, destination_parent, destination.name)
        try:
            shutil.copytree(source, staging, symlinks=True)
            if _cache_manifest(source, verify_hashes=True) != _cache_manifest(staging, verify_hashes=True):
                raise OSError(f"Kontrola kopii modelu nie powiodła się: {source.name}")
            os.replace(staging, destination)
            return True
        except Exception:
            if staging.exists():
                _remove_safe_staging(staging, destination_parent, destination.name)
            raise


def _cache_manifest(repository_path: Path, verify_hashes: bool = False) -> tuple[tuple[str, str, int | str], ...]:
    entries: list[tuple[str, str, int | str]] = []
    if repository_path.is_symlink() or _is_unexpected_redirect(repository_path):
        raise ValueError(f"Punkt przekierowania w cache modelu: {repository_path}")
    if not repository_path.is_dir():
        return ()
    for parent, directories, files in os.walk(repository_path, followlinks=False):
        parent_path = Path(parent)
        safe_directories = []
        for name in sorted(directories):
            path = parent_path / name
            relative = path.relative_to(repository_path).as_posix()
            if path.is_symlink():
                entries.append((relative, "symlink", _safe_symlink_target(path, repository_path)))
            elif _is_unexpected_redirect(path):
                raise ValueError(f"Punkt przekierowania w cache modelu: {path}")
            else:
                entries.append((relative, "directory", 0))
                safe_directories.append(name)
        directories[:] = safe_directories
        for name in sorted(files):
            path = parent_path / name
            relative = path.relative_to(repository_path).as_posix()
            if path.is_symlink():
                entries.append((relative, "symlink", _safe_symlink_target(path, repository_path)))
            elif _is_unexpected_redirect(path):
                raise ValueError(f"Punkt przekierowania w cache modelu: {path}")
            elif path.is_file():
                value: int | str = path.stat().st_size
                if verify_hashes:
                    value = f"{value}:{_file_sha256(path)}"
                entries.append((relative, "file", value))
    return tuple(sorted(entries))


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_symlink_target(path: Path, repository_root: Path) -> str:
    target = path.resolve(strict=False)
    try:
        target.relative_to(repository_root.resolve())
    except ValueError as error:
        raise ValueError(f"Dowiązanie cache modelu wychodzi poza katalog repozytorium: {path}") from error
    return os.readlink(path)


def _is_unexpected_redirect(path: Path) -> bool:
    if path.is_symlink():
        return False
    try:
        if bool(getattr(path, "is_junction", lambda: False)()):
            return True
        return bool(path.lstat().st_file_attributes & 0x400)
    except FileNotFoundError:
        return False
    except AttributeError:
        return False
    except OSError:
        return True


def _reject_redirects_between(start: Path, end: Path) -> None:
    candidates = (*reversed(start.parents), start, end)
    for candidate in candidates:
        if candidate.exists() and _is_unexpected_redirect(candidate):
            raise ValueError(f"Punkt przekierowania w katalogu cache modeli: {candidate}")


def _remove_safe_staging(staging: Path, destination: Path, expected_name: str) -> None:
    if staging.parent != destination or staging.name != f".{expected_name}.migration":
        raise ValueError(f"Nieprawidłowy katalog roboczy migracji: {staging}")
    if _is_unexpected_redirect(staging):
        raise ValueError(f"Katalog roboczy migracji jest punktem przekierowania: {staging}")
    _cache_manifest(staging)
    shutil.rmtree(staging)
