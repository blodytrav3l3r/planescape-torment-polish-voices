"""Local OmniVoice model files and lifecycle safety helpers."""

from __future__ import annotations

import shutil
import json
import os
import re
import struct
import zipfile
import io
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


OMNIVOICE_REPOSITORY = "k2-fsa/OmniVoice"
OMNIVOICE_REVISION = "3fc979d1cd72492cd679c5ac2611e0d7ac047ba1"
REQUIRED_FILES = (
    "config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
)
LORA_REQUIRED_FILES = ("adapter_config.json", "adapter_model.safetensors")
LORA_ARCHIVE_MAX_BYTES = 128 * 1024 * 1024
LORA_ADAPTER_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")


@dataclass(frozen=True)
class ModelInspection:
    state: str
    path: str
    revision: str
    size_bytes: int
    missing: tuple[str, ...]
    error: str | None = None


def inspect_lora_adapter(adapter_dir: Path, managed_root: Path, base_model: str = OMNIVOICE_REPOSITORY) -> dict[str, object]:
    root = _validated_managed_root(managed_root)
    target = adapter_dir.expanduser().absolute()
    if target.parent != root or not _valid_adapter_name(target.name):
        return {"state": "unsafe", "path": str(target), "size_bytes": 0, "error": "Adapter musi znajdować się bezpośrednio w zarządzanym katalogu OmniVoice."}
    if _has_reparse_point(target):
        return {"state": "unsafe", "path": str(target), "size_bytes": 0, "error": "Katalog adaptera jest dowiązaniem lub punktem przekierowania."}
    if not target.is_dir():
        return {"state": "missing", "path": str(target), "size_bytes": 0, "error": "Brak katalogu adaptera."}
    unsafe_link = next((Path(parent) / name for parent, directories, files in os.walk(target, followlinks=False) for name in (*directories, *files) if _has_reparse_point(Path(parent) / name)), None)
    if unsafe_link:
        return {"state": "unsafe", "path": str(target), "size_bytes": 0, "error": f"Adapter zawiera punkt przekierowania: {unsafe_link.name}."}
    missing = [name for name in LORA_REQUIRED_FILES if not (target / name).is_file()]
    config: dict[str, object] = {}
    if not missing:
        try:
            value = json.loads((target / "adapter_config.json").read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                raise ValueError("Konfiguracja adaptera musi być obiektem JSON.")
            config = value
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
            return {"state": "incomplete", "path": str(target), "size_bytes": 0, "error": f"Nieprawidłowy adapter_config.json: {error}"}
    base = config.get("base_model_name_or_path")
    base_label = str(base or "").casefold()
    compatible_base = any(marker in base_label for marker in ("omnivoice", "qwen3"))
    if base and not compatible_base:
        return {"state": "incompatible", "compatibility": "incompatible", "path": str(target), "size_bytes": _directory_size(target), "error": f"Adapter wskazuje nieznany model bazowy: {base}. Wymagany jest OmniVoice/Qwen3."}
    weights = target / "adapter_model.safetensors"
    if weights.is_file() and not _valid_safetensors_header(weights):
        missing.append("adapter_model.safetensors (plik uszkodzony lub niekompletny)")
    state = "incomplete" if missing else "ready"
    return {
        "state": state,
        "compatibility": "verified" if compatible_base else "unverified",
        "path": str(target),
        "size_bytes": _directory_size(target),
        "missing": missing,
        "error": ", ".join(missing) if missing else None,
    }


def import_lora_adapter_archive(archive_bytes: bytes, adapter_name: str, managed_root: Path, _base_model_dir: Path | None = None) -> dict[str, object]:
    if not _valid_adapter_name(adapter_name):
        raise ValueError("Nazwa adaptera może zawierać tylko litery, cyfry, kropki, myślniki i podkreślenia (maks. 64 znaki).")
    if not archive_bytes or len(archive_bytes) > LORA_ARCHIVE_MAX_BYTES:
        raise ValueError("Archiwum adaptera jest puste lub przekracza limit 128 MB.")
    root = _validated_managed_root(managed_root)
    target = root / adapter_name
    if target.exists():
        raise FileExistsError("Adapter o tej nazwie już istnieje.")
    staging = root / f"{adapter_name}-staging-{uuid.uuid4().hex}"
    root.mkdir(parents=True, exist_ok=True)
    try:
        entries = _read_lora_archive(archive_bytes)
        staging.mkdir()
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            for filename, entry in entries.items():
                with archive.open(entry) as source, (staging / filename).open("xb") as destination:
                    shutil.copyfileobj(source, destination, length=1024 * 1024)
        inspection = inspect_lora_adapter(staging, root)
        if inspection["state"] != "ready":
            raise ValueError(str(inspection.get("error") or "Adapter LoRA nie przeszedł walidacji."))
        os.replace(staging, target)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return inspect_lora_adapter(target, root)


def remove_lora_adapter(adapter_dir: Path, managed_root: Path) -> int:
    root = _validated_managed_root(managed_root)
    target = adapter_dir.expanduser().absolute()
    if target.parent != root or not _valid_adapter_name(target.name) or target == root:
        raise ValueError("Można usuwać wyłącznie adapter z bezpośredniego katalogu zarządzanego OmniVoice.")
    if _has_reparse_point(target):
        raise ValueError("Katalog adaptera jest dowiązaniem lub punktem przekierowania; usuwanie zablokowano.")
    if target.exists():
        unsafe_link = next((Path(parent) / name for parent, directories, files in os.walk(target, followlinks=False) for name in (*directories, *files) if _has_reparse_point(Path(parent) / name)), None)
        if unsafe_link:
            raise ValueError(f"Adapter zawiera punkt przekierowania: {unsafe_link.name}; usuwanie zablokowano.")
        size = _directory_size(target)
        shutil.rmtree(target)
        return size
    return 0


def remove_lora_adapter_store(adapter_root: Path, managed_parent: Path) -> int:
    target = validate_lora_adapter_store_removal(adapter_root, managed_parent)
    if not target.exists():
        return 0
    size = _directory_size(target)
    shutil.rmtree(target)
    return size


def validate_lora_adapter_store_removal(adapter_root: Path, managed_parent: Path) -> Path:
    parent = managed_parent.expanduser().absolute()
    if parent != parent.resolve(strict=False) or _has_reparse_point(parent):
        raise ValueError("Katalog zarządzany prowadzi przez dowiązanie; usuwanie zablokowano.")
    target = adapter_root.expanduser().absolute()
    if target != parent / "omnivoice-adapters" or _has_reparse_point(target):
        raise ValueError("Można usuwać wyłącznie zarządzany katalog adapterów OmniVoice.")
    if target.exists():
        unsafe_link = next((Path(directory) / name for directory, folders, files in os.walk(target, followlinks=False) for name in (*folders, *files) if _has_reparse_point(Path(directory) / name)), None)
        if unsafe_link:
            raise ValueError(f"Katalog adapterów zawiera punkt przekierowania: {unsafe_link.name}.")
    return target


def validate_lora_adapter_store(adapter_root: Path, managed_parent: Path) -> Path:
    parent = managed_parent.expanduser().absolute()
    target = adapter_root.expanduser().absolute()
    if parent != parent.resolve(strict=False) or _has_reparse_point(parent) or target != parent / "omnivoice-adapters" or _has_reparse_point(target):
        raise ValueError("Katalog adapterów prowadzi przez dowiązanie lub znajduje się poza zarządzanym folderem.")
    target.mkdir(parents=True, exist_ok=True)
    if _has_reparse_point(target):
        raise ValueError("Katalog adapterów jest punktem przekierowania.")
    return target


def _read_lora_archive(archive_bytes: bytes) -> dict[str, zipfile.ZipInfo]:
    try:
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            files = [entry for entry in archive.infolist() if not entry.is_dir()]
            if len(files) > 1024 or sum(entry.file_size for entry in files) > LORA_ARCHIVE_MAX_BYTES:
                raise ValueError("Archiwum adaptera przekracza limit rozpakowanego rozmiaru.")
            candidates: dict[str, list[zipfile.ZipInfo]] = {name: [] for name in LORA_REQUIRED_FILES}
            for entry in files:
                name = entry.filename
                pure = PurePosixPath(name)
                raw_parts = name.split("/")
                if "\\" in name or pure.is_absolute() or name.startswith("/") or any(part in {"", ".", ".."} for part in raw_parts) or (raw_parts and ":" in raw_parts[0]):
                    raise ValueError("Archiwum adaptera zawiera niebezpieczną ścieżkę.")
                mode = entry.external_attr >> 16
                if mode & 0o170000 == 0o120000:
                    raise ValueError("Archiwum adaptera zawiera dowiązanie symboliczne.")
                if pure.name in candidates:
                    candidates[pure.name].append(entry)
            if any(len(entries) != 1 for entries in candidates.values()):
                raise ValueError("Archiwum musi zawierać dokładnie jeden adapter_config.json i adapter_model.safetensors.")
            return {filename: entries[0] for filename, entries in candidates.items()}
    except zipfile.BadZipFile as error:
        raise ValueError("Plik nie jest poprawnym archiwum ZIP adaptera.") from error


def _valid_adapter_name(value: str) -> bool:
    return value not in {".", ".."} and bool(LORA_ADAPTER_NAME_PATTERN.fullmatch(value))


def _validated_managed_root(managed_root: Path) -> Path:
    root = managed_root.expanduser().absolute()
    if _has_reparse_point(root) or root != root.resolve(strict=False):
        raise ValueError("Katalog adapterów prowadzi przez dowiązanie lub punkt przekierowania.")
    return root


def _directory_size(directory: Path) -> int:
    return sum(path.stat().st_size for path in directory.rglob("*") if path.is_file() and not path.is_symlink())


def inspect_model(model_dir: Path, revision: str = OMNIVOICE_REVISION) -> ModelInspection:
    path = model_dir.expanduser().absolute()
    if _has_reparse_point(path):
        return ModelInspection("unsafe", str(path), revision, 0, (), "Katalog modelu jest dowiązaniem symbolicznym lub punktem przekierowania.")
    if not path.exists():
        return ModelInspection("missing", str(path), revision, 0, REQUIRED_FILES + ("audio_tokenizer/",))
    if path.is_dir() and not any(path.iterdir()):
        return ModelInspection("missing", str(path), revision, 0, REQUIRED_FILES + ("audio_tokenizer/ (brak plików tokenizera audio)",))
    unsafe_link = next((Path(parent) / name for parent, directories, files in os.walk(path, followlinks=False) for name in (*directories, *files) if _has_reparse_point(Path(parent) / name)), None)
    if unsafe_link:
        return ModelInspection("unsafe", str(path), revision, 0, (), f"Model zawiera dowiązanie poza kontrolowanym katalogiem: {unsafe_link.name}.")
    missing = tuple(name for name in REQUIRED_FILES if not (path / name).is_file())
    for file_path in path.rglob("*"):
        if not file_path.is_file():
            continue
        relative = file_path.relative_to(path).as_posix()
        if file_path.suffix.lower() == ".json":
            try:
                json.loads(file_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                missing += (f"{relative} (uszkodzony JSON)",)
        if file_path.suffix.lower() == ".safetensors" and not _valid_safetensors_header(file_path):
            missing += (f"{relative} (uszkodzony lub niekompletny plik)",)
    tokenizer_dir = path / "audio_tokenizer"
    if not tokenizer_dir.is_dir() or not any(tokenizer_dir.iterdir()):
        missing += ("audio_tokenizer/ (brak plików tokenizera audio)",)
    size_bytes = sum(item.stat().st_size for item in path.rglob("*") if item.is_file() and not item.is_symlink())
    if missing:
        return ModelInspection("incomplete", str(path), revision, size_bytes, missing)
    return ModelInspection("ready", str(path), revision, size_bytes, ())


def _valid_safetensors_header(path: Path) -> bool:
    try:
        file_size = path.stat().st_size
        with path.open("rb") as stream:
            prefix = stream.read(8)
            if len(prefix) != 8:
                return False
            header_size = struct.unpack("<Q", prefix)[0]
            if header_size < 2 or header_size > min(32 * 1024 * 1024, file_size - 8):
                return False
            header = json.loads(stream.read(header_size).decode("utf-8"))
        tensors = [item for name, item in header.items() if name != "__metadata__"]
        payload_size = file_size - 8 - header_size
        return bool(tensors) and all(
            isinstance(item, dict)
            and isinstance(item.get("data_offsets"), list)
            and len(item["data_offsets"]) == 2
            and 0 <= int(item["data_offsets"][0]) <= int(item["data_offsets"][1]) <= payload_size
            for item in tensors
        )
    except (OSError, ValueError, TypeError, UnicodeError, json.JSONDecodeError, struct.error):
        return False


def validate_removal_target(model_dir: Path, managed_root: Path) -> Path:
    managed_path = managed_root.expanduser().absolute()
    resolved_managed_path = managed_path.resolve(strict=False)
    if managed_path != resolved_managed_path or _has_reparse_point(managed_path):
        raise ValueError("Katalog zarządzany prowadzi przez dowiązanie; usuwanie zablokowano.")
    expected = resolved_managed_path / "omnivoice"
    target = model_dir.expanduser().absolute()
    if target != expected:
        raise ValueError("Można usuwać wyłącznie zarządzany katalog models/tts/omnivoice.")
    if _has_reparse_point(target):
        raise ValueError("Katalog modelu jest dowiązaniem lub punktem przekierowania; usuwanie zablokowano.")
    if target.exists():
        for item in target.rglob("*"):
            if _has_reparse_point(item):
                raise ValueError(f"Katalog modelu zawiera punkt przekierowania: {item.name}. Usuń go ręcznie po sprawdzeniu.")
    return target


def validate_staging_target(staging_dir: Path, managed_root: Path) -> Path:
    managed_path = managed_root.expanduser().absolute()
    if managed_path != managed_path.resolve(strict=False) or _has_reparse_point(managed_path):
        raise ValueError("Katalog zarządzany prowadzi przez dowiązanie; pobieranie zablokowano.")
    expected = managed_path / ".omnivoice-download"
    target = staging_dir.expanduser().absolute()
    if target != expected or _has_reparse_point(target):
        raise ValueError("Niebezpieczny katalog tymczasowy OmniVoice.")
    if target.exists():
        unsafe_link = next((Path(parent) / name for parent, directories, files in os.walk(target, followlinks=False) for name in (*directories, *files) if _has_reparse_point(Path(parent) / name)), None)
        if unsafe_link:
            raise ValueError(f"Katalog tymczasowy zawiera punkt przekierowania: {unsafe_link.name}.")
    return target


def validate_runtime_target(runtime_dir: Path, managed_root: Path, python_path: Path | None = None) -> Path:
    managed_path = managed_root.expanduser().absolute()
    if managed_path != managed_path.resolve(strict=False) or _has_reparse_point(managed_path):
        raise ValueError("Katalog zarządzanego środowiska prowadzi przez dowiązanie.")
    expected = managed_path / "omnivoice"
    target = runtime_dir.expanduser().absolute()
    if target != expected or _has_reparse_point(target):
        raise ValueError("Niebezpieczny katalog środowiska OmniVoice.")
    if python_path is not None:
        executable = python_path.expanduser().absolute()
        if executable.parent != target and target not in executable.parents:
            raise ValueError("Interpreter OmniVoice znajduje się poza zarządzanym środowiskiem.")
        path_chain = (executable, *executable.parents)
        for item in path_chain:
            if item == target or target in item.parents:
                if _has_reparse_point(item):
                    raise ValueError("Ścieżka interpretera OmniVoice zawiera dowiązanie lub punkt przekierowania.")
    return target


def remove_model_files(model_dir: Path, managed_root: Path) -> int:
    target = validate_removal_target(model_dir, managed_root)
    target = validate_removal_target(target, managed_root)
    if not target.exists():
        return 0
    size_bytes = sum(item.stat().st_size for item in target.rglob("*") if item.is_file())
    shutil.rmtree(target)
    return size_bytes


def _has_reparse_point(path: Path) -> bool:
    try:
        if path.is_symlink():
            return True
        is_junction = getattr(path, "is_junction", None)
        if is_junction is not None and is_junction():
            return True
        attributes = path.lstat().st_file_attributes
        return bool(attributes & 0x400)
    except FileNotFoundError:
        return False
    except AttributeError:
        return False
    except OSError:
        return True
