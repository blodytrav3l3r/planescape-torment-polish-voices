"""Isolated ComfyUI/PyTorch adapter for batched Drama 3 W4A8 synthesis."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import signal
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy
import soundfile

COMFYUI_REVISION = "d54bc8caa78b93b53f1c04a6e807331fa6d2922d"
DRAMA3_NODE_REVISION = "cb44d7cbbe80f51611153579df58da69ee9dc01f"
W4A8_MODEL_NAME = "drama3_w4a8experts_bf16.safetensors"
W4A8_CODEC_NAME = "drama3_codec.safetensors"
W4A8_MODEL_SIZE = 24_603_575_736
W4A8_CODEC_SIZE = 1_565_647_484
REFERENCE_AUDIO_MAX_BYTES = 128 * 1024**2
W4A8_ENGINE_ID = "drama3-w4a8"
W4A8_RESOURCE_DEFAULTS = {"vram_cache_gb": 18, "ram_budget_gb": 35, "storage_mode": "pinned_ram", "disk_cache_gb": 16,
                          "parallel_lines": 8}
# A single ComfyUI prompt keeps the shared W4A8 expert bank, codec, and voice
# references alive across four independent Generate nodes. STRREF audio stays separate.
MAX_PROMPT_LINES = 4
LOGGER = logging.getLogger(__name__)


class _ComfyPromptFailed(RuntimeError):
    """ComfyUI confirmed that a prompt reached a terminal error state."""


def normalize_w4a8_resource_settings(values: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(values, dict) or set(values) - set(W4A8_RESOURCE_DEFAULTS):
        raise ValueError("Nieznane ustawienie zasobów W4A8.")
    settings = {**W4A8_RESOURCE_DEFAULTS, **values}
    storage_mode = "pageable_ram" if settings["storage_mode"] == "disk_mmap" else settings["storage_mode"]
    if "parallel_lines" not in values and storage_mode != "pinned_ram":
        settings["parallel_lines"] = 1
    if not isinstance(storage_mode, str) or storage_mode not in {"pinned_ram", "pageable_ram", "disk_cache"}:
        raise ValueError("storage_mode musi mieć wartość pinned_ram, pageable_ram albo disk_cache.")
    for key, low, high in (("vram_cache_gb", 0, 18), ("ram_budget_gb", 16, 128), ("disk_cache_gb", 1, 16)):
        value = settings[key]
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"{key} musi być liczbą całkowitą z zakresu {low}–{high} GB.")
    parallel_lines = settings["parallel_lines"]
    if isinstance(parallel_lines, bool) or not isinstance(parallel_lines, int) or parallel_lines not in {1, 2, 4, 8}:
        raise ValueError("parallel_lines musi mieć wartość 1, 2, 4 albo 8.")
    if parallel_lines > 1 and storage_mode != "pinned_ram":
        raise ValueError("Równoległe dekodowanie wymaga przypiętych ekspertów w RAM.")
    return {**settings, "storage_mode": storage_mode}


def w4a8_paths(root: Path) -> dict[str, Path]:
    comfy = root / ".tools" / "drama3-pytorch-bench" / "ComfyUI"
    model_root = _configured_model_root(root, comfy)
    return {
        "comfy": comfy,
        "python": comfy / ".venv" / "Scripts" / "python.exe",
        "model_root": model_root,
        "model": model_root / "models" / "diffusion_models" / W4A8_MODEL_NAME,
        "codec": model_root / "models" / "vae" / W4A8_CODEC_NAME,
        "nodes": comfy / "custom_nodes" / "ComfyUI-Drama3",
        "extra_model_paths_config": comfy / "w4a8_extra_model_paths.yaml",
    }


def _configured_model_root(root: Path, comfy: Path) -> Path:
    location_path = root / ".tools" / "drama3-pytorch-bench" / "w4a8-location.json"
    if not _path_chain_is_safe(root, location_path):
        raise ValueError("Niebezpieczna ścieżka konfiguracji lokalizacji wag W4A8.")
    if not location_path.exists():
        return comfy
    try:
        value = json.loads(location_path.read_text(encoding="utf-8"))["model_root"]
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Niepoprawna ścieżka katalogu modelu W4A8.")
        model_root = Path(value).expanduser().absolute()
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise ValueError("Nie można odczytać zapisanej lokalizacji modelu W4A8.") from error
    if not model_root.is_absolute() or _has_redirect(model_root):
        raise ValueError("Zapisany katalog modelu W4A8 jest niebezpieczny.")
    return model_root


def move_w4a8_models(root: Path, destination_root: Path, progress: Any = None) -> dict[str, Any]:
    """Copy and verify the W4A8 pair, switch its root, then remove original files."""
    paths = w4a8_paths(root)
    requested_destination = destination_root.expanduser().absolute()
    if (not requested_destination.exists() or not requested_destination.is_dir()
            or not _path_chain_is_safe(Path(requested_destination.anchor), requested_destination)):
        raise ValueError("Wskaż istniejący folder docelowy bez dowiązań i punktów przekierowania.")
    destination = requested_destination.resolve(strict=True)
    if destination.resolve() == paths["model_root"].resolve():
        raise ValueError("Wybrany folder jest już bieżącą lokalizacją modelu W4A8.")
    sources = (paths["model"], paths["codec"])
    expected_sizes = (W4A8_MODEL_SIZE, W4A8_CODEC_SIZE)
    for source, expected_size in zip(sources, expected_sizes, strict=True):
        if (not _path_chain_is_safe(paths["model_root"], source) or not source.is_file()
                or source.stat().st_size != expected_size):
            raise ValueError(f"Brakuje kompletnego, zweryfikowanego pliku W4A8: {source}.")
    required_bytes = sum(expected_sizes)
    if shutil.disk_usage(destination).free < required_bytes:
        raise ValueError(f"Za mało wolnego miejsca. Wymagane co najmniej {required_bytes} bajtów.")

    targets = (
        destination / "models" / "diffusion_models" / W4A8_MODEL_NAME,
        destination / "models" / "vae" / W4A8_CODEC_NAME,
    )
    if any(not _path_chain_is_safe(destination, target) or target.exists() for target in targets):
        raise FileExistsError("W folderze docelowym istnieje już plik modelu lub kodeka. Niczego nie nadpisano.")
    created: list[Path] = []
    temporary: list[Path] = []
    verified_source_bytes = 0
    copied_bytes = 0
    try:
        for source, target, expected_size in zip(sources, targets, expected_sizes, strict=True):
            target.parent.mkdir(parents=True, exist_ok=True)
            if not _path_chain_is_safe(destination, target):
                raise ValueError("Katalog docelowy zawiera dowiązanie lub punkt przekierowania.")
            temp_target = target.with_name(target.name + ".move-part")
            if temp_target.exists() or _has_redirect(temp_target):
                raise FileExistsError(f"Istnieje plik tymczasowy o tej nazwie: {temp_target}.")
            temporary.append(temp_target)
            if progress:
                progress("verifying", verified_source_bytes, required_bytes, source.name)
            source_digest = _sha256_file(
                source,
                progress=(lambda completed, source=source: progress(
                    "verifying", verified_source_bytes + completed, required_bytes, source.name
                )) if progress else None,
            )
            verified_source_bytes += expected_size
            digest = hashlib.sha256()
            copied = 0
            if progress:
                progress("copying", copied_bytes, required_bytes, source.name)
            with source.open("rb") as source_file, temp_target.open("xb") as target_file:
                while chunk := source_file.read(8 * 1024 * 1024):
                    target_file.write(chunk)
                    digest.update(chunk)
                    copied += len(chunk)
                    if progress:
                        progress("copying", copied_bytes + copied, required_bytes, source.name)
                target_file.flush()
                os.fsync(target_file.fileno())
            if copied != expected_size:
                raise OSError(f"Kopia pliku ma nieprawidłowy rozmiar: {source.name}.")
            if temp_target.stat().st_size != expected_size or digest.digest() != source_digest:
                raise OSError(f"Weryfikacja SHA-256 kopii nie powiodła się: {source.name}.")
            _commit_file_no_replace(temp_target, target)
            temporary.remove(temp_target)
            created.append(target)
            copied_bytes += expected_size
        if progress:
            progress("configuring", required_bytes, required_bytes, "")
        _write_location_config(root, destination)
    except (OSError, ValueError):
        for path in (*temporary, *created):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                LOGGER.exception("Nie udało się wycofać częściowej kopii W4A8: %s", path)
        raise

    cleanup_errors = []
    for source in sources:
        try:
            source.unlink()
        except OSError as error:
            cleanup_errors.append(str(error))
    if progress:
        progress("completed", required_bytes, required_bytes, "")
    return {
        "status": "moved" if not cleanup_errors else "copied",
        "path": str(targets[0]), "codec_path": str(targets[1]),
        "model_root": str(destination), "source_cleanup_errors": cleanup_errors,
        "size_bytes": required_bytes,
    }


def _sha256_file(path: Path, progress: Any = None) -> bytes:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(8 * 1024 * 1024):
            digest.update(chunk)
            if progress:
                progress(source.tell())
    return digest.digest()


def _commit_file_no_replace(source: Path, destination: Path) -> None:
    if os.name == "nt":
        os.rename(source, destination)
        return
    os.link(source, destination)
    source.unlink()


def _write_location_config(root: Path, model_root: Path) -> None:
    location_path = root / ".tools" / "drama3-pytorch-bench" / "w4a8-location.json"
    if not _path_chain_is_safe(root, location_path):
        raise ValueError("Katalog ustawień W4A8 zawiera dowiązanie lub punkt przekierowania.")
    location_path.parent.mkdir(parents=True, exist_ok=True)
    if not _path_chain_is_safe(root, location_path):
        raise ValueError("Katalog ustawień W4A8 zawiera dowiązanie lub punkt przekierowania.")
    payload = json.dumps({"model_root": str(model_root)}, ensure_ascii=False) + "\n"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=location_path.parent,
                                     prefix=".w4a8-location-", suffix=".tmp", delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        temporary.replace(location_path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def _write_extra_model_paths_config(paths: dict[str, Path]) -> None:
    config_path = paths["extra_model_paths_config"]
    if not _path_chain_is_safe(paths["comfy"], config_path):
        raise ValueError("Niebezpieczna ścieżka konfiguracji modeli ComfyUI.")
    config_path.parent.mkdir(parents=True, exist_ok=True)
    if not _path_chain_is_safe(paths["comfy"], config_path):
        raise ValueError("Niebezpieczna ścieżka konfiguracji modeli ComfyUI.")
    marker = "# Managed by Planescape Torment Voice Studio. Do not edit.\n"
    yaml = marker + (
        "drama3_w4a8:\n"
        f"  base_path: {json.dumps(str(paths['model_root']), ensure_ascii=False)}\n"
        "  diffusion_models: models/diffusion_models\n"
        "  vae: models/vae\n"
    )
    if config_path.exists():
        if _has_redirect(config_path) or not config_path.read_text(encoding="utf-8").startswith(marker):
            raise ValueError("Plik konfiguracji ścieżek W4A8 istnieje i nie należy do aplikacji.")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=config_path.parent,
                                     prefix=".w4a8-model-paths-", suffix=".yaml.tmp", delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(yaml)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        temporary.replace(config_path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def inspect_w4a8(root: Path, loaded: bool = False, progress: Any = None) -> dict[str, Any]:
    def report(percent: int, stage: str) -> None:
        if progress:
            progress(percent, stage)

    report(4, "Odczytuję ścieżki środowiska W4A8")
    try:
        paths = w4a8_paths(root)
    except ValueError as error:
        return {
            "path": "", "state": "unsafe", "size_bytes": 0,
            "revision": f"ComfyUI {COMFYUI_REVISION} · Drama3 {DRAMA3_NODE_REVISION}",
            "runtime_ready": False, "files_ready": False, "codec_path": "",
            "runtime_path": str(root / ".tools" / "drama3-pytorch-bench" / "ComfyUI"),
            "model_root": "", "error": str(error),
        }
    state = "missing"
    size = 0
    comfy_ready = paths["python"].is_file() and (paths["comfy"] / "main.py").is_file()
    paths_safe = (
        all(_path_chain_is_safe(root, path) for path in (paths["comfy"], paths["python"], paths["nodes"]))
        and all(_path_chain_is_safe(paths["model_root"], path) for path in (paths["model"], paths["codec"]))
    )
    nodes_ready = False
    comfy_revision_ready = False
    report(10, "Sprawdzam pliki Pythona i bezpieczeństwo ścieżek")
    report(16, "Sprawdzam przypiętą rewizję ComfyUI")
    if comfy_ready and paths_safe:
        try:
            result = subprocess.run(
                ["git", "-C", str(paths["comfy"]), "rev-parse", "HEAD"],
                capture_output=True, text=True, timeout=5, check=False,
            )
            comfy_revision_ready = result.returncode == 0 and result.stdout.strip() == COMFYUI_REVISION
        except (OSError, subprocess.TimeoutExpired):
            comfy_revision_ready = False
    report(22, "Sprawdzam przypiętą rewizję węzła Drama 3")
    if comfy_ready and paths_safe and paths["nodes"].is_dir():
        try:
            result = subprocess.run(
                ["git", "-C", str(paths["nodes"]), "rev-parse", "HEAD"],
                capture_output=True, text=True, timeout=5, check=False,
            )
            nodes_ready = result.returncode == 0 and result.stdout.strip() == DRAMA3_NODE_REVISION
        except (OSError, subprocess.TimeoutExpired):
            nodes_ready = False
    report(30, "Sprawdzam zmiany w środowisku ComfyUI")
    comfy_source_clean = paths_safe and _tracked_python_source_clean(paths["comfy"])
    report(38, "Sprawdzam zmiany w węźle Drama 3")
    nodes_source_clean = paths_safe and _w4a8_disk_patch_status(paths["nodes"]) in {"clean", "installed"}
    report(46, "Sprawdzam dodatkowy kod środowiska")
    custom_comfy_clean = paths_safe and _ignored_custom_node_code_clean(paths["comfy"])
    custom_nodes_clean = paths_safe and _ignored_custom_node_code_clean(paths["nodes"])
    report(52, "Sprawdzam pliki startowe środowiska Python")
    startup_code_clean = paths_safe and _venv_startup_code_clean(paths["comfy"])
    worktrees_clean = (comfy_source_clean and nodes_source_clean and custom_comfy_clean
                       and custom_nodes_clean and startup_code_clean)
    runtime_ready = comfy_ready and comfy_revision_ready and nodes_ready and worktrees_clean
    report(58, "Sprawdzam wagi W4A8 i kodek")
    files_ready = (all(paths[key].is_file() and not _has_redirect(paths[key]) for key in ("model", "codec"))
                   and paths["model"].stat().st_size == W4A8_MODEL_SIZE
                   and paths["codec"].stat().st_size == W4A8_CODEC_SIZE)
    if files_ready:
        size = paths["model"].stat().st_size + paths["codec"].stat().st_size
    if loaded:
        state = "loaded"
    elif files_ready and runtime_ready:
        state = "ready"
    elif any(path.exists() for path in (paths["comfy"], paths["model"], paths["codec"])):
        state = "incomplete"
    report(64, "Kontrola W4A8 zakończona")
    return {
        "path": str(paths["model"]), "state": state, "size_bytes": size,
        "revision": f"ComfyUI {COMFYUI_REVISION} · Drama3 {DRAMA3_NODE_REVISION}",
        "runtime_ready": runtime_ready, "files_ready": files_ready,
        "codec_path": str(paths["codec"]), "runtime_path": str(paths["comfy"]),
        "model_root": str(paths["model_root"]),
    }


def install_w4a8_disk_patch(root: Path) -> None:
    """Install the audited W4A8 disk-cache patch into the pinned, otherwise clean Drama 3 checkout."""
    paths = w4a8_paths(root)
    nodes = paths["nodes"]
    if not _path_chain_is_safe(root, nodes) or not nodes.is_dir():
        raise ValueError("Niebezpieczna lub brakująca ścieżka węzła Drama 3.")
    revision = subprocess.run(["git", "-C", str(nodes), "rev-parse", "HEAD"], capture_output=True,
                              timeout=5, check=False)
    if revision.returncode != 0 or revision.stdout.decode("ascii", errors="replace").strip() != DRAMA3_NODE_REVISION:
        raise ValueError("Tryb dyskowy wymaga przypiętej rewizji ComfyUI-Drama3.")
    status = _w4a8_disk_patch_status(nodes)
    if status == "installed":
        return
    if status != "clean":
        raise ValueError("Węzeł Drama 3 zawiera nieznane zmiany. Nie nadpisano plików.")
    patch_path = root / "scripts" / "drama3-w4a8-patches" / "comfyui-drama3.patch"
    helper_path = root / "scripts" / "drama3-w4a8-patches" / "expert_cache.py"
    if not all(_path_chain_is_safe(root, asset) for asset in (patch_path, helper_path)):
        raise ValueError("Niebezpieczna ścieżka plików patcha W4A8.")
    patch = patch_path.read_bytes()
    helper = helper_path.read_bytes()
    checked = subprocess.run(["git", "-C", str(nodes), "apply", "--check", "--binary", "-"], input=patch,
                             capture_output=True, timeout=15, check=False)
    if checked.returncode != 0:
        raise ValueError("Patch dyskowego cache’u nie pasuje do przypiętego węzła Drama 3.")
    target = nodes / "drama3" / "expert_cache.py"
    if target.exists() or not _path_chain_is_safe(nodes, target):
        raise ValueError("Plik helpera cache’u W4A8 już istnieje lub ma niebezpieczną ścieżkę.")
    temporary_path = None
    applied = False
    try:
        with tempfile.NamedTemporaryFile("wb", dir=target.parent, prefix=".expert-cache-", suffix=".tmp",
                                         delete=False) as handle:
            temporary_path = Path(handle.name)
            handle.write(helper)
            handle.flush()
            os.fsync(handle.fileno())
        temporary_path.replace(target)
        temporary_path = None
        result = subprocess.run(["git", "-C", str(nodes), "apply", "--binary", "-"], input=patch,
                                capture_output=True, timeout=30, check=False)
        if result.returncode != 0:
            raise RuntimeError("Nie udało się zastosować patcha W4A8: " + result.stderr.decode("utf-8", errors="replace"))
        applied = True
        if _w4a8_disk_patch_status(nodes) != "installed":
            raise RuntimeError("Weryfikacja patcha W4A8 po instalacji nie powiodła się.")
    except Exception:
        if applied:
            subprocess.run(["git", "-C", str(nodes), "apply", "--reverse", "--binary", "-"], input=patch,
                           capture_output=True, timeout=30, check=False)
        target.unlink(missing_ok=True)
        raise
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _w4a8_disk_patch_status(nodes: Path) -> str:
    """Return clean/installed only when the node checkout matches the exact project patch."""
    try:
        diff = subprocess.run(["git", "-C", str(nodes), "diff", "--binary", "HEAD"], capture_output=True,
                              timeout=5, check=False)
        untracked = subprocess.run(["git", "-C", str(nodes), "ls-files", "--others", "--exclude-standard"],
                                   capture_output=True, text=True, timeout=5, check=False)
        project_root = Path(__file__).resolve().parents[1]
        patch = (project_root / "scripts" / "drama3-w4a8-patches" / "comfyui-drama3.patch").read_bytes()
        helper = (project_root / "scripts" / "drama3-w4a8-patches" / "expert_cache.py").read_bytes()
    except (OSError, subprocess.TimeoutExpired):
        return "modified"
    if diff.returncode != 0 or untracked.returncode != 0:
        return "modified"
    untracked_files = set(untracked.stdout.splitlines())
    code_files = {item for item in untracked_files
                  if Path(item).suffix.lower() in {".py", ".pyw", ".pyd", ".dll", ".exe"}}
    helper_file = nodes / "drama3" / "expert_cache.py"
    if not diff.stdout and not code_files:
        return "clean"
    if (diff.stdout == patch and code_files == {"drama3/expert_cache.py"}
            and helper_file.is_file() and not _has_redirect(helper_file) and helper_file.read_bytes() == helper):
        return "installed"
    return "modified"


def _available_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        return int(server.getsockname()[1])


def _has_redirect(path: Path) -> bool:
    try:
        return path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)())
    except OSError:
        return True


def _path_chain_is_safe(root: Path, path: Path) -> bool:
    try:
        root_path = root.absolute()
        target = path.absolute()
        target.relative_to(root_path)
    except (OSError, ValueError):
        return False
    current = Path(target.anchor)
    if _has_redirect(current):
        return False
    for part in target.parts[1:]:
        current = current / part
        if current.exists() and _has_redirect(current):
            return False
    return True


def _tracked_python_source_clean(repository: Path) -> bool:
    try:
        changes = subprocess.run(["git", "-C", str(repository), "diff", "--quiet", "HEAD", "--"],
                                 timeout=5, check=False)
        untracked = subprocess.run(["git", "-C", str(repository), "ls-files", "--others", "--exclude-standard"],
                                   capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    if changes.returncode != 0 or untracked.returncode != 0:
        return False
    return not any(Path(item).suffix.lower() in {".py", ".pyw", ".pyd", ".dll", ".exe"}
                   for item in untracked.stdout.splitlines())


def _ignored_custom_node_code_clean(repository: Path) -> bool:
    try:
        ignored = subprocess.run(
            ["git", "-C", str(repository), "ls-files", "--others", "--ignored", "--exclude-standard"],
            capture_output=True, text=True, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if ignored.returncode != 0:
        return False
    executable_suffixes = {".py", ".pyw", ".pyd", ".dll", ".exe", ".pth"}
    return not any(Path(item).parts[0].lower() != ".venv"
                   and Path(item).suffix.lower() in executable_suffixes
                   for item in ignored.stdout.splitlines())


def _venv_startup_code_clean(comfy: Path) -> bool:
    config_path = comfy / ".venv" / "pyvenv.cfg"
    try:
        config = {key.strip().lower(): value.strip().lower()
                  for line in config_path.read_text(encoding="utf-8").splitlines()
                  if "=" in line for key, value in [line.split("=", 1)]}
    except OSError:
        return False
    if config.get("include-system-site-packages") != "false":
        return False
    site_packages = comfy / ".venv" / "Lib" / "site-packages"
    if not site_packages.is_dir() or not _path_chain_is_safe(comfy, site_packages):
        return False
    allowed_pth = {
        "_virtualenv.pth": "import _virtualenv",
        "distutils-precedence.pth": "import os; var = 'SETUPTOOLS_USE_DISTUTILS'; enabled = os.environ.get(var, 'local') == 'local'; enabled and __import__('_distutils_hack').add_shim();",
    }
    try:
        startup_files = [path for path in site_packages.iterdir()
                         if path.name in {"sitecustomize.py", "usercustomize.py"}
                         or (path.suffix.lower() == ".pth" and path.name not in allowed_pth)]
        for path in site_packages.glob("*.pth"):
            if (not _path_chain_is_safe(comfy, path)
                    or path.read_text(encoding="utf-8").strip() != allowed_pth.get(path.name)):
                return False
    except OSError:
        return False
    return not startup_files


def _comfy_process_environment(comfy: Path) -> dict[str, str]:
    environment = dict(os.environ)
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE"):
        environment.pop(key, None)
    environment["PYTHONPATH"] = str(comfy.resolve())
    environment["PYTHONNOUSERSITE"] = "1"
    environment["PYTHONSAFEPATH"] = "1"
    return environment


def _isPinnedMemoryMappingError(error: Exception) -> bool:
    message = str(error).casefold()
    return "resource already mapped" in message or (
        "cumemhostalloc" in message and "failed to allocate physical memory" in message
    )


def _processExists(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        result = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=5, creationflags=flags, check=False,
        )
        return f'"{pid}"' in result.stdout
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _process_command_line(pid: int) -> str | None:
    if os.name == "nt":
        script = f"$p = Get-CimInstance Win32_Process -Filter 'ProcessId = {pid}'; if ($p) {{ $p.CommandLine }}"
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
        )
        return result.stdout if result.returncode == 0 and result.stdout.strip() else None
    command_path = Path(f"/proc/{pid}/cmdline")
    try:
        return command_path.read_bytes().replace(b"\0", b" ").decode("utf-8", errors="replace")
    except OSError:
        return None


def _processMatchesRuntime(pid: int, runtime_path: Path) -> bool | None:
    commandLine = _process_command_line(pid)
    if commandLine is None:
        return None
    commandLine = commandLine.casefold()
    return (
        str(runtime_path.resolve()).casefold() in commandLine
        and "main.py" in commandLine
        and "--port" in commandLine
    )


def _listening_process_pid(port: int) -> int | None:
    if os.name != "nt":
        return None
    script = f"Get-NetTCPConnection -State Listen -LocalPort {port} -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty OwningProcess"
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, timeout=5,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
    )
    try:
        pid = int(result.stdout.strip())
    except ValueError:
        return None
    return pid if result.returncode == 0 and pid > 0 else None


def _find_existing_runtime_processes(runtime_path: Path) -> list[tuple[int, int]] | None:
    if os.name != "nt":
        return []
    escapedPath = str(runtime_path.resolve()).replace("'", "''")
    script = (
        f"$root = '{escapedPath}'; "
        "$rows = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and "
        "$_.CommandLine.ToLower().Contains($root.ToLower()) -and $_.CommandLine -like '*main.py*' "
        "-and $_.CommandLine -like '*--port*' } | Select-Object ProcessId,CommandLine; "
        "if ($rows) { $rows | ConvertTo-Json -Compress }"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, timeout=10,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
    )
    if result.returncode != 0:
        return None
    try:
        rows = json.loads(result.stdout) if result.stdout.strip() else []
        if isinstance(rows, dict):
            rows = [rows]
        matches = []
        for row in rows:
            commandLine = str(row.get("CommandLine") or "")
            portMatch = re.search(r"--port\s+(\d{1,5})", commandLine, re.IGNORECASE)
            pid = int(row["ProcessId"])
            port = int(portMatch.group(1)) if portMatch else 0
            if pid > 0 and 1 <= port <= 65535:
                matches.append((pid, port))
        return matches
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None


def _terminate_process_tree(pid: int, *, force: bool) -> None:
    if os.name == "nt":
        command = ["taskkill", "/PID", str(pid), "/T"]
        if force:
            command.append("/F")
        subprocess.run(
            command, capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
        )
        return
    signal_number = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.killpg(pid, signal_number)
    except ProcessLookupError:
        return


def _try_lock_runtime(lock_path: Path) -> Any:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+b")
    handle.seek(0, os.SEEK_END)
    if handle.tell() == 0:
        handle.write(b"0")
        handle.flush()
    handle.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def _comfy_api_is_running(port: int) -> bool:
    try:
        request = urllib.request.Request(f"http://127.0.0.1:{port}/system_stats")
        with urllib.request.urlopen(request, timeout=1) as response:
            return response.status == 200
    except (OSError, ValueError, urllib.error.URLError):
        return False


class _AttachedComfyProcess:
    def __init__(self, pid: int, port: int, runtime_path: Path):
        self.pid = pid
        self.port = port
        self.runtime_path = runtime_path
        self._checked_at = 0.0
        self._cached_exit_code: int | None = None

    def poll(self) -> int | None:
        now = time.monotonic()
        if now - self._checked_at < 0.5:
            return self._cached_exit_code
        if _comfy_api_is_running(self.port):
            if os.name == "nt":
                listeningPid = _listening_process_pid(self.port)
                if not listeningPid or _processMatchesRuntime(listeningPid, self.runtime_path) is not True:
                    self._cached_exit_code = 1
                    self._checked_at = now
                    return self._cached_exit_code
                if _processMatchesRuntime(self.pid, self.runtime_path) is not True:
                    self.pid = listeningPid
            self._cached_exit_code = None
        elif not _processExists(self.pid):
            self._cached_exit_code = 1
        else:
            matches = _processMatchesRuntime(self.pid, self.runtime_path)
            self._cached_exit_code = 1 if matches is False else None
        self._checked_at = now
        return self._cached_exit_code

    def terminate(self) -> None:
        _terminate_process_tree(self.pid, force=False)

    def kill(self) -> None:
        _terminate_process_tree(self.pid, force=True)

    def wait(self, timeout: float | None = None) -> int:
        deadline = time.monotonic() + (timeout if timeout is not None else 0)
        while self.poll() is None:
            if timeout is not None and time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired("ComfyUI", timeout)
            time.sleep(0.1)
        return 1


class Drama3W4A8Adapter:
    """Keep one isolated ComfyUI process and share its model graph across batch prompts."""
    engine_id = W4A8_ENGINE_ID
    sample_rate = 44100
    startup_timeout_seconds = 1800
    request_timeout_seconds = 7200
    idle_unload_seconds = 300

    def __init__(self, root: Path, on_idle_unload: Any = None,
                 resource_settings: dict[str, Any] | None = None):
        self.root = root
        self.paths = w4a8_paths(root)
        self.resource_settings = normalize_w4a8_resource_settings(resource_settings or {})
        self._lock = threading.RLock()
        self._process: Any = None
        self._base_url: str | None = None
        self._log_stream: Any = None
        self._process_marker = root / ".tools" / "drama3-w4a8-comfyui-process.json"
        self._runtime_lock_file: Any = None
        self.model_warmed = False
        self._pinExperts = self.resource_settings["storage_mode"] == "pinned_ram"
        self._idle_timer: threading.Timer | None = None
        self._idle_generation = 0
        self._on_idle_unload = on_idle_unload

    def count_tokens(self, text: str) -> int:
        return max(1, len(text.split()))

    def generate(self, text: str, voice_ref: str, reference_text: str,
                 options: dict[str, Any] | None = None, cancel_event: threading.Event | None = None,
                 **_extra: Any) -> numpy.ndarray:
        result = self.generate_batch([{
            "line_id": uuid.uuid4().hex,
            "segments": [{"speaker_id": "narrator", "text": text, "reference_audio": voice_ref,
                          "reference_text": reference_text}],
            "temperature": (options or {}).get("temperature", 1.0),
            "top_p": (options or {}).get("top_p", 0.9),
        }], cancel_event=cancel_event)
        return result[next(iter(result))]

    def start(self, progress: Any = None, cancel_event: threading.Event | None = None) -> None:
        with self._lock:
            self._cancel_idle_unload_locked()
            self._ensure_running(progress, cancel_event)

    def _cancel_idle_unload_locked(self) -> None:
        self._idle_generation += 1
        timer, self._idle_timer = self._idle_timer, None
        if timer is not None:
            timer.cancel()

    def schedule_idle_unload(self) -> None:
        with self._lock:
            self._cancel_idle_unload_locked()
            if self._process is None or self._process.poll() is not None:
                return
            generation = self._idle_generation
            timer = threading.Timer(self.idle_unload_seconds, self._unload_if_idle, args=(generation,))
            timer.daemon = True
            self._idle_timer = timer
            timer.start()

    def _unload_if_idle(self, generation: int) -> None:
        with self._lock:
            if generation != self._idle_generation:
                return
            self._idle_timer = None
            self._unload_locked()
        if self._on_idle_unload is not None:
            self._on_idle_unload(self)

    def is_running(self) -> bool:
        with self._lock:
            return self._process is not None and self._process.poll() is None

    def _ensure_running(self, progress: Any, cancel_event: threading.Event | None) -> None:
        if self._process is not None and self._process.poll() is None and self._base_url:
            self._cancel_idle_unload_locked()
            return
        if self.resource_settings["storage_mode"] == "disk_cache" or self.resource_settings["parallel_lines"] > 1:
            install_w4a8_disk_patch(self.root)
        status = inspect_w4a8(self.root, progress=progress)
        if not status["files_ready"]:
            raise RuntimeError(f"Brak plików Drama 3 W4A8 lub kodeka. Wymagane katalogi: {status['path']} oraz {status['codec_path']}.")
        if not status["runtime_ready"]:
            raise RuntimeError(f"Brak przypiętego runtime ComfyUI/Drama3. Oczekiwany katalog: {status['runtime_path']}.")
        if self._runtime_lock_file is None:
            lock_path = self.root / ".tools" / "drama3-w4a8-runtime.lock"
            self._runtime_lock_file = _try_lock_runtime(lock_path)
            if self._runtime_lock_file is None:
                raise RuntimeError("Silnik Drama 3 jest już uruchomiony przez inną instancję aplikacji. Zamknij tamtą instancję przed ponownym ładowaniem.")
        try:
            if self._attach_existing_runtime(progress):
                self._cancel_idle_unload_locked()
                return
            self._start_comfy_process(progress, cancel_event)
        except Exception:
            self._unload_locked()
            raise

    def _attach_existing_runtime(self, progress: Any) -> bool:
        marker = self._process_marker
        if not marker.exists():
            processes = _find_existing_runtime_processes(self.paths["comfy"])
            if processes is None:
                raise RuntimeError("Nie udało się sprawdzić, czy ComfyUI działa już dla tego projektu. Nie uruchamiam drugiej kopii.")
            for candidatePid, candidatePort in processes:
                if not _comfy_api_is_running(candidatePort):
                    continue
                listeningPid = _listening_process_pid(candidatePort)
                if os.name == "nt" and listeningPid is None:
                    raise RuntimeError("Wykryto ComfyUI, ale nie udało się potwierdzić procesu nasłuchującego. Nie uruchamiam drugiej kopii.")
                ownerPid = listeningPid or candidatePid
                if _processMatchesRuntime(ownerPid, self.paths["comfy"]) is not True:
                    raise RuntimeError("Port działającego ComfyUI należy do procesu spoza tego projektu. Nie podłączam się.")
                marker.write_text(json.dumps({
                    "pid": candidatePid, "port": candidatePort,
                    "runtime_path": str(self.paths["comfy"].resolve()), "started_at": time.time(),
                }), encoding="utf-8")
                self._process = _AttachedComfyProcess(candidatePid, candidatePort, self.paths["comfy"])
                self._base_url = f"http://127.0.0.1:{candidatePort}"
                self.model_warmed = True
                LOGGER.warning("Wykryto istniejący ComfyUI PID %s na porcie %s; nie uruchamiam drugiej kopii.", candidatePid, candidatePort)
                if progress:
                    progress(100, "Wykryto działający ComfyUI · używam istniejącego procesu")
                return True
            if processes:
                raise RuntimeError("Wykryto proces ComfyUI tego projektu, ale jego API nie odpowiada. Nie uruchamiam drugiej kopii.")
            return False
        if marker.is_symlink():
            raise RuntimeError("Plik identyfikacji procesu ComfyUI jest dowiązaniem; usuń go ręcznie przed startem.")
        try:
            record = json.loads(marker.read_text(encoding="utf-8"))
            pid, port = int(record["pid"]), int(record["port"])
            recordedRoot = Path(record["runtime_path"]).resolve()
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
            raise RuntimeError("Nie można odczytać identyfikatora poprzedniego procesu ComfyUI.") from error
        if recordedRoot != self.paths["comfy"].resolve() or not 1 <= port <= 65535 or pid <= 0:
            raise RuntimeError("Identyfikator procesu ComfyUI nie pasuje do tego projektu.")
        baseUrl = f"http://127.0.0.1:{port}"
        recordedProcessMatches = _processMatchesRuntime(pid, recordedRoot) if _processExists(pid) else False
        if not _comfy_api_is_running(port):
            if recordedProcessMatches is True:
                raise RuntimeError("Wykryto pozostawiony proces ComfyUI, ale jego API nie odpowiada. Nie uruchamiam drugiego procesu; zamknij poprzedni proces i spróbuj ponownie.")
            if recordedProcessMatches is None:
                raise RuntimeError("Nie mogę potwierdzić, czy poprzedni proces ComfyUI nadal działa. Nie uruchamiam drugiej kopii; sprawdź proces Drama 3 i spróbuj ponownie.")
            marker.unlink(missing_ok=True)
            return False
        listeningPid = _listening_process_pid(port)
        if os.name == "nt" and listeningPid is None:
            raise RuntimeError("Nie udało się potwierdzić procesu nasłuchującego ComfyUI; nie podłączam się do niego.")
        listeningProcessMatches = _processMatchesRuntime(listeningPid, recordedRoot) if listeningPid else None
        if listeningPid and listeningProcessMatches is not True:
            raise RuntimeError("Port poprzedniego ComfyUI należy do procesu spoza tego runtime. Nie podłączam się i nie zatrzymuję obcego procesu.")
        ownerPid = pid if recordedProcessMatches is True else listeningPid
        if ownerPid is None:
            raise RuntimeError("ComfyUI odpowiada, ale nie udało się potwierdzić jego procesu. Nie podłączam obcej instancji.")
        self._process = _AttachedComfyProcess(ownerPid, port, recordedRoot)
        self._base_url = baseUrl
        self.model_warmed = True
        LOGGER.warning("Podłączono do działającego już procesu ComfyUI PID %s na porcie %s.", pid, port)
        if progress:
            progress(100, "Wykryto działający ComfyUI · używam istniejącego procesu")
        return True

    def _start_comfy_process(self, progress: Any, cancel_event: threading.Event | None) -> None:
        port = _available_loopback_port()
        comfy = self.paths["comfy"]
        log_path = self.root / ".tools" / "drama3-w4a8-comfyui.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log_stream = log_path.open("a", encoding="utf-8")
        _write_extra_model_paths_config(self.paths)
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        self._process = subprocess.Popen(
            [str(self.paths["python"]), "main.py", "--listen", "127.0.0.1", "--port", str(port),
             "--disable-auto-launch", "--extra-model-paths-config", str(self.paths["extra_model_paths_config"])],
            cwd=comfy, stdout=self._log_stream, stderr=subprocess.STDOUT,
            creationflags=creation_flags, env=_comfy_process_environment(comfy),
            start_new_session=os.name != "nt",
        )
        self._base_url = f"http://127.0.0.1:{port}"
        temporaryMarker = self._process_marker.with_suffix(".tmp")
        temporaryMarker.write_text(json.dumps({
            "pid": self._process.pid, "port": port, "runtime_path": str(comfy.resolve()),
            "started_at": time.time(),
        }), encoding="utf-8")
        temporaryMarker.replace(self._process_marker)
        deadline = time.monotonic() + self.startup_timeout_seconds
        started_at = time.monotonic()
        last_heartbeat = started_at
        if progress:
            progress(70, "Proces ComfyUI działa, oczekuję na API (/system_stats)")
        while time.monotonic() < deadline:
            if cancel_event is not None and cancel_event.is_set():
                self.unload()
                raise RuntimeError("Uruchamianie Drama 3 W4A8 anulowano.")
            if self._process.poll() is not None:
                raise RuntimeError(f"ComfyUI zakończył pracę. Szczegóły: {log_path}")
            try:
                self._request("/system_stats", timeout=3)
                if progress:
                    progress(100, "ComfyUI odpowiada · runtime W4A8 jest gotowy")
                return
            except (OSError, ValueError, urllib.error.URLError):
                now = time.monotonic()
                if progress and now - last_heartbeat >= 5:
                    elapsed = int(now - started_at)
                    progress(70, f"Proces ComfyUI działa, oczekuję na API · {elapsed} s")
                    last_heartbeat = now
                time.sleep(1)
        self.unload()
        raise RuntimeError(f"ComfyUI nie uruchomił się w czasie {self.startup_timeout_seconds}s. Log: {log_path}")

    def generate_batch(self, requests: list[dict[str, Any]], cancel_event: threading.Event | None = None,
                       progress_callback: Any = None, lineStartedCallback: Any = None,
                       resultCallback: Any = None, errorCallback: Any = None) -> dict[str, numpy.ndarray]:
        if not requests:
            return {}
        seeded_requests = [
            request if request.get("seed") is not None else {**request, "seed": secrets.randbits(63)}
            for request in requests
        ]
        with self._lock:
            try:
                return self._generate_batch_locked(seeded_requests, cancel_event, progress_callback,
                                                   lineStartedCallback, resultCallback, errorCallback)
            finally:
                self.schedule_idle_unload()

    def _generate_batch_locked(self, requests: list[dict[str, Any]], cancel_event: threading.Event | None,
                               progress_callback: Any, lineStartedCallback: Any,
                               resultCallback: Any, errorCallback: Any) -> dict[str, numpy.ndarray]:
        audio: dict[str, numpy.ndarray] = {}
        pending = list(enumerate(requests))
        completed_count = 0
        serial_fallback = False
        while pending:
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("Generowanie Drama 3 W4A8 anulowano.")
            configured_width = self.resource_settings["parallel_lines"]
            batch_limit = 1 if serial_fallback else max(MAX_PROMPT_LINES, configured_width)
            indexed_batch = pending[:batch_limit]
            pending = pending[batch_limit:]
            batch = [request for _, request in indexed_batch]
            if lineStartedCallback:
                for offset, request in indexed_batch:
                    lineStartedCallback(
                        str(request["line_id"]), offset, len(requests), len(batch), indexed_batch[0][0],
                    )
            completedAudio, batch_error, retryable = self._execute_prompt_batch(batch, cancel_event)
            if batch_error is not None:
                if len(batch) > 1 and retryable:
                    LOGGER.warning(
                        "Drama 3 W4A8 batch of %s lines failed; retrying each line separately.", len(batch),
                        exc_info=(type(batch_error), batch_error, batch_error.__traceback__),
                    )
                    pending = indexed_batch + pending
                    serial_fallback = True
                    continue
                if errorCallback is None:
                    raise batch_error
                failed_requests = batch if len(batch) > 1 else batch[:1]
                for request in failed_requests:
                    errorCallback(str(request["line_id"]), batch_error)
                completed_count += len(failed_requests)
                if progress_callback:
                    progress_callback(completed_count, len(requests))
                continue
            if resultCallback is None:
                audio.update(completedAudio)
            if resultCallback:
                for completed_line_id, samples in completedAudio.items():
                    resultCallback(completed_line_id, samples)
            self.model_warmed = True
            completed_count += len(batch)
            if progress_callback:
                progress_callback(completed_count, len(requests))
        return audio

    def _execute_prompt_batch(self, batch: list[dict[str, Any]], cancel_event: threading.Event | None
                              ) -> tuple[dict[str, numpy.ndarray] | None, Exception | None, bool]:
        retriedWithoutPinnedMemory = False
        restartedAfterCrash = False
        retriedMissingAudioOutput = False
        outputPrefixes: dict[str, str] = {}
        prompt_terminal = False
        while True:
            try:
                self._ensure_running(None, cancel_event)
                pinExperts = self._pinExperts and not retriedWithoutPinnedMemory
                prompt, save_nodes, outputPrefixes = self._build_prompt(batch, pinExperts)
                queued = self._request("/prompt", {"prompt": prompt, "client_id": "planescape-w4a8"})
                prompt_id = queued.get("prompt_id")
                if not isinstance(prompt_id, str):
                    raise RuntimeError("ComfyUI nie zwrócił identyfikatora zadania.")
                record = self._wait_for_prompt(prompt_id, cancel_event)
                prompt_terminal = True
                return self._read_outputs(record, save_nodes), None, True
            except Exception as error:
                self.cleanupOutputs(outputPrefixes.values())
                if cancel_event is not None and cancel_event.is_set():
                    raise
                if (not retriedMissingAudioOutput and isinstance(error, RuntimeError)
                        and str(error).startswith("ComfyUI nie zapisał audio dla kwestii ")):
                    LOGGER.warning(
                        "Drama 3 W4A8 completed a prompt without returning a SaveAudio file; "
                        "retrying the prompt once.",
                        exc_info=True,
                    )
                    retriedMissingAudioOutput = True
                    continue
                if not retriedWithoutPinnedMemory and self._pinExperts and _isPinnedMemoryMappingError(error):
                    LOGGER.warning(
                        "Drama 3 W4A8 encountered a CUDA pinned-memory mapping failure; "
                        "restarting ComfyUI and retrying once with unpinned experts.",
                        exc_info=True,
                    )
                    self.unload()
                    self.model_warmed = False
                    retriedWithoutPinnedMemory = True
                    continue
                process = self._process
                exit_code = process.poll() if process is not None else None
                if process is not None and exit_code is not None and not restartedAfterCrash:
                    LOGGER.warning(
                        "Drama 3 W4A8 ComfyUI exited with code %s during a prompt; "
                        "restarting once and retrying the current batch.",
                        exit_code,
                        exc_info=True,
                    )
                    self.unload()
                    self.model_warmed = False
                    restartedAfterCrash = True
                    continue
                return None, error, prompt_terminal or isinstance(error, _ComfyPromptFailed)

    def _build_prompt(self, requests: list[dict[str, Any]], pinExperts: bool | None = None
                      ) -> tuple[dict[str, Any], dict[str, str], dict[str, str]]:
        if pinExperts is None:
            pinExperts = self._pinExperts
        prompt: dict[str, Any] = {
            "1": {"class_type": "Drama3Loader", "inputs": {
            "model_name": W4A8_MODEL_NAME, "experts": "in RAM",
                "expert_cache_gb": float(self.resource_settings["vram_cache_gb"]),
                "second_gpu": "none", "split_layer": 0, "pin_experts": pinExperts,
                "disk_experts": self.resource_settings["storage_mode"] == "disk_cache",
                "disk_cache_gb": float(self.resource_settings["disk_cache_gb"]),
            }},
            "2": {"class_type": "Drama3CodecLoader", "inputs": {"codec_name": W4A8_CODEC_NAME}},
        }
        voice_cache: dict[str, str] = {}
        next_node = 10
        save_nodes: dict[str, str] = {}
        output_prefixes: dict[str, str] = {}
        parallel_width = self.resource_settings["parallel_lines"]
        if parallel_width > 1 and len(requests) > 1 and self._can_parallelize_requests(requests):
            return self._build_parallel_prompt(requests, prompt, voice_cache, next_node)
        for request in requests:
            line_id = str(request["line_id"])
            segments = request["segments"]
            speakers: list[str] = []
            for segment in segments:
                speaker = str(segment["speaker_id"])
                if speaker not in speakers:
                    speakers.append(speaker)
            slots = {speaker: index for index, speaker in enumerate(speakers)}
            generation_inputs: dict[str, Any] = {
                "model": ["1", 0],
                "text": "\n".join(f"<|speaker:{slots[segment['speaker_id']]}|> {segment['text']}" for segment in segments),
                "seed": int(request.get("seed", 0)), "temperature": float(request.get("temperature", 1.0)),
                "top_p": float(request.get("top_p", 0.9)), "top_k": 0, "max_frames": 0,
                "split_long_text": True, "speakers": "one take per line", "voice_guidance": 0.0,
            }
            for speaker, slot in slots.items():
                segment = next(item for item in segments if item["speaker_id"] == speaker)
                key = self._voice_key(segment)
                voice_node = voice_cache.get(key)
                if voice_node is None:
                    load_id, encode_id = str(next_node), str(next_node + 1)
                    next_node += 2
                    audio_name = self._copy_reference(segment["reference_audio"])
                    prompt[load_id] = {"class_type": "Drama3LoadReferenceAudio", "inputs": {
                "audio": audio_name, "trim": False, "length": "20 s",
                    }}
                    prompt[encode_id] = {"class_type": "Drama3EncodeVoice", "inputs": {
                        "codec": ["2", 0], "audio": [load_id, 0], "transcript": segment["reference_text"],
                    }}
                    voice_node = encode_id
                    voice_cache[key] = voice_node
                generation_inputs[f"voices.voice{slot}"] = [voice_node, 0]
            generate_id, decode_id, save_id = str(next_node), str(next_node + 1), str(next_node + 2)
            next_node += 3
            output_prefix = f"planescape_w4a8/{uuid.uuid4().hex}_{hashlib.sha256(line_id.encode('utf-8')).hexdigest()[:16]}"
            prompt[generate_id] = {"class_type": "Drama3Generate", "inputs": generation_inputs}
            prompt[decode_id] = {"class_type": "Drama3Decode", "inputs": {
                "codec": ["2", 0], "codes": [generate_id, 0], "shorten_long_pauses": True,
            }}
            prompt[save_id] = {"class_type": "SaveAudio", "inputs": {
                "audio": [decode_id, 0],
                "filename_prefix": output_prefix,
            }}
            save_nodes[line_id] = save_id
            output_prefixes[line_id] = output_prefix
        return prompt, save_nodes, output_prefixes

    @staticmethod
    def _can_parallelize_requests(requests: list[dict[str, Any]]) -> bool:
        if len(requests) > 8:
            return False
        for request in requests:
            segments = request.get("segments", [])
            if len(segments) != 1:
                return False
            segment_text = str(segments[0].get("text", ""))
            text = f"<|speaker:0|> {segment_text}"
            if "\n" in segment_text or "<|speaker:" in segment_text or len(text.encode("utf-8")) > 300:
                return False
        return True

    def _build_parallel_prompt(self, requests: list[dict[str, Any]], prompt: dict[str, Any],
                               voice_cache: dict[str, str], next_node: int
                               ) -> tuple[dict[str, Any], dict[str, str], dict[str, str]]:
        width = self.resource_settings["parallel_lines"]
        speed_id = str(next_node)
        generate_id = str(next_node + 1)
        split_id = str(next_node + 2)
        next_node += 3
        prompt[speed_id] = {"class_type": "Drama3SpeedOptions", "inputs": {
            "model": ["1", 0], "lines_at_once": width, "repeatable_takes": False,
        }}
        generation_inputs: dict[str, Any] = {
            "model": [speed_id, 0],
            "text": "\n".join(f"<|speaker:{index}|> {request['segments'][0]['text']}"
                              for index, request in enumerate(requests)),
            "seed": int(requests[0].get("seed", 0)), "temperature": float(requests[0].get("temperature", 1.0)),
            "top_p": float(requests[0].get("top_p", 0.9)), "top_k": 0, "max_frames": 0,
            "split_long_text": True, "speakers": "one take per line", "voice_guidance": 0.0,
        }
        for index, request in enumerate(requests):
            segment = request["segments"][0]
            key = self._voice_key(segment)
            voice_node = voice_cache.get(key)
            if voice_node is None:
                load_id, encode_id = str(next_node), str(next_node + 1)
                next_node += 2
                audio_name = self._copy_reference(segment["reference_audio"])
                prompt[load_id] = {"class_type": "Drama3LoadReferenceAudio", "inputs": {
                    "audio": audio_name, "trim": False, "length": "20 s",
                }}
                prompt[encode_id] = {"class_type": "Drama3EncodeVoice", "inputs": {
                    "codec": ["2", 0], "audio": [load_id, 0], "transcript": segment["reference_text"],
                }}
                voice_node = encode_id
                voice_cache[key] = voice_node
            generation_inputs[f"voices.voice{index}"] = [voice_node, 0]
        prompt[generate_id] = {"class_type": "Drama3Generate", "inputs": generation_inputs}
        prompt[split_id] = {"class_type": "Drama3SelectTakeGroup", "inputs": {
            "codes": [generate_id, 0], "group_sizes": json.dumps([1] * len(requests)),
        }}
        save_nodes: dict[str, str] = {}
        output_prefixes: dict[str, str] = {}
        for index, request in enumerate(requests):
            line_id = str(request["line_id"])
            decode_id, save_id = str(next_node), str(next_node + 1)
            next_node += 2
            output_prefix = f"planescape_w4a8/{uuid.uuid4().hex}_{hashlib.sha256(line_id.encode('utf-8')).hexdigest()[:16]}"
            prompt[decode_id] = {"class_type": "Drama3Decode", "inputs": {
                "codec": ["2", 0], "codes": [split_id, index], "shorten_long_pauses": True,
            }}
            prompt[save_id] = {"class_type": "SaveAudio", "inputs": {
                "audio": [decode_id, 0], "filename_prefix": output_prefix,
            }}
            save_nodes[line_id] = save_id
            output_prefixes[line_id] = output_prefix
        return prompt, save_nodes, output_prefixes

    def cleanupOutputs(self, output_prefixes: Any) -> None:
        output_root = (self.paths["comfy"] / "output" / "planescape_w4a8").absolute()
        if not output_root.exists() or not _path_chain_is_safe(self.paths["comfy"], output_root):
            return
        resolved_root = output_root.resolve()
        for prefix in output_prefixes:
            filename_prefix = Path(str(prefix)).name + "_"
            for path in output_root.glob(filename_prefix + "*"):
                try:
                    if not path.is_file() or _has_redirect(path):
                        continue
                    resolved_path = path.resolve(strict=True)
                    if resolved_path.is_relative_to(resolved_root):
                        resolved_path.unlink(missing_ok=True)
                except OSError:
                    LOGGER.warning("Nie udało się usunąć częściowego pliku ComfyUI: %s", path, exc_info=True)

    def _voice_key(self, segment: dict[str, Any]) -> str:
        path = Path(segment["reference_audio"])
        digest = self._reference_digest(path)
        return hashlib.sha256(f"{digest}\0{segment['reference_text']}".encode("utf-8")).hexdigest()

    def _copy_reference(self, source_value: str) -> str:
        source = Path(source_value)
        digest = self._reference_digest(source)
        destination_name = f"planescape-w4a8-{digest[:24]}{source.suffix.lower()}"
        input_root = self.paths["comfy"] / "input"
        input_root.mkdir(parents=True, exist_ok=True)
        if _has_redirect(input_root):
            raise RuntimeError("Katalog wejściowy ComfyUI jest dowiązaniem lub punktem przekierowania.")
        destination = input_root / destination_name
        if _has_redirect(destination):
            raise RuntimeError("Plik próbki wejściowej ComfyUI jest dowiązaniem lub punktem przekierowania.")
        if not destination.exists():
            with source.open("rb") as source_stream, destination.open("xb") as destination_stream:
                import shutil

                shutil.copyfileobj(source_stream, destination_stream, 8 * 1024**2)
        return destination_name

    @staticmethod
    def _reference_digest(path: Path) -> str:
        if not path.is_file() or _has_redirect(path) or path.stat().st_size > REFERENCE_AUDIO_MAX_BYTES:
            raise RuntimeError("Próbka W4A8 nie istnieje, jest przekierowaniem albo przekracza limit 128 MB.")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(8 * 1024**2), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _wait_for_prompt(self, prompt_id: str, cancel_event: threading.Event | None) -> dict[str, Any]:
        started = time.monotonic()
        while time.monotonic() - started < self.request_timeout_seconds:
            if cancel_event is not None and cancel_event.is_set():
                self._request("/interrupt", {}, timeout=5)
                raise RuntimeError("Generowanie Drama 3 W4A8 anulowano.")
            history = self._request(f"/history/{urllib.parse.quote(prompt_id)}", timeout=15)
            record = history.get(prompt_id)
            if record and record.get("outputs"):
                return record
            if record and record.get("status", {}).get("status_str") == "error":
                raise _ComfyPromptFailed(
                    "ComfyUI: " + json.dumps(record.get("status", {}), ensure_ascii=False)[:1200]
                )
            time.sleep(0.5)
        raise RuntimeError("Przekroczono limit czasu generowania Drama 3 W4A8.")

    def _read_outputs(self, record: dict[str, Any], save_nodes: dict[str, str]) -> dict[str, numpy.ndarray]:
        outputs: dict[str, numpy.ndarray] = {}
        output_files: list[Path] = []
        try:
            for line_id, node_id in save_nodes.items():
                files = record.get("outputs", {}).get(node_id, {}).get("audio", [])
                if not files:
                    raise RuntimeError(f"ComfyUI nie zapisał audio dla kwestii {line_id}.")
                metadata = files[0]
                saved_path = self._managed_output_path(metadata)
                output_files.append(saved_path)
                query = urllib.parse.urlencode(metadata)
                with urllib.request.urlopen(f"{self._base_url}/view?{query}", timeout=60) as response:
                    audio, sample_rate = soundfile.read(BytesIO(response.read()), dtype="float32")
                if sample_rate != self.sample_rate:
                    raise RuntimeError(f"ComfyUI zwrócił nieoczekiwane próbkowanie {sample_rate} Hz.")
                mono = numpy.asarray(audio, dtype=numpy.float32)
                outputs[line_id] = mono.mean(axis=1) if mono.ndim == 2 else mono.reshape(-1)
        finally:
            for path in output_files:
                path.unlink(missing_ok=True)
        return outputs

    def _managed_output_path(self, metadata: dict[str, Any]) -> Path:
        if metadata.get("type") != "output":
            raise RuntimeError("ComfyUI zwrócił plik poza katalogiem wyjściowym.")
        output_root = self.paths["comfy"] / "output"
        if not _path_chain_is_safe(self.paths["comfy"], output_root):
            raise RuntimeError("Katalog wyjściowy ComfyUI jest dowiązaniem lub punktem przekierowania.")
        filename = str(metadata.get("filename") or "")
        subfolder = str(metadata.get("subfolder") or "")
        if not filename or Path(filename).name != filename or "\\" in filename or "/" in filename:
            raise RuntimeError("ComfyUI zwrócił niebezpieczną ścieżkę audio.")
        relative_folder = Path(subfolder)
        if (relative_folder.is_absolute() or relative_folder.drive or ":" in subfolder
                or any(part in {"..", ""} for part in relative_folder.parts)):
            raise RuntimeError("ComfyUI zwrócił niebezpieczny katalog audio.")
        lexical_root = output_root.absolute()
        target = (lexical_root / relative_folder / filename).absolute()
        try:
            target.relative_to(lexical_root)
        except ValueError as error:
            raise RuntimeError("ComfyUI zwrócił ścieżkę poza katalogiem wyjściowym.") from error
        cursor = target
        while cursor != lexical_root:
            if _has_redirect(cursor):
                raise RuntimeError("ComfyUI zwrócił plik audio przez dowiązanie lub punkt przekierowania.")
            if cursor.parent == cursor:
                raise RuntimeError("ComfyUI zwrócił niebezpieczną ścieżkę audio.")
            cursor = cursor.parent
        resolved_root, resolved_target = lexical_root.resolve(), target.resolve(strict=True)
        if not resolved_target.is_relative_to(resolved_root) or not resolved_target.is_file():
            raise RuntimeError("ComfyUI zwrócił niebezpieczną ścieżkę audio.")
        return resolved_target

    def _request(self, endpoint: str, payload: dict[str, Any] | None = None, timeout: int = 30) -> Any:
        if not self._base_url:
            raise RuntimeError("Runtime ComfyUI Drama 3 W4A8 nie jest uruchomiony.")
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            f"{self._base_url}{endpoint}", data=body,
            headers={"Content-Type": "application/json"} if body is not None else {},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            content = response.read()
        return json.loads(content.decode("utf-8")) if content else {}

    def unload(self) -> None:
        with self._lock:
            self._cancel_idle_unload_locked()
            self._unload_locked()

    def _unload_locked(self) -> None:
        process, self._process = self._process, None
        self._base_url = None
        self.model_warmed = False
        if process is not None and process.poll() is None:
            _terminate_process_tree(process.pid, force=False)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                _terminate_process_tree(process.pid, force=True)
                process.wait(timeout=5)
        if process is not None and self._process_marker.is_file() and not self._process_marker.is_symlink():
            try:
                record = json.loads(self._process_marker.read_text(encoding="utf-8"))
                if int(record.get("pid", -1)) == int(process.pid):
                    self._process_marker.unlink(missing_ok=True)
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                LOGGER.warning("Nie udało się usunąć identyfikatora procesu ComfyUI.")
        if self._log_stream is not None:
            self._log_stream.close()
            self._log_stream = None
        if self._runtime_lock_file is not None:
            self._runtime_lock_file.close()
            self._runtime_lock_file = None
