"""Safe indexing and path resolution for game reference recordings."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any


@lru_cache(maxsize=16)
def reference_audio_request_index(relative_paths: tuple[str | None, ...]) -> tuple[tuple[Path, frozenset[str]], ...]:
    requested: dict[Path, set[str]] = {}
    for relative_text in relative_paths:
        if not relative_text:
            continue
        relative = Path(relative_text.replace("/", os.sep).replace("\\", os.sep))
        if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
            continue
        requested.setdefault(relative.parent, set()).add(os.path.normcase(relative.name))
    return tuple((directory, frozenset(filenames)) for directory, filenames in requested.items())


def reference_audio_inventory(lines: list[dict[str, Any]], root: Path) -> dict[str, str]:
    relative_paths = tuple(
        relative_text if isinstance(relative_text := line.get("original_audio"), str) and relative_text.strip() else None
        for line in lines
    )
    requested = reference_audio_request_index(relative_paths)
    try:
        resolved_root = root.resolve()
    except (OSError, RuntimeError, ValueError):
        return {}
    inventory: dict[str, str] = {}
    for relative_directory, filenames in requested:
        try:
            directory = (resolved_root / relative_directory).resolve()
            if not directory.is_relative_to(resolved_root):
                continue
            with os.scandir(directory) as entries:
                for entry in entries:
                    normalized_name = os.path.normcase(entry.name)
                    if normalized_name not in filenames:
                        continue
                    try:
                        if entry.is_symlink():
                            audio_path = Path(entry.path).resolve()
                            if not audio_path.is_relative_to(resolved_root) or not audio_path.is_file():
                                continue
                            audio_path_text = str(audio_path)
                        elif entry.is_file(follow_symlinks=False):
                            audio_path_text = entry.path
                        else:
                            continue
                    except (OSError, RuntimeError, ValueError):
                        continue
                    relative_name = os.path.normcase(os.path.normpath(os.path.join(str(relative_directory), entry.name)))
                    inventory[relative_name] = audio_path_text
        except (OSError, RuntimeError, ValueError):
            continue
    return inventory


def reference_audio_path_within_root(path: str | Path, root: Path) -> Path | None:
    try:
        resolved = Path(path).resolve()
        return resolved if resolved.is_relative_to(root) and resolved.is_file() else None
    except (OSError, RuntimeError, ValueError):
        return None
