"""Read-only catalog for the local models exposed by the studio."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any


MODEL_ORDER = ("voxcpm2", "reverb", "omnivoice", "whisper")
MODEL_NAMES = {
    "voxcpm2": ("VoxCPM2", "TTS", "openbmb/VoxCPM2"),
    "reverb": ("Reverb-TTS", "TTS", "software-mansion/Reverb-TTS"),
    "omnivoice": ("OmniVoice", "TTS", "k2-fsa/OmniVoice"),
    "whisper": ("Whisper large-v3-turbo", "ASR", "openai/whisper-large-v3-turbo"),
}


def build_model_catalog(
    *,
    runtime: dict[str, Any],
    omnivoice: dict[str, Any],
    whisper: dict[str, Any],
    cached_models: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Normalize existing engine-specific status into four lightweight cards."""
    runtime_model = runtime.get("model") or {}
    return [
        _tts_model("voxcpm2", runtime, runtime_model, cached_models),
        _tts_model("reverb", runtime, runtime_model, cached_models),
        _omnivoice_model(runtime.get("selected_engine"), runtime_model, omnivoice),
        _whisper_model(whisper),
    ]


def inspect_hub_model(cache_root: Path, repository: str) -> dict[str, Any]:
    """Inspect only a known HF repo directory; never load or scan unrelated cache entries."""
    safe_name = "models--" + repository.replace("/", "--")
    repo_path = cache_root.expanduser().absolute() / safe_name
    if repo_path.is_symlink():
        return {"path": str(repo_path), "ready": False, "state": "unsafe", "size_bytes": 0, "revisions": []}
    if not repo_path.exists() or not repo_path.is_dir():
        return {"path": str(repo_path), "ready": False, "state": "missing", "size_bytes": 0, "revisions": []}
    snapshots = repo_path / "snapshots"
    revisions = []
    unique_files: dict[str, int] = {}
    usable_revisions = []
    if snapshots.is_dir() and not snapshots.is_symlink():
        for revision_path in snapshots.iterdir():
            if revision_path.is_symlink() or not revision_path.is_dir():
                continue
            revisions.append(revision_path.name)
            revision_files: set[str] = set()
            for parent, directories, files in os.walk(revision_path, followlinks=False):
                directories[:] = [name for name in directories if not (Path(parent) / name).is_symlink()]
                for name in files:
                    path = Path(parent) / name
                    try:
                        if path.is_file():
                            resolved = str(path.resolve(strict=True))
                            unique_files[resolved] = path.stat().st_size
                            revision_files.add(path.relative_to(revision_path).as_posix())
                    except (OSError, RuntimeError):
                        continue
            has_config = "config.json" in revision_files
            has_weights = any(name.lower().endswith((".safetensors", ".bin", ".pt", ".pth")) for name in revision_files)
            if has_config and has_weights:
                usable_revisions.append(revision_path.name)
    ready = bool(usable_revisions)
    state = "ready" if ready else "incomplete" if revisions else "missing"
    return {"path": str(repo_path), "ready": ready, "state": state, "size_bytes": sum(unique_files.values()), "revisions": sorted(revisions)}


def remove_hub_model_revisions(cache_root: Path, repository: str, scanner: Any | None = None) -> dict[str, Any]:
    """Delete only snapshots belonging to a known repository via HF's reference-aware cache API."""
    if repository not in {"openbmb/VoxCPM2", "software-mansion/Reverb-TTS"}:
        raise ValueError("Nieznane repozytorium modelu.")
    if scanner is None:
        from huggingface_hub import scan_cache_dir

        scanner = scan_cache_dir
    cache = scanner(str(cache_root.expanduser().resolve()))
    repo = next((item for item in cache.repos if item.repo_id == repository), None)
    if repo is None:
        return {"removed_bytes": 0, "repository": repository, "removed_revisions": []}
    revisions = tuple(revision.commit_hash for revision in repo.revisions)
    if not revisions:
        return {"removed_bytes": 0, "repository": repository, "removed_revisions": []}
    strategy = cache.delete_revisions(*revisions)
    result = strategy.execute()
    return {
        "removed_bytes": int(getattr(result, "freed_size", getattr(strategy, "expected_freed_size", 0)) or 0),
        "repository": repository,
        "removed_revisions": list(revisions),
    }


def remove_managed_model_directory(path: Path, expected_path: Path) -> int:
    target = path.expanduser().absolute()
    expected = expected_path.expanduser().absolute()
    if target != expected or target != target.resolve(strict=False):
        raise ValueError("Usuwanie jest dozwolone wyłącznie w dokładnym katalogu zarządzanym modelu.")
    if _has_redirect(target):
        raise ValueError("Katalog modelu jest dowiązaniem lub punktem przekierowania.")
    if not target.exists():
        return 0
    for parent, directories, files in os.walk(target, followlinks=False):
        for name in (*directories, *files):
            if _has_redirect(Path(parent) / name):
                raise ValueError(f"Model zawiera dowiązanie lub punkt przekierowania: {name}.")
    size = sum(item.stat().st_size for item in target.rglob("*") if item.is_file())
    shutil.rmtree(target)
    return size


def _has_redirect(path: Path) -> bool:
    try:
        if path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)()):
            return True
        return bool(path.lstat().st_file_attributes & 0x400)
    except FileNotFoundError:
        return False
    except AttributeError:
        return False
    except OSError:
        return True


def _tts_model(
    model_id: str,
    runtime: dict[str, Any],
    runtime_model: dict[str, Any],
    cached_models: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    name, kind, repository = MODEL_NAMES[model_id]
    cache = cached_models.get(repository, {})
    loaded = runtime_model.get("status") == "loaded" and runtime_model.get("engine_id") == model_id
    selected = runtime.get("selected_engine") == model_id
    state = "loaded" if loaded else cache.get("state", "ready" if cache.get("ready") else "missing")
    return {
        "id": model_id,
        "name": name,
        "kind": kind,
        "repository": repository,
        "state": state,
        "selected": selected,
        "loaded": loaded,
        "path": cache.get("path", ""),
        "size_bytes": int(cache.get("size_bytes", 0)),
        "revision": cache.get("revisions", []),
        "capabilities": ["load", "unload", "delete"],
    }


def _omnivoice_model(selected_engine: str | None, runtime_model: dict[str, Any], model: dict[str, Any]) -> dict[str, Any]:
    name, kind, repository = MODEL_NAMES["omnivoice"]
    loaded = runtime_model.get("status") == "loaded" and runtime_model.get("engine_id") == "omnivoice"
    state = "loaded" if loaded else model.get("state", "missing")
    return {
        "id": "omnivoice",
        "name": name,
        "kind": kind,
        "repository": model.get("repository", repository),
        "state": state,
        "selected": selected_engine == "omnivoice",
        "loaded": loaded,
        "path": model.get("path", ""),
        "size_bytes": int(model.get("size_bytes", 0)),
        "revision": model.get("revision", ""),
        "capabilities": ["install", "validate", "load", "unload", "delete", "lora"],
    }


def _whisper_model(model: dict[str, Any]) -> dict[str, Any]:
    name, kind, repository = MODEL_NAMES["whisper"]
    state = "loaded" if model.get("loaded") else "ready" if model.get("ready") else str(model.get("state", "missing"))
    return {
        "id": "whisper",
        "name": name,
        "kind": kind,
        "repository": model.get("model_id", repository),
        "state": state,
        "selected": False,
        "loaded": bool(model.get("loaded")),
        "path": model.get("path", ""),
        "size_bytes": int(model.get("approximate_bytes", 0)),
        "revision": model.get("revision", ""),
        "capabilities": ["install", "validate", "load", "unload", "delete"],
    }
