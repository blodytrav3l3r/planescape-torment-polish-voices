"""File storage for per-engine dialogue audio and its metadata records."""

from __future__ import annotations

import json
import re
import shutil
import uuid
from pathlib import Path
from time import time
from typing import Any, Callable, Collection


SUPPORTED_AUDIO_SUFFIXES = frozenset({".wav", ".flac", ".ogg"})
RECORD_ID_PATTERN = re.compile(r"[a-zA-Z0-9_-]+")
REVISION_PATTERN = re.compile(r"[a-f0-9]{32}")
AUDIO_FILENAME_PATTERN = re.compile(r"([a-zA-Z0-9_-]+)\.([a-f0-9]{32})\.(wav|flac|ogg)")


def record_parts(line: dict[str, Any], engine: str, engines: Collection[str]) -> tuple[str, str, str]:
    if engine not in engines:
        raise ValueError("Nieznany silnik audio.")
    parts = (line["group_id"], line["speaker_id"], line["id"])
    if any(not isinstance(part, str) or not RECORD_ID_PATTERN.fullmatch(part) for part in parts):
        raise ValueError("Nieprawidłowy identyfikator kwestii.")
    return parts


def record_path(
    line: dict[str, Any], engine: str, model_root: Path, engines: Collection[str],
) -> Path:
    group_id, speaker_id, line_id = record_parts(line, engine, engines)
    root = Path(model_root).resolve()
    path = (root / engine / group_id / speaker_id / f"{line_id}.json").resolve()
    if not path.is_relative_to(root):
        raise ValueError("Nieprawidłowa ścieżka nagrania.")
    return path


def read_audio(
    line: dict[str, Any], engine: str, version: str | None, model_root: Path,
    engines: Collection[str],
) -> tuple[dict[str, Any], Path | None]:
    root = Path(model_root).resolve()
    group_id, speaker_id, line_id = record_parts(line, engine, engines)
    requested_record_path = root / engine / group_id / speaker_id / f"{line_id}.json"
    if requested_record_path.is_symlink():
        return {}, None
    try:
        path = requested_record_path.resolve()
    except (OSError, RuntimeError, ValueError):
        return {}, None
    if not path.is_relative_to(root):
        raise ValueError("Nieprawidłowa ścieżka nagrania.")
    if version is not None:
        if not REVISION_PATTERN.fullmatch(version):
            return {}, None
        path = path.with_name(f"{path.stem}.run-{version}.json")
    if path.is_symlink():
        return {}, None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, None
    if not isinstance(record, dict):
        return {}, None
    filename = record.get("filename")
    filename_match = AUDIO_FILENAME_PATTERN.fullmatch(filename) if isinstance(filename, str) else None
    if filename_match is None or filename_match.group(1) != line_id:
        return {}, None
    audio_path = path.parent / filename
    if audio_path.is_symlink() or not audio_path.is_file():
        return record, None
    return record, audio_path


def write_record(path: Path, record: dict[str, Any], on_write: Callable[[], None] | None = None) -> None:
    temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)
        if on_write:
            on_write()
    finally:
        temporary.unlink(missing_ok=True)


def archive_audio(
    line: dict[str, Any], engine: str, source: Path, signature: str, text: str,
    version: str | None, model_root: Path, engines: Collection[str],
    hash_text: Callable[[str], str], write_record_fn: Callable[[Path, dict[str, Any]], None],
    revision_factory: Callable[[], str] = lambda: uuid.uuid4().hex,
    clock: Callable[[], float] = time,
) -> str:
    if version is not None and not REVISION_PATTERN.fullmatch(version):
        raise ValueError("Nieprawidłowa wersja generowania.")
    root = Path(model_root).resolve()
    group_id, speaker_id, line_id = record_parts(line, engine, engines)
    requested_record_path = root / engine / group_id / speaker_id / f"{line_id}.json"
    if requested_record_path.is_symlink():
        raise ValueError("Nieprawidłowa ścieżka nagrania.")
    record_path_value = record_path(line, engine, root, engines)
    suffix = source.suffix.lower()
    if suffix not in SUPPORTED_AUDIO_SUFFIXES:
        raise ValueError("Nieobsługiwany format nagrania.")
    record_path_value.parent.mkdir(parents=True, exist_ok=True)
    revision = revision_factory()
    if not isinstance(revision, str) or not REVISION_PATTERN.fullmatch(revision):
        raise ValueError("Nieprawidłowa wersja nagrania.")
    filename = f"{line['id']}.{revision}{suffix}"
    destination = record_path_value.parent / filename
    try:
        shutil.copyfile(source, destination)
        record = {
            "filename": filename, "revision": revision, "engine": engine,
            "generation_sha256": signature, "text_sha256": hash_text(text), "approved": False,
            "version": version or revision, "created_at": clock(),
        }
        write_record_fn(record_path_value.with_name(f"{record_path_value.stem}.run-{record['version']}.json"), record)
        write_record_fn(record_path_value, record)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return revision
