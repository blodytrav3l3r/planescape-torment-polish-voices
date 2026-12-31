"""Run the optional Rust reader for installed Planescape game resources."""

from __future__ import annotations

import json
import os
import platform
import subprocess
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_PLATFORM_NAME = {
    ("Windows", "AMD64"): "windows-x86_64",
    ("Linux", "x86_64"): "linux-x86_64",
    ("Darwin", "arm64"): "macos-arm64",
    ("Darwin", "x86_64"): "macos-x86_64",
}.get((platform.system(), platform.machine()), "")
_BINARY_NAME = "pst-game-resources.exe" if os.name == "nt" else "pst-game-resources"
_BUNDLED_BINARY = PROJECT_ROOT / "rust" / "pst_game_resources" / "bin" / _PLATFORM_NAME / _BINARY_NAME
_LOCAL_BINARY = PROJECT_ROOT / "rust" / "pst_game_resources" / "target" / "release" / _BINARY_NAME
NATIVE_BINARY = _BUNDLED_BINARY if _PLATFORM_NAME and _BUNDLED_BINARY.is_file() else _LOCAL_BINARY


def run_native(operation: str, game_root: Path, *arguments: str) -> Any | None:
    """Return parsed native output, or None when the optional binary is absent."""
    if not NATIVE_BINARY.is_file():
        return None
    try:
        result = subprocess.run(
            [str(NATIVE_BINARY), operation, str(game_root.resolve()), *arguments],
            capture_output=True,
            check=True,
            encoding="utf-8",
            timeout=60,
        )
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError, json.JSONDecodeError) as error:
        details = getattr(error, "stderr", None) or str(error)
        raise RuntimeError(f"Nie udało się odczytać zasobów gry parserem Rust: {details}") from error


def native_resource_records(game_root: Path, resource_type: int, signature: bytes) -> list[tuple[str, bytes]] | None:
    """Read KEY/BIFF records natively, leaving resource interpretation to Python."""
    records = run_native("resources", game_root, str(resource_type), signature.hex())
    if records is None:
        return None
    if not isinstance(records, list):
        raise RuntimeError("Parser Rust zwrócił nieprawidłową listę zasobów gry.")
    try:
        return [(record["resref"], bytes.fromhex(record["data_hex"])) for record in records]
    except (KeyError, TypeError, ValueError) as error:
        raise RuntimeError("Parser Rust zwrócił nieprawidłowy rekord zasobu gry.") from error
