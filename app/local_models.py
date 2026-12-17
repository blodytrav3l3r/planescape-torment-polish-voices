"""Read-only catalog for the local models exposed by the studio."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any


MODEL_ORDER = ("voxcpm2", "reverb", "omnivoice", "whisper", "drama3-q3", "drama3-q4", "drama3-w4a8")
VOXCPM2_REVISION = "7936080b41163874f38610f46f438e2c0757f9fd"
REVERB_REVISION = "v1.0.0"
REVERB_CODEC_REPOSITORY = "eustlb/higgs-audio-v2-tokenizer"
REVERB_CODEC_REVISION = "0e3a9177c2991016b8e5e17d23aa474ee665bef2"
MODEL_NAMES = {
    "drama3-q3": ("Drama 3 · Q3_K_S", "TTS", "Jmica/Drama-3-GGUF"),
    "drama3-q4": ("Drama 3 · Q4_K_S", "TTS", "Jmica/Drama-3-GGUF"),
    "drama3-w4a8": ("Drama 3 · W4A8 · PyTorch", "TTS", "fishaudio/drama-3"),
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
    drama3: dict[str, dict[str, Any]] | None = None,
    w4a8: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Normalize existing engine-specific status into four lightweight cards."""
    runtime_model = runtime.get("model") or {}
    reverb_cache = dict(cached_models.get(MODEL_NAMES["reverb"][2], {}))
    reverb_codec = cached_models.get(REVERB_CODEC_REPOSITORY, {})
    reverb_cache.setdefault("state", "missing")
    reverb_codec_state = reverb_codec.get("state", "missing")
    reverb_cache["ready"] = bool(reverb_cache.get("ready") and reverb_codec.get("ready"))
    reverb_cache["state"] = "ready" if reverb_cache["ready"] else "incomplete" if reverb_cache.get("state") != "missing" or reverb_codec_state != "missing" else "missing"
    reverb_cache["size_bytes"] = int(reverb_cache.get("size_bytes", 0)) + int(reverb_codec.get("size_bytes", 0))
    reverb_cache["revisions"] = [*reverb_cache.get("revisions", []), *reverb_codec.get("revisions", [])]
    return [
        _tts_model("voxcpm2", runtime, runtime_model, cached_models),
        _tts_model("reverb", runtime, runtime_model, {**cached_models, MODEL_NAMES["reverb"][2]: reverb_cache}),
        _omnivoice_model(runtime.get("selected_engine"), runtime_model, omnivoice),
        _whisper_model(whisper),
        *[_drama3_model(key, runtime.get("selected_engine"), runtime_model, (drama3 or {}).get(key, {}))
          for key in ("drama3-q3", "drama3-q4") if drama3 is not None],
        *([_drama3_model("drama3-w4a8", runtime.get("selected_engine"), runtime_model, w4a8 or {})]
          if w4a8 is not None else []),
    ]


def _drama3_model(key: str, selected: str | None, runtime: dict[str, Any], status: dict[str, Any]) -> dict[str, Any]:
    name, kind, repository = MODEL_NAMES[key]
    loaded = runtime.get("engine_id") == key and runtime.get("status") == "loaded"
    return {"id": key, "name": name, "kind": kind, "repository": repository,
            "state": "loaded" if loaded else status.get("state", "missing"),
            "selected": selected == key, "loaded": loaded, "path": status.get("path", ""),
            "codec_path": status.get("codec_path", ""), "model_root": status.get("model_root", ""),
            "size_bytes": status.get("size_bytes", 0), "revision": status.get("revision", ""),
            "runtime_ready": status.get("runtime_ready", False), "files_ready": status.get("files_ready", False),
            "error": status.get("error", ""),
            "capabilities": (["validate", "load", "unload"] if key == "drama3-w4a8" else
                             ["install", "cancel_install", "validate", "load", "unload", "delete"])}


def inspect_hub_model(cache_root: Path, repository: str, expected_revision: str | None = None) -> dict[str, Any]:
    """Inspect only a known HF repo directory; never load or scan unrelated cache entries."""
    try:
        validate_hub_cache_root(cache_root)
    except ValueError:
        return {"path": str(cache_root), "ready": False, "state": "unsafe", "size_bytes": 0, "revisions": []}
    safe_name = "models--" + repository.replace("/", "--")
    repo_path = cache_root.expanduser().absolute() / safe_name
    if _has_redirect(repo_path):
        return {"path": str(repo_path), "ready": False, "state": "unsafe", "size_bytes": 0, "revisions": []}
    if not repo_path.exists() or not repo_path.is_dir():
        return {"path": str(repo_path), "ready": False, "state": "missing", "size_bytes": 0, "revisions": []}
    repo_root = repo_path.resolve(strict=True)
    snapshots = repo_path / "snapshots"
    revisions = []
    unique_files: dict[str, int] = {}
    usable_revisions = []
    unsafe = False
    blobs = repo_path / "blobs"
    if (
        _has_redirect(snapshots)
        or _has_redirect(blobs)
        or (snapshots.exists() and not _is_within(snapshots, repo_root))
        or (blobs.exists() and not _is_within(blobs, repo_root))
    ):
        return {"path": str(repo_path), "ready": False, "state": "unsafe", "size_bytes": 0, "revisions": []}
    try:
        blobs_root = blobs.resolve(strict=True) if blobs.is_dir() else None
    except (OSError, RuntimeError):
        blobs_root = None
    if snapshots.is_dir():
        for revision_path in snapshots.iterdir():
            if _has_redirect(revision_path):
                unsafe = True
                continue
            if not _is_within(revision_path, repo_root):
                unsafe = True
                continue
            if not revision_path.is_dir():
                continue
            revisions.append(revision_path.name)
            revision_files: set[str] = set()
            for parent, directories, files in os.walk(revision_path, followlinks=False):
                safe_directories = []
                for name in directories:
                    directory = Path(parent) / name
                    if _has_redirect(directory) or not _is_within(directory, repo_root):
                        unsafe = True
                        continue
                    safe_directories.append(name)
                directories[:] = safe_directories
                for name in files:
                    path = Path(parent) / name
                    try:
                        if path.is_file():
                            resolved = str(path.resolve(strict=True))
                            resolved_path = Path(resolved)
                            if _has_redirect(path) and (
                                blobs_root is None
                                or not resolved_path.is_relative_to(blobs_root)
                                or _has_redirect(resolved_path)
                            ):
                                unsafe = True
                                continue
                            unique_files[resolved] = path.stat().st_size
                            revision_files.add(path.relative_to(revision_path).as_posix())
                    except (OSError, RuntimeError):
                        continue
            has_config = "config.json" in revision_files
            has_weights = any(name.lower().endswith((".safetensors", ".bin", ".pt", ".pth")) for name in revision_files)
            if has_config and has_weights:
                usable_revisions.append(revision_path.name)
    expected_commit = resolve_hub_revision(cache_root, repository, expected_revision) if expected_revision else None
    if expected_revision and expected_commit is None:
        refs = repo_path / "refs"
        if _has_redirect(refs) or _has_redirect(refs / expected_revision) or "/" in expected_revision or "\\" in expected_revision:
            unsafe = True
    ready_revisions = usable_revisions if expected_revision is None else [revision for revision in usable_revisions if revision == expected_commit]
    ready = bool(ready_revisions) and not unsafe
    state = "unsafe" if unsafe else "ready" if ready else "incomplete" if revisions else "missing"
    return {"path": str(repo_path), "ready": ready, "state": state, "size_bytes": sum(unique_files.values()), "revisions": sorted(revisions)}


def resolve_hub_revision(cache_root: Path, repository: str, revision: str) -> str | None:
    """Resolve a pinned SHA or a safe Hugging Face cache ref without network access."""
    normalized = revision.lower()
    if len(normalized) == 40 and all(character in "0123456789abcdef" for character in normalized):
        return normalized
    if not revision or "/" in revision or "\\" in revision or revision in {".", ".."}:
        return None
    try:
        validate_hub_cache_root(cache_root)
    except ValueError:
        return None
    repo_path = cache_root.expanduser().absolute() / ("models--" + repository.replace("/", "--"))
    refs = repo_path / "refs"
    ref_path = refs / revision
    if _has_redirect(repo_path) or _has_redirect(refs) or _has_redirect(ref_path):
        return None
    try:
        commit = ref_path.read_text(encoding="utf-8").strip().lower()
    except (OSError, UnicodeError):
        return None
    return commit if len(commit) == 40 and all(character in "0123456789abcdef" for character in commit) else None


def remove_hub_model_revisions(cache_root: Path, repository: str, scanner: Any | None = None) -> dict[str, Any]:
    """Delete only snapshots belonging to a known repository via HF's reference-aware cache API."""
    validate_hub_cache_root(cache_root)
    if repository not in {"openbmb/VoxCPM2", "software-mansion/Reverb-TTS", REVERB_CODEC_REPOSITORY}:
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


def validate_hub_cache_root(cache_root: Path) -> Path:
    """Reject a redirected Hub directory before inspecting, downloading, or deleting its contents."""
    target = cache_root.expanduser().absolute()
    if _has_redirect(target):
        raise ValueError("Katalog cache Hugging Face jest dowiązaniem lub punktem przekierowania.")
    if target.exists() and not target.is_dir():
        raise ValueError("Katalog cache Hugging Face nie jest katalogiem.")
    return target


def _is_within(path: Path, parent: Path) -> bool:
    try:
        return path.resolve(strict=True).is_relative_to(parent)
    except (OSError, RuntimeError):
        return False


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
        "capabilities": ["install", "cancel_install", "validate", "load", "unload", "delete"],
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
        "runtime_ready": bool(model.get("runtime_ready")),
        "path": model.get("path", ""),
        "size_bytes": int(model.get("size_bytes", 0)),
        "revision": model.get("revision", ""),
        "capabilities": ["install", "cancel_install", "validate", "load", "unload", "delete", "lora"],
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
        "capabilities": ["install", "cancel_install", "validate", "load", "unload", "delete"],
    }
