"""Validation and durable TOML updates for machine-local paths."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import struct
import tempfile
import tomllib
from pathlib import Path
from typing import Any, Callable

from fastapi import HTTPException


def validated_game_root(raw_path: Any, language: str, read_tlk: Callable[[Path], Any]) -> Path:
    if not isinstance(raw_path, str) or not raw_path.strip() or len(raw_path) > 2048:
        raise HTTPException(status_code=400, detail="Podaj pełną ścieżkę do katalogu gry.")
    if any(ord(character) < 32 for character in raw_path):
        raise HTTPException(status_code=400, detail="Ścieżka zawiera niedozwolone znaki.")
    try:
        game_root = Path(raw_path.strip().strip('"')).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise HTTPException(status_code=400, detail="Nie znaleziono wskazanego katalogu gry.") from error
    if not game_root.is_dir():
        raise HTTPException(status_code=400, detail="Wskazana ścieżka nie jest katalogiem.")
    tlk_path = game_root / "lang" / language / "dialog.tlk"
    if not tlk_path.is_file():
        raise HTTPException(status_code=400, detail=f"W katalogu brakuje pliku lang/{language}/dialog.tlk.")
    key_path = game_root / "chitin.key"
    if not key_path.is_file():
        raise HTTPException(status_code=400, detail="W katalogu brakuje pliku chitin.key.")
    try:
        read_tlk(tlk_path)
        key_data = key_path.read_bytes()
        if len(key_data) < 24 or key_data[:8] != b"KEY V1  ":
            raise ValueError("Nieobsługiwany lub uszkodzony plik KEY.")
        bif_count, resource_count, bif_offset, resource_offset = struct.unpack_from("<IIII", key_data, 8)
        if bif_offset + bif_count * 12 > len(key_data) or resource_offset + resource_count * 14 > len(key_data):
            raise ValueError("Nieprawidłowe offsety w pliku KEY.")
    except (OSError, ValueError, struct.error) as error:
        raise HTTPException(
            status_code=400,
            detail="Pliki dialogowe gry TLK lub KEY są uszkodzone albo mają nieobsługiwany format.",
        ) from error
    return game_root


def replace_game_root_in_config(config_text: str, game_root: Path) -> str:
    lines = config_text.splitlines(keepends=True)
    game_section_start = next((index for index, line in enumerate(lines) if line.strip() == "[game]"), None)
    root_line = f"root = {json.dumps(game_root.as_posix(), ensure_ascii=False)}\n"
    if game_section_start is None:
        separator = "" if not config_text or config_text.endswith(("\n", "\r")) else "\n"
        return f"{config_text}{separator}\n[game]\n{root_line}"
    section_end = next(
        (index for index in range(game_section_start + 1, len(lines)) if re.match(r"^\s*\[", lines[index])),
        len(lines),
    )
    root_index = next(
        (index for index in range(game_section_start + 1, section_end) if re.match(r"^\s*root\s*=", lines[index])),
        None,
    )
    if root_index is not None:
        line_ending = "\r\n" if lines[root_index].endswith("\r\n") else "\n"
        lines[root_index] = root_line.rstrip("\n") + line_ending
    else:
        lines.insert(game_section_start + 1, root_line)
    return "".join(lines)


def replace_models_root_in_config(config_text: str, models_root: Path) -> str:
    lines = config_text.splitlines(keepends=True)
    paths_section = next(
        (index for index, line in enumerate(lines) if re.match(r"^\s*\[paths\]\s*(?:#.*)?(?:\r?\n)?$", line)),
        None,
    )
    root_line = f"models = {json.dumps(models_root.as_posix(), ensure_ascii=False)}\n"
    if paths_section is None:
        separator = "" if not config_text or config_text.endswith(("\n", "\r")) else "\n"
        return f"{config_text}{separator}\n[paths]\n{root_line}"
    section_end = next(
        (index for index in range(paths_section + 1, len(lines)) if re.match(r"^\s*\[", lines[index])),
        len(lines),
    )
    root_index = next(
        (index for index in range(paths_section + 1, section_end) if re.match(r"^\s*models\s*=", lines[index])),
        None,
    )
    if root_index is not None:
        line_ending = "\r\n" if lines[root_index].endswith("\r\n") else "\n"
        lines[root_index] = root_line.rstrip("\n") + line_ending
    else:
        lines.insert(paths_section + 1, root_line)
    return "".join(lines)


def write_local_game_root(config_path: Path, workspace_root: Path, game_root: Path) -> None:
    if not config_path.is_file():
        raise HTTPException(status_code=409, detail="Brak config/local.toml. Uruchom ponownie kreator pierwszego uruchomienia.")
    try:
        config_text = config_path.read_text(encoding="utf-8")
        updated_text = replace_game_root_in_config(config_text, game_root)
        _replace_local_config(config_path, workspace_root, updated_text, "local.toml.bak", ".local-")
    except HTTPException:
        raise
    except OSError as error:
        raise HTTPException(status_code=500, detail="Nie udało się bezpiecznie zapisać lokalnej konfiguracji gry.") from error


def write_local_models_root(config_path: Path, workspace_root: Path, models_root: Path) -> None:
    if not config_path.is_file():
        raise HTTPException(status_code=409, detail="Brakuje lokalnej konfiguracji config/local.toml.")
    try:
        updated_text = replace_models_root_in_config(config_path.read_text(encoding="utf-8"), models_root)
        tomllib.loads(updated_text)
        _replace_local_config(config_path, workspace_root, updated_text, "local-models.toml.bak", ".local-models-")
    except tomllib.TOMLDecodeError as error:
        raise HTTPException(status_code=409, detail="Lokalna konfiguracja jest nieprawidłowym TOML; lokalizacja modeli nie została zapisana.") from error
    except HTTPException:
        raise
    except OSError as error:
        raise HTTPException(status_code=500, detail="Nie udało się bezpiecznie zapisać lokalizacji modeli.") from error


def _replace_local_config(
    config_path: Path, workspace_root: Path, content: str, backup_name: str, temporary_prefix: str,
) -> None:
    backup_directory = Path(tempfile.gettempdir()) / "planescape-voice-studio" / hashlib.sha256(
        str(workspace_root).encode("utf-8"),
    ).hexdigest()[:12]
    backup_directory.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        shutil.copy2(config_path, backup_directory / backup_name)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", newline="", dir=config_path.parent,
            prefix=temporary_prefix, suffix=".toml.tmp", delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, config_path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
