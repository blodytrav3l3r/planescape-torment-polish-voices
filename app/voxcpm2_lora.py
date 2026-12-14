"""Safe storage and validation for VoxCPM2 LoRA inference adapters."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import struct
import uuid
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from app.omnivoice_model import _directory_size, _has_reparse_point


VOXCPM2_REPOSITORY = "openbmb/VoxCPM2"
VOXCPM2_LORA_MAX_BYTES = 512 * 1024 * 1024
VOXCPM2_LORA_REQUIRED_CONFIG = "lora_config.json"
VOXCPM2_LORA_WEIGHT_FILES = ("lora_weights.safetensors", "lora_weights.ckpt")
VOXCPM2_ADAPTER_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_CONFIG_SIZE_LIMIT = 1024 * 1024
_MAX_ARCHIVE_ENTRIES = 2048


def inspect_voxcpm2_lora_adapter(adapter_dir: Path, managed_root: Path) -> dict[str, object]:
    root = _validated_managed_root(managed_root)
    target = adapter_dir.expanduser().absolute()
    if target.parent != root or not _valid_adapter_name(target.name):
        return {"state": "unsafe", "path": str(target), "size_bytes": 0, "error": "Adapter musi znajdować się bezpośrednio w katalogu adapterów VoxCPM2."}
    if _has_reparse_point(target):
        return {"state": "unsafe", "path": str(target), "size_bytes": 0, "error": "Katalog adaptera jest dowiązaniem lub punktem przekierowania."}
    if not target.is_dir():
        return {"state": "missing", "path": str(target), "size_bytes": 0, "error": "Brak katalogu adaptera."}
    unsafe_link = _first_reparse_point(target)
    if unsafe_link:
        return {"state": "unsafe", "path": str(target), "size_bytes": 0, "error": f"Adapter zawiera punkt przekierowania: {unsafe_link.name}."}
    try:
        config = _read_adapter_config(target / VOXCPM2_LORA_REQUIRED_CONFIG)
        weight_path = _adapter_weights(target)
        if weight_path is None:
            raise ValueError("Brak lora_weights.safetensors lub lora_weights.ckpt.")
        if weight_path.suffix == ".safetensors" and not _valid_lora_safetensors(weight_path):
            raise ValueError("Plik lora_weights.safetensors jest niekompletny lub nie zawiera wag LoRA.")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, struct.error) as error:
        return {"state": "incomplete", "path": str(target), "size_bytes": _directory_size(target), "error": str(error)}
    base_model = config.get("base_model")
    compatibility = _base_model_compatibility(base_model)
    if compatibility == "incompatible":
        return {"state": "incompatible", "compatibility": compatibility, "path": str(target), "size_bytes": _directory_size(target), "error": f"Adapter wskazuje inny model bazowy niż {VOXCPM2_REPOSITORY}."}
    return {
        "state": "ready",
        "compatibility": compatibility,
        "path": str(target),
        "size_bytes": _directory_size(target),
        "base_model": base_model,
        "weights_file": weight_path.name,
        "error": None,
    }


def import_voxcpm2_lora_archive(archive_bytes: bytes, adapter_name: str, managed_root: Path) -> dict[str, object]:
    if not _valid_adapter_name(adapter_name):
        raise ValueError("Nazwa adaptera może zawierać tylko litery, cyfry, kropki, myślniki i podkreślenia (maks. 64 znaki).")
    if not archive_bytes or len(archive_bytes) > VOXCPM2_LORA_MAX_BYTES:
        raise ValueError("Archiwum LoRA jest puste lub przekracza limit 512 MB.")
    root = _validated_managed_root(managed_root)
    target = root / adapter_name
    if target.exists():
        raise FileExistsError("Adapter o tej nazwie już istnieje.")
    entries = _read_adapter_archive(archive_bytes)
    staging = root / f".{adapter_name}.staging-{uuid.uuid4().hex}"
    root.mkdir(parents=True, exist_ok=True)
    try:
        staging.mkdir()
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            for name, entry in entries.items():
                with archive.open(entry) as source, (staging / name).open("xb") as destination:
                    _copy_archive_entry(source, destination, entry.file_size)
        _read_adapter_config(staging / VOXCPM2_LORA_REQUIRED_CONFIG)
        weights = _adapter_weights(staging)
        if weights is None:
            raise ValueError("Archiwum nie zawiera wag LoRA VoxCPM2.")
        if weights.suffix == ".safetensors" and not _valid_lora_safetensors(weights):
            raise ValueError("Wagi safetensors nie są poprawnym checkpointem LoRA.")
        if _base_model_compatibility(_read_adapter_config(staging / VOXCPM2_LORA_REQUIRED_CONFIG).get("base_model")) == "incompatible":
            raise ValueError(f"Adapter nie jest przeznaczony dla {VOXCPM2_REPOSITORY}.")
        os.replace(staging, target)
    except (zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as error:
        raise ValueError("Nie udało się bezpiecznie rozpakować archiwum adaptera VoxCPM2.") from error
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return inspect_voxcpm2_lora_adapter(target, root)


def remove_voxcpm2_lora_adapter(adapter_dir: Path, managed_root: Path) -> int:
    root = _validated_managed_root(managed_root)
    target = adapter_dir.expanduser().absolute()
    if target.parent != root or not _valid_adapter_name(target.name) or target == root:
        raise ValueError("Można usuwać wyłącznie adapter z bezpośredniego katalogu VoxCPM2.")
    if _has_reparse_point(target):
        raise ValueError("Katalog adaptera jest dowiązaniem lub punktem przekierowania; usuwanie zablokowano.")
    if not target.exists():
        return 0
    unsafe_link = _first_reparse_point(target)
    if unsafe_link:
        raise ValueError(f"Adapter zawiera punkt przekierowania: {unsafe_link.name}; usuwanie zablokowano.")
    size = _directory_size(target)
    shutil.rmtree(target)
    return size


def remove_voxcpm2_lora_adapter_store(adapter_root: Path, managed_parent: Path) -> int:
    parent = managed_parent.expanduser().absolute()
    target = adapter_root.expanduser().absolute()
    if parent != parent.resolve(strict=False) or _has_reparse_point(parent) or target != parent / "voxcpm2-adapters" or _has_reparse_point(target):
        raise ValueError("Można usuwać wyłącznie zarządzany katalog adapterów VoxCPM2.")
    if not target.exists():
        return 0
    unsafe_link = _first_reparse_point(target)
    if unsafe_link:
        raise ValueError(f"Katalog adapterów zawiera punkt przekierowania: {unsafe_link.name}.")
    size = _directory_size(target)
    shutil.rmtree(target)
    return size


def validate_voxcpm2_adapter_store(adapter_root: Path, managed_parent: Path) -> Path:
    parent = managed_parent.expanduser().absolute()
    target = adapter_root.expanduser().absolute()
    if parent != parent.resolve(strict=False) or _has_reparse_point(parent) or target != parent / "voxcpm2-adapters" or _has_reparse_point(target):
        raise ValueError("Katalog adapterów VoxCPM2 prowadzi przez dowiązanie lub znajduje się poza zarządzanym folderem.")
    target.mkdir(parents=True, exist_ok=True)
    if _has_reparse_point(target):
        raise ValueError("Katalog adapterów VoxCPM2 jest punktem przekierowania.")
    return target


def _read_adapter_archive(archive_bytes: bytes) -> dict[str, zipfile.ZipInfo]:
    try:
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            files = [entry for entry in archive.infolist() if not entry.is_dir()]
            if len(files) > _MAX_ARCHIVE_ENTRIES or sum(entry.file_size for entry in files) > VOXCPM2_LORA_MAX_BYTES:
                raise ValueError("Archiwum LoRA przekracza limit liczby plików lub rozpakowanego rozmiaru.")
            candidates: dict[str, list[zipfile.ZipInfo]] = {VOXCPM2_LORA_REQUIRED_CONFIG: []}
            candidates.update({name: [] for name in VOXCPM2_LORA_WEIGHT_FILES})
            for entry in files:
                name = entry.filename
                pure = PurePosixPath(name)
                raw_parts = name.split("/")
                if "\\" in name or pure.is_absolute() or name.startswith("/") or any(part in {"", ".", ".."} for part in raw_parts) or (raw_parts and ":" in raw_parts[0]):
                    raise ValueError("Archiwum LoRA zawiera niebezpieczną ścieżkę.")
                mode = entry.external_attr >> 16
                if mode & 0o170000 == 0o120000:
                    raise ValueError("Archiwum LoRA zawiera dowiązanie symboliczne.")
                if pure.name in candidates:
                    candidates[pure.name].append(entry)
            if len(candidates[VOXCPM2_LORA_REQUIRED_CONFIG]) != 1:
                raise ValueError("Archiwum musi zawierać dokładnie jeden lora_config.json.")
            weight_matches = [name for name in VOXCPM2_LORA_WEIGHT_FILES if len(candidates[name]) == 1]
            if len(weight_matches) != 1 or any(len(candidates[name]) > 1 for name in VOXCPM2_LORA_WEIGHT_FILES):
                raise ValueError("Archiwum musi zawierać dokładnie jeden lora_weights.safetensors lub lora_weights.ckpt.")
            selected = weight_matches[0]
            return {VOXCPM2_LORA_REQUIRED_CONFIG: candidates[VOXCPM2_LORA_REQUIRED_CONFIG][0], selected: candidates[selected][0]}
    except (zipfile.BadZipFile, RuntimeError, EOFError) as error:
        raise ValueError("Plik nie jest poprawnym archiwum ZIP adaptera VoxCPM2.") from error


def _read_adapter_config(path: Path) -> dict[str, object]:
    if not path.is_file() or path.stat().st_size > _CONFIG_SIZE_LIMIT:
        raise ValueError("Brak lora_config.json albo konfiguracja przekracza limit 1 MB.")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("lora_config.json musi zawierać obiekt JSON.")
    config = value.get("lora_config")
    if not isinstance(config, dict):
        raise ValueError("lora_config.json nie zawiera konfiguracji LoRA.")
    if not any(config.get(flag) is True for flag in ("enable_lm", "enable_dit", "enable_proj")):
        raise ValueError("Konfiguracja LoRA nie włącza żadnej części modelu.")
    rank = config.get("r")
    alpha = config.get("alpha")
    if isinstance(rank, bool) or not isinstance(rank, int) or not 1 <= rank <= 256:
        raise ValueError("Nieprawidłowy parametr rank LoRA (r).")
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0 < alpha <= 4096:
        raise ValueError("Nieprawidłowy parametr alpha LoRA.")
    dropout = config.get("dropout", 0.0)
    if isinstance(dropout, bool) or not isinstance(dropout, (int, float)) or not 0 <= dropout < 1:
        raise ValueError("Nieprawidłowy parametr dropout LoRA.")
    base = value.get("base_model")
    if base is not None and not isinstance(base, str):
        raise ValueError("Pole base_model musi być tekstem.")
    return value


def _copy_archive_entry(source: BinaryIO, destination: BinaryIO, expected_size: int) -> None:
    copied = 0
    while True:
        chunk = source.read(min(1024 * 1024, expected_size - copied + 1))
        if not chunk:
            break
        copied += len(chunk)
        if copied > expected_size or copied > VOXCPM2_LORA_MAX_BYTES:
            raise ValueError("Rozpakowany plik adaptera przekracza zadeklarowany rozmiar lub limit 512 MB.")
        destination.write(chunk)
    if copied != expected_size:
        raise ValueError("Rozmiar pliku adaptera po rozpakowaniu nie zgadza się z archiwum.")


def _adapter_weights(adapter_dir: Path) -> Path | None:
    for name in VOXCPM2_LORA_WEIGHT_FILES:
        path = adapter_dir / name
        if path.is_file():
            return path
    return None


def _valid_lora_safetensors(path: Path) -> bool:
    try:
        size = path.stat().st_size
        with path.open("rb") as stream:
            prefix = stream.read(8)
            if len(prefix) != 8:
                return False
            header_size = struct.unpack("<Q", prefix)[0]
            if header_size < 2 or header_size > min(32 * 1024 * 1024, size - 8):
                return False
            header = json.loads(stream.read(header_size).decode("utf-8"))
        payload_size = size - 8 - header_size
        tensors = [(name, item) for name, item in header.items() if name != "__metadata__"]
        if not tensors or not any("lora_" in name.casefold() for name, _ in tensors):
            return False
        return all(
            isinstance(item, dict)
            and isinstance(item.get("data_offsets"), list)
            and len(item["data_offsets"]) == 2
            and 0 <= int(item["data_offsets"][0]) < int(item["data_offsets"][1]) <= payload_size
            for _, item in tensors
        )
    except (OSError, ValueError, TypeError, UnicodeError, json.JSONDecodeError, struct.error):
        return False


def _base_model_compatibility(base_model: object) -> str:
    if not isinstance(base_model, str) or not base_model.strip():
        return "unverified"
    normalized = base_model.replace("\\", "/").rstrip("/").casefold()
    if normalized == VOXCPM2_REPOSITORY.casefold() or "voxcpm2" in normalized:
        return "verified"
    if any(marker in normalized for marker in ("voxcpm1.5", "voxcpm-0.5b", "voxcpm-0.5", "omnivoice")):
        return "incompatible"
    return "unverified"


def _valid_adapter_name(value: str) -> bool:
    return value not in {".", ".."} and bool(VOXCPM2_ADAPTER_NAME_PATTERN.fullmatch(value))


def _validated_managed_root(managed_root: Path) -> Path:
    root = managed_root.expanduser().absolute()
    if _has_reparse_point(root) or root != root.resolve(strict=False):
        raise ValueError("Katalog adapterów VoxCPM2 prowadzi przez dowiązanie lub punkt przekierowania.")
    return root


def _first_reparse_point(directory: Path) -> Path | None:
    return next((Path(parent) / name for parent, directories, files in os.walk(directory, followlinks=False) for name in (*directories, *files) if _has_reparse_point(Path(parent) / name)), None)
