"""Loopback-only API and job runner for the local voice studio."""

from __future__ import annotations

import asyncio
import configparser
from array import array
import copy
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack, contextmanager, redirect_stderr
import gc
import hashlib
import inspect
import ipaddress
import io
import json
import logging
import math
import os
import re
import shutil
import sys
import stat
import struct
import subprocess
import tempfile
import threading
import tomllib
import uuid
import zipfile
import ctypes
from collections import Counter, OrderedDict, deque
from datetime import datetime
from functools import lru_cache
from itertools import groupby
from pathlib import Path, PurePosixPath
from queue import Empty, Queue
from time import perf_counter, sleep, time
from typing import Any, Callable, Collection, Iterator
from urllib.parse import quote, urlsplit

from scripts.build_dialogue_manifest import CONFIG_PATHS, ROOT, build_manifest, configured_path, has_polish_text, load_config, read_tlk
from app.model_storage import huggingface_cache_directory, huggingface_home, migrate_huggingface_repositories, resolve_models_root, validate_models_root_directory

CONFIG, CONFIG_DIR = load_config()
MODEL_ROOT = resolve_models_root(ROOT, CONFIG, CONFIG_DIR)
PENDING_MODELS_ROOT = MODEL_ROOT
HF_HOME_PATH = Path(os.environ.get("HF_HOME") or huggingface_home(MODEL_ROOT)).expanduser().resolve()
os.environ.setdefault("HF_HOME", str(HF_HOME_PATH))

from app.atomic_files import interprocess_file_lock, replace_file_with_retry
from app.audio_status import AudioStatusDependencies, build_project_audio_status_index
from app.dialogue_synthesis import DialogueSynthesisDependencies, render_dialogue_line
from app.dialogue_selection import filtered_original_dubbing_lines, validated_dubbing_bulk_filters
from app.audio_review import AudioReviewDependencies, AudioReviewService
from app import model_audio_storage
from app.dialogue_query import DialogueQueryDependencies, query_dialogues
from app.original_dubbing import original_sounds
from app.reference_audio_files import reference_audio_inventory, reference_audio_path_within_root, reference_audio_request_index
from app import hybrid_dubbing
from app import revoiced_coverage
from app.catalog_inventory import _gameCatalogItemHasUsableText, _gameCatalogItemIsUnvoicedStandaloneName
from app.asr_runtime import AsrModelRuntime
from app.audio_quality import analyze_audio, compare_transcripts
from app.acting_cues import acting_cues_for_segments
from app.voice_markup import INLINE_VOICE_STYLES, parse_inline_voice_styles, strip_inline_voice_styles
import soundfile as sf
from fastapi import BackgroundTasks, Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from app import game_voices, game_voice_library, game_voice_mapping, player_responses
from fastapi.responses import Response, FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from app.voice_segments import prepareVhailorSpeechText, split_text_for_synthesis, split_voice_segments
from app.speech_text import (
    OMNIVOICE_NONVERBAL_TAGS,
    OMNIVOICE_TAG_PATTERN,
    _is_canonical_tts_text,
    _replace_ellipsis,
    acting_instruction,
    apply_pronunciation_rules,
    apply_pronunciation_rules_with_ids,
    clean_omnivoice_text,
    clean_target_tts_text,
    clean_tts_text,
    controlled_text,
    pronunciation_rules_for_speaker,
    speech_text_for_speaker,
    voice_instruction,
)
from app.state_validation import (
    StateValidationDependencies,
    valid_sigil_content_state_key as _validSigilContentStateKey,
    valid_voice_controls_shape,
    valid_voice_design_sample_shape as _valid_voice_design_sample_shape,
    valid_persisted_state_shape as _valid_persisted_state_shape,
)
from app.state_repository import (
    STATE_LOCK,
    StateRepository,
    dialogue_snapshot as _dialogue_state_snapshot,
    rollback_if_unchanged as _rollback_state_if_unchanged,
    snapshot as _state_snapshot,
    update as _update_state,
    write_state_atomically,
)
from app.api.routers.game_voices import GameVoiceRouterDependencies, create_game_voice_router
from app.api.routers.voice_references import (
    ProfileReferenceRouterDependencies,
    VoiceReferenceRouterDependencies,
    create_profile_reference_router,
    create_voice_reference_router,
)
from app.api.routers.voice_samples import VoiceSampleRouterDependencies, create_voice_sample_router
from app.api.routers.dialogues import DialogueRouterDependencies, create_dialogue_router
from app.api.routers.characters import CharacterRouterDependencies, create_character_router
from app.api.routers.local_voice_files import LocalVoiceFileDependencies, create_local_voice_file_router
from app.api.routers.locations import LocationRouterDependencies, create_location_router
from app.api.routers.pronunciation import PronunciationRouterDependencies, create_pronunciation_router
from app.api.routers.model_audio import ModelAudioDependencies, create_model_audio_router
from app.api.routers.project_settings import ProjectSettingsDependencies, create_project_settings_router
from app.api.routers.selection import SelectionDependencies, create_selection_router
from app.api.routers.review import ReviewDependencies, create_review_router
from app.api.routers.dialogue_edits import DialogueEditDependencies, create_dialogue_edit_router
from app.api.routers.sigil import SigilDependencies, create_sigil_router
from app.api.routers.nameless import NamelessReadDependencies, create_nameless_read_router
from app.api.routers.drama_settings import DramaSettingsDependencies, create_drama_settings_router
from app.location_config import (
    replace_game_root_in_config as _replace_game_root_in_config,
    replace_models_root_in_config as _replace_models_root_in_config,
    validated_game_root as _validated_game_root,
    write_local_game_root as _write_local_game_root,
    write_local_models_root as _write_local_models_root,
)
from app.audio_storage import DEFAULT_AUDIO_OUTPUT_PROFILE, convert_audio_file, normalize_audio_output_profile, write_audio_file
from app.tts_engines import ReverbTTSAdapter, VoxCPM2Adapter
from app.omnivoice_model import LORA_ARCHIVE_MAX_BYTES, OMNIVOICE_REPOSITORY, OMNIVOICE_REVISION, import_lora_adapter_archive, inspect_lora_adapter, inspect_model, remove_lora_adapter, remove_lora_adapter_store, remove_model_files, validate_lora_adapter_store, validate_lora_adapter_store_removal, validate_removal_target, validate_runtime_target, validate_staging_target
from app.omnivoice_runtime import OmniVoiceAdapter, OmniVoiceWorker
from app.drama3_runtime import (
    DRAMA3_ENGINES, DRAMA3_REPOSITORY, DRAMA3_REVISION, DRAMA3_RUNTIME_REVISION, DRAMA3_VARIANTS,
    Drama3Adapter, drama3_server_executable, drama3_session_settings,
    drama3_model_path, drama3_options, verify_drama3_file,
    drama3_status as inspect_drama3_status, mark_drama3_verified,
    install_drama3_weights, verify_manually_installed_drama3,
    normalize_drama3_settings,
)
from app.drama3_w4a8_runtime import (
    Drama3W4A8Adapter, W4A8_ENGINE_ID, inspect_w4a8, install_w4a8_disk_patch, move_w4a8_models,
    normalize_w4a8_resource_settings,
)
from app.voxcpm2_lora import VOXCPM2_LORA_MAX_BYTES, import_voxcpm2_lora_archive, inspect_voxcpm2_lora_adapter, remove_voxcpm2_lora_adapter, remove_voxcpm2_lora_adapter_store, validate_voxcpm2_adapter_store
from app.local_models import REVERB_CODEC_REPOSITORY, REVERB_CODEC_REVISION, REVERB_REVISION, VOXCPM2_REVISION, build_model_catalog, inspect_hub_model, remove_hub_model_revisions, resolve_hub_revision, validate_hub_cache_root
from app.local_model_installation import ACTIVE_INSTALL_STATES, LocalModelInstallManager
from app.model_downloads import download_hub_repository, model_repository_lock_path
from app import polish_lexicon, nameless_preview
from app.drama3_reference import effective_reference_tuning, normalize_reference_gender, normalize_reference_tuning, read_tuned_reference


TEST_CONFIG_PATH = os.environ.get("PST_TEST_CONFIG_PATH")
CONFIG_PATH = Path(TEST_CONFIG_PATH).expanduser().resolve() if TEST_CONFIG_PATH else CONFIG_PATHS[0]
MANIFEST_PATH = configured_path(CONFIG, "paths", "manifest", CONFIG_DIR, "../manifests/generated/dialogues.json")
REVOICED_ROOT = configured_path(CONFIG, "source_mod", "revoiced_root", CONFIG_DIR, "../EN2/PST_Revoiced")
STATE_PATH = Path(os.environ.get("PST_TEST_STATE_PATH", ROOT / "manifests" / "generated" / "studio-state.json")).expanduser().resolve()
SIGIL_GENERATION_JOBS_PATH = STATE_PATH.with_name(STATE_PATH.stem + "-sigil-jobs.json")
PROJECT_TRANSLATIONS_PATH = Path(os.environ.get("PST_TEST_TRANSLATIONS_PATH", ROOT / "translations" / "pl_PL" / "dialogue-overrides.json")).expanduser().resolve()
VOICE_DIR = MODEL_ROOT / "voices"
VOICE_SAMPLE_DIR = ROOT / "generated" / "voice-samples"
VOICE_CANDIDATE_DIR = ROOT / "generated" / "voice-candidates"
MAX_AUDIO_CANDIDATES = 300
MAX_AUDIO_CANDIDATES_PER_LINE = 30
MAX_AUDIO_CANDIDATE_BYTES = 2 * 1024 * 1024 * 1024
PILOT_DIR = ROOT / "audio" / "pilot"
PACKAGE_RESREF_ALIASES = {"HA106497V": "HA106497", "VH106513V": "VH106513"}
WEB_DIR = ROOT / "web"
MOD_ROOT = configured_path(CONFIG, "source_mod", "english_root", CONFIG_DIR, "../EN") / "PST_AI_Voices"
GAME_ROOT_AT_START = configured_path(CONFIG, "game", "root", CONFIG_DIR, "../game")
PENDING_GAME_ROOT = GAME_ROOT_AT_START
GENERATED_DIR = configured_path(CONFIG, "paths", "generated_audio", CONFIG_DIR, "../generated/audio")
SIGIL_CATALOG_PATH = ROOT / "manifests" / "generated" / "sigil-catalog.json"
SIGIL_INVENTORY_PATH = ROOT / "manifests" / "generated" / "sigil-source-inventory.json"
SIGIL_RUNTIME_CATALOG_PATH = configured_path(CONFIG, "paths", "sigil_runtime_catalog", CONFIG_DIR, "../manifests/generated/sigil-runtime-catalog.json")
SIGIL_SCAN_LOCK = threading.Lock()
SIGIL_CATALOG_CACHE_LOCK = threading.Lock()
SIGIL_CATALOG_CACHE: tuple[int, dict[str, Any]] | None = None
SIGIL_DERIVED_CACHE_LOCK = threading.Lock()
SIGIL_DERIVED_CACHE_BUILD_LOCK = threading.Lock()
SIGIL_DERIVED_CACHE: tuple[tuple[Any, ...], dict[str, Any]] | None = None
SIGIL_AUDITED_CACHE_LOCK = threading.Lock()
SIGIL_AUDITED_CACHE: tuple[tuple[Any, ...], list[dict[str, Any]]] | None = None
SIGIL_CATEGORY_OVERRIDES_CACHE_LOCK = threading.Lock()
SIGIL_CATEGORY_OVERRIDES_CACHE: tuple[tuple[Any, ...], dict[str, str]] | None = None
SIGIL_FILTER_CACHE_LOCK = threading.Lock()
SIGIL_FILTER_CACHE: OrderedDict[tuple[Any, ...], list[dict[str, Any]]] = OrderedDict()
SIGIL_AUDIO_STATUS_LOCK = threading.Lock()
SIGIL_AUDIO_STATUS_PENDING: set[str] = set()
SIGIL_AUDIO_STATUS_OVERRIDES: dict[str, bool] = {}
HYBRID_ASR_MODEL_PATH = MODEL_ROOT / "asr" / "whisper-large-v3-turbo"
HYBRID_RECORDS_PATH = STATE_PATH.with_name(STATE_PATH.stem + "-hybrid-dubbing.json")
HYBRID_QUEUE_PATH = STATE_PATH.with_name(STATE_PATH.stem + "-hybrid-queue.json")
HYBRID_QUEUE_LOCK_PATH = HYBRID_QUEUE_PATH.with_suffix(".lock")
HYBRID_WORKER_LOCK_PATH = HYBRID_QUEUE_PATH.with_name(HYBRID_QUEUE_PATH.stem + "-worker.lock")
HYBRID_CANDIDATE_DIR = STATE_PATH.parent / "hybrid-dubbing-candidates"
HYBRID_CANDIDATE_STORAGE_LIMIT = 512 * 1024 * 1024
HYBRID_ASR_MODEL_ID = "openai/whisper-large-v3-turbo"
OMNIVOICE_MODEL_DIR = MODEL_ROOT / "tts" / "omnivoice"
OMNIVOICE_ADAPTERS_DIR = MODEL_ROOT / "tts" / "omnivoice-adapters"
OMNIVOICE_ADAPTER_SELECTION_PATH = OMNIVOICE_ADAPTERS_DIR / "selection.json"
VOXCPM2_ADAPTERS_DIR = MODEL_ROOT / "tts" / "voxcpm2-adapters"
VOXCPM2_ADAPTER_SELECTION_PATH = VOXCPM2_ADAPTERS_DIR / "selection.json"
OMNIVOICE_STAGING_DIR = MODEL_ROOT / "tts" / ".omnivoice-download"
OMNIVOICE_VENV_DIR = ROOT / ".tools" / "venvs" / "omnivoice"
OMNIVOICE_RUNTIME_MARKER = OMNIVOICE_VENV_DIR / ".omnivoice-ready.json"
OMNIVOICE_REQUIREMENTS = ROOT / "requirements-omnivoice.txt"
PACKAGE_DIR = ROOT / "generated" / "packages"
PACKAGE_RELEASE_LOCK = threading.RLock()
PACKAGE_JOB_LOG_LIMIT = 80
PACKAGE_BUILD_PROGRESS_INTERVAL = 25
PACKAGE_AUDIO_COPY_WORKERS = 4
RUNTIME_STATS_PATH = Path(os.environ.get("PST_TEST_RUNTIME_STATS_PATH", ROOT / "manifests" / "generated" / "runtime-stats.json")).expanduser().resolve()
VERSION_PATH = ROOT / "VERSION"
WEIDU_EXE = ROOT / ".tools" / "weidu-v250" / "WeiDU-Windows" / "weidu.exe"
MOD_LAUNCHER_EXE = ROOT / ".tools" / "mod-launcher" / "PST_Voices_Launcher.exe"
MOD_LAUNCHER_NAME = "PST_Voices_Launcher.exe"
PST_FOREVER_RUNTIME_DIR = ROOT / ".tools" / "pst-ee-forever" / "sigil-voice-runtime"
PST_FOREVER_RUNTIME_SOURCE = "https://github.com/b5635/pst-ee-forever/tree/e540cfc54b4a62ce65e7140ebf430500e7c4a8a8"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_LOCAL_VOICE_IMPORT_BYTES = 500 * 1024 * 1024
ALLOWED_VOICE_SUFFIXES = {".wav", ".ogg", ".flac"}
LOCAL_HOSTNAMES = {"127.0.0.1", "localhost"}
DEFAULT_VOICE_CONTROLS = {"mode": "controlled", "accent": "polish", "pitch": "natural", "timbre": "", "style": "", "inference_steps": 30, "cfg_value": 2.0, "normalize": False, "retry_badcase": True, "retry_badcase_max_times": 3, "retry_badcase_ratio_threshold": 6.0, "reverb_steps": 8, "reverb_speed": 1.0, "reverb_remasking": True}
DEFAULT_GLOBAL_INFERENCE_STEPS = 30
VOICE_QUALITY_VERSION = 7
DRAMA3_ENGINE_IDS = frozenset((*DRAMA3_ENGINES, W4A8_ENGINE_ID))
TTS_ENGINES = {"voxcpm2": "VoxCPM2", "reverb": "Reverb-TTS", "omnivoice": "OmniVoice", **DRAMA3_ENGINES,
               W4A8_ENGINE_ID: "Drama 3 · W4A8 · PyTorch"}
MAX_SAMPLE_TEXT = 1200
MAX_VOICE_DESCRIPTION = 500
MAX_PREVIEW_TEXT = 240
MAX_ACTING_INSTRUCTION = 240
ACTING_INTENTS = {"neutral", "happy", "sad", "angry", "afraid", "ironic", "tender", "curious", "reluctant", "disgusted", "determined"}
ACTING_DELIVERIES = {"neutral", "whisper", "hiss", "raised", "calm", "firm", "trembling", "breathy", "crying", "laughing", "slow", "quick"}
REVOICED_READ_ALOUD_CATEGORIES = frozenset({"examine", "journal", "quest", "biography", "bestiary", "character_help", "item", "spell", "other"})
REVOICED_DIALOGUE_CATEGORIES = frozenset({"dialogue", "restored_dialogue"})
SIGIL_TEST_AUDIO_TEXT_PATTERN = re.compile(
    r"^\s*[\"'“‘]?\s*this is a test\.\s*had this been a real journal entry\b",
    re.IGNORECASE,
)
PREVIEW_INFERENCE_STEPS = 10
NARRATOR_PROFILE_ID = "narrator"
NAMELESS_PROFILE_ID = "nameless"
# This shared STRREF belongs to the NPC line (HB2894V), not a player response.
NPC_OWNED_NAMELESS_STRREFS = frozenset({2894})
VOICE_PIPELINE_VERSION = "quoted-roles-clean-text-v3-chunked"
LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(logging.INFO)
ACTIVE_GENERATION_STATES = {"queued", "running", "cancelling"}
TERMINAL_GENERATION_STATES = {"completed", "completed_with_errors", "failed", "cancelled"}


class GenerationCancelled(Exception):
    """Stop a generation job without treating cancellation as a synthesis error."""


class ServerLogBuffer(logging.Handler):
    def __init__(self, capacity: int = 200) -> None:
        super().__init__()
        self.entries: deque[dict[str, str]] = deque(maxlen=capacity)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = record.getMessage()
            if not message.startswith(("Generowanie ", "Zadanie ")):
                return
            message = message.replace("\r", "").strip()
            if record.exc_info:
                message = f"{message}\n{logging.Formatter().formatException(record.exc_info)}"
            if len(message) > 1200:
                message = message[:1197] + "…"
            self.entries.append({
                "time": datetime.fromtimestamp(record.created).strftime("%H:%M:%S"),
                "level": record.levelname,
                "logger": record.name,
                "message": message,
            })
        except Exception:
            self.handleError(record)

    def snapshot(self, limit: int) -> list[dict[str, str]]:
        self.acquire()
        try:
            return [dict(entry) for entry in list(self.entries)[-limit:]]
        finally:
            self.release()

    def append_tqdm_progress(self, job_id: str, message: str) -> None:
        self.acquire()
        try:
            self.entries.append({
                "time": datetime.now().strftime("%H:%M:%S"),
                "level": "INFO",
                "logger": __name__,
                "message": f"Generowanie {job_id}: [tqdm] {message}",
            })
        finally:
            self.release()


SERVER_LOG_BUFFER = ServerLogBuffer()
SERVER_LOG_BUFFER.setLevel(logging.INFO)
logging.getLogger().addHandler(SERVER_LOG_BUFFER)


def configure_server_logging() -> None:
    for logger_name in ("uvicorn", "uvicorn.access"):
        target_logger = logging.getLogger(logger_name)
        if SERVER_LOG_BUFFER not in target_logger.handlers:
            target_logger.addHandler(SERVER_LOG_BUFFER)

    if not any(getattr(handler, "_voice_studio_console", False) for handler in LOGGER.handlers):
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
        console_handler._voice_studio_console = True
        LOGGER.addHandler(console_handler)


configure_server_logging()

ANSI_ESCAPE_PATTERN = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
TQDM_PROGRESS_PATTERN = re.compile(
    r"(?P<percent>\d+(?:\.\d+)?)%\|.*?\|\s*\d+/\d+\s+\[[^\]]*,\s*(?P<rate>\d+(?:\.\d+)?)\s*(?P<unit>it/s|s/it)\]"
)


class GenerationProgressCapture:
    def __init__(self, job_id: str, stream: Any) -> None:
        self.job_id = job_id
        self.stream = stream
        self.pending = ""

    def write(self, value: str) -> int:
        written = self.stream.write(value)
        parts = re.split(r"[\r\n]+", self.pending + value)
        self.pending = parts.pop()
        for part in parts:
            self._record_progress(part)
        return written

    def flush(self) -> None:
        self.stream.flush()

    def _record_progress(self, line: str) -> None:
        clean_line = ANSI_ESCAPE_PATTERN.sub("", line).strip()
        if TQDM_PROGRESS_PATTERN.search(clean_line):
            SERVER_LOG_BUFFER.append_tqdm_progress(self.job_id, clean_line)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.stream, name)


def load_manifest() -> dict[str, Any]:
    test_manifest = os.environ.get("PST_TEST_MANIFEST")
    if test_manifest:
        path = Path(test_manifest).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Nie znaleziono manifestu testowego: {path}")
        return json.loads(path.read_text(encoding="utf-8"))
    if not MANIFEST_PATH.is_file():
        build_manifest(CONFIG_PATH, MANIFEST_PATH)
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


NON_DIALOGUE_PLACEHOLDER_STRREFS = frozenset({63485, 59631, 59632, 59633, 59634, 40231, 40234, 40266})


def manifest_without_non_dialogue_placeholders(
    manifest: dict[str, Any], excluded_strrefs: Collection[int] = NON_DIALOGUE_PLACEHOLDER_STRREFS,
) -> dict[str, Any]:
    excluded = {int(value) for value in excluded_strrefs}
    lines = [line for line in manifest.get("lines", []) if int(line.get("strref", -1)) not in excluded]
    totals_by_speaker = Counter(line["speaker_id"] for line in lines)
    totals_by_group = Counter(line["group_id"] for line in lines)
    characters = [
        {**character, "total": totals_by_speaker.get(character["speaker_id"], 0)}
        for character in manifest.get("characters", [])
    ]
    summary = {
        **manifest.get("summary", {}),
        "total_lines": len(lines),
        "with_original_audio": sum(bool(line.get("has_original_audio")) for line in lines),
        "without_resref": sum(not line.get("resref") for line in lines),
        "missing_original_audio": sum(bool(line.get("original_audio_missing")) for line in lines),
        "missing_polish_text": sum(bool(line.get("polish_text_missing")) for line in lines),
        "groups": dict(totals_by_group),
    }
    return {**manifest, "lines": lines, "characters": characters, "summary": summary}


def load_project_translations() -> dict[str, Any]:
    if not PROJECT_TRANSLATIONS_PATH.is_file():
        return {"translations": {}, "excluded_strrefs": [], "silent_strrefs": []}
    try:
        data = json.loads(PROJECT_TRANSLATIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Nie można wczytać tłumaczeń projektu: {PROJECT_TRANSLATIONS_PATH}") from error
    translations = data.get("translations") if isinstance(data, dict) else None
    excluded = data.get("excluded_strrefs", []) if isinstance(data, dict) else None
    silent = data.get("silent_strrefs", []) if isinstance(data, dict) else None
    if not isinstance(translations, dict) or not isinstance(excluded, list) or not isinstance(silent, list):
        raise RuntimeError(f"Nieprawidłowy format tłumaczeń projektu: {PROJECT_TRANSLATIONS_PATH}")
    silent_ids = {str(value) for value in silent if str(value).isdigit()}
    if len(silent_ids) != len(silent):
        raise RuntimeError(f"Nieprawidłowy wpis ciszy projektu: {PROJECT_TRANSLATIONS_PATH}")
    if any(not str(key).isdigit() or not isinstance(value, str) or not (has_polish_text(value) or (str(key) in silent_ids and value.strip() == ".")) for key, value in translations.items()):
        raise RuntimeError(f"Nieprawidłowy wpis tłumaczenia projektu: {PROJECT_TRANSLATIONS_PATH}")
    if any(not str(value).isdigit() for value in excluded):
        raise RuntimeError(f"Nieprawidłowy wpis wykluczenia projektu: {PROJECT_TRANSLATIONS_PATH}")
    if any(str(value) not in translations or translations[str(value)].strip() != "." for value in silent):
        raise RuntimeError(f"Cichy wpis musi mieć kropkę jako tekst: {PROJECT_TRANSLATIONS_PATH}")
    return {"translations": translations, "excluded_strrefs": [int(value) for value in excluded], "silent_strrefs": [int(value) for value in silent]}


def valid_voice_design_sample_shape(sample: dict[str, Any]) -> bool:
    return _valid_voice_design_sample_shape(sample, MAX_VOICE_DESCRIPTION, MAX_SAMPLE_TEXT)


def valid_persisted_state_shape(state: Any) -> bool:
    dependencies = StateValidationDependencies(
        tts_engines=TTS_ENGINES,
        default_global_inference_steps=DEFAULT_GLOBAL_INFERENCE_STEPS,
        default_audio_output_profile=DEFAULT_AUDIO_OUTPUT_PROFILE,
        known_voice_ids={"narrator", "nameless", *CHARACTER_BY_ID.keys()},
        acting_intents=ACTING_INTENTS,
        acting_deliveries=ACTING_DELIVERIES,
        max_acting_instruction=MAX_ACTING_INSTRUCTION,
        normalize_audio_output_profile=normalize_audio_output_profile,
        normalize_drama3_settings=normalize_drama3_settings,
        normalize_w4a8_resource_settings=normalize_w4a8_resource_settings,
        normalize_reference_tuning=normalize_reference_tuning,
        normalize_reference_gender=normalize_reference_gender,
    )
    return _valid_persisted_state_shape(state, dependencies, MAX_VOICE_DESCRIPTION, MAX_SAMPLE_TEXT)


def is_local_mutation_origin(request: Request, origin: str | None) -> bool:
    try:
        host = urlsplit(f"http://{request.headers.get('host', '')}")
        if host.hostname not in LOCAL_HOSTNAMES or host.port is None:
            return False
        if not origin:
            return False
        source = urlsplit(origin)
        return (
            source.scheme == "http"
            and source.hostname in LOCAL_HOSTNAMES
            and source.port == host.port
            and source.username is None
            and source.password is None
            and source.path in {"", "/"}
        )
    except ValueError:
        return False


class UnicodeJsonResponse(JSONResponse):
    def render(self, content: Any) -> bytes:
        return json.dumps(content, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii")


MANIFEST = manifest_without_non_dialogue_placeholders(load_manifest())
PROJECT_TRANSLATIONS = load_project_translations()
PROJECT_POLISH_TEXT_OVERRIDES = PROJECT_TRANSLATIONS["translations"]
PROJECT_EXCLUDED_STRREFS = set(PROJECT_TRANSLATIONS["excluded_strrefs"]) | set(NON_DIALOGUE_PLACEHOLDER_STRREFS)
PROJECT_SILENT_STRREFS = set(PROJECT_TRANSLATIONS["silent_strrefs"])
try:
    ORIGINAL_SOUNDS = original_sounds(GAME_ROOT_AT_START)
except (OSError, ValueError, struct.error) as error:
    LOGGER.warning("Nie udało się odczytać oryginalnego polskiego dubbingu: %s", error)
    ORIGINAL_SOUNDS = {}
LINES = MANIFEST["lines"]
LINE_BY_ID = {line["id"]: line for line in LINES}
NAMELESS_DIALOGUE_RESOURCE_SPEAKERS: dict[str, set[str]] = {}
NAMELESS_DIALOGUE_RESOURCE_SPEAKER_IDS: dict[str, set[str]] = {}
for _manifest_line in LINES:
    _manifest_speaker = str(_manifest_line.get("speaker_name") or "").strip()
    _manifest_speaker_id = str(_manifest_line.get("speaker_id") or "").strip()
    for _dialogue_resource in _manifest_line.get("game_dialog_resources", []):
        if _manifest_speaker and isinstance(_dialogue_resource, str):
            NAMELESS_DIALOGUE_RESOURCE_SPEAKERS.setdefault(_dialogue_resource.upper(), set()).add(_manifest_speaker)
            if _manifest_speaker_id:
                NAMELESS_DIALOGUE_RESOURCE_SPEAKER_IDS.setdefault(_dialogue_resource.upper(), set()).add(_manifest_speaker_id)
NAMELESS_CATALOG_CACHE_LOCK = threading.Lock()
NAMELESS_CATALOG_CACHE: tuple[dict[int, dict], dict[int, dict]] | None = None
NAMELESS_SUMMARY_CACHE_LOCK = threading.Lock()
NAMELESS_SUMMARY_CACHE: tuple[dict[str, Any], int, dict[str, Any]] | None = None
NAMELESS_AUDIO_INVENTORY_CACHE_LOCK = threading.Lock()
# App writes invalidate the index immediately; this TTL catches audio changed outside the studio.
NAMELESS_AUDIO_INVENTORY_CACHE_SECONDS = 600
CHARACTER_BY_ID = {character["speaker_id"]: character for character in MANIFEST["characters"]}
LINES_BY_CHARACTER: dict[str, list[dict[str, Any]]] = {}
LINES_BY_GROUP: dict[str, list[dict[str, Any]]] = {}
for _line in LINES:
    LINES_BY_CHARACTER.setdefault(_line["speaker_id"], []).append(_line)
    LINES_BY_GROUP.setdefault(_line["group_id"], []).append(_line)
DIALOGUE_SEARCH_INDEX = {
    line["id"]: (
        str(line.get("english_text") or "").casefold(),
        str(PROJECT_POLISH_TEXT_OVERRIDES.get(str(line["strref"]), line.get("polish_text") or "")).casefold(),
        str(line["strref"]),
        str(line.get("speaker_name") or "").casefold(),
    )
    for line in LINES
}
DIALOGUE_SEARCH_NGRAM_CACHE: tuple[
    list[dict[str, Any]], dict[str, array], dict[str, tuple[int, ...]],
] | None = None
DIALOGUE_SEARCH_NGRAM_LOCK = threading.Lock()
DIALOGUE_SEARCH_NGRAM_BUILDING = False
DIALOGUE_SEARCH_NGRAM_RETRY: tuple[list[dict[str, Any]], float] | None = None


def _build_dialogue_search_ngram_index(lines: list[dict[str, Any]]) -> None:
    global DIALOGUE_SEARCH_NGRAM_CACHE, DIALOGUE_SEARCH_NGRAM_BUILDING, DIALOGUE_SEARCH_NGRAM_RETRY
    try:
        postings: dict[str, array] = {}
        lines_by_strref: dict[str, list[int]] = {}
        for line_index, line in enumerate(lines):
            fields = DIALOGUE_SEARCH_INDEX.get(line["id"], ())
            grams = {
                field[start:start + 3]
                for field in fields
                for start in range(max(0, len(field) - 2))
            }
            for gram in grams:
                postings.setdefault(gram, array("I")).append(line_index)
            lines_by_strref.setdefault(str(line["strref"]), []).append(line_index)
        cached_lines = {key: tuple(indices) for key, indices in lines_by_strref.items()}
        with DIALOGUE_SEARCH_NGRAM_LOCK:
            if LINES is lines:
                DIALOGUE_SEARCH_NGRAM_CACHE = (lines, postings, cached_lines)
    except Exception:
        LOGGER.exception("Nie udało się zbudować indeksu wyszukiwania kwestii.")
        with DIALOGUE_SEARCH_NGRAM_LOCK:
            DIALOGUE_SEARCH_NGRAM_RETRY = (lines, perf_counter() + 60)
    finally:
        with DIALOGUE_SEARCH_NGRAM_LOCK:
            DIALOGUE_SEARCH_NGRAM_BUILDING = False


def _schedule_dialogue_search_ngram_build(lines: list[dict[str, Any]]) -> None:
    global DIALOGUE_SEARCH_NGRAM_BUILDING
    try:
        timer = threading.Timer(0.5, _build_dialogue_search_ngram_index, args=(lines,))
        timer.name = "dialogue-search-index"
        timer.daemon = True
        timer.start()
    except RuntimeError:
        with DIALOGUE_SEARCH_NGRAM_LOCK:
            DIALOGUE_SEARCH_NGRAM_BUILDING = False


def dialogue_search_ngram_index(
    background_tasks: BackgroundTasks | None = None,
) -> tuple[dict[str, array], dict[str, tuple[int, ...]]] | None:
    global DIALOGUE_SEARCH_NGRAM_BUILDING
    lines = LINES
    with DIALOGUE_SEARCH_NGRAM_LOCK:
        cached = DIALOGUE_SEARCH_NGRAM_CACHE
        if cached is not None and cached[0] is lines:
            return cached[1], cached[2]
        if DIALOGUE_SEARCH_NGRAM_BUILDING:
            return None
        retry = DIALOGUE_SEARCH_NGRAM_RETRY
        if retry is not None and retry[0] is lines and perf_counter() < retry[1]:
            return None
        DIALOGUE_SEARCH_NGRAM_BUILDING = True
    if background_tasks is not None:
        background_tasks.add_task(_schedule_dialogue_search_ngram_build, lines)
    else:
        _schedule_dialogue_search_ngram_build(lines)
    return None


def dialogue_search_matches(
    query: str,
    normalized_overrides: dict[str, str],
    background_tasks: BackgroundTasks | None = None,
) -> list[dict[str, Any]] | None:
    if len(query) < 3:
        return None
    index = dialogue_search_ngram_index(background_tasks)
    if index is None:
        return None
    postings, lines_by_strref = index
    query_grams = {query[start:start + 3] for start in range(len(query) - 2)}
    matching_postings = [postings.get(gram) for gram in query_grams]
    if any(posting is None for posting in matching_postings):
        candidate_indices: set[int] = set()
    else:
        ordered_postings = sorted(matching_postings, key=len)
        candidate_indices = set(ordered_postings[0]) if ordered_postings else set()
        for posting in ordered_postings[1:]:
            candidate_indices.intersection_update(posting)
    for strref, text in normalized_overrides.items():
        if query in text:
            candidate_indices.update(lines_by_strref.get(strref, ()))
    matches = []
    for index in sorted(candidate_indices):
        line = LINES[index]
        fields = DIALOGUE_SEARCH_INDEX.get(line["id"])
        if fields is None:
            fields = (
                str(line.get("english_text") or "").casefold(),
                str(line.get("polish_text") or "").casefold(),
                str(line["strref"]),
                str(line.get("speaker_name") or "").casefold(),
            )
        polish_text = normalized_overrides.get(str(line["strref"]), fields[1])
        if any(query in field for field in (fields[0], polish_text, fields[2], fields[3])):
            matches.append(line)
    return matches


def read_runtime_stats() -> dict[str, int | float]:
    keys = (
        "dialogue_seconds", "dialogue_audio_seconds", "dialogue_task_seconds", "dialogue_calls", "dialogue_failures", "dialogue_files",
        "sample_seconds", "sample_audio_seconds", "sample_task_seconds", "sample_calls", "sample_failures", "sample_files",
    )
    defaults: dict[str, int | float] = {key: 0.0 if key.endswith(("_seconds", "_audio_seconds")) else 0 for key in keys}
    if not RUNTIME_STATS_PATH.is_file():
        return defaults
    try:
        stored = json.loads(RUNTIME_STATS_PATH.read_text(encoding="utf-8"))
        if not isinstance(stored, dict):
            raise ValueError("statistics root must be an object")
        for key in keys:
            value = stored.get(key, defaults[key])
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"invalid runtime statistic: {key}")
            defaults[key] = value
    except (OSError, json.JSONDecodeError, ValueError) as error:
        LOGGER.error("Nie można wczytać trwałych statystyk generowania %s: %s", RUNTIME_STATS_PATH, error)
    return defaults


def read_state() -> dict[str, Any]:
    empty_state = {"selected_ids": [], "approved_ids": [], "voice_profiles": {}, "voice_samples": {}, "local_voice_names": {}, "acting_directions": {}, "polish_text_overrides": {}, "revoiced_categories": {}, "sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "sigil_acting_directions": {}, "sigil_active_catalog_samples": {}, "revoiced_voice_routes": {}, "nameless_response_overrides": {}, "nameless_voice_assignments": {}, "pronunciation_rules": [], "excluded_strrefs": [], "included_strrefs": [], "replace_original_strrefs": [], "tts_engine": "voxcpm2", "global_inference_steps": DEFAULT_GLOBAL_INFERENCE_STEPS, "voice_quality_version": VOICE_QUALITY_VERSION, "audio_output_profile": DEFAULT_AUDIO_OUTPUT_PROFILE, "w4a8_resource_settings": normalize_w4a8_resource_settings({})}
    if not STATE_PATH.is_file():
        return empty_state
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Nie można wczytać stanu aplikacji: {STATE_PATH}") from error
    if not valid_persisted_state_shape(state):
        raise RuntimeError(f"Nieprawidłowy format stanu aplikacji: {STATE_PATH}")
    replaced = {int(value) for value in state.get("replace_original_strrefs", [])}
    valid_ids = {line["id"] for line in LINES if line["strref"] not in ORIGINAL_SOUNDS or line["strref"] in replaced}
    return {
        "selected_ids": [value for value in state.get("selected_ids", []) if value in valid_ids],
        "approved_ids": state.get("approved_ids", []),
        **({"legacy_approved_ids": state["legacy_approved_ids"]} if "legacy_approved_ids" in state else {}),
        **({"legacy_audio_engine": state["legacy_audio_engine"]} if "legacy_audio_engine" in state else {}),
        "voice_profiles": state.get("voice_profiles", {}),
        "drama3_reference_tuning": state.get("drama3_reference_tuning", {}),
        "drama3_reference_gender": state.get("drama3_reference_gender", {}),
        "nameless_responses": state.get("nameless_responses", {}),
        "nameless_directions": state.get("nameless_directions", {}),
        "nameless_text_overrides": state.get("nameless_text_overrides", {}),
        "nameless_response_overrides": state.get("nameless_response_overrides", {}),
        "nameless_voice_assignments": state.get("nameless_voice_assignments", {}),
        "voice_samples": state.get("voice_samples", {}),
        "local_voice_names": state.get("local_voice_names", {}),
        "acting_directions": state.get("acting_directions", {}),
        "polish_text_overrides": state.get("polish_text_overrides", {}),
        "revoiced_categories": state.get("revoiced_categories", {}),
        "sigil_categories": state.get("sigil_categories", {}),
        "sigil_text_overrides": state.get("sigil_text_overrides", {}),
        "sigil_voice_routes": state.get("sigil_voice_routes", {}),
        "sigil_acting_directions": state.get("sigil_acting_directions", {}),
        "sigil_active_catalog_samples": state.get("sigil_active_catalog_samples", {}),
        "revoiced_voice_routes": state.get("revoiced_voice_routes", {}),
        "pronunciation_rules": state.get("pronunciation_rules", []),
        "excluded_strrefs": state.get("excluded_strrefs", []),
        "included_strrefs": state.get("included_strrefs", []),
        "replace_original_strrefs": sorted(replaced & {line["strref"] for line in LINES}),
        "tts_engine": state.get("tts_engine", "voxcpm2"),
        "drama3_settings": normalize_drama3_settings(state.get("drama3_settings", {})),
        "w4a8_resource_settings": normalize_w4a8_resource_settings(state.get("w4a8_resource_settings", {})),
        "global_inference_steps": state.get("global_inference_steps", DEFAULT_GLOBAL_INFERENCE_STEPS),
        "voice_quality_version": state.get("voice_quality_version", 1),
        "audio_output_profile": normalize_audio_output_profile(state.get("audio_output_profile", DEFAULT_AUDIO_OUTPUT_PROFILE)),
    }


STATE = read_state()
STATE_REVISION = 0
STATE_REPOSITORY = StateRepository()
PROJECT_AUDIO_STATUS_LOCK = threading.RLock()
PROJECT_AUDIO_STATUS_BUILD_LOCK = threading.Lock()
AUDIO_LIBRARY_INDEX_BUILD_LOCK = threading.Lock()
PROJECT_AUDIO_STATUS_REVISION = 0
PROJECT_AUDIO_STATUS_CACHE: tuple[int, str, dict[str, tuple[tuple[Any, ...], dict[str, bool]]]] | None = None
PROJECT_AUDIO_STATUS_CACHE_STATE_KEY: str | None = None
AUDIO_LIBRARY_INDEX_CACHE: tuple[int, str, list[tuple[dict[str, Any], dict[str, Any], Path]]] | None = None
AUDIO_LIBRARY_INVENTORY_CACHE: tuple[int, str, dict[Path, dict[str, tuple[Path, float]]]] | None = None
JOB_LOCK = threading.RLock()
MODEL_LOCK = threading.Lock()
MODEL_STATE_LOCK = threading.RLock()
MODEL_LOAD_STALL_THRESHOLD_SECONDS = 45
MODEL_LOAD_API_WAIT_WARNING_SECONDS = 60
MODEL_LOAD_MONITORED_ENGINES = frozenset({"drama3-w4a8"})
GENERATION_LOCK = threading.Lock()
DRAMA_REFERENCE_PREVIEW_LOCK = threading.Lock()
MODEL_AUDIO_INVENTORY_LINE_THRESHOLD = 64
MODEL_AUDIO_RECORD_CACHE: tuple[str, str, int, dict[str, tuple[str, str, dict[str, Any]]]] | None = None
DRAMA3_PILOT_CANCEL = threading.Event()
DRAMA3_PILOT_ACTIVE = False
AUDIO_QUALITY_LOCK = threading.Lock()
MODEL_TRANSITION_LOCK = threading.Lock()
LOCAL_MODEL_OPERATION_LOCK = threading.RLock()
W4A8_MOVE_JOBS_LOCK = threading.RLock()
W4A8_MOVE_JOBS: dict[str, dict[str, Any]] = {}
W4A8_MOVE_JOB_HISTORY_LIMIT = 100
W4A8_MOVE_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="w4a8-model-move")
REVIEW_BULK_JOB_HISTORY_LIMIT = 24
REVIEW_BULK_JOBS_LOCK = threading.RLock()
REVIEW_BULK_JOBS: dict[str, dict[str, Any]] = {}
REVIEW_BULK_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bulk-audio-review")
RUNTIME_STATS_LOCK = threading.Lock()
GPU_STATS_LOCK = threading.Lock()
GPU_STATS_CACHE: dict[str, Any] = {"available": None, "name": None, "total_bytes": None, "free_bytes": None, "allocated_bytes": None, "reserved_bytes": None, "error": None}
GPU_STATS_CACHE_AT = 0.0
GPU_STATS_CACHE_TTL = 5.0
EXTERNAL_GPU_STATS: dict[str, Any] = {}
EXTERNAL_GPU_STATS_AT = -GPU_STATS_CACHE_TTL
JOBS: dict[str, dict[str, Any]] = {}
CANCEL_EVENTS: dict[str, threading.Event] = {}
SIGIL_JOB_RECOVERY: dict[str, dict[str, Any]] = {}
SIGIL_JOB_HISTORY_LIMIT = 40
AUDIO_CONVERSION_JOBS: dict[str, dict[str, Any]] = {}
AUDIO_CONVERSION_CANCEL_EVENTS: dict[str, threading.Event] = {}
AUDIO_CONVERSION_LOCK = threading.RLock()
HYBRID_DUBBING_LOCK = threading.RLock()
ASR_RUNTIME_LOCK = threading.RLock()
ASR_MODEL_RUNTIMES: dict[str, AsrModelRuntime] = {}
ASR_MODEL_RUNTIMES[str(HYBRID_ASR_MODEL_PATH)] = AsrModelRuntime(HYBRID_ASR_MODEL_PATH, operation_lock=GENERATION_LOCK)
HYBRID_DUBBING_JOBS: dict[str, dict[str, Any]] = {}
HYBRID_DUBBING_CANCEL_EVENTS: dict[str, threading.Event] = {}
HYBRID_BATCH_LOCK = threading.RLock()
HYBRID_BATCH_STATE: dict[str, Any] | None = None
HYBRID_BATCH_CANCEL_EVENTS: dict[str, threading.Event] = {}
HYBRID_BATCH_CHILDREN: dict[str, str] = {}
HYBRID_BATCH_THREAD: threading.Thread | None = None
HYBRID_BATCH_MAX_ITEMS = 250
AUDIO_LIBRARY_PROGRESS_LOCK = threading.RLock()
AUDIO_LIBRARY_PROGRESS: dict[str, dict[str, Any]] = {}
VOICE_DESIGN_PROGRESS_LOCK = threading.RLock()
LOCAL_VOICE_IMPORT_LOCK = threading.RLock()
VOICE_DESIGN_PROGRESS: dict[str, Any] = {"id": None, "active": False, "stage": "idle", "message": "", "updated_at": None}
PACKAGE_JOBS: dict[str, dict[str, Any]] = {}
AUDIO_VERSION_DELETION_JOBS: dict[str, dict[str, Any]] = {}
AUDIO_VERSION_SELECTION_JOBS: dict[str, dict[str, Any]] = {}
MAX_AUDIO_VERSION_DELETION_ITEMS = 20000
MAX_AUDIO_VERSION_SELECTION_UPDATES = 100
LINE_JOB_STATUS: dict[str, str] = {}
TTS_MODEL: Any = None
TORCH_MODULE: Any = None
OMNIVOICE_WORKER: OmniVoiceWorker | None = None
OMNIVOICE_INSTALL_LOCK = threading.RLock()
OMNIVOICE_STORAGE_LOCK = threading.Lock()
OMNIVOICE_ADAPTER_LOCK = threading.RLock()
VOXCPM2_ADAPTER_LOCK = threading.RLock()
OMNIVOICE_INSTALL_STATE: dict[str, Any] = {"status": "idle", "progress": 0, "message": "", "error": None}
OMNIVOICE_INSTALL_CANCEL = threading.Event()
OMNIVOICE_INSTALL_PROCESS: subprocess.Popen[str] | None = None
MODEL_STATUS: dict[str, Any] = {"status": "unloaded", "loaded_at": None, "device": None, "last_error": None, "engine_id": "voxcpm2"}
APP_STARTED_AT = time()
RUNTIME_STAT_KEYS = (
    "dialogue_seconds", "dialogue_audio_seconds", "dialogue_task_seconds", "dialogue_calls", "dialogue_failures", "dialogue_files",
    "sample_seconds", "sample_audio_seconds", "sample_task_seconds", "sample_calls", "sample_failures", "sample_files",
)
RUNTIME_STATS = read_runtime_stats()
SESSION_STATS = {key: 0.0 if key.endswith(("_seconds", "_audio_seconds")) else 0 for key in RUNTIME_STAT_KEYS}
ENGINE_STATS_PATH = RUNTIME_STATS_PATH.with_name(RUNTIME_STATS_PATH.stem + "-engines.json")
ENGINE_STATS = {}
ENGINE_SESSION_STATS = {}
try:
    if ENGINE_STATS_PATH.is_file():
        ENGINE_STATS = json.loads(ENGINE_STATS_PATH.read_text(encoding="utf-8"))
        if not isinstance(ENGINE_STATS, dict):
            raise ValueError("Nieprawidłowy format statystyk silników.")
except (OSError, ValueError) as error:
    LOGGER.error("Nie można odczytać statystyk silników: %s", error)
    ENGINE_STATS = {}
PILOT_INDEX: dict[str, Path] = {}
if PILOT_DIR.is_dir():
    for _path in sorted(PILOT_DIR.glob("*_PL*.wav"), key=lambda path: path.stat().st_mtime, reverse=True):
        _resref = _path.name.split("_PL", 1)[0].upper()
        PILOT_INDEX.setdefault(_resref, _path)


def save_state(new_state: dict[str, Any]) -> None:
    global STATE, STATE_REVISION, MODEL_AUDIO_CATALOG_CACHE, MODEL_AUDIO_CATALOG_REVISION
    legacy_changed = any(STATE.get(key) != new_state.get(key) for key in ("legacy_audio_engine", "legacy_approved_ids"))
    write_state_atomically(STATE_PATH, new_state)
    with STATE_LOCK:
        STATE = new_state
        STATE_REVISION = STATE_REPOSITORY.advance_revision()
    if legacy_changed:
        with PROJECT_AUDIO_STATUS_LOCK:
            MODEL_AUDIO_CATALOG_CACHE = None
            MODEL_AUDIO_CATALOG_REVISION += 1


def state_snapshot() -> dict[str, Any]:
    return _state_snapshot(STATE, STATE_LOCK)


def dialogue_state_snapshot(*, exclude_nameless_state: bool = False) -> dict[str, Any]:
    return _dialogue_state_snapshot(STATE, STATE_LOCK, STATE_REPOSITORY.revision, exclude_nameless_state=exclude_nameless_state)


def update_state(transform) -> dict[str, Any]:
    return _update_state(STATE, STATE_LOCK, transform, save_state)


def _rollback_state_update_if_unchanged(previous: dict[str, Any], applied: dict[str, Any]) -> None:
    _rollback_state_if_unchanged(STATE, STATE_LOCK, previous, applied, save_state)


def default_reference(speaker_id: str, state: dict[str, Any] | None = None) -> dict[str, Any] | None:
    if speaker_id in {NARRATOR_PROFILE_ID, NAMELESS_PROFILE_ID}:
        return None
    line = recommended_reference_line(speaker_id)
    if not line:
        line = next((item for item in LINES_BY_CHARACTER.get(speaker_id, []) if item["original_audio"]), None)
    if not line:
        return None
    return {"kind": "mod", "line_id": line["id"], "transcript": line["english_text"], "reference_language": "en", "controls": project_default_voice_controls(speaker_id, state)}


def project_default_voice_controls(speaker_id: str | None = None, state: dict[str, Any] | None = None) -> dict[str, Any]:
    current_state = state if state is not None else state_snapshot()
    controls = {**DEFAULT_VOICE_CONTROLS, "inference_steps": current_state.get("global_inference_steps", DEFAULT_GLOBAL_INFERENCE_STEPS)}
    return {**controls, "mode": "controlled", "accent": "polish"} if speaker_id == NARRATOR_PROFILE_ID else controls


def voice_controls_for_speaker(speaker_id: str, controls: dict[str, Any] | None) -> dict[str, Any]:
    normalized = normalized_voice_controls({}, controls)
    return {**normalized, "mode": "controlled", "accent": "polish"} if speaker_id == NARRATOR_PROFILE_ID else normalized


def normalized_voice_controls(payload: dict[str, Any], fallback: dict[str, Any] | None = None) -> dict[str, Any]:
    current = fallback or project_default_voice_controls()
    mode = payload.get("mode", current.get("mode", "controlled"))
    accent = payload.get("accent", current.get("accent", "polish"))
    pitch = payload.get("pitch", current.get("pitch", "natural"))
    if (
        not isinstance(mode, str)
        or mode not in {"controlled", "faithful"}
        or not isinstance(accent, str)
        or accent not in {"polish", "source"}
        or not isinstance(pitch, str)
        or pitch not in {"natural", "lower", "higher"}
    ):
        raise HTTPException(status_code=400, detail="Nieprawidłowe ustawienie wymowy lub tonu.")
    timbre = str(payload.get("timbre", current.get("timbre", ""))).strip()
    style = str(payload.get("style", current.get("style", ""))).strip()
    if len(timbre) > 240 or len(style) > 240:
        raise HTTPException(status_code=400, detail="Opis barwy lub stylu może mieć maksymalnie 240 znaków.")
    try:
        current_steps = min(max(int(current.get("inference_steps", DEFAULT_GLOBAL_INFERENCE_STEPS)), 4), 50)
        inference_steps = int(payload.get("inference_steps", current_steps))
        cfg_value = float(payload.get("cfg_value", current.get("cfg_value", 2.0)))
        retry_badcase_max_times = int(payload.get("retry_badcase_max_times", current.get("retry_badcase_max_times", DEFAULT_VOICE_CONTROLS["retry_badcase_max_times"])))
        retry_badcase_ratio_threshold = float(payload.get("retry_badcase_ratio_threshold", current.get("retry_badcase_ratio_threshold", 6.0)))
        reverb_steps = int(payload.get("reverb_steps", current.get("reverb_steps", 8)))
        reverb_speed = float(payload.get("reverb_speed", current.get("reverb_speed", 1.0)))
    except (OverflowError, TypeError, ValueError) as error:
        raise HTTPException(status_code=400, detail="Nieprawidłowa wartość jakości lub CFG.") from error
    if isinstance(payload.get("inference_steps"), bool) or not 4 <= inference_steps <= 50:
        raise HTTPException(status_code=400, detail="Liczba kroków musi mieścić się w zakresie 4–50.")
    if not math.isfinite(cfg_value) or not 1.0 <= cfg_value <= 3.0:
        raise HTTPException(status_code=400, detail="Wartość CFG musi mieścić się w zakresie 1,0–3,0.")
    normalize = payload.get("normalize", current.get("normalize", False))
    retry_badcase = payload.get("retry_badcase", current.get("retry_badcase", True))
    reverb_remasking = payload.get("reverb_remasking", current.get("reverb_remasking", True))
    if not isinstance(normalize, bool) or not isinstance(retry_badcase, bool) or not isinstance(reverb_remasking, bool):
        raise HTTPException(status_code=400, detail="Normalizacja i ponawianie muszą być wartościami logicznymi.")
    if not 0 <= retry_badcase_max_times <= 5 or not math.isfinite(retry_badcase_ratio_threshold) or not 1.0 <= retry_badcase_ratio_threshold <= 20.0:
        raise HTTPException(status_code=400, detail="Limit prób musi mieścić się w 0–5, a próg długości w 1–20.")
    if not 1 <= reverb_steps <= 32 or not math.isfinite(reverb_speed) or not 0.7 <= reverb_speed <= 1.3:
        raise HTTPException(status_code=400, detail="Kroki Reverb muszą mieścić się w 1–32, a tempo w 0,7–1,3.")
    return {
        "mode": mode,
        "accent": accent,
        "pitch": pitch,
        "timbre": timbre,
        "style": style,
        "inference_steps": inference_steps,
        "cfg_value": cfg_value,
        "normalize": normalize,
        "retry_badcase": retry_badcase,
        "retry_badcase_max_times": retry_badcase_max_times,
        "retry_badcase_ratio_threshold": retry_badcase_ratio_threshold,
        "reverb_steps": reverb_steps,
        "reverb_speed": reverb_speed,
        "reverb_remasking": reverb_remasking,
    }


def reference_language(payload: dict[str, Any], fallback: str = "en") -> str:
    language = payload.get("reference_language", fallback)
    if not isinstance(language, str) or language not in {"en", "pl", "de", "fr", "es", "it", "pt"}:
        raise HTTPException(status_code=400, detail="Język próbki musi być jednym z języków obsługiwanych przez Reverb-TTS.")
    return language


def migrate_voice_quality_defaults() -> None:
    state = state_snapshot()
    quality_version = state.get("voice_quality_version", 1)
    migration_needed = quality_version < VOICE_QUALITY_VERSION
    migrated_profiles = {}
    for speaker_id, profile in state["voice_profiles"].items():
        controls = normalized_voice_controls({}, profile.get("controls"))
        if migration_needed:
            if quality_version < 6:
                controls = {**controls, "inference_steps": DEFAULT_GLOBAL_INFERENCE_STEPS}
            if speaker_id == NARRATOR_PROFILE_ID:
                controls = {**controls, "mode": "controlled", "accent": "polish"}
        migrated_profiles[speaker_id] = {**profile, "controls": controls}
    migrated_samples = {}
    for speaker_id, samples in state["voice_samples"].items():
        migrated_samples[speaker_id] = [
            {
                **sample,
                "controls": {
                    **normalized_voice_controls({}, sample.get("controls")),
                    **({"inference_steps": DEFAULT_GLOBAL_INFERENCE_STEPS} if quality_version < 6 else {}),
                },
            }
            if migration_needed and quality_version < 6
            else sample
            for sample in samples
        ]
    global_steps = state.get("global_inference_steps", DEFAULT_GLOBAL_INFERENCE_STEPS)
    if migration_needed and quality_version < 6:
        global_steps = DEFAULT_GLOBAL_INFERENCE_STEPS
    if migrated_profiles != state["voice_profiles"] or migrated_samples != state["voice_samples"] or migration_needed or global_steps != state.get("global_inference_steps"):
        update_state(lambda current: {**current, "voice_profiles": migrated_profiles, "voice_samples": migrated_samples, "global_inference_steps": global_steps, "voice_quality_version": VOICE_QUALITY_VERSION})


migrate_voice_quality_defaults()


def sigil_catalog_acting_direction(
    state: dict[str, Any], strref: int, speaker_id: str, text: str,
    item: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    direction = (
        _sigilCatalogStateValue(state, "sigil_acting_directions", item)
        if item is not None else state.get("sigil_acting_directions", {}).get(str(strref))
    )
    if not isinstance(direction, dict):
        return None
    if direction.get("speaker_id") != speaker_id or direction.get("text_sha256") != text_hash(text):
        return None
    return direction


def generation_options(
    text: str,
    profile: dict[str, Any],
    reference_path: Path,
    preview: bool = False,
    performance_instruction: str = "",
    prompt_path: Path | None = None,
    prompt_transcript: str | None = None,
) -> dict[str, Any]:
    controls = normalized_voice_controls({}, profile.get("controls"))
    speech_text = clean_target_tts_text(text)
    if not speech_text:
        raise RuntimeError("Tekst nie zawiera słów do wygenerowania po usunięciu znaczników.")
    if performance_instruction and controls["mode"] == "controlled":
        controls = {**controls, "style": " ".join(filter(None, (controls["style"], performance_instruction)))}
    rendered_text = speech_text if prompt_path is not None else controlled_text(speech_text, controls)
    options: dict[str, Any] = {
        "text": speech_text if controls["mode"] == "faithful" else rendered_text,
        "reference_wav_path": str(reference_path),
        "inference_timesteps": PREVIEW_INFERENCE_STEPS if preview else controls["inference_steps"],
        "cfg_value": controls["cfg_value"],
        "normalize": controls["normalize"],
        "retry_badcase": not preview and controls["retry_badcase"],
        "retry_badcase_max_times": controls["retry_badcase_max_times"],
        "retry_badcase_ratio_threshold": controls["retry_badcase_ratio_threshold"],
    }
    if controls["mode"] == "faithful":
        transcript = clean_tts_text(str(prompt_transcript if prompt_transcript is not None else profile.get("transcript", "")))
        if not transcript:
            raise RuntimeError("Tryb wiernego klonowania wymaga transkrypcji próbki referencyjnej.")
        options["prompt_wav_path"] = str(prompt_path or reference_path)
        options["prompt_text"] = transcript
    elif prompt_path is not None or prompt_transcript is not None:
        transcript = clean_tts_text(str(prompt_transcript or ""))
        if prompt_path is None or not transcript:
            raise RuntimeError("Próbka Hi‑Fi wymaga pliku WAV i dokładnej polskiej transkrypcji.")
        options["prompt_wav_path"] = str(prompt_path)
        options["prompt_text"] = transcript
    return options


def engine_generation_options(
    engine_id: str,
    model: Any,
    text: str,
    profile: dict[str, Any],
    reference_path: Path,
    preview: bool = False,
    performance_instruction: str = "",
    prompt_path: Path | None = None,
    prompt_transcript: str | None = None,
) -> dict[str, Any]:
    if engine_id == "voxcpm2":
        return generation_options(text, profile, reference_path, preview, performance_instruction, prompt_path, prompt_transcript)
    if engine_id in DRAMA3_ENGINES:
        # Drama accepts one reference, so prefer an explicitly selected, confirmed Hi-Fi sample.
        reference = prompt_path or reference_path
        transcript = prompt_transcript if prompt_path else str(profile.get("transcript", ""))
        options = drama3_options(text, reference, transcript or "", profile.get("drama3_settings"), engine_id)
        reference_tuning = effective_reference_tuning(
            profile.get("drama3_reference_tuning", {}), profile.get("drama3_reference_gender", {}),
        )
        return {**options, "options": {**options["options"], "reference_tuning": reference_tuning}}
    if engine_id == W4A8_ENGINE_ID:
        reference = prompt_path or reference_path
        transcript = prompt_transcript if prompt_path else str(profile.get("transcript", ""))
        options = drama3_options(text, reference, transcript or "", profile.get("drama3_settings"), "drama3-q4")
        return {**options, "options": {
            "temperature": 1.0, "top_p": 0.9,
            "reference_tuning": profile.get("drama3_reference_tuning", {}),
            "reference_gender": profile.get("drama3_reference_gender", {}),
        }}
    if engine_id == "omnivoice":
        speech_text = clean_omnivoice_text(text)
        transcript = str(profile.get("transcript", "")).strip()
        if not speech_text:
            raise RuntimeError("Tekst nie zawiera słów do wygenerowania po usunięciu znaczników.")
        if not transcript:
            raise RuntimeError("OmniVoice wymaga zatwierdzonej transkrypcji próbki referencyjnej.")
        voice = model.prepare_voice(reference_path, transcript, profile.get("reference_language", "pl"))
        controls = normalized_voice_controls({}, profile.get("controls"))
        instruction = " ".join(filter(None, (performance_instruction, controls.get("style", ""))))
        return {"text": speech_text, **voice, "language": "pl", "instruction": instruction or None, "num_step": controls["inference_steps"], "speed": 1.0}
    if engine_id != "reverb":
        raise RuntimeError(f"Nieobsługiwany silnik TTS: {engine_id}")
    speech_text = clean_target_tts_text(text)
    # Keep the reference transcript verbatim: Reverb aligns it with the audio.
    transcript = str(profile.get("transcript", "")).strip()
    if not speech_text:
        raise RuntimeError("Tekst nie zawiera słów do wygenerowania po usunięciu znaczników.")
    if not transcript:
        raise RuntimeError("Reverb wymaga dokładnej transkrypcji próbki głosu.")
    controls = normalized_voice_controls({}, profile.get("controls"))
    voice = model.prepare_voice(reference_path, transcript, profile.get("reference_language", "en"))
    steps = controls["reverb_steps"]
    if preview:
        steps = min(4, steps)
    return {
        "text": speech_text,
        "voice": voice,
        "language": "pl",
        "steps": steps,
        "speed": controls["reverb_speed"],
        "remasking": controls["reverb_remasking"],
    }


def segment_token_text(engine_id: str, model: Any, segment: dict[str, Any], state: dict[str, Any]) -> str:
    if engine_id in DRAMA3_ENGINE_IDS:
        return clean_target_tts_text(segment["text"])
    if engine_id == "reverb":
        if segment.get("inline_style"):
            raise RuntimeError("Znaczniki ekspresji fragmentu wymagają silnika VoxCPM2.")
        return clean_target_tts_text(segment["text"])
    profile, path, _ = profile_reference(segment.get("speaker_id", NARRATOR_PROFILE_ID), state)
    direction = applicable_acting_direction(segment, state)
    controlled = profile and normalized_voice_controls({}, profile.get("controls"))["mode"] == "controlled"
    if engine_id == "omnivoice":
        instruction = " ".join(filter(None, (
            acting_instruction(direction),
            segment.get("inline_instruction", ""),
        )))
        return engine_generation_options(engine_id, model, segment["text"], profile or {}, path, performance_instruction=instruction)["text"]
    if segment.get("inline_style") and not controlled:
        raise RuntimeError("Znaczniki ekspresji fragmentu wymagają trybu VoxCPM2 kontrolowanego.")
    instruction = " ".join(filter(None, (
        acting_instruction(direction) if controlled else "",
        segment.get("inline_instruction", "") if controlled else "",
    )))
    return engine_generation_options(engine_id, model, segment["text"], profile or {}, path, performance_instruction=instruction)["text"]


def samples_for_character(speaker_id: str, state: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    current_state = state if state is not None else state_snapshot()
    samples = current_state["voice_samples"].get(speaker_id, [])
    active_sample_id = (current_state["voice_profiles"].get(speaker_id) or {}).get("source_sample_id")
    return [
        {**sample, "is_active": sample["id"] == active_sample_id, "audio_url": f"/api/voices/{speaker_id}/samples/{sample['id']}/audio"}
        for sample in samples
    ]


def confirmed_voice_sample_transcript(sample: dict[str, Any]) -> str:
    if sample.get("origin") == "voice-design":
        if sample.get("transcript_verified") is not True:
            return ""
        return str(sample.get("transcript", "")).strip()
    if sample.get("origin") == "external":
        return str(sample.get("transcript") or sample.get("text", "")).strip()
    return str(sample.get("text", "")).strip()


def validate_hifi_prompt_sample(speaker_id: str, sample_id: str | None, state: dict[str, Any] | None = None) -> dict[str, Any] | None:
    if sample_id is None:
        return None
    current = state if state is not None else state_snapshot()
    if not re.fullmatch(r"[a-f0-9]{32}", sample_id):
        raise ValueError("Nieprawidłowy identyfikator próbki Hi‑Fi.")
    sample = next((item for item in current.get("voice_samples", {}).get(speaker_id, []) if item.get("id") == sample_id), None)
    if not sample:
        raise ValueError("Wybierz próbkę należącą do tej samej postaci.")
    if sample.get("language") != "pl" or sample.get("transcript_verified") is not True or not confirmed_voice_sample_transcript(sample):
        raise ValueError("Próbka Hi‑Fi wymaga zatwierdzonej transkrypcji po polsku.")
    sample_dir = (VOICE_SAMPLE_DIR / speaker_id).resolve()
    path = VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav"
    if path.is_symlink() or path.resolve().parent != sample_dir or not path.is_file():
        raise ValueError("Nie znaleziono pliku wybranej próbki Hi‑Fi.")
    return sample


def hifi_prompt_reference(speaker_id: str, profile: dict[str, Any], state: dict[str, Any]) -> tuple[Path | None, str | None]:
    sample_id = profile.get("hifi_prompt_sample_id")
    sample = validate_hifi_prompt_sample(speaker_id, sample_id, state) if sample_id else None
    if not sample:
        return None, None
    return VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav", confirmed_voice_sample_transcript(sample)


def drama3_reference(speaker_id: str, profile: dict[str, Any], state: dict[str, Any]) -> tuple[Path | None, str]:
    prompt, transcript = hifi_prompt_reference(speaker_id, profile, state)
    if prompt and transcript:
        return prompt, transcript
    if profile.get("transcript"):
        return None, str(profile["transcript"])
    for sample in state.get("voice_samples", {}).get(speaker_id, []):
        sample_id = sample.get("id", "")
        if not re.fullmatch(r"[a-f0-9]{32}", sample_id):
            continue
        path = VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav"
        transcript = confirmed_voice_sample_transcript(sample)
        if path.is_file() and not path.is_symlink() and transcript and sample.get("reference_language", sample.get("language")) == "pl":
            return path, transcript
    return None, ""


def valid_voice_profile_id(speaker_id: str) -> bool:
    return speaker_id in {NARRATOR_PROFILE_ID, NAMELESS_PROFILE_ID} or speaker_id in CHARACTER_BY_ID


def _resolve_mod_root() -> Path | None:
    try:
        return MOD_ROOT.resolve()
    except (OSError, RuntimeError, ValueError):
        return None


def _resolve_voice_root() -> Path | None:
    try:
        return VOICE_DIR.resolve()
    except (OSError, RuntimeError, ValueError):
        return None


def _resolve_voice_sample_root() -> Path | None:
    try:
        return VOICE_SAMPLE_DIR.resolve()
    except (OSError, RuntimeError, ValueError):
        return None


def _resolve_reference_path(path: Path) -> Path | None:
    try:
        return path.resolve()
    except (OSError, RuntimeError, ValueError):
        return None


_UNRESOLVED_MOD_ROOT = object()
_UNRESOLVED_VOICE_ROOT = object()
_UNRESOLVED_VOICE_SAMPLE_ROOT = object()


def profile_reference(
    speaker_id: str,
    state: dict[str, Any] | None = None,
    *,
    resolved_mod_root: Path | None | object = _UNRESOLVED_MOD_ROOT,
    resolved_voice_root: Path | None | object = _UNRESOLVED_VOICE_ROOT,
    resolved_voice_sample_root: Path | None | object = _UNRESOLVED_VOICE_SAMPLE_ROOT,
) -> tuple[dict[str, Any] | None, Path | None, str | None]:
    current_state = state or state_snapshot()
    profiles = current_state["voice_profiles"]
    stored_profile = profiles.get(speaker_id)
    if stored_profile and stored_profile.get("uses_default_reference"):
        profile = default_reference(speaker_id, current_state)
        if profile:
            profile = {
                **profile,
                "controls": stored_profile.get("controls", profile.get("controls")),
                "uses_default_reference": True,
                **({"transcript": stored_profile["transcript"]} if "transcript" in stored_profile else {}),
                **{key: stored_profile[key] for key in ("source_sample_id", "source_sample_speaker_id", "hifi_prompt_sample_id", "pronunciation_enabled") if key in stored_profile},
            }
        else:
            profile = stored_profile
    else:
        profile = stored_profile or default_reference(speaker_id, current_state)
    if not profile:
        return None, None, None
    profile = {
        **profile,
        "drama3_reference_tuning": normalize_reference_tuning(current_state.get("drama3_reference_tuning", {}).get(speaker_id, {})),
        "drama3_reference_gender": normalize_reference_gender(current_state.get("drama3_reference_gender", {}).get(speaker_id, {})),
        "drama3_settings": current_state.get("drama3_settings", {}),
        "reference_language": profile.get("reference_language", "en"),
        "controls": voice_controls_for_speaker(speaker_id, profile.get("controls")),
    }
    if profile.get("kind") == "game_pl":
        archive = GAME_ROOT_AT_START / "lang/pl_PL/data/voice.bif"
        return profile, archive if archive.is_file() else None, profile.get("transcript", "")
    if profile.get("kind") == "upload":
        source_sample_speaker_id = profile.get("source_sample_speaker_id")
        if source_sample_speaker_id:
            if not valid_voice_profile_id(source_sample_speaker_id):
                return profile, None, profile.get("transcript", "")
            sample_id = profile.get("source_sample_id", "")
            sample = next((item for item in (state or state_snapshot())["voice_samples"].get(source_sample_speaker_id, []) if item["id"] == sample_id), None)
            sample_root = _resolve_voice_sample_root() if resolved_voice_sample_root is _UNRESOLVED_VOICE_SAMPLE_ROOT else resolved_voice_sample_root
            if not isinstance(sample_root, Path):
                return profile, None, profile.get("transcript", "")
            sample_directory = _resolve_reference_path(sample_root / source_sample_speaker_id)
            if sample_directory is None or not sample_directory.is_relative_to(sample_root):
                return profile, None, profile.get("transcript", "")
            path = _resolve_reference_path(sample_directory / f"{sample_id}.wav")
            if not sample or path is None or path.parent != sample_directory or not path.is_file():
                return profile, None, profile.get("transcript", "")
            return profile, path, profile.get("transcript", sample["text"])
        filename = Path(profile.get("filename", "")).name
        voice_root = _resolve_voice_root() if resolved_voice_root is _UNRESOLVED_VOICE_ROOT else resolved_voice_root
        if not isinstance(voice_root, Path):
            return profile, None, profile.get("transcript", "")
        candidate = voice_root / filename
        try:
            if candidate.is_symlink():
                path = _resolve_reference_path(candidate)
                if path is None or path.parent != voice_root:
                    return profile, None, profile.get("transcript", "")
            else:
                path = candidate
            if path.parent != voice_root or not path.is_file():
                return profile, None, profile.get("transcript", "")
        except (OSError, RuntimeError, ValueError):
            return profile, None, profile.get("transcript", "")
        return profile, path, profile.get("transcript", "")
    line = LINE_BY_ID.get(profile.get("line_id", ""))
    if not line or not line.get("original_audio"):
        return profile, None, None
    mod_root = _resolve_mod_root() if resolved_mod_root is _UNRESOLVED_MOD_ROOT else resolved_mod_root
    if not isinstance(mod_root, Path):
        return profile, None, None
    path = _resolve_reference_path(mod_root / line["original_audio"])
    if path is None or not path.is_relative_to(mod_root) or not path.is_file():
        return profile, None, None
    return profile, path, profile.get("transcript", line["english_text"])


@lru_cache(maxsize=65536)
def _generated_path_cached(root: Path, group_id: str, speaker_id: str, line_id: str) -> Path:
    return root / group_id / speaker_id / f"{line_id}.wav"


def generated_path(line: dict[str, Any]) -> Path:
    return _generated_path_cached(
        GENERATED_DIR, line["group_id"], line["speaker_id"], line["id"],
    )


def package_audio_source(value: Any = "active") -> str:
    if not isinstance(value, str):
        raise HTTPException(status_code=400, detail="Nieznane źródło audio moda.")
    engine, separator, version = value.partition(":")
    if engine not in {"active", *TTS_ENGINES} or (separator and (engine == "active" or not re.fullmatch(r"[a-f0-9]{32}", version))):
        raise HTTPException(status_code=400, detail="Nieznane źródło audio moda.")
    return value


def split_model_source(source: str) -> tuple[str, str | None]:
    engine, separator, version = source.partition(":")
    return engine, version if separator else None


def model_audio_storage_root() -> Path:
    generated_root = GENERATED_DIR.resolve()
    root = (GENERATED_DIR / "_models").resolve()
    if not root.is_relative_to(generated_root):
        raise ValueError("Nieprawidłowy katalog modeli audio.")
    return root


def is_reparse_point_stat(metadata: os.stat_result) -> bool:
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISLNK(metadata.st_mode) or bool(getattr(metadata, "st_file_attributes", 0) & reparse_flag)


def is_reparse_point(path: Path) -> bool:
    try:
        return is_reparse_point_stat(path.lstat())
    except OSError:
        return False


def model_audio_record_parts(line: dict[str, Any], engine: str) -> tuple[str, str, str]:
    return model_audio_storage.record_parts(line, engine, TTS_ENGINES)


def model_audio_record_path(
    line: dict[str, Any],
    engine: str,
    model_root: Path | None = None,
) -> Path:
    root = model_root if model_root is not None else model_audio_storage_root()
    return model_audio_storage.record_path(line, engine, root, TTS_ENGINES)


def read_model_audio(
    line: dict[str, Any],
    engine: str,
    version: str | None = None,
    model_root: Path | None = None,
) -> tuple[dict[str, Any], Path | None]:
    root = model_root if model_root is not None else model_audio_storage_root()
    return model_audio_storage.read_audio(line, engine, version, root, TTS_ENGINES)


def invalidate_model_audio_catalog() -> None:
    global MODEL_AUDIO_CATALOG_CACHE, MODEL_AUDIO_CATALOG_REVISION
    with PROJECT_AUDIO_STATUS_LOCK:
        MODEL_AUDIO_CATALOG_CACHE = None
        MODEL_AUDIO_CATALOG_REVISION += 1


def write_model_audio_record(path: Path, record: dict[str, Any]) -> None:
    model_audio_storage.write_record(path, record, invalidate_model_audio_catalog)


def archive_model_audio(line: dict[str, Any], engine: str, source: Path, signature: str, text: str, version: str | None = None) -> str:
    return model_audio_storage.archive_audio(
        line, engine, source, signature, text, version, model_audio_storage_root(),
        TTS_ENGINES, text_hash, write_model_audio_record,
    )


def review_model_audio(line: dict[str, Any], approved: bool, state: dict[str, Any] | None = None) -> None:
    engine = (state or state_snapshot()).get("tts_engine", "voxcpm2")
    path = model_audio_record_path(line, engine)
    record, audio = read_model_audio(line, engine)
    if audio:
        updated = {**record, "approved": approved}
        version = record.get("version")
        if isinstance(version, str) and re.fullmatch(r"[a-f0-9]{32}", version):
            write_model_audio_record(path.with_name(path.stem + ".run-" + version + ".json"), updated)
        write_model_audio_record(path, updated)


def package_source_audio_path(line: dict[str, Any], state: dict[str, Any]) -> Path:
    source = state.get("package_audio_source", "active")
    if source == "active":
        selected = selected_audio_path(line, state)
        if selected:
            return current_package_ogg_variant(line, selected)
        return generated_path(line).with_suffix(".missing")
    engine, version = split_model_source(source)
    _, path = read_model_audio(line, engine, version)
    legacy = legacy_model_audio(line, engine, state) if version is None else None
    selected = path or legacy
    return prefer_current_ogg(selected) if selected else model_audio_record_path(line, engine).with_suffix(".missing")


def audio_is_ogg(path: Path) -> bool:
    try:
        with path.open("rb") as audio_file:
            return audio_file.read(4) == b"OggS"
    except OSError:
        return False


def prefer_current_ogg(source: Path) -> Path:
    if source.suffix.lower() == ".ogg":
        if audio_is_ogg(source):
            return source
        fallback = source.with_suffix(".wav")
        return fallback if fallback.is_file() else source
    candidate = source.with_suffix(".ogg")
    try:
        if candidate.is_file() and not candidate.is_symlink() and candidate.stat().st_mtime_ns >= source.stat().st_mtime_ns and audio_is_ogg(candidate):
            return candidate
    except OSError:
        pass
    return source


def current_package_ogg_variant(line: dict[str, Any], source: Path) -> Path:
    direct = prefer_current_ogg(source)
    if direct != source:
        return direct
    if source.suffix.lower() == ".ogg":
        return direct
    marker = read_audio_marker(line)
    candidates: list[tuple[str, Path]] = []
    for variant in audio_storage_variants(line, marker, source):
        if variant.get("format") != "ogg" or variant.get("active"):
            continue
        candidate = audio_artifact_path(line, variant.get("filename"))
        if not candidate or candidate.is_symlink() or not candidate.is_file() or not audio_is_ogg(candidate):
            continue
        try:
            if candidate.stat().st_mtime_ns >= source.stat().st_mtime_ns:
                candidates.append((str(variant.get("created_at", "")), candidate))
        except OSError:
            continue
    return max(candidates, key=lambda item: item[0])[1] if candidates else source


def model_audio_ready(line: dict[str, Any], state: dict[str, Any]) -> bool:
    engine, version = split_model_source(state["package_audio_source"])
    record, path = read_model_audio(line, engine, version)
    if not path:
        return (version is None and line["id"] in state.get("legacy_approved_ids", [])
                and legacy_model_audio(line, engine, state) is not None)
    if record.get("text_sha256") != text_hash(effective_polish_text(line, state)):
        return False
    if record.get("approved") is True:
        return True
    engine_state = {**state, "tts_engine": engine}
    return record.get("generation_sha256") == generation_signature(line, effective_polish_text(line, state), engine_state)


def legacy_model_audio(line: dict[str, Any], engine: str, state: dict[str, Any]) -> Path | None:
    if state.get("legacy_audio_engine") != engine:
        return None
    marker = read_audio_marker(line)
    if marker.get("model_audio"):
        return None
    path = active_generated_path(line, marker)
    return path if path.is_file() else None


def selected_model_record(line: dict[str, Any], state: dict[str, Any]) -> tuple[dict[str, Any], Path | None]:
    return read_model_audio(line, state.get("tts_engine", "voxcpm2"))


def selected_model_records_for_lines(
    lines: list[dict[str, Any]], engine: str,
    progress_callback: Callable[[int, int], None] | None = None,
) -> dict[str, tuple[dict[str, Any], Path]]:
    global MODEL_AUDIO_RECORD_CACHE
    if engine not in TTS_ENGINES:
        return {}
    directory = GENERATED_DIR / "_models" / engine
    if not directory.is_dir():
        return {}
    model_root = model_audio_storage_root()
    directory = model_root / engine
    if len(lines) <= MODEL_AUDIO_INVENTORY_LINE_THRESHOLD:
        records = {}
        for index, line in enumerate(lines, start=1):
            record, audio = read_model_audio(line, engine, model_root=model_root)
            if audio is not None:
                records[line["id"]] = (record, audio)
            if progress_callback and (index % 100 == 0 or index == len(lines)):
                progress_callback(index, len(lines))
        return records
    if is_reparse_point(directory) or not directory.is_dir():
        return {}
    model_root_key = str(model_root.resolve())
    with PROJECT_AUDIO_STATUS_LOCK:
        model_revision = MODEL_AUDIO_CATALOG_REVISION
        cached_records = (
            MODEL_AUDIO_RECORD_CACHE[3]
            if MODEL_AUDIO_RECORD_CACHE
            and MODEL_AUDIO_RECORD_CACHE[:3] == (model_root_key, engine, model_revision)
            else {}
        )
    next_cached_records = {**cached_records}
    sorted_lines = sorted(lines, key=lambda line: (line["group_id"], line["speaker_id"]))
    lines_by_location = {
        location: tuple(grouped_lines)
        for location, grouped_lines in groupby(
            sorted_lines, key=lambda line: (line["group_id"], line["speaker_id"]),
        )
    }
    records = {}
    total = max(1, len(lines))
    scanned = 0
    if progress_callback:
        progress_callback(0, total)
    for (group_id, speaker_id), grouped_lines in lines_by_location.items():
        group_directory = directory / group_id
        speaker_directory = group_directory / speaker_id
        if (is_reparse_point(group_directory) or not group_directory.is_dir()
                or is_reparse_point(speaker_directory) or not speaker_directory.is_dir()):
            scanned += len(grouped_lines)
            continue
        record_paths = {}
        audio_files = set()
        try:
            with os.scandir(speaker_directory) as entries:
                for entry in entries:
                    try:
                        metadata = entry.stat(follow_symlinks=False)
                        if is_reparse_point_stat(metadata) or not stat.S_ISREG(metadata.st_mode):
                            continue
                    except OSError:
                        continue
                    if entry.name.endswith(".json") and ".run-" not in entry.name:
                        record_paths[entry.name] = Path(entry.path)
                    elif model_audio_storage.AUDIO_FILENAME_PATTERN.fullmatch(entry.name):
                        audio_files.add(os.path.normcase(entry.name))
        except OSError:
            scanned += len(grouped_lines)
            continue
        for line in grouped_lines:
            scanned += 1
            path = record_paths.get(f"{line['id']}.json")
            if path is not None:
                try:
                    record_bytes = path.read_bytes()
                except OSError:
                    record_bytes = None
                if record_bytes is not None:
                    content_hash = hashlib.sha256(record_bytes).hexdigest()
                    cached_record = cached_records.get(line["id"])
                    if cached_record and cached_record[:2] == (str(path), content_hash):
                        record = cached_record[2]
                    else:
                        try:
                            record = json.loads(record_bytes)
                        except (OSError, ValueError):
                            record = None
                        if isinstance(record, dict):
                            next_cached_records[line["id"]] = (str(path), content_hash, record)
                else:
                    record = None
                filename = record.get("filename") if isinstance(record, dict) else None
                filenameMatch = model_audio_storage.AUDIO_FILENAME_PATTERN.fullmatch(filename) if isinstance(filename, str) else None
                if (filenameMatch is not None and filenameMatch.group(1) == line["id"]
                        and os.path.normcase(filename) in audio_files):
                    records[line["id"]] = (record, path.parent / filename)
            if progress_callback and (scanned % 100 == 0 or scanned == total):
                progress_callback(min(scanned, total), total)
    if progress_callback:
        progress_callback(total, total)
    with PROJECT_AUDIO_STATUS_LOCK:
        if model_revision == MODEL_AUDIO_CATALOG_REVISION:
            MODEL_AUDIO_RECORD_CACHE = (model_root_key, engine, model_revision, next_cached_records)
    return records


def generated_audio_file_inventory(
    lines: list[dict[str, Any]],
    *,
    allow_internal_symlinks: bool = False,
) -> dict[Path, dict[str, tuple[Path, float]]]:
    try:
        generated_root = GENERATED_DIR.resolve()
    except (OSError, RuntimeError, ValueError):
        return {}
    directories = {generated_path(line).parent for line in lines}
    inventory: dict[Path, dict[str, tuple[Path, float]]] = {}
    filename_pattern = re.compile(r"([a-zA-Z0-9_-]+)(?:\.variant-[a-f0-9]{12})?\.(wav|flac|ogg)", re.IGNORECASE)
    for directory in directories:
        try:
            resolved_directory = directory.resolve()
            resolved_directory.relative_to(generated_root)
            with os.scandir(resolved_directory) as entries:
                available_files = {}
                for entry in entries:
                    if not filename_pattern.fullmatch(entry.name):
                        continue
                    try:
                        if entry.is_symlink():
                            if not allow_internal_symlinks:
                                continue
                            path = Path(entry.path).resolve()
                            if path.parent != resolved_directory or not path.is_file():
                                continue
                            metadata = entry.stat()
                        else:
                            if not entry.is_file(follow_symlinks=False):
                                continue
                            path = Path(entry.path)
                            metadata = entry.stat(follow_symlinks=False)
                    except (OSError, RuntimeError):
                        continue
                    available_files[os.path.normcase(entry.name)] = (path, metadata.st_mtime)
        except (OSError, RuntimeError, ValueError):
            continue
        if available_files:
            inventory[directory] = available_files
    return inventory


def active_generated_path_from_inventory(
    line: dict[str, Any],
    marker: dict[str, Any],
    inventory: dict[Path, dict[str, tuple[Path, float]]],
    *,
    verify_current_files: bool = True,
) -> Path:
    directory = generated_path(line).parent
    files = inventory.get(directory, {})
    line_id = os.path.normcase(line["id"])

    def available(filename: Any) -> Path | None:
        if not valid_generated_audio_filename(line_id, filename):
            return None
        item = files.get(os.path.normcase(filename))
        if not item:
            return None
        # Inventory construction already rejects non-files and unsafe symlinks.
        # Library indexing can trust that snapshot; other callers retain the
        # final existence check to recover from concurrent file removal.
        if verify_current_files:
            try:
                metadata = item[0].stat(follow_symlinks=False)
                return item[0] if stat.S_ISREG(metadata.st_mode) else None
            except OSError:
                return None
        return item[0]

    storage = marker.get("audio_storage")
    if isinstance(storage, dict):
        active = available(storage.get("active_file"))
        if active:
            return active
        variants = storage.get("variants")
        if isinstance(variants, list):
            for variant in reversed(variants):
                candidate = available(variant.get("filename") if isinstance(variant, dict) else None)
                if candidate:
                    return candidate
    canonical = available(generated_path(line).name)
    if canonical:
        return canonical
    prefix = os.path.normcase(line["id"] + ".variant-")
    recovered = [item for name, item in files.items() if name.startswith(prefix)]
    if recovered:
        return max(recovered, key=lambda item: item[1])[0]
    return generated_path(line)


def valid_generated_audio_filename(line_id: str, filename: Any) -> bool:
    if not isinstance(filename, str) or Path(filename).name != filename:
        return False
    stem, separator, extension = filename.rpartition(".")
    if not separator or extension.casefold() not in {"wav", "flac", "ogg"}:
        return False
    normalized_stem = os.path.normcase(stem)
    if normalized_stem == line_id:
        return True
    prefix = line_id + ".variant-"
    variant_hash = normalized_stem[len(prefix):] if normalized_stem.startswith(prefix) else ""
    return len(variant_hash) == 12 and all(character in "0123456789abcdef" for character in variant_hash.casefold())


def generated_audio_id_inventory(lines: list[dict[str, Any]]) -> dict[Path, set[str]]:
    inventory = generated_audio_file_inventory(lines, allow_internal_symlinks=True)
    filename_pattern = re.compile(r"([a-zA-Z0-9_-]+)(?:\.variant-[a-f0-9]{12})?\.(wav|flac|ogg)", re.IGNORECASE)
    return {
        directory: {
            os.path.normcase(match.group(1))
            for filename in files
            if (match := filename_pattern.fullmatch(filename)) is not None
        }
        for directory, files in inventory.items()
    }


def selected_audio_path(
    line: dict[str, Any],
    state: dict[str, Any],
    model_audio: tuple[dict[str, Any], Path | None] | None = None,
    marker_data: dict[str, Any] | None = None,
) -> Path | None:
    record, path = model_audio if model_audio is not None else selected_model_record(line, state)
    if path:
        return path
    marker = marker_data if marker_data is not None else read_audio_marker(line)
    engine = state.get("tts_engine", "voxcpm2")
    if marker.get("model_audio") or state.get("legacy_audio_engine", engine) != engine:
        return None
    legacy = active_generated_path(line, marker)
    return legacy if legacy.is_file() else None


def selected_audio_approved(
    line: dict[str, Any],
    state: dict[str, Any],
    model_audio: tuple[dict[str, Any], Path | None] | None = None,
    marker_data: dict[str, Any] | None = None,
) -> bool:
    record, path = model_audio if model_audio is not None else selected_model_record(line, state)
    if path:
        return record.get("approved") is True
    if marker_data is not None:
        has_audio = has_saved_generated_audio(line, state, model_audio, marker_data)
    elif model_audio is not None:
        has_audio = has_saved_generated_audio(line, state, model_audio)
    else:
        has_audio = has_saved_generated_audio(line, state)
    return line["id"] in state["approved_ids"] and has_audio


def approvals_for_engine(engine: str, state: dict[str, Any]) -> list[str]:
    previous = set(state["approved_ids"])
    approved = []
    for line in LINES:
        record, path = read_model_audio(line, engine)
        if path:
            if record.get("approved") is True:
                approved.append(line["id"])
        elif line["id"] in previous and state.get("legacy_audio_engine", engine) == engine and not read_audio_marker(line).get("model_audio"):
            approved.append(line["id"])
    return approved


MODEL_AUDIO_CATALOG_CACHE: tuple[str, dict[str, Any]] | None = None
MODEL_AUDIO_CATALOG_REVISION = 0


def model_audio_catalog() -> dict[str, Any]:
    global MODEL_AUDIO_CATALOG_CACHE
    root_key = str(GENERATED_DIR.resolve())
    with PROJECT_AUDIO_STATUS_LOCK:
        cached_models = (
            copy.deepcopy(MODEL_AUDIO_CATALOG_CACHE[1])
            if MODEL_AUDIO_CATALOG_CACHE and MODEL_AUDIO_CATALOG_CACHE[0] == root_key
            else None
        )
        revision = MODEL_AUDIO_CATALOG_REVISION
    if cached_models is not None:
        return add_nameless_model_counts(cached_models, state_snapshot())
    models = scan_model_audio_catalog()
    with PROJECT_AUDIO_STATUS_LOCK:
        if revision == MODEL_AUDIO_CATALOG_REVISION:
            MODEL_AUDIO_CATALOG_CACHE = (root_key, models)
    return add_nameless_model_counts(copy.deepcopy(models), state_snapshot())


def add_nameless_model_counts(models: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    nameless_counts = {
        engine: {"generated": 0, "approved": 0}
        for engine in models
    }
    for versions in state.get("nameless_responses", {}).values():
        if not isinstance(versions, list):
            continue
        for engine, counts in nameless_counts.items():
            matching = [version for version in versions if isinstance(version, dict) and version.get("engine") == engine]
            counts["generated"] += bool(matching)
            counts["approved"] += any(version.get("approved") is True for version in matching)
    return {
        engine: {
            **model,
            "nameless_generated": nameless_counts[engine]["generated"],
            "nameless_approved": nameless_counts[engine]["approved"],
        }
        for engine, model in models.items()
    }


def model_audio_directory_entries(
    directory: Path, filename_pattern: re.Pattern[str],
) -> tuple[list[Path], set[str], list[Path]]:
    records: list[Path] = []
    audio_files: set[str] = set()
    directories: list[Path] = []
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                try:
                    metadata = entry.stat(follow_symlinks=False)
                    if is_reparse_point_stat(metadata):
                        continue
                    if stat.S_ISDIR(metadata.st_mode):
                        directories.append(Path(entry.path))
                        continue
                    is_record = os.path.normcase(entry.name).endswith(".json")
                    is_audio = filename_pattern.fullmatch(entry.name) is not None
                    if not (is_record or is_audio) or not stat.S_ISREG(metadata.st_mode):
                        continue
                except FileNotFoundError:
                    continue
                except OSError as error:
                    LOGGER.warning("Nie udało się sprawdzić wpisu w katalogu modelowych nagrań %s: %s", entry.path, error)
                    continue
                if is_record:
                    records.append(Path(entry.path))
                else:
                    audio_files.add(os.path.normcase(entry.name))
    except FileNotFoundError:
        return [], set(), []
    except (OSError, RuntimeError) as error:
        LOGGER.warning("Nie udało się odczytać katalogu modelowych nagrań %s: %s", directory, error)
        return [], set(), []
    return records, audio_files, directories


def scan_model_audio_catalog() -> dict[str, Any]:
    models = {engine: {"label": label, "saved": 0, "approved": 0, "versions": []}
              for engine, label in TTS_ENGINES.items()}
    versions: dict[tuple[str, str], dict[str, Any]] = {}
    model_audio_line_ids = {engine: set() for engine in TTS_ENGINES}
    generated_root = GENERATED_DIR.resolve()
    root = GENERATED_DIR / "_models"
    if is_reparse_point(root):
        return models
    try:
        resolved_root = root.resolve()
    except (OSError, RuntimeError, ValueError):
        return models
    if not resolved_root.is_relative_to(generated_root):
        return models
    filename_pattern = re.compile(r"[a-zA-Z0-9_-]+\.[a-f0-9]{32}\.(wav|flac|ogg)", re.IGNORECASE)
    for engine in TTS_ENGINES:
        directory = root / engine
        try:
            if is_reparse_point(directory) or not directory.is_dir():
                continue
        except OSError as error:
            LOGGER.warning("Nie udało się sprawdzić katalogu modelowych nagrań %s: %s", directory, error)
            continue
        pending = [directory]
        while pending:
            current_directory = pending.pop()
            record_paths, audio_files, child_directories = model_audio_directory_entries(
                current_directory, filename_pattern,
            )
            pending.extend(child_directories)
            for path in record_paths:
                try:
                    record = json.loads(path.read_text(encoding="utf-8"))
                    version = record.get("version")
                    if not isinstance(version, str) or not re.fullmatch(r"[a-f0-9]{32}", version):
                        continue
                    filename = record.get("filename")
                    if (
                        not isinstance(filename, str)
                        or not filename_pattern.fullmatch(filename)
                        or os.path.normcase(filename) not in audio_files
                    ):
                        continue
                    if path.name.endswith(".run-" + version + ".json"):
                        key = (engine, version)
                        entry = versions.setdefault(key, {"id": version, "saved": 0, "approved": 0, "created_at": record.get("created_at", 0)})
                        entry["saved"] += 1
                        entry["approved"] += record.get("approved") is True
                    elif ".run-" not in path.name:
                        models[engine]["saved"] += 1
                        models[engine]["approved"] += record.get("approved") is True
                        relative_parts = path.relative_to(directory).parts
                        canonical_line = LINE_BY_ID.get(path.stem)
                        if (
                            len(relative_parts) == 3
                            and canonical_line is not None
                            and canonical_line["group_id"] == relative_parts[0]
                            and canonical_line["speaker_id"] == relative_parts[1]
                        ):
                            model_audio_line_ids[engine].add(path.stem)
                except (OSError, ValueError, AttributeError):
                    continue
    for (engine, _), entry in versions.items():
        models[engine]["versions"].append(entry)
    for model in models.values():
        model["versions"].sort(key=lambda entry: entry["created_at"] or 0, reverse=True)
    state = state_snapshot()
    legacy_engine = state.get("legacy_audio_engine")
    if legacy_engine in models:
        approved = set(state.get("legacy_approved_ids", []))
        generated_audio_ids = generated_audio_id_inventory(LINES)
        marker_inventory = generated_audio_marker_inventory(LINES)
        for line in LINES:
            if line["id"] in model_audio_line_ids[legacy_engine]:
                continue
            if state.get("legacy_audio_engine") != legacy_engine or read_audio_marker_from_inventory(line, marker_inventory, copy_result=False).get("model_audio"):
                continue
            if os.path.normcase(line["id"]) in generated_audio_ids.get(generated_path(line).parent, set()):
                models[legacy_engine]["saved"] += 1
                models[legacy_engine]["approved"] += line["id"] in approved
    return models


def audio_text_marker_path(line: dict[str, Any]) -> Path:
    return generated_path(line).with_suffix(".json")


def read_audio_marker(line: dict[str, Any], *, copy_result: bool = True) -> dict[str, Any]:
    marker_path = audio_text_marker_path(line)
    try:
        metadata = marker_path.stat()
    except OSError:
        return {}
    marker = _read_audio_marker_cached(
        str(marker_path), metadata.st_mtime_ns, metadata.st_ctime_ns,
        metadata.st_size, getattr(metadata, "st_ino", 0),
    )
    return copy.deepcopy(marker) if copy_result else marker


@lru_cache(maxsize=16384)
def _read_audio_marker_cached(
    path_text: str,
    modified_ns: int,
    changed_ns: int,
    size: int,
    inode: int,
) -> dict[str, Any]:
    try:
        marker = json.loads(Path(path_text).read_bytes())
    except (OSError, json.JSONDecodeError):
        return {}
    return marker if isinstance(marker, dict) else {}


def generated_audio_marker_inventory(lines: list[dict[str, Any]]) -> dict[Path, dict[str, os.stat_result]]:
    filenames_by_directory: dict[Path, set[str]] = {}
    for line in lines:
        marker_path = audio_text_marker_path(line)
        filenames_by_directory.setdefault(marker_path.parent, set()).add(os.path.normcase(marker_path.name))
    inventory = {}
    for directory, filenames in filenames_by_directory.items():
        try:
            with os.scandir(directory) as entries:
                markers = {}
                for entry in entries:
                    normalized_name = os.path.normcase(entry.name)
                    if normalized_name not in filenames:
                        continue
                    try:
                        markers[normalized_name] = entry.stat()
                    except OSError:
                        continue
        except OSError:
            continue
        if markers:
            inventory[directory] = markers
    return inventory


def _read_audio_marker_cache_entry(arguments: tuple[str, int, int, int, int]) -> dict[str, Any]:
    return _read_audio_marker_cached(*arguments)


def _read_audio_marker_cache_batch(
    batch: list[tuple[str, int, int, int, int]],
) -> None:
    for arguments in batch:
        _read_audio_marker_cache_entry(arguments)


AUDIO_MARKER_WARMUP_SIGNATURE: tuple[tuple[str, int, int, int, int], ...] | None = None
AUDIO_MARKER_WARMUP_PARALLEL_THRESHOLD = 256
AUDIO_MARKER_WARMUP_BATCH_SIZE = 128


def _warm_audio_marker_cache(inventory: dict[Path, dict[str, os.stat_result]]) -> None:
    global AUDIO_MARKER_WARMUP_SIGNATURE
    if not inventory:
        return
    entries = [
        (
            str(directory / filename), metadata.st_mtime_ns, metadata.st_ctime_ns,
            metadata.st_size, getattr(metadata, "st_ino", 0),
        )
        for directory, markers in inventory.items()
        for filename, metadata in markers.items()
    ]
    if not entries:
        return
    signature = tuple(entries)
    # This avoids rebuilding a pool for an unchanged inventory; later reads remain correct if LRU entries were evicted.
    if (
        signature == AUDIO_MARKER_WARMUP_SIGNATURE
        and _read_audio_marker_cached.cache_info().currsize >= len(entries)
    ):
        return
    if len(entries) < AUDIO_MARKER_WARMUP_PARALLEL_THRESHOLD:
        for entry in entries:
            _read_audio_marker_cache_entry(entry)
        AUDIO_MARKER_WARMUP_SIGNATURE = signature
        return
    batch_size = AUDIO_MARKER_WARMUP_BATCH_SIZE
    batches = [entries[offset:offset + batch_size] for offset in range(0, len(entries), batch_size)]
    worker_count = min(8, len(batches))
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        tuple(executor.map(_read_audio_marker_cache_batch, batches))
    AUDIO_MARKER_WARMUP_SIGNATURE = signature


def read_audio_marker_from_inventory(
    line: dict[str, Any],
    inventory: dict[Path, dict[str, os.stat_result]],
    *,
    copy_result: bool = True,
) -> dict[str, Any]:
    marker_path = audio_text_marker_path(line)
    metadata = inventory.get(marker_path.parent, {}).get(os.path.normcase(marker_path.name))
    if metadata is None:
        return {}
    marker = _read_audio_marker_cached(
        str(marker_path), metadata.st_mtime_ns, metadata.st_ctime_ns,
        metadata.st_size, getattr(metadata, "st_ino", 0),
    )
    return copy.deepcopy(marker) if copy_result else marker


def audio_artifact_path(
    line: dict[str, Any],
    filename: Any,
    *,
    resolved_parent: Path | None = None,
) -> Path | None:
    if not isinstance(filename, str) or Path(filename).name != filename:
        return None
    base = generated_path(line)
    match = re.fullmatch(re.escape(line["id"]) + r"(?:\.variant-[a-f0-9]{12})?\.(wav|flac|ogg)", filename, re.IGNORECASE)
    if not match:
        return None
    if resolved_parent is not None:
        candidate = resolved_parent / filename
        try:
            return None if candidate.is_symlink() else candidate
        except (OSError, RuntimeError):
            return None
    try:
        candidate = (base.parent / filename).resolve()
        parent = base.parent.resolve()
    except (OSError, RuntimeError):
        return None
    return candidate if candidate.parent == parent else None


def active_generated_path(
    line: dict[str, Any],
    marker: dict[str, Any] | None = None,
    *,
    resolved_parent: Path | None = None,
) -> Path:
    marker = marker if marker is not None else read_audio_marker(line)
    audio_storage = marker.get("audio_storage")
    if isinstance(audio_storage, dict):
        path = audio_artifact_path(line, audio_storage.get("active_file"), resolved_parent=resolved_parent)
        if path and path.is_file():
            return path
        variants = audio_storage.get("variants")
        if isinstance(variants, list):
            for variant in reversed(variants):
                path = audio_artifact_path(
                    line,
                    variant.get("filename") if isinstance(variant, dict) else None,
                    resolved_parent=resolved_parent,
                )
                if path and path.is_file():
                    return path
    legacy_path = generated_path(line)
    if legacy_path.is_file():
        return legacy_path
    parent = legacy_path.parent
    if parent.is_dir():
        variants = sorted(parent.glob(line["id"] + ".variant-*.*"), key=lambda path: path.stat().st_mtime, reverse=True)
        for path in variants:
            if audio_artifact_path(line, path.name) == path.resolve() and path.is_file():
                return path
    return legacy_path


def audio_storage_variants(
    line: dict[str, Any], marker: dict[str, Any] | None = None, active_path: Path | None = None,
) -> list[dict[str, Any]]:
    marker = marker if marker is not None else read_audio_marker(line)
    try:
        generated_root = GENERATED_DIR.resolve()
        expected_parent = generated_path(line).parent.resolve()
        expected_parent.relative_to(generated_root)
    except (OSError, RuntimeError, ValueError):
        return []
    storage = marker.get("audio_storage")
    if not isinstance(storage, dict):
        return legacy_audio_storage_variants(line, marker, active_path, generated_root, expected_parent)
    return marked_audio_storage_variants(line, marker, active_path, storage, generated_root, expected_parent)


def legacy_audio_storage_variants(
    line: dict[str, Any],
    marker: dict[str, Any],
    active_path: Path | None,
    generated_root: Path,
    expected_parent: Path,
) -> list[dict[str, Any]]:
    legacy = generated_path(line)
    active = active_path if active_path is not None else active_generated_path(line, marker)
    paths = [legacy]
    if legacy.parent.is_dir():
        paths.extend(legacy.parent.glob(line["id"] + ".variant-*.*"))
    entries = []
    for path in paths:
        if not valid_generated_audio_filename(line["id"], path.name):
            continue
        metadata = safe_generated_audio_stat(path, generated_root, expected_parent)
        if metadata is not None:
            entries.append((path, metadata))
    legacy_entries = [item for item in entries if item[0].name == legacy.name]
    variants = sorted(
        (item for item in entries if ".variant-" in item[0].name),
        key=lambda item: item[1].st_mtime,
        reverse=True,
    )
    return [
        audio_storage_variant_entry(path, path == active, metadata, recovered=".variant-" in path.name)
        for path, metadata in [*legacy_entries, *variants]
    ]


def marked_audio_storage_variants(
    line: dict[str, Any],
    marker: dict[str, Any],
    active_path: Path | None,
    storage: dict[str, Any],
    generated_root: Path,
    expected_parent: Path,
) -> list[dict[str, Any]]:
    active_filename = (active_path if active_path is not None else active_generated_path(line, marker)).name
    filenames = [active_filename, *(item.get("filename") for item in storage.get("variants", []) if isinstance(item, dict))] if isinstance(storage.get("variants", []), list) else [active_filename]
    result = []
    seen = set()
    for filename in filenames:
        if not isinstance(filename, str):
            continue
        path = audio_artifact_path(line, filename)
        metadata = safe_generated_audio_stat(path, generated_root, expected_parent) if path else None
        if not path or metadata is None or filename in seen:
            continue
        seen.add(filename)
        details = next((item for item in storage.get("variants", []) if isinstance(item, dict) and item.get("filename") == filename), {})
        result.append(audio_storage_variant_entry(path, filename == active_filename, metadata, details))
    parent = generated_path(line).parent
    if parent.is_dir():
        known = {item["filename"] for item in result}
        recovered = []
        for path in parent.glob(line["id"] + ".variant-*.*"):
            if path.name in known or not valid_generated_audio_filename(line["id"], path.name):
                continue
            metadata = safe_generated_audio_stat(path, generated_root, expected_parent)
            if metadata is not None:
                recovered.append((path, metadata))
        for path, metadata in sorted(recovered, key=lambda item: item[1].st_mtime, reverse=True):
            result.append(audio_storage_variant_entry(path, path.name == active_filename, metadata, recovered=True))
    return result


def audio_storage_variant_entry(
    path: Path,
    active: bool,
    file_stats: os.stat_result,
    details: dict[str, Any] | None = None,
    recovered: bool = False,
) -> dict[str, Any]:
    metadata = details or {}
    entry = {
        **{key: metadata[key] for key in ("quality", "sample_rate") if key in metadata},
        "filename": path.name,
        "format": path.suffix.lower().lstrip("."),
        "active": active,
        "size_bytes": file_stats.st_size,
        "created_at": metadata.get("created_at") or file_stats.st_mtime,
    }
    return {**entry, **({"recovered": True} if recovered else {})}


def audio_artifact_filename(line: dict[str, Any], profile: dict[str, str], variant: bool = False) -> str:
    suffix = f".variant-{uuid.uuid4().hex[:12]}" if variant else ""
    return f"{line['id']}{suffix}.{profile['format']}"


def save_audio_candidate(
    line: dict[str, Any],
    audio_bytes: bytes,
    options: dict[str, Any],
    state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    candidate_id = uuid.uuid4().hex
    if VOICE_CANDIDATE_DIR.is_symlink():
        raise ValueError("Katalog kandydatów audio nie może być dowiązaniem symbolicznym.")
    root = VOICE_CANDIDATE_DIR.resolve()
    requested_directory = VOICE_CANDIDATE_DIR / line["id"]
    if requested_directory.is_symlink():
        raise ValueError("Katalog kandydatów audio nie może być dowiązaniem symbolicznym.")
    directory = requested_directory.resolve()
    if directory.parent != root:
        raise ValueError("Nieprawidłowa ścieżka zapisu kandydata audio.")
    directory.mkdir(parents=True, exist_ok=True)
    line_count = sum(1 for item in directory.glob("*.json") if not item.is_symlink())
    project_count, project_bytes = audio_candidate_usage()
    if line_count >= MAX_AUDIO_CANDIDATES_PER_LINE:
        raise ValueError("Dla tej kwestii zapisano już 30 kandydatów. Usuń starsze porównania przed kolejną syntezą.")
    if project_count >= MAX_AUDIO_CANDIDATES or project_bytes + len(audio_bytes) > MAX_AUDIO_CANDIDATE_BYTES:
        raise ValueError("Osiągnięto limit miejsca dla porównawczych wariantów. Usuń starsze warianty audio.")
    audio_path = directory / f"{candidate_id}.wav"
    temporary_path = directory / f"{candidate_id}.tmp.wav"
    record_path = directory / f"{candidate_id}.json"
    generation_state = state if state is not None else state_snapshot()
    record = {
        "id": candidate_id, "line_id": line["id"], "strref": line["strref"],
        "filename": audio_path.name, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "generation_sha256": generation_signature(line, effective_polish_text(line, generation_state), generation_state),
        "options": {key: value for key, value in options.items() if key in {"cfg_value", "inference_timesteps", "normalize", "prompt_text", "engine_id", "seed", "drama3_provenance"}},
        "sha256": hashlib.sha256(audio_bytes).hexdigest(), "audio_url": f"/api/dialogues/{line['id']}/audio-candidates/{candidate_id}/audio",
    }
    try:
        serialized_record = json.dumps(record, ensure_ascii=False)
        temporary_path.write_bytes(audio_bytes)
        temporary_path.replace(audio_path)
        record_path.write_text(serialized_record, encoding="utf-8")
    except Exception:
        record_path.unlink(missing_ok=True)
        audio_path.unlink(missing_ok=True)
        temporary_path.unlink(missing_ok=True)
        raise
    return record


def audio_candidate_record(line_id: str, candidate_id: str) -> tuple[dict[str, Any], Path] | None:
    if not re.fullmatch(r"[a-f0-9]{32}", candidate_id):
        return None
    line = LINE_BY_ID.get(line_id)
    if not line:
        return None
    if VOICE_CANDIDATE_DIR.is_symlink():
        return None
    requested_directory = VOICE_CANDIDATE_DIR / line_id
    if requested_directory.is_symlink():
        return None
    directory = requested_directory.resolve()
    if directory.parent != VOICE_CANDIDATE_DIR.resolve():
        return None
    record_path = directory / f"{candidate_id}.json"
    audio_path = directory / f"{candidate_id}.wav"
    if record_path.is_symlink() or audio_path.is_symlink():
        return None
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return (record, audio_path) if audio_path.is_file() and record.get("id") == candidate_id else None


def audio_candidate_usage() -> tuple[int, int]:
    root = VOICE_CANDIDATE_DIR
    if root.is_symlink():
        raise ValueError("Katalog porównawczych wariantów nie może być dowiązaniem symbolicznym.")
    if not root.exists():
        return 0, 0
    count = 0
    total_bytes = 0
    for directory in root.iterdir():
        if not directory.is_dir() or directory.is_symlink():
            continue
        for audio_path in directory.glob("*.wav"):
            if not audio_path.is_symlink() and audio_path.is_file():
                total_bytes += audio_path.stat().st_size
        for record_path in directory.glob("*.json"):
            if record_path.is_symlink():
                continue
            audio_path = record_path.with_suffix(".wav")
            if audio_path.is_symlink() or not audio_path.is_file():
                continue
            count += 1
    return count, total_bytes


def discard_audio_candidates(candidates: list[dict[str, Any]]) -> None:
    for candidate in candidates:
        stored = audio_candidate_record(candidate.get("line_id", ""), candidate.get("id", ""))
        if not stored:
            continue
        for path in (stored[1], stored[1].with_suffix(".json")):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                LOGGER.exception("Nie udało się usunąć niedokończonego wariantu audio %s.", candidate.get("id"))


def update_audio_storage_marker(
    line: dict[str, Any],
    filename: str,
    profile: dict[str, str],
    *,
    preserve_active: bool = True,
) -> dict[str, Any]:
    marker = read_audio_marker(line)
    storage = marker.get("audio_storage")
    storage = storage if isinstance(storage, dict) else {}
    variants = [item for item in storage.get("variants", []) if isinstance(item, dict)]
    old_active = storage.get("active_file")
    if not old_active and generated_path(line).is_file():
        old_active = generated_path(line).name
    new_variants = list(variants)
    if preserve_active and old_active and old_active != filename and audio_artifact_path(line, old_active):
        if not any(item.get("filename") == old_active for item in new_variants):
            old_path = audio_artifact_path(line, old_active)
            if old_path and old_path.is_file():
                new_variants.append({"filename": old_active, "format": old_path.suffix.lower().lstrip("."), "quality": "legacy", "sample_rate": "source"})
    new_variants = [item for item in new_variants if item.get("filename") != filename]
    new_variants.append({"filename": filename, "format": profile["format"], "quality": profile["quality"], "sample_rate": profile["sample_rate"], "created_at": time()})
    return {**marker, "audio_storage": {"active_file": filename, "variants": new_variants}}


def write_audio_marker(line: dict[str, Any], marker: dict[str, Any]) -> None:
    destination = audio_text_marker_path(line)
    temporary = destination.with_name(destination.stem + ".tmp-" + uuid.uuid4().hex[:8] + ".json")
    try:
        temporary.write_text(json.dumps(marker, ensure_ascii=False), encoding="utf-8")
        temporary.replace(destination)
        invalidate_project_audio_status_cache({line["id"]})
    finally:
        temporary.unlink(missing_ok=True)


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@lru_cache(maxsize=16_384)
def _cached_voice_segments(text: str, speaker_id: str) -> tuple[tuple[str, str | None, str], ...]:
    segments = split_voice_segments(text, speaker_id)
    return tuple(
        (segment["role"], segment.get("speaker_id"), segment["text"])
        for segment in segments
        if clean_tts_text(segment["text"])
    )


def line_voice_segments(line: dict[str, Any], text: str) -> list[dict[str, Any]]:
    speaker_id = line.get("canonical_speaker_id") or line["speaker_id"]
    return [
        {"role": role, "text": segment_text, **({"speaker_id": segment_speaker} if segment_speaker is not None else {})}
        for role, segment_speaker, segment_text in _cached_voice_segments(
            prepareVhailorSpeechText(text, speaker_id), speaker_id,
        )
    ]


@lru_cache(maxsize=16_384)
def voice_structure_roles(text: str, speaker_id: str) -> frozenset[str]:
    """Cache immutable speech roles by content so edited text cannot reuse stale routing."""
    return frozenset(
        segment["role"]
        for segment in line_voice_segments({"speaker_id": speaker_id}, text)
    )


def line_voice_segments_with_cues(
    line: dict[str, Any],
    text: str,
    voice_segments: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    segments = voice_segments if voice_segments is not None else line_voice_segments(line, text)
    speaker_id = line.get("canonical_speaker_id") or line["speaker_id"]
    cues = acting_cues_for_segments(line.get("english_text", ""), segments, speaker_id, line.get("speaker_name"))
    return [
        {**segment, **({"source_acting_cue": cue} if cue else {})}
        for segment, cue in zip(segments, cues)
    ]


def line_voice_structure(line: dict[str, Any], state: dict[str, Any]) -> str:
    roles = voice_structure_roles(effective_polish_text(line, state), line.get("canonical_speaker_id") or line["speaker_id"])
    if roles == {"narrator", "character"}:
        return "mixed"
    if roles == {"narrator"}:
        return "narrator"
    if roles == {"character"}:
        return "character"
    return "none"


def line_synthesis_segments(line: dict[str, Any], text: str, engine_id: str) -> list[dict[str, Any]]:
    segments = [
        {**segment, "segment_index": index, "line_id": line["id"], "acting_segment_hash": text_hash(segment["text"])}
        for index, segment in enumerate(line_voice_segments_with_cues(line, text))
    ]
    synthesis_segments = []
    for segment in segments:
        for span in parse_inline_voice_styles(segment["text"]):
            inline_style = span["style"]
            if inline_style and engine_id != "voxcpm2" and not (engine_id in DRAMA3_ENGINE_IDS and inline_style == "rozbawienie"):
                raise RuntimeError("Znaczniki ekspresji fragmentu wymagają silnika VoxCPM2.")
            if engine_id in DRAMA3_ENGINE_IDS:
                # Preserve sentence boundaries; audio.cpp can split each request further.
                chunks = split_text_for_synthesis(span["text"], max_chars=360)
            else:
                chunks = split_text_for_synthesis(span["text"]) if engine_id == "voxcpm2" else [span["text"]]
            for chunk in chunks:
                if clean_tts_text(chunk):
                    synthesis_segments.append({
                        **segment,
                        "text": chunk,
                        "inline_style": inline_style,
                        "inline_instruction": INLINE_VOICE_STYLES.get(inline_style or "", ""),
                    })
    return synthesis_segments


def applicable_acting_direction(segment: dict[str, Any], state: dict[str, Any]) -> dict[str, Any] | None:
    line_id = segment.get("line_id")
    segment_index = segment.get("segment_index")
    if not isinstance(line_id, str) or not isinstance(segment_index, int):
        return None
    direction = state.get("acting_directions", {}).get(line_id, {}).get(str(segment_index))
    if not isinstance(direction, dict):
        return segment.get("source_acting_cue")
    speaker_id = segment.get("speaker_id", NARRATOR_PROFILE_ID if segment.get("role") == "narrator" else None)
    if direction.get("role") != segment.get("role") or direction.get("speaker_id") != speaker_id:
        return segment.get("source_acting_cue")
    expected_hash = segment.get("acting_segment_hash") or text_hash(segment.get("text", ""))
    if direction.get("segment_hash") != expected_hash:
        return segment.get("source_acting_cue")
    if direction.get("intent", "neutral") == "neutral" and direction.get("delivery", "neutral") == "neutral" and not direction.get("custom_instruction", "").strip():
        return segment.get("source_acting_cue")
    return direction


def suggested_character_transcript(line: dict[str, Any]) -> str:
    speaker_id = line.get("canonical_speaker_id") or line["speaker_id"]
    segments = split_voice_segments(line.get("english_text", ""), speaker_id)
    speech = [
        segment["text"] for segment in segments
        if segment["role"] == "character" and segment.get("speaker_id") == speaker_id
    ]
    return " ".join(speech)


@lru_cache(maxsize=16384)
def reference_line_quality_status(speaker_id: str, english_text: str) -> str:
    segments = split_voice_segments(english_text, speaker_id)
    own_speech = [
        segment for segment in segments
        if segment["role"] == "character" and segment.get("speaker_id") == speaker_id
        and any(character.isalnum() for character in segment["text"])
    ]
    if len(segments) == 1 and len(own_speech) == 1:
        return "clean_dialogue" if len(own_speech[0]["text"]) >= 30 else "short_dialogue"
    elif own_speech:
        return "mixed_dialogue"
    return "no_character_speech"


REFERENCE_LINE_QUALITY_MESSAGES = {
    "clean_dialogue": "Czysty dialog postaci według tekstu EN. Odsłuchaj, aby potwierdzić barwę głosu.",
    "short_dialogue": "Krótka wypowiedź postaci. Odsłuchaj i rozważ dłuższą próbkę.",
    "mixed_dialogue": "Tekst zawiera też narrację. Sprawdź nagranie lub wybierz czystą wypowiedź.",
    "no_character_speech": "W tekście nie wykryto wypowiedzi tej postaci. Ta referencja wymaga odsłuchu.",
}


def reference_line_quality(speaker_id: str, line: dict[str, Any]) -> dict[str, Any]:
    english_text = line.get("english_text", "")
    status = reference_line_quality_status(speaker_id, english_text)
    return {"status": status, "message": REFERENCE_LINE_QUALITY_MESSAGES[status], "english_text": english_text}


@lru_cache(maxsize=1024)
def audio_duration_seconds(path_text: str) -> float | None:
    try:
        return round(float(sf.info(path_text).duration), 1)
    except (OSError, RuntimeError, ValueError) as error:
        LOGGER.warning("Nie można odczytać długości próbki %s: %s", path_text, error)
        return None


@lru_cache(maxsize=480)
def recommended_reference_line(speaker_id: str) -> dict[str, Any] | None:
    candidates = []
    for line in LINES_BY_CHARACTER.get(speaker_id, []):
        if not line.get("original_audio"):
            continue
        quality = reference_line_quality(speaker_id, line)
        if quality["status"] not in {"clean_dialogue", "short_dialogue"}:
            continue
        segments = split_voice_segments(line.get("english_text", ""), speaker_id)
        length = len(segments[0]["text"])
        score = (quality["status"] != "clean_dialogue", abs(length - 120))
        candidates.append((score, line))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    for _, line in candidates[:2]:
        duration = audio_duration_seconds(str(MOD_ROOT / line["original_audio"]))
        if duration is not None and 5 <= duration <= 30:
            return line
    return candidates[0][1]


def reference_audit(speaker_id: str, profile: dict[str, Any] | None, path: Path | None) -> dict[str, Any]:
    if profile and profile.get("kind") == "game_pl":
        if not path:
            return {"status": "missing", "message": "Brak polskiego archiwum voice.bif w folderze gry."}
        return {"status": "game_pl", "message": "Polskie nagranie z gry · " + profile["game_resref"]}
    if speaker_id == NARRATOR_PROFILE_ID:
        if not profile or not path:
            return {"status": "narrator_unassigned", "message": "Narrator wymaga osobnego, czystego nagrania referencyjnego."}
        if profile.get("kind") == "mod":
            line = LINE_BY_ID.get(profile.get("line_id", ""))
            if not line:
                return {"status": "missing", "message": "Nie można odnaleźć kwestii źródłowej narratora."}
            quality = reference_line_quality(line["speaker_id"], line)
            return {
                "status": "narrator_mod_reference",
                "message": f"Głos narratora używa barwy nagrania postaci {line['speaker_name']}. Odsłuchaj je i potwierdź, że pasuje.",
                "strref": line["strref"],
                "resref": line["resref"],
                "source_speaker_name": line["speaker_name"],
                "duration_seconds": audio_duration_seconds(str(path)),
                "line_id": line["id"],
                "quality": quality["status"],
            }
        source_line = LINE_BY_ID.get(profile.get("source_line_id", ""))
        if source_line or profile.get("trim_accepted_by_user"):
            quality = reference_line_quality(source_line["speaker_id"], source_line) if source_line else None
            message = "Wycinek został zapisany i zaakceptowany jako próbka głosu narratora."
            if quality:
                message += " Ocena całej kwestii źródłowej: " + quality["message"]
            audit = {
                "status": "trimmed_accepted",
                "message": message,
                "duration_seconds": audio_duration_seconds(str(path)),
                "source_start_seconds": profile.get("source_start_seconds"),
                "source_end_seconds": profile.get("source_end_seconds"),
            }
            if source_line and quality:
                audit.update({
                    "source_quality": quality["status"],
                    "source_strref": source_line["strref"],
                    "source_resref": source_line["resref"],
                    "source_speaker_name": source_line["speaker_name"],
                })
            return audit
        return {
            "status": "uploaded_unchecked",
            "message": "Własna próbka narratora. Odsłuchaj, aby potwierdzić jej czystość.",
            "duration_seconds": audio_duration_seconds(str(path)),
        }
    if not profile or not path:
        return {"status": "missing", "message": "Brak dostępnej próbki audio."}
    if profile.get("kind") == "upload":
        source_line = LINE_BY_ID.get(profile.get("source_line_id", ""))
        if source_line or profile.get("trim_accepted_by_user"):
            quality = reference_line_quality(speaker_id, source_line) if source_line else None
            message = "Wycinek został zapisany i zaakceptowany jako próbka głosu postaci."
            if quality:
                message += " Ocena całej kwestii źródłowej: " + quality["message"]
            audit = {
                "status": "trimmed_accepted",
                "message": message,
                "duration_seconds": audio_duration_seconds(str(path)),
                "source_start_seconds": profile.get("source_start_seconds"),
                "source_end_seconds": profile.get("source_end_seconds"),
            }
            if source_line and quality:
                audit.update({
                    "source_quality": quality["status"],
                    "source_strref": source_line["strref"],
                    "source_resref": source_line["resref"],
                    "source_speaker_name": source_line["speaker_name"],
                })
            return audit
        return {
            "status": "uploaded_unchecked",
            "message": "Własna próbka. Odsłuchaj, aby potwierdzić czystość i zgodność głosu.",
            "duration_seconds": audio_duration_seconds(str(path)),
        }
    line = LINE_BY_ID.get(profile.get("line_id", ""))
    if not line:
        return {"status": "missing", "message": "Nie można odnaleźć kwestii źródłowej próbki."}
    quality = reference_line_quality(speaker_id, line)
    duration = audio_duration_seconds(str(path))
    message = quality["message"]
    if duration is not None and (duration < 5 or duration > 30):
        message += f" Nagranie ma {duration:.1f} s; preferowana długość referencji to 5–30 s."
    return {
        **quality,
        "message": message,
        "line_id": line["id"],
        "strref": line["strref"],
        "resref": line["resref"],
        "duration_seconds": duration,
        "audio_url": f"/api/media/original/{line['id']}",
        "recommended_line_id": (recommended_reference_line(speaker_id) or {}).get("id"),
    }


def reference_candidates(speaker_id: str, limit: int = 12) -> list[dict[str, Any]]:
    candidates = []
    for line in LINES_BY_CHARACTER.get(speaker_id, []):
        if not line.get("original_audio"):
            continue
        quality = reference_line_quality(speaker_id, line)
        if quality["status"] not in {"clean_dialogue", "short_dialogue"}:
            continue
        segments = split_voice_segments(line.get("english_text", ""), speaker_id)
        length = len(segments[0]["text"])
        candidates.append((quality["status"] != "clean_dialogue", abs(length - 120), line, quality))
    candidates.sort(key=lambda item: (item[0], item[1]))
    return [
        {
            "line_id": line["id"],
            "speaker_id": speaker_id,
            "strref": line["strref"],
            "resref": line["resref"],
            "english_text": line["english_text"],
            "quality": quality["status"],
            "duration_seconds": audio_duration_seconds(str(MOD_ROOT / line["original_audio"])),
            "audio_url": f"/api/media/original/{line['id']}",
        }
        for _, _, line, quality in candidates[:limit]
    ]


def reference_audio_search_candidates(
    speaker_id: str,
    source_lines: list[dict[str, Any]],
    normalized_query: str,
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    if speaker_id != NARRATOR_PROFILE_ID or source_lines is not LINES or len(normalized_query) < 3:
        return source_lines
    normalized_overrides = {
        key: value.casefold()
        for key, value in state.get("polish_text_overrides", {}).items()
        if isinstance(value, str)
    }
    matches = dialogue_search_matches(normalized_query, normalized_overrides)
    if matches is None:
        return source_lines
    matching_ids = {line["id"] for line in matches}
    matching_ids.update(
        line["id"]
        for line in source_lines
        if normalized_query in str(line.get("resref") or "").casefold()
    )
    return [line for line in source_lines if line["id"] in matching_ids]


def reference_audio_catalog(speaker_id: str, query: str = "", offset: int = 0, limit: int = 60) -> dict[str, Any]:
    normalized_query = query.strip().casefold()
    try:
        mod_root = MOD_ROOT.resolve()
    except (OSError, RuntimeError, ValueError) as error:
        LOGGER.warning("Nie można bezpiecznie otworzyć katalogu moda do katalogu referencji: %s", error)
        raise HTTPException(status_code=500, detail="Nie można bezpiecznie odczytać katalogu moda.") from error
    with STATE_LOCK:
        state = {"polish_text_overrides": copy.deepcopy(STATE.get("polish_text_overrides", {}))}
    source_lines = LINES if speaker_id == NARRATOR_PROFILE_ID else LINES_BY_CHARACTER.get(speaker_id, [])
    candidate_lines = reference_audio_search_candidates(speaker_id, source_lines, normalized_query, state)
    audio_inventory = reference_audio_inventory(candidate_lines, mod_root)
    candidates = []
    for line in candidate_lines:
        relative_audio = line.get("original_audio")
        if not isinstance(relative_audio, str):
            continue
        relative_key = os.path.normcase(os.path.normpath(relative_audio.replace("/", os.sep).replace("\\", os.sep)))
        audio_path = audio_inventory.get(relative_key)
        if audio_path is None:
            continue
        source_speaker = line.get("speaker_name", "") if speaker_id == NARRATOR_PROFILE_ID else ""
        polish_text = effective_polish_text(line, state)
        searchable = f"{source_speaker} {line['strref']} {line.get('resref') or ''} {line.get('english_text') or ''} {polish_text}".casefold()
        if normalized_query and normalized_query not in searchable:
            continue
        source_speaker_id = line["speaker_id"] if speaker_id == NARRATOR_PROFILE_ID else speaker_id
        quality = reference_line_quality(source_speaker_id, line)
        candidates.append((quality["status"] != "clean_dialogue", line["strref"], line, quality, audio_path))
    candidates.sort(key=lambda candidate: (candidate[0], candidate[1]))
    options = []
    for _, _, line, quality, audio_path in candidates[offset:offset + limit]:
        safe_audio_path = reference_audio_path_within_root(audio_path, mod_root)
        if safe_audio_path is None:
            continue
        options.append({
            "line_id": line["id"],
            "speaker_id": line["speaker_id"],
            "speaker_name": line["speaker_name"],
            "strref": line["strref"],
            "resref": line.get("resref"),
            "english_text": line.get("english_text", ""),
            "polish_text": effective_polish_text(line, state),
            "suggested_transcript": suggested_character_transcript(line),
            "quality": quality["status"],
            "quality_message": quality["message"],
            "duration_seconds": audio_duration_seconds(str(safe_audio_path)),
            "audio_url": f"/api/media/original/{line['id']}",
        })
    return {"total": len(candidates), "offset": offset, "limit": limit, "options": options}


def generation_progress(job: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    timestamp = time() if now is None else now
    elapsed = max(0.0, timestamp - float(job.get("started_at", timestamp)))
    rate_elapsed = max(0.0, float(job.get("finished_at", timestamp)) - float(job.get("started_at", timestamp)))
    completed = int(job.get("completed", 0))
    total = int(job.get("total", 0))
    remaining = max(0, total - completed)
    if job.get("state") in TERMINAL_GENERATION_STATES:
        eta = 0.0
    elif completed > 0 and elapsed > 0:
        eta = remaining * (elapsed / completed)
    else:
        eta = None
    return {
        **job,
        "remaining_items": remaining,
        "elapsed_seconds": round(elapsed, 1),
        "eta_seconds": round(eta, 1) if eta is not None else None,
        "total_text_tokens": job.get("total_tokens"),
        "completed_text_tokens": job.get("completed_tokens", 0),
        "average_items_per_second": round(completed / rate_elapsed, 4) if rate_elapsed > 0 else None,
    }


def log_live_generation_rate(progress: dict[str, Any]) -> None:
    average_rate = progress.get("average_items_per_second")
    if progress.get("state") not in ACTIVE_GENERATION_STATES or average_rate is None:
        return
    LOGGER.info(
        "Zadanie %s: tempo średnie %.3f it/s (%s/%s kwestii).",
        progress["id"], average_rate, progress["completed"], progress["total"],
    )


@lru_cache(maxsize=512)
def _suggested_voice_sample_text_cached(
    speaker_id: str,
    lines: tuple[tuple[str, str], ...],
) -> str:
    is_narrator = speaker_id == NARRATOR_PROFILE_ID
    expected_role = "narrator" if is_narrator else "character"
    for line_speaker_id, text in lines:
        for segment in line_voice_segments({"speaker_id": line_speaker_id}, text):
            if segment["role"] != expected_role:
                continue
            if not is_narrator and segment.get("speaker_id") != speaker_id:
                continue
            text = segment["text"].strip()
            if not has_polish_text(text) or any(mark in text for mark in {'"', "„", "”", "“", "«", "»"}):
                continue
            return text if is_narrator else f'"{text}"'
    return ""


def suggested_voice_sample_text(
    speaker_id: str,
    lines: list[dict[str, Any]],
    state: dict[str, Any] | None = None,
) -> str:
    cache_key = tuple(
        (
            line.get("canonical_speaker_id") or line["speaker_id"],
            effective_polish_text(line, state) if state is not None else line.get("polish_text", ""),
        )
        for line in lines
    )
    return _suggested_voice_sample_text_cached(speaker_id, cache_key)


def voice_profile_signature(speaker_id: str, state: dict[str, Any]) -> dict[str, Any] | None:
    profile, path, _ = profile_reference(speaker_id, state)
    if not profile:
        return None
    signature: dict[str, Any] = {
        "kind": profile.get("kind"),
        **({"game_resref": profile["game_resref"]} if profile.get("kind") == "game_pl" else {}),
        "line_id": profile.get("line_id"),
        "filename": profile.get("filename"),
        "transcript": profile.get("transcript", ""),
        "controls": normalized_voice_controls({}, profile.get("controls")),
    }
    if state.get("tts_engine") in DRAMA3_ENGINE_IDS:
        signature["drama3_reference_tuning"] = normalize_reference_tuning(state.get("drama3_reference_tuning", {}).get(speaker_id, {}))
        signature["drama3_reference_gender"] = normalize_reference_gender(state.get("drama3_reference_gender", {}).get(speaker_id, {}))
    if profile.get("pronunciation_enabled", True) is False:
        signature["pronunciation_enabled"] = False
    source_sample_speaker_id = profile.get("source_sample_speaker_id")
    source_sample_id = profile.get("source_sample_id")
    if source_sample_speaker_id:
        signature["source_sample_speaker_id"] = source_sample_speaker_id
        if source_sample_id:
            signature["source_sample_id"] = source_sample_id
    prompt_sample_id = profile.get("hifi_prompt_sample_id")
    if prompt_sample_id:
        prompt_sample = validate_hifi_prompt_sample(speaker_id, prompt_sample_id, state)
        prompt_path = VOICE_SAMPLE_DIR / speaker_id / f"{prompt_sample_id}.wav"
        prompt_stats = prompt_path.stat()
        signature["hifi_prompt"] = {
            "sample_id": prompt_sample_id,
            "transcript_sha256": text_hash(confirmed_voice_sample_transcript(prompt_sample)),
            "size": prompt_stats.st_size,
            "modified": prompt_stats.st_mtime_ns,
        }
    if path and path.is_file():
        metadata = path.stat()
        signature["reference_file"] = {"size": metadata.st_size, "modified": metadata.st_mtime_ns}
    return signature


def profile_signature_snapshot(
    speaker_ids: set[str],
    state: dict[str, Any],
    progress_callback: Callable[[int, int], None] | None = None,
) -> dict[str, dict[str, Any] | None]:
    ordered_speakers = sorted(speaker_ids)
    total = len(ordered_speakers)
    progress_batch = max(1, total // 100)
    if progress_callback:
        progress_callback(0, total)
    signatures = {}
    for index, speaker_id in enumerate(ordered_speakers, start=1):
        signatures[speaker_id] = voice_profile_signature(speaker_id, state)
        if progress_callback and (index % progress_batch == 0 or index == total):
            progress_callback(index, total)
    return signatures


def generation_signature(
    line: dict[str, Any],
    text: str,
    state: dict[str, Any],
    profile_signatures: dict[str, dict[str, Any] | None] | None = None,
    voice_segments: list[dict[str, Any]] | None = None,
) -> str:
    segments = voice_segments if voice_segments is not None else line_voice_segments(line, text)
    speaker_ids = sorted({segment.get("speaker_id", NARRATOR_PROFILE_ID) for segment in segments})
    profiles = {
        speaker_id: profile_signatures[speaker_id]
        if profile_signatures is not None and speaker_id in profile_signatures
        else voice_profile_signature(speaker_id, state)
        for speaker_id in speaker_ids
    }
    payload = {
        "pipeline": VOICE_PIPELINE_VERSION,
        "text": text,
        "segments": segments,
        "profiles": profiles,
    }
    engine_id = state.get("tts_engine", "voxcpm2")
    if engine_id in DRAMA3_ENGINE_IDS:
        payload["drama3"] = {
            "engine": engine_id, "revision": DRAMA3_REVISION if engine_id in DRAMA3_ENGINES else "W4A8",
            "weights_sha256": DRAMA3_VARIANTS[engine_id.rsplit("-", 1)[1]]["sha256"] if engine_id in DRAMA3_ENGINES else None,
            "sampling_version": 1,
            "settings": normalize_drama3_settings(state.get("drama3_settings", {})) if engine_id in DRAMA3_ENGINES else {"temperature": 1.0, "top_p": 0.9},
        }
    if state.get("pronunciation_rules"):
        speech_text = [
            speech_text_for_speaker(segment["text"], segment.get("speaker_id", NARRATOR_PROFILE_ID), state)
            for segment in segments
        ]
        original_speech_text = [segment["text"] for segment in segments]
        if speech_text != original_speech_text:
            payload["speech_text"] = speech_text
    if engine_id == "voxcpm2":
        performance_directions = []
        directed_segments = line_voice_segments_with_cues(line, text, segments)
        for segment_index, segment in enumerate(directed_segments):
            speaker_id = segment.get("speaker_id", NARRATOR_PROFILE_ID)
            profile_signature = profiles.get(speaker_id)
            controls = normalized_voice_controls(
                {}, profile_signature.get("controls") if profile_signature else project_default_voice_controls(state=state),
            )
            direction = applicable_acting_direction(
                {**segment, "line_id": line["id"], "segment_index": segment_index}, state,
            )
            if direction and controls["mode"] == "controlled":
                performance_directions.append({
                    "segment_index": segment_index,
                    "role": segment["role"],
                    "speaker_id": speaker_id,
                    "intent": direction.get("intent", "neutral"),
                    "delivery": direction.get("delivery", "neutral"),
                    "custom_instruction": direction.get("custom_instruction", ""),
                    "instruction": acting_instruction(direction),
                    "source_cue": direction.get("label", "") if direction is segment.get("source_acting_cue") else "",
                })
        if performance_directions:
            payload["performance_directions"] = performance_directions
        inline_spans = [
            {
                "segment_index": segment_index,
                "style": span["style"],
                "instruction": INLINE_VOICE_STYLES[span["style"]],
            }
            for segment_index, segment in enumerate(segments)
            for span in parse_inline_voice_styles(segment["text"])
            if span["style"]
        ]
        if inline_spans:
            payload["inline_voice_styles"] = inline_spans
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def generated_audio_is_current(
    line: dict[str, Any],
    text: str,
    state: dict[str, Any] | None = None,
    profile_signatures: dict[str, dict[str, Any] | None] | None = None,
    *,
    active_audio_path: Path | None = None,
    active_audio_is_verified: bool = False,
    marker_data: dict[str, Any] | None = None,
    voice_segments: list[dict[str, Any]] | None = None,
) -> bool:
    audio = active_audio_path if active_audio_path is not None else active_generated_path(line, marker_data)
    if not active_audio_is_verified and not audio.is_file():
        return False
    try:
        current_state = state or state_snapshot()
        current_marker = marker_data if marker_data is not None else read_audio_marker(line)
        expected = generation_signature(line, text, current_state, profile_signatures, voice_segments)
        return current_marker.get("generation_sha256") == expected
    except (OSError, json.JSONDecodeError):
        return False


def current_generated_audio(
    line: dict[str, Any],
    state: dict[str, Any],
    profile_signatures: dict[str, dict[str, Any] | None] | None = None,
    model_audio: tuple[dict[str, Any], Path | None] | None = None,
    marker_data: dict[str, Any] | None = None,
) -> bool:
    record, path = model_audio if model_audio is not None else selected_model_record(line, state)
    if path:
        return record.get("generation_sha256") == generation_signature(line, effective_polish_text(line, state), state, profile_signatures)
    if selected_audio_path(line, state, model_audio, marker_data) is None:
        return False
    return generated_audio_is_current(
        line, effective_polish_text(line, state), state, profile_signatures, marker_data=marker_data,
    )


def invalidate_project_audio_status_cache(line_ids: Collection[str] | None = None) -> None:
    global AUDIO_LIBRARY_INDEX_CACHE, AUDIO_LIBRARY_INVENTORY_CACHE, PROJECT_AUDIO_STATUS_CACHE
    global PROJECT_AUDIO_STATUS_CACHE_STATE_KEY, PROJECT_AUDIO_STATUS_REVISION
    affected_ids = None if line_ids is None else frozenset(line_ids)
    if affected_ids is not None and any(not isinstance(line_id, str) for line_id in affected_ids):
        raise ValueError("Nieprawidłowy identyfikator kwestii do odświeżenia statusu audio.")
    if affected_ids == frozenset():
        return
    with SIGIL_AUDIO_STATUS_LOCK:
        SIGIL_AUDIO_STATUS_PENDING.update(LINE_BY_ID if affected_ids is None else affected_ids)
    with PROJECT_AUDIO_STATUS_LOCK:
        previous_revision = PROJECT_AUDIO_STATUS_REVISION
        PROJECT_AUDIO_STATUS_REVISION += 1
        PROJECT_AUDIO_STATUS_CACHE_STATE_KEY = None
        if affected_ids is None:
            PROJECT_AUDIO_STATUS_CACHE = None
        elif (
            PROJECT_AUDIO_STATUS_CACHE
            and PROJECT_AUDIO_STATUS_CACHE[0] == PROJECT_AUDIO_STATUS_REVISION - 1
        ):
            _cached_revision, generated_root, entries = PROJECT_AUDIO_STATUS_CACHE
            PROJECT_AUDIO_STATUS_CACHE = (
                PROJECT_AUDIO_STATUS_REVISION,
                generated_root,
                {line_id: entry for line_id, entry in entries.items() if line_id not in affected_ids},
            )
        else:
            PROJECT_AUDIO_STATUS_CACHE = None
        AUDIO_LIBRARY_INDEX_CACHE = None
        if affected_ids is None:
            AUDIO_LIBRARY_INVENTORY_CACHE = None
        elif (
            AUDIO_LIBRARY_INVENTORY_CACHE
            and AUDIO_LIBRARY_INVENTORY_CACHE[0] == previous_revision
            and AUDIO_LIBRARY_INVENTORY_CACHE[1] == str(GENERATED_DIR.resolve())
        ):
            _cached_revision, generated_root, inventory = AUDIO_LIBRARY_INVENTORY_CACHE
            affected_lines = [LINE_BY_ID[line_id] for line_id in affected_ids if line_id in LINE_BY_ID]
            affected_directories = {generated_path(line).parent for line in affected_lines}
            refreshed_inventory = generated_audio_file_inventory(affected_lines, allow_internal_symlinks=True)
            retained_inventory = {
                directory: files
                for directory, files in inventory.items()
                if directory not in affected_directories
            }
            AUDIO_LIBRARY_INVENTORY_CACHE = (
                PROJECT_AUDIO_STATUS_REVISION,
                generated_root,
                {**retained_inventory, **refreshed_inventory},
            )
        else:
            AUDIO_LIBRARY_INVENTORY_CACHE = None


def _sigilAudioStatusSets(catalog: dict[str, Any], state: dict[str, Any]) -> tuple[set[str], set[str]]:
    lineStatusIndex = catalog.get("line_status_index", {})
    snapshotIds = set(lineStatusIndex.get("generated_line_ids", ()))
    with SIGIL_AUDIO_STATUS_LOCK:
        pendingIds = tuple(SIGIL_AUDIO_STATUS_PENDING)
        updatedOverrides = {
            lineId: has_saved_generated_audio(LINE_BY_ID[lineId], state)
            for lineId in pendingIds if lineId in LINE_BY_ID
        }
        SIGIL_AUDIO_STATUS_OVERRIDES.update(updatedOverrides)
        SIGIL_AUDIO_STATUS_PENDING.difference_update(pendingIds)
        overrides = dict(SIGIL_AUDIO_STATUS_OVERRIDES)
    activeIds = (snapshotIds - set(overrides)) | {lineId for lineId, active in overrides.items() if active}
    approvedIds = set(state.get("approved_ids", [])) & activeIds
    return activeIds, approvedIds
def audio_library_inventories(
    revision: int, generated_root: str,
) -> dict[Path, dict[str, tuple[Path, float]]]:
    global AUDIO_LIBRARY_INVENTORY_CACHE
    with PROJECT_AUDIO_STATUS_LOCK:
        cached = AUDIO_LIBRARY_INVENTORY_CACHE
        if cached and cached[:2] == (revision, generated_root):
            return cached[2]
    audio = generated_audio_file_inventory(LINES, allow_internal_symlinks=True)
    with PROJECT_AUDIO_STATUS_LOCK:
        if revision == PROJECT_AUDIO_STATUS_REVISION and generated_root == str(GENERATED_DIR.resolve()):
            AUDIO_LIBRARY_INVENTORY_CACHE = (revision, generated_root, audio)
    return audio


def generated_audio_line_files(
    lines: list[dict[str, Any]],
    inventory: dict[Path, dict[str, tuple[Path, float]]],
) -> dict[str, list[Path]]:
    line_ids = {
        (generated_path(line).parent, os.path.normcase(line["id"])): line["id"]
        for line in lines
    }
    filename_pattern = re.compile(r"([a-zA-Z0-9_-]+)(?:\.variant-[a-f0-9]{12})?\.(wav|flac|ogg)", re.IGNORECASE)
    files_by_line: dict[str, list[Path]] = {}
    for directory, files in inventory.items():
        for filename, (path, _modified) in files.items():
            match = filename_pattern.fullmatch(filename)
            if match is None:
                continue
            line_id = line_ids.get((directory, os.path.normcase(match.group(1))))
            if line_id:
                files_by_line.setdefault(line_id, []).append(path)
    return files_by_line


def audio_library_audio_index(scan_id: str | None = None) -> list[tuple[dict[str, Any], dict[str, Any], Path]]:
    global AUDIO_LIBRARY_INDEX_CACHE
    generated_root = str(GENERATED_DIR.resolve())
    with PROJECT_AUDIO_STATUS_LOCK:
        revision = PROJECT_AUDIO_STATUS_REVISION
        if AUDIO_LIBRARY_INDEX_CACHE and AUDIO_LIBRARY_INDEX_CACHE[:2] == (revision, generated_root):
            return AUDIO_LIBRARY_INDEX_CACHE[2]
    with AUDIO_LIBRARY_INDEX_BUILD_LOCK:
        with PROJECT_AUDIO_STATUS_LOCK:
            revision = PROJECT_AUDIO_STATUS_REVISION
            if AUDIO_LIBRARY_INDEX_CACHE and AUDIO_LIBRARY_INDEX_CACHE[:2] == (revision, generated_root):
                return AUDIO_LIBRARY_INDEX_CACHE[2]
        audio_inventory = audio_library_inventories(revision, generated_root)
        files_by_line = generated_audio_line_files(LINES, audio_inventory)
        ambiguous_lines = [line for line in LINES if len(files_by_line.get(line["id"], [])) > 1]
        marker_inventory = generated_audio_marker_inventory(ambiguous_lines) if ambiguous_lines else {}
        indexed = []
        for scanned, line in enumerate(LINES, start=1):
            if scan_id and scanned % 100 == 1:
                with AUDIO_LIBRARY_PROGRESS_LOCK:
                    if AUDIO_LIBRARY_PROGRESS.get(scan_id, {}).get("state") == "cancelled":
                        raise HTTPException(status_code=409, detail="Wczytywanie listy zostało zastąpione nowszym filtrowaniem.")
            line_files = files_by_line.get(line["id"], [])
            if len(line_files) == 1:
                indexed.append((line, None, line_files[0]))
            elif len(line_files) > 1:
                marker = read_audio_marker_from_inventory(line, marker_inventory, copy_result=False)
                audio = active_generated_path_from_inventory(
                    line, marker, audio_inventory, verify_current_files=False,
                )
                indexed.append((line, marker, audio))
            if scan_id and (scanned % 100 == 0 or scanned == len(LINES)):
                with AUDIO_LIBRARY_PROGRESS_LOCK:
                    current = AUDIO_LIBRARY_PROGRESS.get(scan_id, {})
                    if current.get("state") == "cancelled":
                        raise HTTPException(status_code=409, detail="Wczytywanie listy zostało zastąpione nowszym filtrowaniem.")
                    AUDIO_LIBRARY_PROGRESS[scan_id] = {
                        "state": "running", "scanned": scanned, "total": len(LINES),
                        "matched": len(indexed), "updated_at": time(),
                    }
        with PROJECT_AUDIO_STATUS_LOCK:
            if revision == PROJECT_AUDIO_STATUS_REVISION and generated_root == str(GENERATED_DIR.resolve()):
                AUDIO_LIBRARY_INDEX_CACHE = (revision, generated_root, indexed)
        return indexed


def project_audio_status_index(
    state: dict[str, Any],
    lines: list[dict[str, Any]] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    summary_only: bool = False,
) -> dict[str, dict[str, bool]]:
    global PROJECT_AUDIO_STATUS_CACHE_STATE_KEY
    requested_lines = LINES if lines is None else lines
    if len(requested_lines) <= MODEL_AUDIO_INVENTORY_LINE_THRESHOLD:
        if summary_only:
            return _project_audio_status_index_impl(
                state, requested_lines, progress_callback, summary_only=True,
            )
        return _project_audio_status_index_impl(state, requested_lines, progress_callback)
    # Prevent overlapping startup requests from building duplicate large indexes; later calls reuse the cache.
    stateKey = _projectAudioStatusStateKey(state)
    with PROJECT_AUDIO_STATUS_LOCK:
        requestRevision = PROJECT_AUDIO_STATUS_REVISION
    acquiredImmediately = PROJECT_AUDIO_STATUS_BUILD_LOCK.acquire(blocking=False)
    if not acquiredImmediately:
        PROJECT_AUDIO_STATUS_BUILD_LOCK.acquire()
    try:
        cachedStatuses = (
            _cachedConcurrentAudioStatuses(stateKey, requestRevision, requested_lines)
            if not acquiredImmediately else None
        )
        if cachedStatuses is None:
            cachedStatuses = _cachedNoModelAudioStatuses(state, requested_lines)
        if cachedStatuses is not None and len(cachedStatuses) == len(requested_lines):
            if progress_callback:
                progress_callback(0, len(requested_lines))
                progress_callback(len(requested_lines), len(requested_lines))
            return cachedStatuses
        missingLines = [line for line in requested_lines if str(line["id"]) not in (cachedStatuses or {})]
        startingProgress = len(requested_lines) - len(missingLines)
        if progress_callback and startingProgress:
            progress_callback(startingProgress, len(requested_lines))
        missingProgress = (
            (lambda completed, _total: progress_callback(
                startingProgress + completed, len(requested_lines),
            )) if progress_callback else None
        )
        if summary_only:
            scannedStatuses = _project_audio_status_index_impl(
                state, missingLines, missingProgress, summary_only=True,
            )
        else:
            scannedStatuses = _project_audio_status_index_impl(state, missingLines, missingProgress)
        result = {**(cachedStatuses or {}), **scannedStatuses}
        with PROJECT_AUDIO_STATUS_LOCK:
            requestedIds = {str(line["id"]) for line in requested_lines}
            allLineIds = {str(line["id"]) for line in LINES}
            if PROJECT_AUDIO_STATUS_REVISION == requestRevision and requestedIds == allLineIds:
                PROJECT_AUDIO_STATUS_CACHE_STATE_KEY = stateKey
        return result
    finally:
        PROJECT_AUDIO_STATUS_BUILD_LOCK.release()


def _projectAudioStatusStateKey(state: dict[str, Any]) -> str:
    fields = (
        "tts_engine", "legacy_audio_engine", "approved_ids", "legacy_approved_ids", "voice_profiles",
        "drama3_reference_tuning", "drama3_reference_gender", "acting_directions", "polish_text_overrides",
        "pronunciation_rules", "drama3_settings", "global_inference_steps", "voice_quality_version",
        "audio_output_profile",
    )
    relevantState = {key: state.get(key) for key in fields}
    return json.dumps(
        relevantState,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=lambda value: sorted(value) if isinstance(value, (set, frozenset)) else str(value),
    )


def _cachedConcurrentAudioStatuses(
    stateKey: str, requestRevision: int, requestedLines: list[dict[str, Any]],
) -> dict[str, dict[str, bool]] | None:
    try:
        generatedRoot = str(GENERATED_DIR.resolve())
    except (OSError, RuntimeError, ValueError):
        return None
    with PROJECT_AUDIO_STATUS_LOCK:
        cache = PROJECT_AUDIO_STATUS_CACHE
        if (PROJECT_AUDIO_STATUS_REVISION != requestRevision or PROJECT_AUDIO_STATUS_CACHE_STATE_KEY != stateKey
                or not cache or cache[:2] != (requestRevision, generatedRoot)):
            return None
        entries = cache[2]
        result = {}
        for line in requestedLines:
            lineId = str(line["id"])
            entry = entries.get(lineId)
            if entry is not None:
                result[lineId] = dict(entry[1])
        return result


def _cachedNoModelAudioStatuses(
    state: dict[str, Any], requestedLines: list[dict[str, Any]],
) -> dict[str, dict[str, bool]] | None:
    selectedEngine = state.get("tts_engine", "voxcpm2")
    legacyEngine = state.get("legacy_audio_engine", selectedEngine)
    if selectedEngine == legacyEngine:
        return None
    try:
        generatedRoot = str(GENERATED_DIR.resolve())
    except (OSError, RuntimeError, ValueError):
        return None
    with PROJECT_AUDIO_STATUS_LOCK:
        revision = PROJECT_AUDIO_STATUS_REVISION
        cache = PROJECT_AUDIO_STATUS_CACHE
        if not cache or cache[:2] != (revision, generatedRoot):
            return None
        entries = cache[2]
        cachedStatuses = {}
        for line in requestedLines:
            lineId = str(line["id"])
            entry = entries.get(lineId)
            expectedKey = (selectedEngine, legacyEngine, "no-selected-model-audio")
            if not entry or entry[0] != expectedKey:
                return None
            cachedStatuses[lineId] = dict(entry[1])
    return cachedStatuses


def _project_audio_status_index_impl(
    state: dict[str, Any],
    lines: list[dict[str, Any]] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    summary_only: bool = False,
) -> dict[str, dict[str, bool]]:
    global PROJECT_AUDIO_STATUS_CACHE
    requested_lines = LINES if lines is None else lines
    generated_root = str(GENERATED_DIR.resolve())
    with PROJECT_AUDIO_STATUS_LOCK:
        revision = PROJECT_AUDIO_STATUS_REVISION
        cached_entries = (
            dict(PROJECT_AUDIO_STATUS_CACHE[2])
            if PROJECT_AUDIO_STATUS_CACHE
            and PROJECT_AUDIO_STATUS_CACHE[0] == revision
            and PROJECT_AUDIO_STATUS_CACHE[1] == generated_root
            else {}
        )
    dependencies = AudioStatusDependencies(
        selected_model_records_for_lines=selected_model_records_for_lines,
        line_voice_segments=line_voice_segments,
        effective_polish_text=effective_polish_text,
        profile_signature_snapshot=profile_signature_snapshot,
        generated_audio_marker_inventory=generated_audio_marker_inventory,
        warm_audio_marker_cache=_warm_audio_marker_cache,
        read_audio_marker_from_inventory=read_audio_marker_from_inventory,
        generated_audio_file_inventory=generated_audio_file_inventory,
        active_generated_path_from_inventory=active_generated_path_from_inventory,
        active_generated_path=active_generated_path,
        generated_path=generated_path,
        read_audio_marker=read_audio_marker,
        is_silent_strref=is_silent_strref,
        generation_signature=generation_signature,
        generated_audio_is_current=generated_audio_is_current,
        has_saved_generated_audio=has_saved_generated_audio,
        current_generated_audio=current_generated_audio,
        narrator_profile_id=NARRATOR_PROFILE_ID,
        inventory_line_threshold=MODEL_AUDIO_INVENTORY_LINE_THRESHOLD,
    )
    indexed, next_entries = build_project_audio_status_index(
        state,
        requested_lines,
        cached_entries=cached_entries,
        dependencies=dependencies,
        progress_callback=progress_callback,
        summary_only=summary_only,
    )
    with PROJECT_AUDIO_STATUS_LOCK:
        if PROJECT_AUDIO_STATUS_REVISION == revision:
            latest_entries = (
                PROJECT_AUDIO_STATUS_CACHE[2]
                if PROJECT_AUDIO_STATUS_CACHE
                and PROJECT_AUDIO_STATUS_CACHE[0] == revision
                and PROJECT_AUDIO_STATUS_CACHE[1] == generated_root
                else {}
            )
            PROJECT_AUDIO_STATUS_CACHE = (revision, generated_root, {**latest_entries, **next_entries})
    return indexed


def effective_polish_text(line: dict[str, Any], state: dict[str, Any]) -> str:
    strref = line.get("strref")
    base_text = line.get("polish_text")
    if strref is None or not isinstance(base_text, str):
        return ""
    overrides = state.get("polish_text_overrides")
    if not isinstance(overrides, dict):
        overrides = {}
    strref_key = str(strref)
    return str(overrides.get(strref_key, PROJECT_POLISH_TEXT_OVERRIDES.get(strref_key, base_text)) or "")


def package_polish_text(line: dict[str, Any], state: dict[str, Any]) -> str:
    return strip_inline_voice_styles(effective_polish_text(line, state))


def is_silent_strref(line: dict[str, Any], state: dict[str, Any]) -> bool:
    return line["strref"] in PROJECT_SILENT_STRREFS and effective_polish_text(line, state).strip() == "."


def has_saved_generated_audio(
    line: dict[str, Any],
    state: dict[str, Any],
    model_audio: tuple[dict[str, Any], Path | None] | None = None,
    marker_data: dict[str, Any] | None = None,
) -> bool:
    return not is_silent_strref(line, state) and selected_audio_path(line, state, model_audio, marker_data) is not None


def audio_ready_for_package(line: dict[str, Any], state: dict[str, Any]) -> bool:
    if state.get("package_audio_source", "active") != "active":
        return model_audio_ready(line, state)
    if current_generated_audio(line, state):
        return True
    return line["id"] in state["approved_ids"] and has_saved_generated_audio(line, state)


def package_line_can_export(line: dict[str, Any], state: dict[str, Any]) -> bool:
    return is_silent_strref(line, state) or (
        has_polish_text(package_polish_text(line, state)) and audio_ready_for_package(line, state)
    )


def line_is_selectable_for_package(line: dict[str, Any], state: dict[str, Any], excluded: set[int] | None = None) -> bool:
    excluded_strref_set = excluded if excluded is not None else excluded_strrefs(state)
    return (
        line["strref"] not in excluded_strref_set
        and not is_silent_strref(line, state)
        and has_polish_text(effective_polish_text(line, state))
    )


def canonical_character_lines(speaker_id: str) -> list[dict[str, Any]]:
    return [
        line for line in LINES_BY_CHARACTER[speaker_id]
        if line.get("canonical_for_package") and line.get("canonical_speaker_id") == speaker_id
    ]


def excluded_strrefs(state: dict[str, Any], replacement_strrefs: set[int] | None = None) -> set[int]:
    excluded = {int(value) for value in state.get("excluded_strrefs", [])}
    included = {int(value) for value in state.get("included_strrefs", [])}
    replaced = replacement_strrefs if replacement_strrefs is not None else {int(value) for value in state.get("replace_original_strrefs", [])}
    protected = set(ORIGINAL_SOUNDS) - replaced
    return excluded | (PROJECT_EXCLUDED_STRREFS - included) | protected


def pilot_path(line: dict[str, Any]) -> Path | None:
    resref = line.get("resref")
    if not resref or not PILOT_DIR.is_dir():
        return None
    return PILOT_INDEX.get(resref.upper())


def active_audio(
    line: dict[str, Any],
    state: dict[str, Any] | None = None,
    model_audio: tuple[dict[str, Any], Path | None] | None = None,
    marker_data: dict[str, Any] | None = None,
) -> Path | None:
    selected_state = state or state_snapshot()
    if is_silent_strref(line, selected_state):
        return None
    generated = selected_audio_path(line, selected_state, model_audio, marker_data)
    if generated:
        return generated
    pilot = pilot_path(line)
    return pilot if pilot and pilot.is_file() else None


def line_status(
    line: dict[str, Any],
    state: dict[str, Any],
    model_audio: tuple[dict[str, Any], Path | None] | None = None,
    marker_data: dict[str, Any] | None = None,
) -> str:
    job_status = LINE_JOB_STATUS.get(line["id"])
    if job_status in {"queued", "generating", "error"}:
        return job_status
    if is_silent_strref(line, state):
        return "silent"
    is_approved = selected_audio_approved(line, state, model_audio, marker_data)
    if is_approved:
        return "approved"
    is_current = (
        current_generated_audio(line, state, model_audio=model_audio)
        if marker_data is None
        else current_generated_audio(line, state, model_audio=model_audio, marker_data=marker_data)
    )
    if is_current:
        return "generated"
    if marker_data is not None:
        has_saved = has_saved_generated_audio(line, state, model_audio, marker_data)
    elif model_audio is not None:
        has_saved = has_saved_generated_audio(line, state, model_audio)
    else:
        has_saved = has_saved_generated_audio(line, state)
    return "stale" if has_saved else "waiting"


def line_view(
    line: dict[str, Any],
    state: dict[str, Any],
    hybrid_records: dict[str, Any] | None = None,
    model_audio_records: dict[str, tuple[dict[str, Any], Path | None]] | None = None,
    excluded_strref_set: set[int] | None = None,
    replacement_strref_set: set[int] | None = None,
) -> dict[str, Any]:
    polish_text = effective_polish_text(line, state)
    model_audio = model_audio_records.get(line["id"], ({}, None)) if model_audio_records is not None else None
    marker_data = read_audio_marker(line, copy_result=False) if model_audio is not None and model_audio[1] is None else None
    audio = active_audio(line, state, model_audio, marker_data)
    excluded = line["strref"] in (excluded_strref_set if excluded_strref_set is not None else excluded_strrefs(state, replacement_strref_set))
    replaced_originals = replacement_strref_set if replacement_strref_set is not None else {int(value) for value in state.get("replace_original_strrefs", [])}
    original_dubbing = ORIGINAL_SOUNDS.get(line["strref"])
    hybrid_record = (hybrid_records if hybrid_records is not None else _hybrid_record_items()).get(line["id"])
    if isinstance(hybrid_record, dict):
        candidate_id = hybrid_record.get("candidate_id")
        try:
            candidate_directory = _hybrid_candidate_directory(line["id"])
        except ValueError:
            candidate_directory = None
        candidate_path = (candidate_directory / f"{candidate_id}.wav").resolve() if candidate_directory and isinstance(candidate_id, str) else None
        hybrid_record = {
            key: hybrid_record.get(key)
            for key in ("state", "transcript", "words", "segments", "match_ratio", "matched_words", "target_words", "unmatched_source_words", "unmatched_source_words_unknown", "unmatched_source_words_acknowledged", "error", "model_id", "candidate_id", "updated_at")
            if key in hybrid_record
        }
        if candidate_path and candidate_path.parent == (HYBRID_CANDIDATE_DIR / line["id"]).resolve() and candidate_path.is_file():
            hybrid_record["candidate_url"] = f"/api/game-dubbing/{line['id']}/candidate/audio"
    status = line_status(line, state, model_audio, marker_data)
    is_current = status == "generated"
    if status == "approved":
        is_current = current_generated_audio(line, state, model_audio=model_audio, marker_data=marker_data)
    reviewable_audio = status in {"approved", "generated", "stale"}
    if status in {"queued", "generating", "error"}:
        reviewable_audio = has_saved_generated_audio(line, state, model_audio, marker_data)
    approved_with_old_settings = status == "approved" and not is_current
    manually_excluded = line["strref"] in {int(value) for value in state.get("excluded_strrefs", [])} or (line["strref"] in PROJECT_EXCLUDED_STRREFS and line["strref"] not in {int(value) for value in state.get("included_strrefs", [])})
    voice_segments = [
        {
            **segment,
            "segment_index": segment_index,
            "acting_direction": applicable_acting_direction(
                {**segment, "line_id": line["id"], "segment_index": segment_index}, state,
            ),
            "acting_direction_supported": (
                state.get("tts_engine", "voxcpm2") == "voxcpm2"
                and normalized_voice_controls(
                    {}, (state.get("voice_profiles", {}).get(segment.get("speaker_id", NARRATOR_PROFILE_ID if segment["role"] == "narrator" else None)) or {}).get("controls")
                    or project_default_voice_controls(state=state),
                )["mode"] == "controlled"
            ),
            "speaker_name": "Narrator" if segment["role"] == "narrator" else CHARACTER_BY_ID.get(segment["speaker_id"], {}).get("speaker_name", line["speaker_name"]),
        }
        for segment_index, segment in enumerate(line_voice_segments_with_cues(line, polish_text))
    ]
    inline_voice_markup_supported = bool(voice_segments) and all(segment["acting_direction_supported"] for segment in voice_segments)
    return {
        **line,
        "polish_text": polish_text,
        "source_polish_text": line["polish_text"],
        "polish_text_missing": not has_polish_text(polish_text) and not is_silent_strref(line, state),
        "silent_audio": is_silent_strref(line, state),
        "translation_overridden": str(line["strref"]) in state["polish_text_overrides"] or str(line["strref"]) in PROJECT_POLISH_TEXT_OVERRIDES,
        "excluded": excluded,
        "original_dubbing": original_dubbing,
        "dubbing_protected": bool(original_dubbing and line["strref"] not in replaced_originals),
        "replace_original": bool(original_dubbing and line["strref"] in replaced_originals),
        "manually_excluded": manually_excluded,
        "original_dubbing_url": f"/api/game-voices/{original_dubbing}/audio" if original_dubbing else None,
        "resref_exceeds_limit": len(str(line.get("resref") or "")) > 8,
        "package_resref": package_resref(line),
        "selected": line["id"] in state["selected_ids"],
        "status": status,
        "approved_with_old_settings": approved_with_old_settings,
        "reviewable_audio": reviewable_audio,
        "original_audio_url": f"/api/media/original/{line['id']}" if line["original_audio"] else None,
        "generated_audio_url": f"/api/media/generated/{line['id']}" if audio else None,
        "voice_segments": voice_segments,
        "inline_voice_markup_supported": inline_voice_markup_supported,
        "hybrid_dubbing": hybrid_record,
    }


def counts_for_lines(
    lines: list[dict[str, Any]],
    state: dict[str, Any] | None = None,
    excluded: set[int] | None = None,
    profile_signatures: dict[str, dict[str, Any] | None] | None = None,
    audio_statuses: dict[str, dict[str, bool]] | None = None,
    precomputed_selectable_ids: set[str] | None = None,
) -> dict[str, int]:
    current_state = state if state is not None else state_snapshot()
    lines = [line for line in lines if has_polish_text(effective_polish_text(line, current_state))]
    excluded_strref_set = excluded if excluded is not None else excluded_strrefs(current_state)
    approved_ids = set(current_state["approved_ids"])
    if precomputed_selectable_ids is None:
        selectable_lines = [line for line in lines if line_is_selectable_for_package(line, current_state, excluded_strref_set)]
        selectable_ids = {line["id"] for line in selectable_lines}
    else:
        selectable_ids = precomputed_selectable_ids
        selectable_lines = [line for line in lines if line["id"] in selectable_ids]
    indexed_statuses = audio_statuses
    if indexed_statuses is None and profile_signatures is None:
        indexed_statuses = project_audio_status_index(current_state, selectable_lines)
    generated = 0
    saved_audio = 0
    current_generated = 0
    stale_audio = 0
    approved = 0
    approved_stale = 0
    stale_to_review = 0
    to_review = 0
    generation_target = 0
    for line in lines:
        if line["id"] not in selectable_ids:
            continue
        generation_target += 1
        audio_status = indexed_statuses[line["id"]] if indexed_statuses is not None else None
        saved = audio_status["saved"] if audio_status is not None else has_saved_generated_audio(line, current_state)
        current = audio_status["current"] if audio_status is not None else current_generated_audio(line, current_state, profile_signatures)
        is_approved = audio_status.get("approved", saved and line["id"] in approved_ids) if audio_status is not None else saved and line["id"] in approved_ids
        saved_audio += saved
        generated += current or is_approved
        current_generated += current
        stale_audio += saved and not current
        approved += is_approved
        approved_stale += is_approved and not current
        to_review += saved and not is_approved
        stale_to_review += saved and not current and not is_approved
    return {
        "total": len(lines),
        "generated": generated,
        "saved_audio": saved_audio,
        "current_generated": current_generated,
        "stale_audio": stale_audio,
        "generation_target": generation_target,
        "approved": approved,
        "approved_stale": approved_stale,
        "to_review": to_review,
        "stale_to_review": stale_to_review,
    }


def canonical_package_lines() -> list[dict[str, Any]]:
    by_strref: dict[int, dict[str, Any]] = {}
    for line in LINES:
        if line.get("canonical_for_package") and line.get("resref"):
            by_strref.setdefault(line["strref"], line)
    return list(by_strref.values())


def package_resref(line: dict[str, Any]) -> str:
    source_resref = str(line["resref"]).upper()
    return PACKAGE_RESREF_ALIASES.get(source_resref, source_resref[:8])


def package_release_history() -> list[dict[str, Any]]:
    history_path = PACKAGE_DIR / "releases.json"
    if not history_path.is_file():
        return []
    try:
        payload = json.loads(history_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError("Nie można odczytać historii wydań moda.") from error
    releases = payload.get("releases") if isinstance(payload, dict) else None
    if not isinstance(releases, list) or not all(isinstance(item, dict) for item in releases):
        raise RuntimeError("Nieprawidłowy format historii wydań moda.")
    return releases


@contextmanager
def package_process_file_lock(lock_path: Path) -> Iterator[None]:
    with interprocess_file_lock(lock_path):
        yield


@contextmanager
def package_release_process_lock() -> Iterator[None]:
    with package_process_file_lock(PACKAGE_DIR / ".release-history.lock"):
        yield


def package_job_publish_lock_path(job_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise ValueError("Nieprawidłowy identyfikator zadania kompilacji.")
    return package_jobs_directory() / f"{job_id}.publish.lock"


def package_build_publish_lock(job_id: str):
    return package_process_file_lock(package_job_publish_lock_path(job_id))


def save_package_release(release: dict[str, Any]) -> None:
    PACKAGE_DIR.mkdir(parents=True, exist_ok=True)
    with PACKAGE_RELEASE_LOCK, package_release_process_lock():
        releases = package_release_history()
        if any(item.get("version") == release["version"] and item.get("package_scope", "full") == release.get("package_scope", "full") for item in releases):
            raise RuntimeError("To wydanie moda o tym numerze już istnieje.")
        write_package_release_history([*releases, release])


def write_package_release_history(releases: list[dict[str, Any]]) -> None:
    PACKAGE_DIR.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"schema_version": 1, "releases": releases}, ensure_ascii=False, indent=2)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=PACKAGE_DIR, prefix=".releases-", suffix=".json.tmp", delete=False) as handle:
            temporary_path = Path(handle.name)
            handle.write(payload + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, PACKAGE_DIR / "releases.json")
    except OSError as error:
        raise RuntimeError("Nie udało się bezpiecznie zapisać historii wydań moda.") from error
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def validate_package_release(payload: dict[str, Any]) -> dict[str, Any]:
    package_audio_source(payload.get("audio_source", "active"))
    if not isinstance(payload.get("nameless_preview", True), bool):
        raise HTTPException(400, "Opcja głośniczka musi być wartością logiczną.")
    if not isinstance(payload.get("game_strref_toggle", True), bool):
        raise HTTPException(400, "Opcja przełącznika STRREF musi być wartością logiczną.")
    if not isinstance(payload.get("include_weidu_exe", True), bool):
        raise HTTPException(400, "Opcja dołączania instalatora musi być wartością logiczną.")
    version = payload.get("version", "0.1.0")
    notes = payload.get("notes", "")
    release_type = payload.get("release_type", "full")
    package_scope = payload.get("package_scope", "full")
    base_release_id = payload.get("base_release_id")
    semver_pattern = r"(?:0|[1-9]\d{0,8})\.(?:0|[1-9]\d{0,8})\.(?:0|[1-9]\d{0,8})"
    if not isinstance(version, str) or not re.fullmatch(semver_pattern, version):
        raise HTTPException(status_code=400, detail="Wersja moda musi mieć format semver, np. 1.2.3.")
    if not isinstance(notes, str) or len(notes) > 4000:
        raise HTTPException(status_code=400, detail="Opis wydania może mieć maksymalnie 4000 znaków.")
    if not isinstance(release_type, str) or release_type not in {"full", "update"}:
        raise HTTPException(status_code=400, detail="Nieobsługiwany typ wydania.")
    if not isinstance(package_scope, str) or package_scope not in {"full", "characters", "nameless", "sigil", "custom"}:
        raise HTTPException(status_code=400, detail="Nieobsługiwany zakres paczki.")
    if package_scope == "custom" and "package_sections" not in payload:
        raise HTTPException(status_code=400, detail="Dla własnego zakresu przekaż wybrane sekcje moda.")
    sections = package_sections_for_scope(package_scope) if "package_sections" not in payload else validate_package_sections(payload["package_sections"])
    if package_scope != "custom" and sections != package_sections_for_scope(package_scope):
        raise HTTPException(status_code=400, detail="Wybrane sekcje nie pasują do gotowego zakresu paczki.")
    if package_scope == "custom" and sections == package_sections_for_scope("full"):
        package_scope = "full"
    with PACKAGE_RELEASE_LOCK, package_release_process_lock():
        releases = package_release_history()
    if any(item.get("version") == version and item.get("package_scope", "full") == package_scope for item in releases):
        raise HTTPException(status_code=409, detail="To wydanie moda o tym numerze już istnieje.")
    base_release = None
    if release_type == "update":
        if not isinstance(base_release_id, str) or not base_release_id:
            raise HTTPException(status_code=400, detail="Wybierz wydanie bazowe aktualizacji.")
        base_release = next((item for item in releases if item.get("id") == base_release_id), None)
        if base_release is None:
            raise HTTPException(status_code=404, detail="Nie znaleziono wydania bazowego.")
        base_sections = base_release.get("package_sections", package_sections_for_scope(str(base_release.get("package_scope", "full"))))
        if tuple(base_sections) != sections:
            raise HTTPException(status_code=400, detail="Wydanie bazowe musi należeć do tego samego zakresu moda.")
        base_version = base_release.get("version")
        if not isinstance(base_version, str) or not re.fullmatch(semver_pattern, base_version):
            raise HTTPException(status_code=409, detail="Wydanie bazowe ma nieprawidłowy numer wersji.")
        if tuple(map(int, version.split("."))) <= tuple(map(int, base_version.split("."))):
            raise HTTPException(status_code=400, detail="Wersja aktualizacji musi być wyższa od wersji bazowej.")
    include_weidu_exe = payload.get("include_weidu_exe", True)
    if package_scope == "characters":
        include_weidu_exe = True
    if include_weidu_exe and not WEIDU_EXE.is_file():
        raise HTTPException(status_code=409, detail="Nie znaleziono lokalnego WeiDU w .tools/weidu-v250. Pobierz WeiDU albo wybierz paczkę bez instalatora.")
    if include_weidu_exe and not MOD_LAUNCHER_EXE.is_file():
        raise HTTPException(status_code=409, detail="Nie znaleziono zbudowanego launchera w .tools/mod-launcher. Uruchom scripts/build_mod_launcher.ps1 albo wybierz paczkę bez instalatora.")
    return {"version": version, "notes": notes.strip(), "release_type": release_type, "package_scope": package_scope, "package_sections": list(sections), "base_release_id": base_release_id, "base_version": base_release.get("version") if base_release else None, "audio_source": package_audio_source(payload.get("audio_source", "active")), "nameless_preview": payload.get("nameless_preview", True) if "nameless" in sections else False, "game_strref_toggle": payload.get("game_strref_toggle", True) if "nameless" in sections else False, "include_weidu_exe": include_weidu_exe, "installer_type": "launcher" if include_weidu_exe else "none"}


PACKAGE_SECTION_ORDER = ("characters", "nameless", "sigil", "en2")
PACKAGE_SCOPE_SECTIONS = {
    "full": PACKAGE_SECTION_ORDER,
    "characters": ("characters",),
    "nameless": ("nameless",),
    "sigil": ("sigil",),
}


def package_sections_for_scope(package_scope: str) -> tuple[str, ...]:
    return PACKAGE_SCOPE_SECTIONS.get(package_scope, ())


def validate_package_sections(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or any(not isinstance(item, str) for item in value):
        raise HTTPException(status_code=400, detail="Wybierz co najmniej jedną prawidłową sekcję moda.")
    if len(value) != len(set(value)) or any(item not in PACKAGE_SECTION_ORDER for item in value):
        raise HTTPException(status_code=400, detail="Wybierz prawidłowe, niepowtarzające się sekcje moda.")
    return tuple(section for section in PACKAGE_SECTION_ORDER if section in value)


def package_mod_root(package_scope: str) -> str:
    return {
        "nameless": "PST_Nameless",
        "characters": "PST_PL_Characters",
        "sigil": "PST_Sigil_V2",
    }.get(package_scope, "PST_PL_Voices")


def package_component_keys(release: dict[str, Any], nameless_refs: list[int] | None = None) -> list[str]:
    scope = release.get("package_scope")
    sections = set(release.get("package_sections", package_sections_for_scope(str(scope))))
    core = (["companions", "key_npcs", "side_npcs", "minor_npcs"] if "characters" in sections else [])
    has_nameless_component = "nameless" in sections and bool(nameless_refs)
    if has_nameless_component:
        core.append("nameless")
    components = core + (["nameless_preview"] if release.get("nameless_preview") and has_nameless_component else [])
    if "nameless" in sections and release.get("game_strref_toggle", True):
        components.append("game_strref_toggle")
    if "en2" in sections and release.get("revoiced_dialogue_count", 0):
        components.append("revoiced_dialogue")
    if "sigil" in sections and release.get("revoiced_read_aloud_count", 0):
        components.append("revoiced_read_aloud")
    return components


def selected_package_revoiced_audio(
    state: dict[str, Any], package_sections: Collection[str],
) -> list[dict[str, Any]]:
    sections = set(package_sections)
    selected: list[dict[str, Any]] = []
    all_rows = canonical_package_lines()
    if "en2" in sections:
        en2, _missing = revoiced_package_audio_selection(state, all_rows)
        selected.extend(item for item in en2 if item.get("category") in REVOICED_DIALOGUE_CATEGORIES)
    if "sigil" in sections:
        read_aloud = sigil_revoiced_read_aloud_package_selection(state, all_rows)
        catalog = sigil_catalog_package_audio_selection(state, all_rows, read_aloud)
        selected.extend(read_aloud)
        selected.extend(catalog)
    return selected


def validate_nameless_package_payload(
    work_dir: Path,
    mod_root: str,
    selected: list[tuple[int, Path]],
    *,
    include_preview: bool,
    include_strref_toggle: bool,
) -> None:
    """Fail package generation if Nameless audio, Lua map, or TP2 wiring disagree."""
    root = work_dir / mod_root
    tp2_path = work_dir / f"setup-{mod_root}.tp2"
    lua_path = root / "nameless" / "M_PNCLK.lua"
    audio_root = root / "nameless" / "audio"
    if not tp2_path.is_file() or not lua_path.is_file():
        raise RuntimeError("Paczka Bezimiennego nie zawiera pliku TP2 lub mapy odtwarzania audio.")

    refs = [ref for ref, _ in selected]
    if len(refs) != len(set(refs)):
        raise RuntimeError("Paczka Bezimiennego zawiera powtórzone STRREF-y.")
    expected = {ref: f"PN{ref:06X}" for ref in refs}
    lua = lua_path.read_text(encoding="utf-8")
    actual = {
        int(ref): resref
        for ref, resref in re.findall(r'pstNamelessSounds\[(\d+)\]\s*=\s*"([A-Z0-9_]+)"', lua)
    }
    if actual != expected:
        raise RuntimeError("Mapa audio Bezimiennego nie zgadza się z wybranymi STRREF-ami.")

    expected_files = {f"{resref}.wav" for resref in expected.values()}
    actual_files = {path.name for path in audio_root.glob("*.wav")} if audio_root.is_dir() else set()
    if actual_files != expected_files:
        missing = len(expected_files - actual_files)
        extra = len(actual_files - expected_files)
        raise RuntimeError(f"Pliki audio Bezimiennego nie zgadzają się z mapą (brak: {missing}, nadmiar: {extra}).")

    tp2 = tp2_path.read_text(encoding="utf-8")
    response_component = re.search(r"(?ms)^BEGIN ~Odpowiedzi Bezimiennego~(.*?)(?=^BEGIN |\Z)", tp2)
    if response_component is None:
        raise RuntimeError("W TP2 brakuje komponentu odpowiedzi Bezimiennego.")
    response_tp2 = response_component.group(1)
    required = (f"COPY ~{mod_root}/nameless/audio~ ~override~", f"COPY ~{mod_root}/nameless/M_PNCLK.lua~ ~override/M_PNCLK.lua~", "pstNamelessReplyClick(")
    if any(fragment not in response_tp2 for fragment in required):
        raise RuntimeError("TP2 nie instaluje wszystkich elementów odtwarzania odpowiedzi Bezimiennego.")
    tp2_refs = {
        int(ref)
        for ref in re.findall(r"^STRING_SET\s+(\d+)\s+@\d+\s*$", response_tp2, flags=re.MULTILINE)
    }
    if tp2_refs != set(expected):
        raise RuntimeError("TP2 i mapa audio Bezimiennego nie zawierają tych samych STRREF-ów.")
    if include_preview and "Głośniczki odpowiedzi Bezimiennego" not in tp2:
        raise RuntimeError("Manifest włącza głośniczki Bezimiennego, ale komponentu brakuje w TP2.")
    if include_strref_toggle and "Przełącznik STRREF w dialogach" not in tp2:
        raise RuntimeError("Manifest włącza przełącznik STRREF, ale komponentu brakuje w TP2.")


def stage_pst_forever_runtime(work_dir: Path) -> None:
    if not PST_FOREVER_RUNTIME_DIR.is_dir():
        raise HTTPException(status_code=409, detail="Brak zbudowanego runtime'u PST:EE Forever. Uruchom scripts/build_pst_forever_runtime.ps1.")
    required = ("version.dll", "pst_forever.dll", "pst_forever/pst_forever.ini", "override/PFVOICE.BAM")
    missing = [name for name in required if not (PST_FOREVER_RUNTIME_DIR / name).is_file()]
    if missing:
        raise HTTPException(status_code=409, detail="Niekompletne pliki runtime'u PST:EE Forever: " + ", ".join(missing))
    if not pst_forever_runtime_voice_only():
        raise HTTPException(status_code=409, detail="Runtime nie jest ograniczony do funkcji głosowych Sigil.")
    destination = work_dir / "PST_Voice_Runtime"
    shutil.copytree(PST_FOREVER_RUNTIME_DIR, destination, dirs_exist_ok=True)
    for notice in ("PST-EE-Forever-GPL-2.0-or-later.txt", "PST-EE-Forever-SOURCE.txt", "PST-EE-Forever-source.tar.gz", "NOTICE.txt"):
        if not (destination / "THIRD_PARTY_LICENSES" / notice).is_file():
            raise HTTPException(status_code=409, detail=f"W paczce runtime'u brakuje informacji licencyjnej {notice}.")


def pst_forever_runtime_ready() -> bool:
    return PST_FOREVER_RUNTIME_DIR.is_dir() and pst_forever_runtime_voice_only() and all(
        (PST_FOREVER_RUNTIME_DIR / name).is_file()
        for name in (
            "version.dll", "pst_forever.dll", "pst_forever/pst_forever.ini", "override/PFVOICE.BAM",
            "THIRD_PARTY_LICENSES/PST-EE-Forever-GPL-2.0-or-later.txt",
            "THIRD_PARTY_LICENSES/PST-EE-Forever-SOURCE.txt",
            "THIRD_PARTY_LICENSES/PST-EE-Forever-source.tar.gz",
            "THIRD_PARTY_LICENSES/NOTICE.txt",
        )
    )


def pst_forever_runtime_voice_only() -> bool:
    config_path = PST_FOREVER_RUNTIME_DIR / "pst_forever" / "pst_forever.ini"
    parser = configparser.ConfigParser()
    try:
        parser.read_string(config_path.read_text(encoding="utf-8-sig"))
        return parser.getboolean("runtime", "voice_only", fallback=False)
    except (OSError, configparser.Error):
        return False


def package_installer_blockers(include_weidu_exe: bool) -> list[dict[str, Any]]:
    blockers = []
    if include_weidu_exe and not WEIDU_EXE.is_file():
        blockers.append({"code": "missing_weidu", "count": 1, "message": "Nie znaleziono lokalnego WeiDU w .tools/weidu-v250."})
    if include_weidu_exe and not MOD_LAUNCHER_EXE.is_file():
        blockers.append({"code": "missing_mod_launcher", "count": 1, "message": "Nie znaleziono zbudowanego launchera w .tools/mod-launcher. Uruchom scripts/build_mod_launcher.ps1."})
    return blockers


def launcher_manifest_payload(
    release: dict[str, Any],
    components: list[str],
    line_count: int,
    component_audio_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    scope = release.get("package_scope", "full")
    mod_root = package_mod_root(scope)
    return {
        "schema_version": 1,
        "mod_id": mod_root,
        "mod_root": mod_root,
        "tp2_file": f"setup-{mod_root}.tp2",
        "mod_folder": mod_root,
        "version": release["version"],
        "release_type": release.get("release_type", "full"),
        "package_scope": scope,
        "package_sections": list(release.get("package_sections", package_sections_for_scope(scope))),
        "line_count": line_count,
        "nameless_audio_count": int(release.get("nameless_audio_count", 0)),
        "nameless_component_included": "nameless" in components,
        "component_audio_counts": component_audio_counts or {},
        "components": components,
        "payload": [f"setup-{mod_root}.tp2", mod_root],
        "source_notice": PST_FOREVER_RUNTIME_SOURCE if release.get("revoiced_read_aloud_count", 0) else None,
        "native_runtime": {
            "component": "revoiced_read_aloud",
            "source_dir": "PST_Voice_Runtime",
            "target_root": ".",
            "source": "PST:EE Forever · GPL-2.0-or-later",
        } if release.get("revoiced_read_aloud_count", 0) else None,
        "site_url": "https://blodytrav3l3r.github.io/planescape-torment-polish-voices/",
        "issues_url": "https://github.com/blodytrav3l3r/planescape-torment-polish-voices/issues/new?template=audio-bug.yml",
        "github_url": "https://github.com/blodytrav3l3r/planescape-torment-polish-voices",
        "installer_type": "launcher",
    }


def package_release_manifest(work_dir: Path, release: dict[str, Any], rows: list[dict[str, Any]], state: dict[str, Any], job_id: str | None = None, nameless_refs: list[int] | None = None, revoiced_selected: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    files = []
    for path in sorted(work_dir.rglob("*")):
        if job_id is not None:
            check_package_build_cancelled(job_id)
        if not path.is_file() or path.name == "release-manifest.json":
            continue
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        files.append({"path": path.relative_to(work_dir).as_posix(), "bytes": path.stat().st_size, "sha256": digest.hexdigest()})
    sections = set(release.get("package_sections", package_sections_for_scope(str(release.get("package_scope", "full")))))
    lines = [] if "characters" not in sections else [{
        "strref": line["strref"],
        "resref": package_resref(line),
        "group_id": line["group_id"],
        "text_sha256": hashlib.sha256(package_polish_text(line, state).encode("utf-8")).hexdigest(),
    } for line in rows if package_line_can_export(line, state)]
    if "nameless" in sections and nameless_refs:
        nameless = nameless_rows()
        lines.extend([{
            "strref": ref,
            "resref": f"PN{ref:06X}",
            "group_id": "nameless",
            "text_sha256": hashlib.sha256(str(nameless[ref]["polish"]).encode("utf-8")).hexdigest(),
        } for ref in sorted(nameless_refs or [])])
    lines.extend({
        "strref": int(item["strref"]),
        "resref": f"VT{int(item['strref'])}" if item.get("category") in REVOICED_READ_ALOUD_CATEGORIES else str(item["resref"]),
        "group_id": "revoiced_read_aloud" if item.get("category") in REVOICED_READ_ALOUD_CATEGORIES else "revoiced_dialogue",
        "category": item.get("category", "dialogue"),
        "text_sha256": hashlib.sha256(str(item["text"]).encode("utf-8")).hexdigest(),
    } for item in revoiced_selected or [])
    return {
        "schema_version": 1,
        "mod_id": package_mod_root(str(release.get("package_scope", "full"))),
        **release,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "components": package_component_keys(release, nameless_refs),
        "nameless_audio_count": len(nameless_refs or []),
        "nameless_component_included": bool(nameless_refs),
        "audio_output": {"format": "OGG Vorbis", "sample_rate": 22050, "channels": 1, "extension": ".WAV"},
        "line_count": len(lines),
        "lines": lines,
        "files": files,
    }


def record_package_job_event(
    job_id: str,
    message: str | None,
    *,
    level: str = "info",
    stage: str | None = None,
    current: dict[str, Any] | None = None,
    completed: int | None = None,
    nameless_completed: int | None = None,
    nameless_total: int | None = None,
) -> None:
    with JOB_LOCK:
        job = PACKAGE_JOBS[job_id]
        event_count = int(job.get("event_count", 0))
        events = list(job.get("events", []))
        if message is not None:
            event_count += 1
            events.append({"id": event_count, "time": datetime.now().astimezone().strftime("%H:%M:%S"), "level": level, "message": message})
        update = {**job, "event_count": event_count, "events": events[-PACKAGE_JOB_LOG_LIMIT:]}
        if stage is not None:
            update["stage"] = stage
        if current is not None:
            update["current"] = current
        if completed is not None:
            update["completed"] = completed
        if nameless_completed is not None:
            update["nameless_completed"] = nameless_completed
        if nameless_total is not None:
            update["nameless_total"] = nameless_total
        PACKAGE_JOBS[job_id] = update
        persist_package_job(update)


def package_jobs_directory() -> Path:
    return PACKAGE_DIR / ".jobs"


class PackageBuildCancelled(Exception):
    """Raised when a build worker observes a cancellation request."""


def package_job_file_path(job_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise ValueError("Nieprawidłowy identyfikator zadania kompilacji.")
    return package_jobs_directory() / f"{job_id}.json"


def package_job_cancel_path(job_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise ValueError("Nieprawidłowy identyfikator zadania kompilacji.")
    return package_jobs_directory() / f"{job_id}.cancel"


def check_package_build_cancelled(job_id: str) -> None:
    if package_job_cancel_path(job_id).is_file():
        raise PackageBuildCancelled("Kompilacja została anulowana przez użytkownika.")


def persist_package_job(job: dict[str, Any]) -> None:
    job_id = str(job["id"])
    path = package_job_file_path(job_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    with package_process_file_lock(path.with_suffix(".lock")):
        job_to_persist = job
        if package_job_cancel_path(job_id).is_file() and job.get("state") in {"queued", "running"}:
            job_to_persist = {**job, "state": "cancelling"}
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=path.parent, prefix=f".{job_id}.", suffix=".tmp", delete=False) as handle:
                temporary_path = Path(handle.name)
                json.dump(job_to_persist, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            replace_file_with_retry(temporary_path, path)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()


def read_package_job(job_id: str) -> dict[str, Any] | None:
    path = package_job_file_path(job_id)
    retry_delays = (0.05, 0.1, 0.2, 0.4)
    for delay in (*retry_delays, None):
        try:
            with package_process_file_lock(path.with_suffix(".lock")):
                return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except PermissionError:
            if delay is None:
                raise
            sleep(delay)
    return None


def package_process_is_running(process_id: Any) -> bool:
    if not isinstance(process_id, int) or process_id <= 0:
        return False
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        kernel.WaitForSingleObject.restype = ctypes.c_ulong
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.CloseHandle.restype = ctypes.c_int
        handle = kernel.OpenProcess(0x00100000, False, process_id)
        if not handle:
            return False
        try:
            return kernel.WaitForSingleObject(handle, 0) == 0x00000102
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(process_id, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def recover_interrupted_package_job(job: dict[str, Any]) -> dict[str, Any]:
    if job.get("state") not in {"queued", "running", "cancelling"}:
        return job
    process_id = job.get("worker_pid")
    cancellation_requested = package_job_cancel_path(str(job["id"])).is_file()
    if process_id is None and time() - float(job.get("queued_at", time())) < 30:
        return {**job, "state": "cancelling"} if cancellation_requested else job
    if package_process_is_running(process_id):
        return {**job, "state": "cancelling"} if cancellation_requested else job
    if cancellation_requested or job.get("state") == "cancelling":
        cancelled = {**job, "state": "cancelled", "stage": "cancelled", "finished_at": time()}
        PACKAGE_JOBS[str(job["id"])] = cancelled
        persist_package_job(cancelled)
        return cancelled
    error = "Proces kompilacji zakończył się przed zapisaniem wyniku. Uruchom budowanie ponownie."
    failed = {**job, "state": "failed", "error": error}
    PACKAGE_JOBS[str(job["id"])] = failed
    persist_package_job(failed)
    return failed


def refresh_package_jobs() -> None:
    directory = package_jobs_directory()
    if not directory.is_dir():
        return
    for path in directory.glob("*.json"):
        job_id = path.stem
        if not re.fullmatch(r"[0-9a-f]{32}", job_id):
            continue
        job = read_package_job(job_id)
        if job:
            PACKAGE_JOBS[job_id] = recover_interrupted_package_job(job)


def monitor_package_worker(job_id: str, process: subprocess.Popen[Any]) -> None:
    return_code = process.wait()
    with JOB_LOCK:
        job = read_package_job(job_id) or PACKAGE_JOBS.get(job_id)
        if not job or job["state"] not in {"queued", "running"}:
            return
        PACKAGE_JOBS[job_id] = job
    message = f"Proces kompilacji zakończył się przed zapisaniem wyniku (kod {return_code})."
    LOGGER.error("%s Id zadania: %s", message, job_id)
    record_package_job_event(job_id, message, level="error", current={})
    with JOB_LOCK:
        failed = {**PACKAGE_JOBS[job_id], "state": "failed", "error": message}
        PACKAGE_JOBS[job_id] = failed
        persist_package_job(failed)


def start_package_worker(job_id: str) -> None:
    log_path = package_jobs_directory() / f"{job_id}.log"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with log_path.open("ab") as log_file:
        process = subprocess.Popen(
            [sys.executable, "-m", "app.package_worker", job_id],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
    try:
        monitor = threading.Thread(target=monitor_package_worker, args=(job_id, process), name=f"package-monitor-{job_id[:8]}", daemon=True)
        monitor.start()
    except Exception as error:
        LOGGER.warning("Nie udało się uruchomić monitora zadania %s; status będzie odczytywany z pliku zadania: %s", job_id, error)


def package_read_aloud_category_summary(
    candidate_categories: dict[int, str], selected: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    category_order = ("journal", "quest", "examine", "biography", "bestiary", "character_help", "item", "spell", "other")
    ready_by_ref = {
        int(item["strref"]): str(item.get("category", ""))
        for item in selected
        if isinstance(item.get("strref"), int) and item.get("category") in REVOICED_READ_ALOUD_CATEGORIES
    }
    all_categories = {**candidate_categories, **ready_by_ref}
    return [
        {
            "category": category,
            "candidates": sum(value == category for value in all_categories.values()),
            "ready": sum(value == category for value in ready_by_ref.values()),
        }
        for category in category_order
    ]


def package_readiness(
    state: dict[str, Any] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    include_weidu_exe: bool = True,
    include_revoiced: bool = False,
    group_ids: Collection[str] | None = None,
) -> dict[str, Any]:
    state = state if state is not None else state_snapshot()
    rows = [line for line in canonical_package_lines() if group_ids is None or line["group_id"] in group_ids]
    total = len(rows)
    progress_total = total * 2
    progress_batch = max(1, progress_total // 100)
    if progress_callback:
        progress_callback(0, progress_total)
    source = state.get("package_audio_source", "active")
    audio_statuses = project_audio_status_index(
        state,
        rows,
        progress_callback=lambda completed, _index_total: progress_callback(completed, progress_total) if progress_callback else None,
    ) if source == "active" else {}
    excluded = excluded_strrefs(state)
    included = []
    missing_text = []
    missing_audio = []
    resref_texts: dict[str, set[tuple[str, bool]]] = {}
    resref_sources: dict[str, set[str]] = {}
    unsupported_resrefs: set[str] = set()
    silent_count = 0
    for index, line in enumerate(rows, start=1):
        if line["strref"] in excluded:
            if progress_callback and (index % progress_batch == 0 or index == total):
                progress_callback(total + index, progress_total)
            continue
        included.append(line)
        silent_audio = is_silent_strref(line, state)
        silent_count += silent_audio
        effective_text = package_polish_text(line, state)
        if not has_polish_text(effective_text) and not silent_audio:
            missing_text.append(line)
        if source == "active":
            audio_status = audio_statuses[line["id"]]
            ready_audio = audio_status["current"] or audio_status.get("approved", False)
        else:
            ready_audio = model_audio_ready(line, state)
        if not silent_audio and not ready_audio:
            missing_audio.append(line)
        key = package_resref(line)
        resref_texts.setdefault(key, set()).add((effective_text, silent_audio))
        resref_sources.setdefault(key, set()).add(str(line["resref"]).upper())
        source_resref = str(line["resref"]).upper()
        if len(source_resref) > 8 and source_resref not in PACKAGE_RESREF_ALIASES:
            unsupported_resrefs.add(source_resref)
        if progress_callback and (index % progress_batch == 0 or index == total):
            progress_callback(total + index, progress_total)
    conflicting_resrefs = sum(len(texts) > 1 for texts in resref_texts.values())
    colliding_resrefs = sum(len(names) > 1 for names in resref_sources.values())
    blockers = []
    warnings = []
    if missing_text:
        warnings.append({"code": "missing_text", "count": len(missing_text),
                         "message": "Wpisy bez polskiego tekstu zostaną pominięte w paczce.",
                         "strrefs": [int(line["strref"]) for line in missing_text]})
    if missing_audio:
        warnings.append({"code": "missing_audio", "count": len(missing_audio),
                         "message": "Wpisy bez aktualnego audio zostaną pominięte w paczce.",
                         "strrefs": [int(line["strref"]) for line in missing_audio[:50]]})
    if conflicting_resrefs:
        blockers.append({"code": "conflicting_resref", "count": conflicting_resrefs, "message": "Ten sam ResRef ma różne polskie teksty; gra nie może odtworzyć dwóch plików pod tą samą nazwą."})
    if colliding_resrefs:
        blockers.append({"code": "resref_collision", "count": colliding_resrefs, "message": "Skrócenie długich nazw ResRef powoduje kolizję nazw zasobów."})
    if unsupported_resrefs:
        blockers.append({"code": "unsupported_resref", "count": len(unsupported_resrefs), "message": "Długie źródłowe ResRefy nie mają zatwierdzonego mapowania do ośmiu znaków."})
    blockers.extend(package_installer_blockers(include_weidu_exe))
    protected_originals = sum(line["strref"] in ORIGINAL_SOUNDS and line["strref"] not in {int(value) for value in state.get("replace_original_strrefs", [])} for line in rows)
    revoiced_selected, revoiced_missing_audio = revoiced_package_audio_selection(state, included) if include_revoiced else ([], 0)
    sigilCatalogSelected = sigil_catalog_package_audio_selection(state, included, revoiced_selected) if include_revoiced else []
    sigilCatalogReadAloudCandidates = sigil_catalog_read_aloud_candidate_refs(state, included, revoiced_selected) if include_revoiced else set()
    if revoiced_missing_audio:
        warnings.append({"code": "revoiced_missing_audio", "count": revoiced_missing_audio,
                         "message": "Brakujące próbki EN2 zostaną pominięte w paczce."})
    read_aloud_count = sum(item.get("category") in REVOICED_READ_ALOUD_CATEGORIES for item in revoiced_selected + sigilCatalogSelected)
    if read_aloud_count and not pst_forever_runtime_ready():
        blockers.append({"code": "missing_pst_forever_runtime", "count": 1, "message": "Zbuduj i przygotuj wbudowany runtime odczytu PST:EE. Uruchom scripts/build_pst_forever_runtime.ps1."})
    sigilCatalogReadAloudSelected = sum(item.get("category") in REVOICED_READ_ALOUD_CATEGORIES for item in sigilCatalogSelected)
    sigilCatalogReadAloudMissing = max(0, len(sigilCatalogReadAloudCandidates) - sigilCatalogReadAloudSelected)
    sigilCatalogReadyRefs = {
        int(item["strref"]) for item in sigilCatalogSelected
        if isinstance(item.get("strref"), int) and item.get("category") in REVOICED_READ_ALOUD_CATEGORIES
    }
    revoicedCandidateCategories = {
        int(item["strref"]): str(item["category"])
        for item in revoiced_selected
        if isinstance(item.get("strref"), int) and item.get("category") in REVOICED_READ_ALOUD_CATEGORIES
    }
    catalogItemsByRef = {
        int(item["strref"]): item
        for item in _readSigilCatalog().get("items", [])
        if isinstance(item.get("strref"), int)
    }
    sigilCandidateCategories = {
        strref: _sigilCatalogReadAloudCategory(catalogItemsByRef[strref], state)
        for strref in sigilCatalogReadAloudCandidates
        if strref in catalogItemsByRef
    }
    readAloudCategorySummary = package_read_aloud_category_summary(
        {**revoicedCandidateCategories, **sigilCandidateCategories}, revoiced_selected + sigilCatalogSelected,
    )
    genericReadAloudRefs = sorted(
        strref for strref, category in sigilCandidateCategories.items() if category == "other"
    )
    if genericReadAloudRefs:
        warnings.append({
            "code": "sigil_catalog_generic_read_aloud_runtime",
            "count": len(genericReadAloudRefs),
            "message": "Audio dla pozostałych tekstów zostanie dołączone do paczki jako VT<STRREF>. PST Forever nie ma dla tej grupy osobnego hooka automatycznego odczytu.",
            "strrefs": genericReadAloudRefs[:100],
            "strref_total": len(genericReadAloudRefs),
            "automatic_playback": False,
        })
    if sigilCatalogReadAloudMissing:
        warnings.append({
            "code": "sigil_catalog_read_aloud_missing",
            "count": sigilCatalogReadAloudMissing,
            "message": "Wpisy Sigil bez zaakceptowanego odczytu zostaną pominięte w paczce.",
            "strrefs": sorted(sigilCatalogReadAloudCandidates - sigilCatalogReadyRefs),
        })
    return {"total": total, "included": len(included), "excluded": total - len(included), "silent": silent_count, "protected_originals": protected_originals, "missing_text": len(missing_text), "missing_text_strrefs": [int(line["strref"]) for line in missing_text], "missing_audio": len(missing_audio), "missing_audio_strrefs": [line["strref"] for line in missing_audio[:50]], "revoiced_included": len(revoiced_selected), "revoiced_read_aloud": sum(item.get("category") in REVOICED_READ_ALOUD_CATEGORIES for item in revoiced_selected), "sigil_catalog_included": len(sigilCatalogSelected), "sigil_catalog_read_aloud": sigilCatalogReadAloudSelected, "sigil_catalog_read_aloud_candidates": len(sigilCatalogReadAloudCandidates), "sigil_catalog_read_aloud_missing": sigilCatalogReadAloudMissing, "sigil_catalog_read_aloud_missing_strrefs": sorted(sigilCatalogReadAloudCandidates - sigilCatalogReadyRefs), "read_aloud_categories": readAloudCategorySummary, "native_runtime_included": bool(read_aloud_count), "native_runtime_ready": pst_forever_runtime_ready(), "ready": not blockers, "blockers": blockers, "warnings": warnings}


def write_package_scaffold(work_dir: Path, version: str = "0.1", include_weidu_exe: bool = True, mod_root: str = "PST_PL_Voices") -> tuple[Path, Path, Path, list[str]]:
    root = work_dir / mod_root
    audio_root = root / "audio"
    tra_root = root / "tra" / "pl_PL"
    tra_root.mkdir(parents=True)
    readme = ["Polski dubbing do Planescape: Torment: Enhanced Edition", ""]
    if include_weidu_exe:
        readme.extend([
            "INSTALACJA MODA",
            "1. Rozpakuj całą zawartość ZIP do głównego katalogu Planescape: Torment: Enhanced Edition.",
            f"2. Uruchom {MOD_LAUNCHER_NAME}.",
            "3. Wskaż folder gry, jeśli launcher nie wykryje go automatycznie, wybierz komponenty i kliknij Zainstaluj mod.",
            f"4. Launcher wymaga Microsoft Edge WebView2 Runtime, zawiera silnik WeiDU i zapisuje log instalacji. Nie uruchamiaj ręcznie pliku setup-{mod_root}.exe.",
            "",
            "MOD INSTALLATION",
            "1. Extract the entire ZIP into the main Planescape: Torment: Enhanced Edition folder.",
            f"2. Run {MOD_LAUNCHER_NAME}.",
            "3. Select the game folder if it is not detected automatically, choose components and click Install mod.",
            f"4. The launcher requires Microsoft Edge WebView2 Runtime, bundles the WeiDU engine and shows the installation log. Do not run setup-{mod_root}.exe manually.",
            "",
        ])
    else:
        readme.extend([
            "INSTALACJA BEZ DOŁĄCZONEGO INSTALATORA",
            "1. Rozpakuj zawartość ZIP do głównego katalogu Planescape: Torment: Enhanced Edition.",
            "2. Pobierz oficjalne WeiDU dla Windows ze strony https://weidu.org/ (sekcja latest WeiDU); kod źródłowy: https://github.com/WeiDUorg/weidu.",
            f"3. Skopiuj weidu.exe obok setup-{mod_root}.tp2 i zmień nazwę na setup-{mod_root}.exe.",
            f"4. Uruchom setup-{mod_root}.exe i wybierz język oraz komponenty. Uruchom go ponownie, aby zmienić lub odinstalować komponenty.",
            "",
            "INSTALLATION WITHOUT THE BUNDLED INSTALLER",
            "1. Extract the ZIP contents into the main Planescape: Torment: Enhanced Edition folder.",
            "2. Download the official Windows WeiDU from https://weidu.org/ (latest WeiDU section); source code: https://github.com/WeiDUorg/weidu.",
            f"3. Copy weidu.exe beside setup-{mod_root}.tp2 and rename it to setup-{mod_root}.exe.",
            f"4. Run setup-{mod_root}.exe and choose the language and components. Run it again to change or uninstall components.",
            "",
        ])
    readme.extend([
        "Zgłoś błąd audio: https://github.com/blodytrav3l3r/planescape-torment-polish-voices/issues/new?template=audio-bug.yml",
        "STRREF i wersje gry/moda są opcjonalne; zrzut nie jest potrzebny. Do zgłoszenia potrzebne jest konto GitHub.",
        "Nie dołączaj plików gry ani oryginalnych nagrań.",
        "",
        "Report an audio issue: https://github.com/blodytrav3l3r/planescape-torment-polish-voices/issues/new?template=audio-bug.yml",
        "STRREF and game/mod versions are optional; no screenshot is needed. A GitHub account is required.",
        "Do not attach game files or original recordings.",
    ])
    (work_dir / "README.txt").write_text("\n".join(readme) + "\n", encoding="utf-8-sig")
    if include_weidu_exe:
        (work_dir / MOD_LAUNCHER_NAME).write_bytes(MOD_LAUNCHER_EXE.read_bytes())
    (tra_root / "setup.tra").write_text("@1 = ~Towarzysze~\n@2 = ~Ważni NPC~\n@3 = ~NPC poboczni~\n@4 = ~NPC pomniejsi~\n", encoding="utf-8")
    tp2 = [f"BACKUP ~{mod_root}/backup~", "AUTHOR ~Polski dubbing fanowski~", f"VERSION ~v{version}~", f"LANGUAGE ~Polski~ ~pl_PL~ ~{mod_root}/tra/pl_PL/setup.tra~", ""]
    return audio_root, tra_root, work_dir, tp2


def write_package_component(group_id: str, component: int, rows: list[dict[str, Any]], state: dict[str, Any], roots: tuple[Path, Path, Path, list[str]], job_id: str, mod_root: str = "PST_PL_Voices") -> None:
    audio_root, tra_root, work_dir, tp2 = roots
    group_rows = sorted((line for line in rows if line["group_id"] == group_id), key=lambda item: item["strref"])
    group_names = {"companions": "Towarzysze", "key_npcs": "Ważni NPC", "side_npcs": "NPC poboczni", "minor_npcs": "NPC pomniejsi"}
    group_name = group_names[group_id]
    record_package_job_event(job_id, f"Rozpoczynam komponent: {group_name} ({len(group_rows)} kwestii).", stage="building", current={})
    tp2.extend([f"BEGIN @{component}", f"COPY ~{mod_root}/audio/{group_id}~ ~override~", f"LOAD_TRA ~{mod_root}/tra/pl_PL/{group_id}.tra~"])
    tra_lines = []
    copied_resrefs: set[str] = set()
    group_audio = audio_root / group_id
    group_audio.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=PACKAGE_AUDIO_COPY_WORKERS, thread_name_prefix="package-audio") as executor:
        for offset in range(0, len(group_rows), PACKAGE_BUILD_PROGRESS_INTERVAL):
            check_package_build_cancelled(job_id)
            batch_rows = group_rows[offset:offset + PACKAGE_BUILD_PROGRESS_INTERVAL]
            audio_tasks = []
            for line in batch_rows:
                strref = line["strref"]
                resref = package_resref(line)
                text = package_polish_text(line, state).replace("~", "~~")
                silent_audio = is_silent_strref(line, state)
                if not package_line_can_export(line, state):
                    continue
                tra_lines.append(f"@{strref} = ~{text}~ [{resref}]")
                tp2.append(f"STRING_SET {strref} @{strref}")
                if resref in copied_resrefs:
                    continue
                destination = group_audio / f"{resref}.WAV"
                if silent_audio:
                    write_silent_game_audio(destination)
                else:
                    audio_tasks.append((strref, package_source_audio_path(line, state), destination))
                copied_resrefs.add(resref)
            tuple(_convert_package_audio_tasks(audio_tasks, executor, job_id))
            with JOB_LOCK:
                job = PACKAGE_JOBS[job_id]
                completed = job["completed"] + len(batch_rows)
                total = job["total"]
                PACKAGE_JOBS[job_id] = {**job, "completed": completed}
            last_line = batch_rows[-1]
            current = {
                "group": group_name, "speaker": last_line["speaker_name"],
                "strref": last_line["strref"], "resref": package_resref(last_line),
            }
            record_package_job_event(
                job_id, f"Przetworzono {completed} / {total} kwestii; ostatnia: {last_line['speaker_name']}, STRREF {last_line['strref']}.",
                stage="building", current=current, completed=completed,
            )
    (tra_root / f"{group_id}.tra").write_text("\n".join(tra_lines) + "\n", encoding="utf-8")
    tp2.append("")
    record_package_job_event(job_id, f"Komponent gotowy: {group_name}.", current={})


def convert_game_audio(source: Path, destination: Path) -> None:
    import soundfile

    source_info = soundfile.info(source)
    if source_info.format == "OGG" and source_info.samplerate == 22050 and source_info.channels == 1:
        shutil.copyfile(source, destination)
        return

    from scipy.signal import resample_poly

    divisor = math.gcd(source_info.samplerate, 22050)
    up = 22050 // divisor
    down = source_info.samplerate // divisor
    chunk_frames = max(down, (8192 // down) * down)
    overlap_frames = 12 * down if up != down else 0
    with soundfile.SoundFile(source) as input_audio, soundfile.SoundFile(
        destination, mode="w", samplerate=22050, channels=1, format="OGG", subtype="VORBIS",
    ) as output_audio:
        core_start = 0
        while core_start < source_info.frames:
            core_end = min(source_info.frames, core_start + chunk_frames)
            extended_start = max(0, core_start - overlap_frames)
            extended_end = min(source_info.frames, core_end + overlap_frames)
            if extended_end < source_info.frames:
                extended_end += (down - extended_end % down) % down
            input_audio.seek(extended_start)
            audio = input_audio.read(extended_end - extended_start, dtype="float32", always_2d=True)
            mono = audio.mean(axis=1) if audio.shape[1] > 1 else audio[:, 0]
            converted = resample_poly(mono, up, down) if up != down else mono
            output_start = (core_start * up + down - 1) // down - (extended_start * up // down)
            output_end = (core_end * up + down - 1) // down - (extended_start * up // down)
            output_audio.write(converted[output_start:output_end])
            core_start = core_end


def _convert_package_audio_tasks(
    tasks: list[tuple[int, Path, Path]],
    executor: ThreadPoolExecutor,
    job_id: str | None = None,
) -> Iterator[tuple[int, Path, Path]]:
    if job_id is not None:
        check_package_build_cancelled(job_id)
    futures = {
        executor.submit(convert_game_audio, task[1], task[2]): task
        for task in tasks
    }
    try:
        for future in as_completed(futures):
            if job_id is not None:
                check_package_build_cancelled(job_id)
            future.result()
            yield futures[future]
    except Exception:
        for future in futures:
            future.cancel()
        raise


def convert_package_audio_batch(
    tasks: list[tuple[int, Path, Path]],
    job_id: str | None = None,
) -> Iterator[tuple[int, Path, Path]]:
    with ThreadPoolExecutor(max_workers=PACKAGE_AUDIO_COPY_WORKERS, thread_name_prefix="package-audio") as executor:
        for offset in range(0, len(tasks), PACKAGE_BUILD_PROGRESS_INTERVAL):
            batch = tasks[offset:offset + PACKAGE_BUILD_PROGRESS_INTERVAL]
            yield from _convert_package_audio_tasks(batch, executor, job_id)


def write_silent_game_audio(destination: Path) -> None:
    import numpy

    sf.write(destination, numpy.zeros(2205, dtype=numpy.float32), 22050, format="OGG", subtype="VORBIS")


def write_package_sources(work_dir: Path, rows: list[dict[str, Any]], state: dict[str, Any], job_id: str, version: str = "0.1", include_weidu_exe: bool = True, package_scope: str = "full", revoiced_selected: list[dict[str, Any]] | None = None, package_sections: Collection[str] | None = None) -> None:
    mod_root = package_mod_root(package_scope)
    sections = set(package_sections or package_sections_for_scope(package_scope))
    roots = write_package_scaffold(work_dir, version, include_weidu_exe, mod_root)
    if "characters" in sections:
        for group_id, component in (("companions", 1), ("key_npcs", 2), ("side_npcs", 3), ("minor_npcs", 4)):
            write_package_component(group_id, component, rows, state, roots, job_id, mod_root)
    _, _, _, tp2 = roots
    if "nameless" in sections:
        write_nameless_component(roots, state, response_component_index=4 if "characters" in sections else 0)
    if "nameless" in sections and state.get("package_game_strref_toggle", True):
        tp2.extend(nameless_preview.strref_toggle_component_lines())
    if revoiced_selected:
        if any(item.get("category") in REVOICED_READ_ALOUD_CATEGORIES for item in revoiced_selected):
            stage_pst_forever_runtime(work_dir)
        write_revoiced_package_component(roots, revoiced_selected, job_id, mod_root)
    (work_dir / f"setup-{mod_root}.tp2").write_text("\n".join(tp2), encoding="utf-8")


def write_revoiced_package_component(roots: tuple, selected: list[dict[str, Any]], job_id: str, mod_root: str) -> None:
    audio_root, tra_root, work_dir, tp2 = roots
    dialogue = [item for item in selected if item.get("category") in REVOICED_DIALOGUE_CATEGORIES]
    read_aloud = [item for item in selected if item.get("category") in REVOICED_READ_ALOUD_CATEGORIES]
    if dialogue:
        write_revoiced_component_group(audio_root, tra_root, tp2, dialogue, job_id, mod_root, "Dialogi NPC · EN2", "revoiced-dialogue")
    if read_aloud:
        write_revoiced_component_group(audio_root, tra_root, tp2, read_aloud, job_id, mod_root, "Odczyt tekstów w grze · Katalog Sigil V2", "read-aloud")
        append_read_aloud_readme(work_dir)


def write_revoiced_component_group(
    audio_root: Path, tra_root: Path, tp2: list[str], selected: list[dict[str, Any]],
    job_id: str, mod_root: str, group_name: str, folder: str,
) -> None:
    component_audio = audio_root / folder
    component_audio.mkdir(parents=True, exist_ok=True)
    tra_name = "read-aloud" if folder == "read-aloud" else "revoiced-dialogue"
    stage = "revoiced_read_aloud" if folder == "read-aloud" else "revoiced_dialogue"
    tra_lines = []
    record_package_job_event(job_id, f"{group_name}: dodaję {len(selected)} zatwierdzonych nagrań.", stage=stage, current={"group": group_name})
    tp2.extend([f"BEGIN ~{group_name}~", f"COPY ~{mod_root}/audio/{folder}~ ~override~", f"LOAD_TRA ~{mod_root}/tra/pl_PL/{tra_name}.tra~"])
    with ThreadPoolExecutor(max_workers=PACKAGE_AUDIO_COPY_WORKERS, thread_name_prefix="package-audio") as executor:
        for offset in range(0, len(selected), PACKAGE_BUILD_PROGRESS_INTERVAL):
            check_package_build_cancelled(job_id)
            batch = selected[offset:offset + PACKAGE_BUILD_PROGRESS_INTERVAL]
            audio_tasks = []
            for item in batch:
                strref = int(item["strref"])
                read_aloud_item = folder == "read-aloud"
                resref = f"VT{strref}" if read_aloud_item else str(item["resref"])
                text = str(item["text"]).replace("~", "~~")
                tra_lines.append(f"@{strref} = ~{text}~ [{resref}]")
                if not read_aloud_item or item.get("category") == "examine":
                    tp2.append(f"STRING_SET {strref} @{strref}")
                source = prefer_current_ogg(Path(item["source"]))
                audio_tasks.append((strref, source, component_audio / f"{resref}.WAV"))
            tuple(_convert_package_audio_tasks(audio_tasks, executor, job_id))
            with JOB_LOCK:
                job = PACKAGE_JOBS[job_id]
                completed = job["completed"] + len(batch)
                PACKAGE_JOBS[job_id] = {**job, "completed": completed}
            last_item = batch[-1]
            last_strref = int(last_item["strref"])
            last_resref = f"VT{last_strref}" if folder == "read-aloud" else str(last_item["resref"])
            record_package_job_event(
                job_id, f"{group_name}: przetworzono {offset + len(batch)} / {len(selected)}; STRREF {last_strref}.",
                stage=stage, current={
                    "group": group_name, "speaker": last_item["speaker_id"],
                    "strref": last_strref, "resref": last_resref,
                    "category": last_item["category"],
                }, completed=completed,
            )
    (tra_root / f"{tra_name}.tra").write_text("\n".join(tra_lines) + "\n", encoding="utf-8")
    tp2.append("")


def append_read_aloud_readme(work_dir: Path) -> None:
    readme_path = work_dir / "README.txt"
    readme = readme_path.read_text(encoding="utf-8-sig") if readme_path.is_file() else ""
    manual = not (work_dir / MOD_LAUNCHER_NAME).is_file()
    manual_install = "\nINSTALACJA RUNTIME'U BEZ LAUNCHERA\nPrzed kopiowaniem wykonaj kopię zapasową istniejących version.dll, pst_forever.dll i folderu pst_forever. Z PST_Voice_Runtime skopiuj version.dll oraz pst_forever.dll do katalogu gry, a folder pst_forever skopiuj do katalogu gry. Potem uruchom setup-*.exe przez WeiDU. Przed instalacją upewnij się, że nie używasz innego proxy version.dll; dwa proxy mogą się ze sobą konfliktować.\n" if manual else ""
    readme += "\nODCZYT TEKSTÓW SIGIL V2 / EN2\nPaczka zawiera runtime odczytu w grze i nie wymaga osobnej instalacji PST:EE Forever. Komponent obejmuje zatwierdzone nagrania kategorii Sigil: oględziny, dziennik, zadania, bestiariusz, biografie, opisy przedmiotów, zaklęcia oraz pomoc postaci. Launcher zapisuje kopię istniejących plików version.dll, pst_forever.dll i ustawień PST:EE Forever, a przy odinstalowaniu przywraca je. Runtime obsługuje PST:EE 3.2.2.0 x64. Dołączone nagrania mają nazwy VT<dziesiętny STRREF>.WAV. Licencję GPL-2.0-or-later i dokładne źródło znajdziesz w PST_Voice_Runtime/THIRD_PARTY_LICENSES. Inne proxy version.dll mogą być niezgodne z wbudowanym loaderem.\n" + manual_install + "\nSIGIL V2 / EN2 TEXT READ-ALOUD\nThis package includes its in-game read-aloud runtime and does not require PST:EE Forever to be installed separately. The component includes approved Sigil recordings for examine, journal, quests, bestiary, biographies, item descriptions, spells and character help. The launcher backs up existing version.dll, pst_forever.dll and PST:EE Forever settings, then restores them when the mod is uninstalled. The runtime supports PST:EE 3.2.2.0 x64. Included recordings are named VT<decimal STRREF>.WAV. The GPL-2.0-or-later license and exact source are in PST_Voice_Runtime/THIRD_PARTY_LICENSES. Other version.dll proxy mods may conflict with the bundled loader.\n"
    readme_path.write_text(readme, encoding="utf-8-sig")


def archive_package(work_dir: Path, job_id: str | None = None, package_scope: str = "full") -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    mod_name = package_mod_root(package_scope)
    archive = PACKAGE_DIR / f"{mod_name}_{stamp}.zip"
    try:
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as output:
            for path in sorted(work_dir.rglob("*")):
                if job_id is not None:
                    check_package_build_cancelled(job_id)
                if path.is_file():
                    output.write(path, path.relative_to(work_dir).as_posix())
    except Exception:
        archive.unlink(missing_ok=True)
        raise
    return archive


def cleanup_package_workdir(work_dir: Path, job_id: str) -> None:
    if not work_dir.exists():
        return
    try:
        shutil.rmtree(work_dir)
    except OSError as error:
        LOGGER.warning("Nie udało się usunąć stagingu paczki %s: %s", job_id, error)
        with JOB_LOCK:
            PACKAGE_JOBS[job_id] = {**PACKAGE_JOBS[job_id], "cleanup_warning": str(error)}
            persist_package_job(PACKAGE_JOBS[job_id])


def validated_game_root(raw_path: Any) -> Path:
    language = str(CONFIG.get("game", {}).get("language", "pl_PL"))
    return _validated_game_root(raw_path, language, read_tlk)


def replace_game_root_in_config(config_text: str, game_root: Path) -> str:
    return _replace_game_root_in_config(config_text, game_root)


def write_local_game_root(game_root: Path) -> None:
    _write_local_game_root(CONFIG_PATH, ROOT, game_root)


def replace_models_root_in_config(config_text: str, models_root: Path) -> str:
    return _replace_models_root_in_config(config_text, models_root)


def write_local_models_root(models_root: Path) -> None:
    _write_local_models_root(CONFIG_PATH, ROOT, models_root)


def project_jobs_active(include_hybrid_batch: bool = True) -> bool:
    with AUDIO_CONVERSION_LOCK:
        conversion_active = any(job["state"] in ACTIVE_GENERATION_STATES for job in AUDIO_CONVERSION_JOBS.values())
    with HYBRID_DUBBING_LOCK:
        hybrid_active = any(job["state"] in ACTIVE_GENERATION_STATES for job in HYBRID_DUBBING_JOBS.values())
    with JOB_LOCK:
        refresh_package_jobs()
        package_build_active = any(job["state"] in {"queued", "running", "cancelling"} for job in PACKAGE_JOBS.values())
    with REVIEW_BULK_JOBS_LOCK:
        review_bulk_active = any(item["status"] in {"queued", "running"} for item in REVIEW_BULK_JOBS.values())
    hybrid_batch_jobs = _hybrid_batch_data().get("jobs", {}) if include_hybrid_batch else {}
    batch_active = any(job.get("state") in {"queued", "running", "cancelling"} for job in hybrid_batch_jobs.values())
    return (
        any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values())
        or hybrid_active
        or batch_active
        or package_build_active
        or review_bulk_active
        or any(job["state"] in {"queued", "running"} for job in AUDIO_VERSION_DELETION_JOBS.values())
        or any(job["state"] in {"queued", "running"} for job in AUDIO_VERSION_SELECTION_JOBS.values())
        or conversion_active
    )


def package_text_state_matches(state: dict[str, Any]) -> bool:
    current = state_snapshot()
    return (
        current["polish_text_overrides"] == state["polish_text_overrides"]
        and excluded_strrefs(current) == excluded_strrefs(state)
    )


def package_audio_snapshot(rows: list[dict[str, Any]], state: dict[str, Any] | None = None) -> list[tuple[int, str, int, int, int]]:
    snapshot = []
    for line in rows:
        path = (package_source_audio_path(line, state) if state else active_generated_path(line)).resolve()
        try:
            stat = path.stat()
        except OSError:
            snapshot.append((line["strref"], str(path), -1, -1, -1))
            continue
        snapshot.append((line["strref"], str(path), stat.st_size, stat.st_mtime_ns, getattr(stat, "st_ino", 0)))
    return snapshot


def package_audio_snapshot_matches(rows: list[dict[str, Any]], snapshot: list[tuple[int, str, int, int, int]], state: dict[str, Any] | None = None) -> bool:
    return package_audio_snapshot(rows, state) == snapshot


def package_nameless_selection(state: dict[str, Any]) -> tuple[dict[int, dict[str, Any]], list[tuple[int, Path]]]:
    rows = nameless_rows()
    source = state.get("package_audio_source", "active")
    engine, version = split_model_source(source)
    if engine == "active":
        engine = state.get("tts_engine", "voxcpm2")
    return rows, selected_nameless_audio(rows, state, engine, version)


def nameless_audio_snapshot(selected: list[tuple[int, Path]]) -> list[tuple[int, str, int, int, int]]:
    snapshot = []
    for ref, path in selected:
        try:
            stat = path.stat()
        except OSError:
            snapshot.append((ref, str(path.resolve()), -1, -1, -1))
            continue
        snapshot.append((ref, str(path.resolve()), stat.st_size, stat.st_mtime_ns, getattr(stat, "st_ino", 0)))
    return snapshot


def write_nameless_package(work_dir: Path, release: dict[str, Any], rows: dict[int, dict[str, Any]], selected: list[tuple[int, Path]], job_id: str) -> None:
    root = work_dir / "PST_Nameless"
    root.mkdir(parents=True)
    readme = ["Polski dubbing odpowiedzi Bezimiennego do Planescape: Torment: Enhanced Edition", ""]
    if release["include_weidu_exe"]:
        readme.extend([
            "INSTALACJA MODA",
            "1. Rozpakuj całą zawartość ZIP do głównego katalogu gry.",
            f"2. Uruchom {MOD_LAUNCHER_NAME}.",
            "3. Wskaż folder gry, jeśli launcher nie wykryje go automatycznie, wybierz komponent Odpowiedzi Bezimiennego i kliknij Zainstaluj mod.",
            "4. Launcher wymaga Microsoft Edge WebView2 Runtime, zawiera silnik WeiDU i zapisuje log instalacji. Nie uruchamiaj ręcznie pliku setup-PST_Nameless.exe.",
            "",
            "MOD INSTALLATION",
            "1. Extract the entire ZIP into the main game folder.",
            f"2. Run {MOD_LAUNCHER_NAME}.",
            "3. Select the game folder if it is not detected automatically, choose the Nameless One responses component and click Install mod.",
            "4. The launcher requires Microsoft Edge WebView2 Runtime, bundles the WeiDU engine and shows the installation log. Do not run setup-PST_Nameless.exe manually.",
            "",
        ])
    else:
        readme.extend([
            "INSTALACJA BEZ DOŁĄCZONEGO INSTALATORA",
            "1. Rozpakuj zawartość ZIP do głównego katalogu gry.",
            "2. Pobierz oficjalne WeiDU dla Windows ze strony https://weidu.org/.",
            "3. Skopiuj weidu.exe obok setup-PST_Nameless.tp2 i zmień nazwę na setup-PST_Nameless.exe.",
            "4. Uruchom setup-PST_Nameless.exe i wybierz komponent Odpowiedzi Bezimiennego.",
            "",
            "INSTALLATION WITHOUT THE BUNDLED INSTALLER",
            "1. Extract the ZIP contents into the main game folder.",
            "2. Download the official Windows WeiDU from https://weidu.org/.",
            "3. Copy weidu.exe beside setup-PST_Nameless.tp2 and rename it to setup-PST_Nameless.exe.",
            "4. Run setup-PST_Nameless.exe and choose the Nameless One responses component.",
            "",
        ])
    (work_dir / "README.txt").write_text("\n".join(readme), encoding="utf-8-sig")
    if release["include_weidu_exe"]:
        (work_dir / MOD_LAUNCHER_NAME).write_bytes(MOD_LAUNCHER_EXE.read_bytes())
    tp2 = [
        "BACKUP ~PST_Nameless/backup~", "AUTHOR ~Polski dubbing fanowski~",
        f"VERSION ~v{release['version']}~", "LANGUAGE ~Polski~ ~pl_PL~ ~PST_Nameless/nameless/tra/choices.tra~",
        "BEGIN ~Odpowiedzi Bezimiennego~", "COPY ~PST_Nameless/nameless/audio~ ~override~",
        "LOAD_TRA ~PST_Nameless/nameless/tra/choices.tra~",
    ]
    record_package_job_event(job_id, f"Przygotowuję osobny mod Bezimiennego: {len(selected)} kwestii.", stage="nameless", current={}, nameless_completed=0, nameless_total=len(selected))
    write_nameless_assets(root / "nameless", rows, selected, job_id=job_id)
    tp2.extend(f"STRING_SET {ref} @{ref}" for ref, _ in sorted(selected))
    tp2.extend(nameless_preview.click_playback_patch_lines("PST_Nameless/nameless"))
    if release.get("nameless_preview"):
        tp2.extend(nameless_preview.preview_component_lines("setup-PST_Nameless.tp2", 0))
    if release.get("game_strref_toggle", True):
        tp2.extend(nameless_preview.strref_toggle_component_lines())
    (work_dir / "setup-PST_Nameless.tp2").write_text("\n".join(tp2) + "\n", encoding="utf-8")


def build_package_archive(job_id: str) -> None:
    work_dir = PACKAGE_DIR / f".build-{job_id}"
    archive: Path | None = None
    failure: Exception | None = None
    cancelled = False
    release_published = False
    try:
        with JOB_LOCK:
            job = copy.deepcopy(read_package_job(job_id) or PACKAGE_JOBS[job_id])
            PACKAGE_JOBS[job_id] = {**job, "worker_pid": os.getpid()}
            if job.get("state") != "cancelling":
                PACKAGE_JOBS[job_id] = {**PACKAGE_JOBS[job_id], "state": "running"}
            persist_package_job(PACKAGE_JOBS[job_id])
        check_package_build_cancelled(job_id)
        record_package_job_event(job_id, "Worker gotowy. Wczytuję dane projektu i sprawdzam gotowość wydania.", stage="preparing", current={})
        with GENERATION_LOCK:
            check_package_build_cancelled(job_id)
            state = {**state_snapshot(), "package_audio_source": package_audio_source(job.get("audio_source", "active"))}
            state["package_nameless_preview"] = bool(job.get("nameless_preview", False))
            state["package_game_strref_toggle"] = bool(job.get("game_strref_toggle", True))
            state["package_job_id"] = job_id
            package_scope = job.get("package_scope", "full")
            package_sections = set(job.get("package_sections", package_sections_for_scope(package_scope)))
            rows = [
                line for line in canonical_package_lines()
                if line["strref"] not in excluded_strrefs(state)
                and "characters" in package_sections
            ]
            nameless_data = package_nameless_selection(state) if "nameless" in package_sections else None
            if package_scope == "custom":
                revoiced_selected = selected_package_revoiced_audio(state, package_sections)
                revoiced_missing_audio = 0
            elif package_scope == "sigil":
                revoiced_selected = sigil_revoiced_read_aloud_package_selection(state, canonical_package_lines())
                revoiced_missing_audio = 0
            else:
                revoiced_selected, revoiced_missing_audio = revoiced_package_audio_selection(state, rows) if package_scope == "full" else ([], 0)
            sigilCatalogSelected = sigil_catalog_package_audio_selection(state, rows, revoiced_selected) if package_scope in {"full", "sigil"} else []
            additional_selected = (revoiced_selected + sigilCatalogSelected) if package_scope != "custom" else revoiced_selected
            if package_scope == "custom":
                nameless_rows_data, nameless_selected = nameless_data or ({}, [])
                readiness = selected_package_readiness(state, package_sections, bool(job.get("include_weidu_exe", True)))
            elif package_scope == "nameless" and "nameless" in package_sections:
                nameless_rows_data, nameless_selected = nameless_data
                readiness = nameless_package_readiness(
                    state, nameless_selected, bool(job.get("include_weidu_exe", True)), nameless_rows_data,
                )
            elif package_scope == "sigil":
                nameless_rows_data, nameless_selected = {}, []
                readiness = sigil_package_readiness(state, bool(job.get("include_weidu_exe", True)))
            else:
                nameless_rows_data, nameless_selected = package_nameless_selection(state) if package_scope == "full" else ({}, [])
                readiness = full_package_readiness(
                    state, bool(job.get("include_weidu_exe", True)), nameless_selected, nameless_rows_data,
                ) if package_scope == "full" else package_readiness(
                    state, include_weidu_exe=bool(job.get("include_weidu_exe", True)), include_revoiced=False,
                )
            if not readiness["ready"]:
                raise RuntimeError("Paczka nie jest gotowa: " + "; ".join(blocker["message"] for blocker in readiness["blockers"]))
            audio_snapshot = nameless_audio_snapshot(nameless_selected) if "nameless" in package_sections else []
            npc_audio_snapshot = package_audio_snapshot([line for line in rows if not is_silent_strref(line, state)], state) if "characters" in package_sections else []
            revoiced_snapshot = revoiced_audio_snapshot(additional_selected)
            exportable_rows = [line for line in rows if package_line_can_export(line, state)]
            line_count = len(exportable_rows) + (len(nameless_selected) if "nameless" in package_sections else 0) + len(additional_selected)
            read_aloud_count = sum(item.get("category") in REVOICED_READ_ALOUD_CATEGORIES for item in additional_selected)
            record_package_job_event(job_id, f"Dane gotowe: {line_count} kwestii; dodatkowe polskie audio: {len(revoiced_selected) + len(sigilCatalogSelected)} (odczyt poza dialogami: {read_aloud_count}); nagrania Bezimiennego: {len(audio_snapshot)}.", current={})
            work_dir.mkdir(parents=True, exist_ok=False)
            release = {key: job[key] for key in ("version", "release_type", "package_scope", "package_sections", "base_release_id", "base_version", "notes") if key in job}
            release["include_weidu_exe"] = bool(job.get("include_weidu_exe", True))
            release["installer_type"] = "launcher" if release["include_weidu_exe"] else "none"
            release["nameless_preview"] = state["package_nameless_preview"]
            release["game_strref_toggle"] = state["package_game_strref_toggle"]
            release["nameless_audio_count"] = len(nameless_selected)
            release["audio_source"] = state["package_audio_source"]
            release["revoiced_dialogue_count"] = sum(item.get("category") in REVOICED_DIALOGUE_CATEGORIES for item in revoiced_selected)
            release["revoiced_read_aloud_count"] = read_aloud_count
            release["sigil_catalog_audio_count"] = len(sigilCatalogSelected)
            record_package_job_event(job_id, "Przygotowuję pliki instalatora WeiDU.", stage="building", current={}, completed=0)
            if package_scope == "nameless":
                write_nameless_package(work_dir, release, nameless_rows_data, nameless_selected, job_id)
            else:
                write_package_sources(work_dir, rows, state, job_id, release["version"], release["include_weidu_exe"], package_scope=package_scope, revoiced_selected=additional_selected, package_sections=package_sections)
            if nameless_selected:
                validate_nameless_package_payload(
                    work_dir,
                    "PST_Nameless" if package_scope == "nameless" else package_mod_root(package_scope),
                    nameless_selected,
                    include_preview=bool(release.get("nameless_preview")),
                    include_strref_toggle=bool(release.get("game_strref_toggle")),
                )
            current_state = state_snapshot()
            current_nameless_selected = package_nameless_selection({**current_state, "package_audio_source": state["package_audio_source"]})[1] if "nameless" in package_sections else []
            if package_scope == "custom":
                current_revoiced_selected = selected_package_revoiced_audio(current_state, package_sections)
            elif package_scope == "sigil":
                current_revoiced_selected = sigil_revoiced_read_aloud_package_selection(current_state, canonical_package_lines())
            else:
                current_en2_selected = revoiced_package_audio_selection(current_state, rows)[0] if package_scope == "full" else []
                current_sigil_selected = sigil_catalog_package_audio_selection(current_state, rows, current_en2_selected) if package_scope in {"full", "sigil"} else []
                current_revoiced_selected = current_en2_selected + current_sigil_selected
            audio_matches = (
                ("characters" not in package_sections or package_audio_snapshot_matches([line for line in rows if not is_silent_strref(line, state)], npc_audio_snapshot, state))
                and ("nameless" not in package_sections or nameless_audio_snapshot(current_nameless_selected) == audio_snapshot)
                and (not ({"sigil", "en2"} & package_sections) or revoiced_audio_snapshot(current_revoiced_selected) == revoiced_snapshot)
            )
            if (package_scope == "full" and not package_text_state_matches(state)) or not audio_matches:
                raise RuntimeError("Teksty, wykluczenia lub pliki audio zmieniły się podczas kompilacji. Uruchom ją ponownie.")
            check_package_build_cancelled(job_id)
            record_package_job_event(job_id, "Tworzę manifest wydania i weryfikuję sumy plików.", stage="manifest", current={})
            nameless_refs = [ref for ref, _ in nameless_selected] if "nameless" in package_sections else None
            if release["include_weidu_exe"]:
                manifest_line_count = line_count
                component_audio_counts = {
                    group: len({package_resref(line) for line in exportable_rows if line["group_id"] == group})
                    for group in ("companions", "key_npcs", "side_npcs", "minor_npcs")
                }
                component_audio_counts["nameless"] = len(nameless_selected)
                component_audio_counts["revoiced_dialogue"] = len({str(item["resref"]).upper() for item in additional_selected if item.get("category") in REVOICED_DIALOGUE_CATEGORIES})
                component_audio_counts["revoiced_read_aloud"] = len({f"VT{int(item['strref'])}" for item in additional_selected if item.get("category") in REVOICED_READ_ALOUD_CATEGORIES})
                launcher_manifest = launcher_manifest_payload(
                    release,
                    package_component_keys(release, nameless_refs),
                    manifest_line_count,
                    component_audio_counts,
                )
                (work_dir / "launcher-manifest.json").write_text(json.dumps(launcher_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            manifest = package_release_manifest(work_dir, release, rows, state, job_id, nameless_refs, additional_selected)
            manifest_root = package_mod_root(package_scope)
            manifest_path = work_dir / manifest_root / "release-manifest.json"
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            check_package_build_cancelled(job_id)
            record_package_job_event(job_id, "Archiwizuję instalator ZIP.", stage="archiving", current={})
            archive = archive_package(work_dir, job_id, package_scope)
        record_package_job_event(job_id, "Obliczam sumę SHA-256 archiwum.", stage="verifying", current={})
        digest = hashlib.sha256()
        with archive.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                check_package_build_cancelled(job_id)
                digest.update(block)
        download_url = "/api/package/download/" + archive.name
        release_record = {
            "id": job_id,
            **release,
            "created_at": manifest["created_at"],
            "line_count": manifest["line_count"],
            "bytes": archive.stat().st_size,
            "sha256": digest.hexdigest(),
            "archive": archive.name,
            "download_url": download_url,
        }
        with package_build_publish_lock(job_id):
            record_package_job_event(job_id, "Publikuję zweryfikowane wydanie.", stage="publishing", current={})
            check_package_build_cancelled(job_id)
            save_package_release(release_record)
            release_published = True
            record_package_job_event(job_id, f"Wydanie v{release['version']} gotowe. SHA-256: {digest.hexdigest()}.", current={})
            with JOB_LOCK:
                PACKAGE_JOBS[job_id] = {
                    **PACKAGE_JOBS[job_id],
                    "state": "completed",
                    "stage": "verified",
                    "completed": line_count,
                    "archive": archive.name,
                    "download_url": download_url,
                    "sha256": digest.hexdigest(),
                }
                persist_package_job(PACKAGE_JOBS[job_id])
    except PackageBuildCancelled:
        cancelled = True
        if archive is not None and archive.exists() and not release_published:
            archive.unlink(missing_ok=True)
        LOGGER.info("Anulowano budowanie pakietu %s.", job_id)
    except Exception as error:
        failure = error
        if archive is not None and archive.exists() and not release_published:
            archive.unlink(missing_ok=True)
        LOGGER.exception("Błąd budowania pakietu %s", job_id)
    finally:
        cleanup_package_workdir(work_dir, job_id)
    if cancelled:
        with JOB_LOCK:
            PACKAGE_JOBS[job_id] = {**PACKAGE_JOBS[job_id], "state": "cancelled", "stage": "cancelled", "finished_at": time()}
            persist_package_job(PACKAGE_JOBS[job_id])
    elif failure is not None:
        record_package_job_event(job_id, f"Błąd budowania: {failure}", level="error", current={})
        with JOB_LOCK:
            PACKAGE_JOBS[job_id] = {**PACKAGE_JOBS[job_id], "state": "failed", "stage": "failed", "error": str(failure), "finished_at": time()}
            persist_package_job(PACKAGE_JOBS[job_id])


class MediaAwareGZipMiddleware(GZipMiddleware):
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") == "http" and scope.get("path", "").startswith("/api/media/"):
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)


app = FastAPI(
    title="Planescape: Torment — Polish Voice Studio",
    docs_url=None,
    redoc_url=None,
    default_response_class=UnicodeJsonResponse,
)
app.add_middleware(MediaAwareGZipMiddleware, minimum_size=1024, compresslevel=5)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.on_event("startup")
def resume_hybrid_dubbing_queue() -> None:
    _start_hybrid_batch_worker()
    resume_sigil_generation_jobs()


@app.on_event("shutdown")
def release_persistent_tts_processes() -> None:
    if isinstance(TTS_MODEL, (Drama3Adapter, Drama3W4A8Adapter)):
        release_tts_model()


@app.get("/api/sigil/catalog")
def getSigilCatalog(
    query: str = "", category: str = "all", polish_audio: str = "all", en_audio: str = "all",
    en2_audio: str = "all", speaker_id: str = "", status: str = "all", text_status: str = "all",
    resref_length: str = "all", source_match: str = "all", voice_structure: str = "all",
    dubbing: str = "all", content_type: str = "all", offset: int = 0, limit: int = 50,
    include_game_npcs: bool = True,
    game_dlg: str = "",
    project_link: str = "all",
    mod_audio: str = "all",
) -> dict[str, Any]:
    if offset < 0 or limit < 1 or limit > 200:
        raise HTTPException(status_code=400, detail="Nieprawidłowy zakres strony katalogu.")
    if len(query) > 200:
        raise HTTPException(status_code=400, detail="Wyszukiwanie może mieć maksymalnie 200 znaków.")
    if len(speaker_id) > 128:
        raise HTTPException(status_code=400, detail="Identyfikator postaci jest nieprawidłowy.")
    if game_dlg and not re.fullmatch(r"[A-Za-z0-9_]{1,8}", game_dlg):
        raise HTTPException(status_code=400, detail="Nieprawidłowy DLG ResRef.")
    if project_link not in {"all", "missing", "linked"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr powiązania z projektem.")
    if category not in {"all", "npc_dialogue", "player_response", "item_description", "missing_polish", "unclassified", "empty", "en2_only", "mod_only", "journal", "quest", "examine", "biography", "bestiary", "character_help", "character_name", "item", "spell", "other", "companions", "key_npcs", "side_npcs", "minor_npcs"}:
        raise HTTPException(status_code=400, detail="Nieznana kategoria katalogu.")
    if any(value not in {"all", "has_audio", "missing_audio"} for value in (polish_audio, en_audio, en2_audio, mod_audio)):
        raise HTTPException(status_code=400, detail="Nieznany filtr dostępności audio.")
    if status not in {"all", "missing_audio", "to_review", "approved"} or text_status not in {"all", "missing", "present"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr tekstu lub statusu audio.")
    if resref_length not in {"all", "long"} or source_match not in {"all", "both_equal", "both_different", "en_only", "en2_only"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr ResRef lub źródeł.")
    if voice_structure not in {"all", "mixed", "narrator", "character"} or dubbing not in {"all", "original", "protected", "override", "none"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr głosów lub dubbingu.")
    if content_type not in {"all", "journal", "quest", "examine", "biography", "bestiary", "character_help", "character_name", "item", "spell", "ui_reference", "other", "unclassified", "missing_polish"}:
        raise HTTPException(status_code=400, detail="Nieznany typ tekstu katalogu.")
    if not SIGIL_CATALOG_PATH.is_file():
        return {"ready": False, "items": [], "total": 0, "summary": {}, "game_root": str(GAME_ROOT_AT_START)}
    try:
        catalog = _readSigilCatalog()
        sourceItems = catalog.get("items", [])
        hiddenEn2OnlyItems = [item for item in sourceItems if _sigilCatalogIsEn2OnlyOutsideGame(item)]
        hiddenEn2OnlyRefs = {int(item["strref"]) for item in hiddenEn2OnlyItems if isinstance(item.get("strref"), int)}
        items = [item for item in sourceItems if not _sigilCatalogIsEn2OnlyOutsideGame(item)]
        hiddenVisibleCount = sum(
            _gameCatalogItemHasUsableText(item)
            and not _sigilHiddenReferenceCategories(item.get("categories", []))
            for item in hiddenEn2OnlyItems
        )
        state = dialogue_state_snapshot(exclude_nameless_state=True)
        customCategories = _sigilCatalogCategoryOverrides(items, state)
        activeAudioIds, approvedIds = _sigilAudioStatusSets(catalog, state)
        revoicedAudioByStrref = revoiced_voice_audio_index(state)
        sigilAudioByStrref = sigil_catalog_audio_index(state, catalog)
        replaceOriginalIds = {int(value) for value in state.get("replace_original_strrefs", [])}
        namelessSummary = _nameless_summary(None)
        activeEngine = state.get("tts_engine", "voxcpm2")
        namelessGeneratedRefs = set(namelessSummary.get("_generated_strrefs_by_engine", {}).get(activeEngine, []))
        namelessApprovedRefs = set(namelessSummary.get("_approved_strrefs_by_engine", {}).get(activeEngine, []))
        auditedItems = _sigilCatalogAuditedItems(
            items, state, customCategories, activeAudioIds, revoicedAudioByStrref,
            sigilAudioByStrref, namelessGeneratedRefs,
        )
        candidateByRef = {}
        for item in auditedItems:
            strref = item.get("strref")
            if not isinstance(strref, int):
                continue
            categories = item.get("categories", [])
            speakers = _sigilItemSpeakers(item)
            isGroup = category in {"companions", "key_npcs", "side_npcs", "minor_npcs"}
            categoryMatch = category == "all" or (
                any(speaker.get("group_id") == category for speaker in speakers)
                if isGroup else category in categories
            )
            if (
                categoryMatch
                and (content_type == "all" or content_type in categories)
                and (not speaker_id or any(speaker.get("speaker_id") == speaker_id for speaker in speakers))
                and (not game_dlg or game_dlg.upper() in {
                    str(resource).upper() for resource in item.get("contexts", {}).get("npc_dialogues", [])
                })
            ):
                candidateByRef[strref] = item
        candidateItems = list(candidateByRef.values())
        folded = query.strip().casefold()
        strref_query = folded.removeprefix("#").removeprefix("strref ").strip()
        filtered = _sigilCatalogFilteredItems(
            catalog, state, candidateItems, customCategories, activeAudioIds, approvedIds,
            revoicedAudioByStrref, sigilAudioByStrref, replaceOriginalIds,
            namelessGeneratedRefs, namelessApprovedRefs,
            query, category, polish_audio, en_audio, en2_audio, speaker_id, status, text_status,
            resref_length, source_match, voice_structure, dubbing, content_type,
            game_dlg, project_link, mod_audio, folded, strref_query,
        )
        pageCatalogItems = filtered[offset:offset + limit]
        hybridRecords = (
            _hybrid_record_items(state)
            if any(
                (item.get("sources") or {}).get("project_polish_line_ids")
                for item in pageCatalogItems
            )
            else {}
        )
        pageItems = [
            _sigilCatalogManagedItem(
                item, state, customCategories.get(str(item.get("strref"))), category, speaker_id,
                polish_audio, status, voice_structure, content_type, activeAudioIds, approvedIds,
                hybridRecords,
            ) | _sigilRevoicedItemAudio(item, state, revoicedAudioByStrref)
            | _sigilCatalogContentDetails(item, state, customCategories.get(str(item.get("strref"))), sigilAudioByStrref)
            | {
                "nameless_audio_current": int(item.get("strref", -1)) in namelessGeneratedRefs,
                "nameless_audio_approved": int(item.get("strref", -1)) in namelessApprovedRefs,
            }
            for item in filtered[offset:offset + limit]
        ]
        responseRows = nameless_rows() if any("player_response" in item.get("categories", []) for item in pageItems) else {}
        pageItems = [
            item | {"nameless_selectable": bool(
                (response := responseRows.get(int(item["strref"])))
                and nameless_response_is_eligible({**response, "strref": int(item["strref"])}, state)
            )}
            if "player_response" in item.get("categories", []) else item
            for item in pageItems
        ]
        revoicedGeneratedRefs, revoicedApprovedRefs = _sigilNamelessRevoicedStrrefs(
            items, customCategories, revoicedAudioByStrref,
        )
        playerGeneratedRefs = namelessGeneratedRefs | revoicedGeneratedRefs
        playerApprovedRefs = namelessApprovedRefs | revoicedApprovedRefs
        derivedCatalog = _sigilCatalogDerivedData(
            catalog, state, auditedItems, customCategories, activeAudioIds, approvedIds,
            revoicedAudioByStrref, sigilAudioByStrref, playerGeneratedRefs, playerApprovedRefs,
        )
        summary = {
            **catalog.get("summary", {}),
            **derivedCatalog["group_counts"],
            **derivedCatalog["status_counts"],
        }
        summary["total_strrefs"] = max(0, int(summary.get("total_strrefs", 0)) - hiddenVisibleCount)
        summary["source_total_strrefs"] = max(0, int(summary.get("source_total_strrefs", len(sourceItems))) - len(hiddenEn2OnlyRefs))
        summary["en2_only_strrefs"] = 0
        if "ui_menu_character_help_strrefs" not in summary:
            summary["ui_menu_character_help_strrefs"] = sum(
                any(context.get("source") == "UI.MENU" for context in item.get("contexts", {}).get("character_help", []))
                for item in items
            )
        projectLineIds = {line["id"] for line in LINES if isinstance(line.get("id"), str) and line["id"]}
        projectAudioLineIds = projectLineIds & activeAudioIds
        projectApprovedLineIds = projectLineIds & approvedIds
        summary.update({
            "project_line_count": len(projectLineIds),
            "project_active_audio_files": len(projectAudioLineIds),
            "project_approved_audio_files": len(projectApprovedLineIds),
            "project_lines_without_audio": len(projectLineIds - projectAudioLineIds),
        })
        namelessCounts = namelessSummary["models"].get(activeEngine, {})
        namelessGenerated = _sigilUniqueStrrefCount(namelessGeneratedRefs, revoicedGeneratedRefs)
        namelessApproved = _sigilUniqueStrrefCount(namelessApprovedRefs, revoicedApprovedRefs)
        namelessAudioFiles = int(namelessCounts.get("active_audio_files", 0))
        namelessApprovedAudioFiles = int(namelessCounts.get("approved_audio_files", 0))
        revoicedPlayerAudioIds = {
            str(sample["id"])
            for strref in revoicedGeneratedRefs
            for sample in revoicedAudioByStrref.get(strref, [])
            if isinstance(sample.get("id"), str) and sample["id"]
        }
        revoicedPlayerApprovedAudioIds = {
            str(sample["id"])
            for strref in revoicedApprovedRefs
            for sample in revoicedAudioByStrref.get(strref, [])
            if sample.get("approved") is True and isinstance(sample.get("id"), str) and sample["id"]
        }
        summary.update({
            "player_response_generated_strrefs": namelessGenerated,
            "player_response_approved_strrefs": namelessApproved,
            "player_response_text_strrefs": int(namelessSummary.get("total", 0)),
            "player_response_missing_audio_strrefs": int(namelessCounts.get("missing_audio", 0)),
            "player_response_project_lines": 0,
            "player_response_nameless_audio_files": namelessAudioFiles,
            "player_response_nameless_approved_audio_files": namelessApprovedAudioFiles,
            "player_response_audio_files_total": (
                int(summary.get("player_response_active_audio_files", 0))
                + namelessAudioFiles
                + len(revoicedPlayerAudioIds)
                + int(summary.get("player_response_sigil_catalog_audio_files", 0))
            ),
            "player_response_approved_audio_files_total": (
                int(summary.get("player_response_approved_project_lines", 0))
                + namelessApprovedAudioFiles
                + len(revoicedPlayerApprovedAudioIds)
                + int(summary.get("player_response_approved_sigil_catalog_audio_files", 0))
            ),
            "player_response_approved_project_lines": 0,
        })
        characterIndex = derivedCatalog["characters"]
        if category in {"companions", "key_npcs", "side_npcs", "minor_npcs"}:
            characterIndex = [character for character in characterIndex if character.get("group_id") == category]
        return {
            "ready": True,
            "game_version_fingerprint": catalog.get("game_version_fingerprint", ""),
            "project_language": catalog.get("project_language", ""),
            "items": pageItems,
            "total": len(filtered),
            "offset": offset,
            "limit": limit,
            "summary": summary,
            "game_npcs": derivedCatalog["game_npcs"] if include_game_npcs else [],
            "characters": characterIndex,
            "game_root": str(GAME_ROOT_AT_START),
        }
    except (OSError, ValueError, TypeError) as error:
        raise HTTPException(status_code=500, detail="Katalog Sigil jest uszkodzony. Uruchom skan ponownie.") from error


def _sigilCatalogDerivedData(
    catalog: dict[str, Any], state: dict[str, Any], items: list[dict[str, Any]],
    customCategories: dict[str, str], activeAudioIds: set[str], approvedIds: set[str],
    revoicedAudioByStrref: dict[int, list[dict[str, Any]]],
    sigilAudioByStrref: dict[int, list[dict[str, Any]]],
    playerGeneratedRefs: set[int], playerApprovedRefs: set[int],
) -> dict[str, Any]:
    global SIGIL_DERIVED_CACHE
    catalogModified = SIGIL_CATALOG_PATH.stat().st_mtime_ns
    with PROJECT_AUDIO_STATUS_LOCK:
        audioRevision = PROJECT_AUDIO_STATUS_REVISION
    cacheKey = (
        catalogModified,
        _sigilStateMapCacheKey(state, "sigil_categories", "revoiced_categories"),
        audioRevision, frozenset(activeAudioIds), frozenset(approvedIds),
        frozenset(playerGeneratedRefs), frozenset(playerApprovedRefs),
        _sigilAudioSampleInventoryKey(revoicedAudioByStrref, sigilAudioByStrref),
    )
    with SIGIL_DERIVED_CACHE_LOCK:
        if SIGIL_DERIVED_CACHE and SIGIL_DERIVED_CACHE[0] == cacheKey:
            return SIGIL_DERIVED_CACHE[1]
    with SIGIL_DERIVED_CACHE_BUILD_LOCK:
        with SIGIL_DERIVED_CACHE_LOCK:
            if SIGIL_DERIVED_CACHE and SIGIL_DERIVED_CACHE[0] == cacheKey:
                return SIGIL_DERIVED_CACHE[1]
        derived = {
            "group_counts": _sigilGroupCounts(items, customCategories, state),
            "status_counts": _sigilStatusCounts(
                items, activeAudioIds, approvedIds, customCategories, revoicedAudioByStrref,
                sigilAudioByStrref, playerGeneratedRefs, playerApprovedRefs, LINES, state,
            ),
            "characters": _sigilCharacterStatusIndex(
                catalog.get("characters", []), catalog.get("line_status_index", {}),
                activeAudioIds, approvedIds, items, revoicedAudioByStrref, sigilAudioByStrref,
            ),
            "game_npcs": _sigilGameNpcStatusIndex(
                catalog.get("game_npcs", []), items, activeAudioIds, approvedIds,
                revoicedAudioByStrref, sigilAudioByStrref,
            ),
        }
        with SIGIL_DERIVED_CACHE_LOCK:
            SIGIL_DERIVED_CACHE = (cacheKey, derived)
        return derived


def _sigilCatalogFilteredItems(
    catalog: dict[str, Any], state: dict[str, Any], candidateItems: list[dict[str, Any]],
    customCategories: dict[str, str], activeAudioIds: set[str], approvedIds: set[str],
    revoicedAudioByStrref: dict[int, list[dict[str, Any]]],
    sigilAudioByStrref: dict[int, list[dict[str, Any]]], replaceOriginalIds: set[int],
    namelessGeneratedRefs: set[int], namelessApprovedRefs: set[int],
    query: str, category: str, polishAudio: str, enAudio: str, en2Audio: str, speakerId: str,
    status: str, textStatus: str, resrefLength: str, sourceMatch: str, voiceStructure: str,
    dubbing: str, contentType: str, gameDlg: str, projectLink: str, modAudio: str,
    folded: str, strrefQuery: str,
) -> list[dict[str, Any]]:
    global SIGIL_FILTER_CACHE
    catalogModified = SIGIL_CATALOG_PATH.stat().st_mtime_ns
    with PROJECT_AUDIO_STATUS_LOCK:
        audioRevision = PROJECT_AUDIO_STATUS_REVISION
    cacheKey = (
        catalogModified, int(state.get("_cache_revision", 0)), audioRevision,
        query, category, polishAudio, enAudio, en2Audio, speakerId, status, textStatus,
        resrefLength, sourceMatch, voiceStructure, dubbing, contentType, gameDlg, projectLink, modAudio,
        frozenset(namelessGeneratedRefs), frozenset(namelessApprovedRefs),
        _sigilAudioSampleInventoryKey(revoicedAudioByStrref or {}, sigilAudioByStrref or {}),
    )
    with SIGIL_FILTER_CACHE_LOCK:
        cached = SIGIL_FILTER_CACHE.get(cacheKey)
        if cached is not None:
            SIGIL_FILTER_CACHE.move_to_end(cacheKey)
            return cached
    filtered = [item for item in candidateItems if _matchesSigilCatalogFilters(
        item, category, folded, strrefQuery, polishAudio, enAudio, en2Audio, speakerId,
        customCategories.get(str(item.get("strref"))), state, status, textStatus,
        resrefLength, sourceMatch, voiceStructure, dubbing, contentType, activeAudioIds,
        approvedIds, replaceOriginalIds, revoicedAudioByStrref, sigilAudioByStrref,
        gameDlg=gameDlg, projectLink=projectLink, modAudio=modAudio,
        namelessGeneratedRefs=namelessGeneratedRefs, namelessApprovedRefs=namelessApprovedRefs,
    )]
    with SIGIL_FILTER_CACHE_LOCK:
        SIGIL_FILTER_CACHE[cacheKey] = filtered
        SIGIL_FILTER_CACHE.move_to_end(cacheKey)
        if len(SIGIL_FILTER_CACHE) > 8:
            SIGIL_FILTER_CACHE.popitem(last=False)
    return filtered


def _sigilCatalogManagedItem(
    item: dict[str, Any], state: dict[str, Any], customCategory: str | None, category: str,
    speakerId: str, polishAudio: str, status: str, voiceStructure: str, contentType: str,
    activeAudioIds: set[str], approvedIds: set[str], hybridRecords: dict[str, Any] | None = None,
) -> dict[str, Any]:
    managedItem = {
        key: value for key, value in _sigilManagedItem(item, state, customCategory, hybridRecords).items()
        if not key.startswith("_sigil_")
    }
    eligibleLineIds = _sigilEligibleLineIds(
        item, category, speakerId, polishAudio, status, voiceStructure, contentType,
        state, activeAudioIds, approvedIds,
    )
    eligibleLineIdSet = set(eligibleLineIds)
    return managedItem | {
        "categories": _sigilCatalogDisplayCategories(item, customCategory, state),
        "eligible_line_ids": eligibleLineIds,
        "managed_lines": [
            line | {"sigil_action_eligible": line["id"] in eligibleLineIdSet}
            for line in managedItem["managed_lines"]
        ],
    }


def _sigilRevoicedItemAudio(
    item: dict[str, Any], state: dict[str, Any], audioByStrref: dict[int, list[dict[str, Any]]],
) -> dict[str, Any]:
    strref = int(item.get("strref", -1))
    samples = audioByStrref.get(strref, [])
    return {
        "revoiced_polish_audio": samples,
        "revoiced_voice_route": str(state.get("revoiced_voice_routes", {}).get(str(strref), "")),
        "revoiced_polish_text": next((sample.get("text", "") for sample in reversed(samples) if sample.get("text")), ""),
    }


def _sigilCatalogContentDetails(
    item: dict[str, Any], state: dict[str, Any], customCategory: str | None,
    audioByStrref: dict[int, list[dict[str, Any]]],
) -> dict[str, Any]:
    strref = int(item.get("strref", -1))
    categoryKey = _sigilCatalogStateKey(item)
    currentState = state | {"sigil_categories": {**state.get("sigil_categories", {}), **(
        {categoryKey: customCategory} if customCategory else {}
    )}}
    canGenerate = _sigilCatalogContentEligible(item, currentState)
    polishText = str(_sigilCatalogStateValue(
        state, "sigil_text_overrides", item, str(item.get("project_language_game_text") or ""),
    ))
    voiceRoute = str(_sigilCatalogStateValue(state, "sigil_voice_routes", item, ""))
    storedDirection = _sigilCatalogStateValue(state, "sigil_acting_directions", item)
    direction = sigil_catalog_acting_direction(state, strref, voiceRoute, polishText, item) if voiceRoute else None
    return {
        "sigil_polish_text": polishText,
        "sigil_catalog_audio": [
            {**sample, "active": sample.get("id") == _sigilCatalogStateValue(
                state, "sigil_active_catalog_samples", item,
            )}
            for sample in audioByStrref.get(strref, [])
        ],
        "sigil_voice_route": voiceRoute,
        "sigil_acting_direction": direction,
        "sigil_acting_direction_stale": bool(storedDirection and not direction),
        "sigil_can_generate": canGenerate,
    }


def _sigilCatalogStateKey(item: dict[str, Any]) -> str:
    contentId = item.get("content_id")
    if isinstance(contentId, str) and re.fullmatch(r"pst-ee:[a-f0-9]{16}:\d+", contentId):
        return contentId
    return str(int(item.get("strref", -1)))


def _sigilCatalogStateValue(
    state: dict[str, Any], field: str, item: dict[str, Any], default: Any = None,
) -> Any:
    values = state.get(field)
    if not isinstance(values, dict):
        return default
    contentKey = _sigilCatalogStateKey(item)
    if contentKey in values:
        return values[contentKey]
    return values.get(str(int(item.get("strref", -1))), default)


def _sigilCatalogSampleMatchesCurrentContent(sample: dict[str, Any], item: dict[str, Any], effectiveText: str) -> bool:
    contentId = sample.get("sigil_catalog_content_id")
    currentContentId = _sigilCatalogStateKey(item)
    if contentId in (None, currentContentId):
        return True
    strref = int(item.get("strref", -1))
    legacyContentId = re.fullmatch(r"pst-ee:[a-f0-9]{16}:(\d+)", str(contentId))
    return bool(
        legacyContentId
        and int(legacyContentId.group(1)) == strref
        and sample.get("text_sha256") == text_hash(effectiveText)
    )


def _sigilUpdatedContentMap(
    state: dict[str, Any], field: str, item: dict[str, Any], value: Any, *, remove: bool = False,
) -> dict[str, Any]:
    values = dict(state.get(field, {}))
    contentKey = _sigilCatalogStateKey(item)
    legacyKey = str(int(item.get("strref", -1)))
    if contentKey != legacyKey:
        values.pop(legacyKey, None)
    if remove:
        values.pop(contentKey, None)
    else:
        values[contentKey] = value
    return values


@app.get("/api/sigil/catalog/strrefs")
def getSigilCatalogStrrefs(
    query: str = "", category: str = "all", polish_audio: str = "all", en_audio: str = "all",
    en2_audio: str = "all", speaker_id: str = "", status: str = "all", text_status: str = "all",
    resref_length: str = "all", source_match: str = "all", voice_structure: str = "all", dubbing: str = "all",
    content_type: str = "all", revoiced_audio: str = "all",
    game_dlg: str = "",
    project_link: str = "all",
    mod_audio: str = "all",
) -> dict[str, Any]:
    if len(query) > 200:
        raise HTTPException(status_code=400, detail="Wyszukiwanie może mieć maksymalnie 200 znaków.")
    if len(speaker_id) > 128:
        raise HTTPException(status_code=400, detail="Identyfikator postaci jest nieprawidłowy.")
    if game_dlg and not re.fullmatch(r"[A-Za-z0-9_]{1,8}", game_dlg):
        raise HTTPException(status_code=400, detail="Nieprawidłowy DLG ResRef.")
    if project_link not in {"all", "missing", "linked"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr powiązania z projektem.")
    if category not in {"all", "npc_dialogue", "player_response", "item_description", "missing_polish", "unclassified", "empty", "en2_only", "mod_only", "journal", "quest", "examine", "biography", "bestiary", "character_help", "character_name", "item", "spell", "other", "companions", "key_npcs", "side_npcs", "minor_npcs"}:
        raise HTTPException(status_code=400, detail="Nieznana kategoria katalogu.")
    if any(value not in {"all", "has_audio", "missing_audio"} for value in (polish_audio, en_audio, en2_audio, mod_audio)):
        raise HTTPException(status_code=400, detail="Nieznany filtr dostępności audio.")
    if revoiced_audio not in {"all", "has_audio", "missing_audio"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr polskiego audio EN2.")
    if status not in {"all", "missing_audio", "to_review", "approved"} or text_status not in {"all", "missing", "present"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr tekstu lub statusu audio.")
    if resref_length not in {"all", "long"} or source_match not in {"all", "both_equal", "both_different", "en_only", "en2_only"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr ResRef lub źródeł.")
    if voice_structure not in {"all", "mixed", "narrator", "character"} or dubbing not in {"all", "original", "protected", "override", "none"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr głosów lub dubbingu.")
    if content_type not in {"all", "journal", "quest", "examine", "biography", "bestiary", "character_help", "character_name", "item", "spell", "ui_reference", "other", "unclassified", "missing_polish"}:
        raise HTTPException(status_code=400, detail="Nieznany typ tekstu katalogu.")
    if not SIGIL_CATALOG_PATH.is_file():
        return {"ready": False, "strrefs": []}
    try:
        catalog = _readSigilCatalog()
        items = [
            item for item in catalog.get("items", [])
            if not _sigilCatalogIsEn2OnlyOutsideGame(item)
        ]
        state = dialogue_state_snapshot(exclude_nameless_state=True)
        customCategories = state.get("sigil_categories", {})
        activeAudioIds, approvedIds = _sigilAudioStatusSets(catalog, state)
        revoicedAudioByStrref = revoiced_voice_audio_index(state)
        sigilAudioByStrref = sigil_catalog_audio_index(state, catalog)
        revoicedSourceStrrefs = frozenset()
        if revoiced_audio != "all":
            coverage = get_revoiced_coverage_report()
            if not coverage.get("error"):
                revoicedSourceStrrefs = revoiced_source_strrefs(coverage)
        replaceOriginalIds = {int(value) for value in state.get("replace_original_strrefs", [])}
        namelessSummary = _nameless_summary(None)
        activeEngine = state.get("tts_engine", "voxcpm2")
        namelessGeneratedRefs = set(namelessSummary.get("_generated_strrefs_by_engine", {}).get(activeEngine, []))
        namelessApprovedRefs = set(namelessSummary.get("_approved_strrefs_by_engine", {}).get(activeEngine, []))
        folded = query.strip().casefold()
        strrefQuery = folded.removeprefix("#").removeprefix("strref ").strip()
        filteredItems = [item for item in items if _matchesSigilCatalogFilters(
            item, category, folded, strrefQuery, polish_audio, en_audio, en2_audio, speaker_id,
            customCategories.get(str(item.get("strref"))), state, status, text_status,
            resref_length, source_match, voice_structure, dubbing, content_type, activeAudioIds,
            approvedIds, replaceOriginalIds, revoicedAudioByStrref, sigilAudioByStrref, revoiced_audio, game_dlg,
            project_link, mod_audio, namelessGeneratedRefs=namelessGeneratedRefs,
            namelessApprovedRefs=namelessApprovedRefs, revoicedSourceStrrefs=revoicedSourceStrrefs,
        )]
        lineIds = list(dict.fromkeys(
            lineId
            for item in filteredItems
            for lineId in _sigilEligibleLineIds(
                item, category, speaker_id, polish_audio, status, voice_structure, content_type,
                state, activeAudioIds, approvedIds,
            )
        ))
        responseRows = nameless_rows() if any("player_response" in item.get("categories", []) for item in filteredItems) else {}
        namelessRefs = [
            int(item["strref"])
            for item in filteredItems
            if "player_response" in item.get("categories", [])
            and (response := responseRows.get(int(item["strref"])))
            and nameless_response_is_eligible({**response, "strref": int(item["strref"])}, state)
        ]
        return {"ready": True, "strrefs": [int(item["strref"]) for item in filteredItems], "line_ids": lineIds,
                "nameless_refs": namelessRefs}
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise HTTPException(status_code=500, detail="Nie udało się odczytać identyfikatorów katalogu.") from error


@app.get("/api/sigil/catalog/source-audio/{source}")
def getSigilCatalogSourceAudio(source: str, path: str = Query(..., max_length=512)) -> FileResponse:
    from app.catalog_inventory import resolveCatalogAudioPath
    try:
        audioPath = resolveCatalogAudioPath(source, path, CONFIG_PATH)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    with audioPath.open("rb") as handle:
        isOgg = handle.read(4) == b"OggS"
    mediaType = "audio/ogg" if isOgg else {".wav": "audio/wav", ".ogg": "audio/ogg", ".flac": "audio/flac"}[audioPath.suffix.lower()]
    return FileResponse(audioPath, media_type=mediaType, headers={"Cache-Control": "private, max-age=3600"})


def _matchesSigilCatalogFilters(
    item: dict[str, Any], category: str, folded: str, strrefQuery: str,
    polishAudio: str, enAudio: str, en2Audio: str, speakerId: str = "",
    customCategory: str | None = None, state: dict[str, Any] | None = None, status: str = "all",
    textStatus: str = "all", resrefLength: str = "all", sourceMatch: str = "all",
    voiceStructure: str = "all", dubbing: str = "all", contentType: str = "all",
    activeAudioIds: set[str] | frozenset[str] | None = None,
    approvedIds: set[str] | None = None, replaceOriginalIds: set[int] | None = None,
    revoicedAudioByStrref: dict[int, list[dict[str, Any]]] | None = None,
    sigilAudioByStrref: dict[int, list[dict[str, Any]]] | None = None,
    revoicedAudio: str = "all",
    gameDlg: str = "",
    projectLink: str = "all",
    modAudio: str = "all",
    namelessGeneratedRefs: set[int] | None = None,
    namelessApprovedRefs: set[int] | None = None,
    revoicedSourceStrrefs: set[int] | frozenset[int] | None = None,
) -> bool:
    if (
        _sigilCatalogIsTestContent(item)
        or not _sigilCatalogHasUsableText(item, state)
    ):
        return False
    isAudited = item.get("_sigil_audited") is True
    categories = item.get("categories") if isinstance(item.get("categories"), list) else []
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    enSources = sources.get("en") if isinstance(sources.get("en"), list) else []
    if not isAudited:
        categories = _sigilCatalogDisplayCategories(item, customCategory, state)
        hasSavedAudio = _sigilCatalogHasSavedAudio(
            item, activeAudioIds or set(), revoicedAudioByStrref or {}, sigilAudioByStrref or {},
            namelessGeneratedRefs or set(),
        )
        indexedEnglishAudio = _sigilCatalogHasIndexedEnglishAudio(item) and _sigilCatalogHasUsefulEnglishSourceText(item)
        hasConfirmedSource = _sigilCatalogHasConfirmedGameSource(item, customCategory, requirePolishText=False)
        if not (hasSavedAudio or indexedEnglishAudio or hasConfirmedSource or _gameCatalogItemHasUsableText(item)):
            return False
    else:
        hasSavedAudio = bool(item.get("_sigil_has_saved_audio"))
    if _sigilHiddenReferenceCategories(categories):
        return False
    if contentType != "all" and contentType not in categories:
        return False
    if category in {"companions", "key_npcs", "side_npcs", "minor_npcs"}:
        if not any(speaker.get("group_id") == category for speaker in _sigilItemSpeakers(item)):
            return False
    elif category != "all" and category not in categories:
        return False
    if speakerId and speakerId not in {speaker["speaker_id"] for speaker in _sigilItemSpeakers(item)}:
        return False
    if gameDlg:
        contexts = item.get("contexts") if isinstance(item.get("contexts"), dict) else {}
        dlgResources = contexts.get("npc_dialogues", [])
        if not any(str(resource).upper() == gameDlg.upper() for resource in dlgResources):
            return False
    projectLineIds = sources.get("project_polish_line_ids", [])
    if projectLink == "missing" and projectLineIds:
        return False
    if projectLink == "linked" and not projectLineIds:
        return False
    if textStatus != "all":
        effectiveText = _sigilCatalogStateValue(
            state or {}, "sigil_text_overrides", item, str(item.get("project_language_game_text") or ""),
        )
        missingText = not has_polish_text(str(effectiveText or ""))
        if missingText != (textStatus == "missing"):
            return False
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    enSources = sources.get("en") if isinstance(sources.get("en"), list) else []
    en2Sources = sources.get("en2") if isinstance(sources.get("en2"), list) else []
    effectiveEn2Sources = [] if enSources else en2Sources
    if revoicedAudio != "all":
        eligibleForRevoicedAudio = not enSources and (
            int(item.get("strref", -1)) in (revoicedSourceStrrefs or set())
            or _sigilCatalogHasEn2ReadAloudSource(item)
        )
        if not eligibleForRevoicedAudio:
            return False
        hasRevoicedAudio = bool((revoicedAudioByStrref or {}).get(int(item.get("strref", -1))))
        if hasRevoicedAudio != (revoicedAudio == "has_audio"):
            return False
    if resrefLength == "long" and not any(len(str(source.get("resref") or "")) > 8 for source in [*enSources, *effectiveEn2Sources] if isinstance(source, dict)):
        return False
    if sourceMatch != "all" and _sigilSourceMatch(enSources, en2Sources) != sourceMatch:
        return False
    projectLines = [LINE_BY_ID[lineId] for lineId in sources.get("project_polish_line_ids", []) if lineId in LINE_BY_ID]
    if voiceStructure != "all" and not any(_sigilLineHasVoiceStructure(line, state or {}, voiceStructure) for line in projectLines):
        return False
    if dubbing != "all":
        strref = int(item.get("strref", -1))
        hasOriginal = strref in ORIGINAL_SOUNDS
        isReplaced = strref in (replaceOriginalIds if replaceOriginalIds is not None else set())
        if dubbing == "original" and not hasOriginal:
            return False
        if dubbing == "protected" and not (hasOriginal and not isReplaced):
            return False
        if dubbing == "override" and not (hasOriginal and isReplaced):
            return False
        if dubbing == "none" and hasOriginal:
            return False
    if status != "all":
        strref = int(item.get("strref", -1))
        isPlayerResponse = "player_response" in categories
        hasNamelessAudio = isPlayerResponse and strref in (namelessGeneratedRefs or set())
        hasApprovedNamelessAudio = isPlayerResponse and strref in (namelessApprovedRefs or set())
        projectLineIds = [str(lineId) for lineId in sources.get("project_polish_line_ids", [])]
        approved = approvedIds or set()
        active = activeAudioIds or set()
        revoicedSamples = (revoicedAudioByStrref or {}).get(strref, [])
        sigilSamples = (sigilAudioByStrref or {}).get(strref, [])
        hasPhysicalPolishAudio = (
            any(lineId in active for lineId in projectLineIds)
            or bool(revoicedSamples)
            or bool(sigilSamples)
            or hasNamelessAudio
        )
        if status == "missing_audio":
            matchingLineExists = not hasPhysicalPolishAudio
        else:
            matchingLineExists = any(
                (status == "approved" and lineId in approved)
                or (status == "to_review" and lineId in active and lineId not in approved)
                for lineId in projectLineIds
            )
            matchingLineExists = matchingLineExists or any(
                (status == "approved" and sample.get("approved") is True)
                or (status == "to_review" and sample.get("approved") is not True)
                for sample in revoicedSamples
            ) or any(
                (status == "approved" and sample.get("approved_current") is True)
                or (status == "to_review" and sample.get("approved_current") is not True)
                for sample in sigilSamples
            )
            matchingLineExists = matchingLineExists or (
                status == "approved" and hasApprovedNamelessAudio
            ) or (status == "to_review" and hasNamelessAudio and not hasApprovedNamelessAudio)
        if not matchingLineExists:
            return False
    audioChoices = (
        (polishAudio, _sigilItemHasAudio(item, activeAudioIds)
         or bool((revoicedAudioByStrref or {}).get(int(item.get("strref", -1))))
         or bool((sigilAudioByStrref or {}).get(int(item.get("strref", -1)))) or (
            "player_response" in categories
            and int(item.get("strref", -1)) in (namelessGeneratedRefs or set())
        )),
        (enAudio, _catalogSourceHasAudio(sources.get("en"))),
        (en2Audio, not enSources and _catalogSourceHasAudio(sources.get("en2"))),
        (modAudio, _catalogSourceHasAudio(sources.get("en")) or (
            not enSources and _catalogSourceHasAudio(sources.get("en2"))
        )),
    )
    if any(value != "all" and hasAudio != (value == "has_audio") for value, hasAudio in audioChoices):
        return False
    if not folded:
        return True
    strref = str(item.get("strref", ""))
    if strrefQuery.isdecimal() and strrefQuery == strref:
        return True
    textParts = [
        item.get("english_game_text", ""), item.get("project_language_game_text", ""),
        _sigilCatalogStateValue(state or {}, "sigil_text_overrides", item, ""),
    ]
    context = item.get("contexts") if isinstance(item.get("contexts"), dict) else {}
    textParts.extend(context.get("npc_dialogues", []) if isinstance(context.get("npc_dialogues"), list) else [])
    characterNameContexts = context.get("character_names", [])
    if isinstance(characterNameContexts, list):
        textParts.extend(
            str(value)
            for row in characterNameContexts if isinstance(row, dict)
            for value in (row.get("character_name"), row.get("cre_resref"), row.get("dialog_resref"))
            if value
        )
    playerContexts = context.get("player_responses", [])
    if isinstance(playerContexts, list):
        textParts.extend(str(value) for value in playerContexts)
    sourceRows = [*enSources, *en2Sources]
    textParts.extend(source[field] for source in sourceRows if isinstance(source, dict)
                     for field in ("resref", "speaker_name", "text") if source.get(field))
    itemContexts = context.get("item_descriptions", [])
    if isinstance(itemContexts, list):
        textParts.extend(f"{row.get('resref', '')} {row.get('kind', '')}" for row in itemContexts if isinstance(row, dict))
    spellContexts = context.get("spell_descriptions", [])
    if isinstance(spellContexts, list):
        textParts.extend(f"{row.get('resref', '')} {row.get('kind', '')}" for row in spellContexts if isinstance(row, dict))
    journalContexts = context.get("journal_entries", [])
    if isinstance(journalContexts, list):
        textParts.extend(f"{row.get('resref', '')} {row.get('kind', '')}" for row in journalContexts if isinstance(row, dict))
    examineContexts = context.get("examine_regions", [])
    if isinstance(examineContexts, list):
        textParts.extend(
            f"{row.get('resref', '')} {row.get('region_name', '')} examine"
            for row in examineContexts if isinstance(row, dict)
        )
    textParts.extend(speaker["speaker_name"] for speaker in _sigilItemSpeakers(item))
    searchable = " ".join(str(part) for part in textParts if part).casefold()
    return folded in searchable


def _sigilSourceMatch(enSources: list[Any], en2Sources: list[Any]) -> str:
    enTexts = {revoiced_coverage.normalized_text(str(row.get("text") or "")) for row in enSources if isinstance(row, dict)}
    en2Texts = {revoiced_coverage.normalized_text(str(row.get("text") or "")) for row in en2Sources if isinstance(row, dict)}
    enTexts.discard("")
    en2Texts.discard("")
    if not enTexts:
        return "en2_only" if en2Texts else "none"
    if not en2Texts:
        return "en_only"
    return "both_equal" if enTexts == en2Texts else "both_different"


def _sigilLineHasVoiceStructure(line: dict[str, Any], state: dict[str, Any], wanted: str) -> bool:
    text = effective_polish_text(line, state)
    segments = line_voice_segments(line, text)
    hasNarrator = any(segment.get("role") == "narrator" for segment in segments)
    hasCharacter = any(segment.get("role") == "character" for segment in segments)
    return {"mixed": hasNarrator and hasCharacter, "narrator": hasNarrator and not hasCharacter,
            "character": hasCharacter and not hasNarrator}.get(wanted, False)


def _sigilEligibleLineIds(
    item: dict[str, Any], category: str, speakerId: str, polishAudio: str, status: str,
    voiceStructure: str, contentType: str, state: dict[str, Any], activeAudioIds: set[str],
    approvedIds: set[str],
) -> list[str]:
    if contentType != "all":
        return []
    sourceData = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    lineIds = sourceData.get("project_polish_line_ids", [])
    if not isinstance(lineIds, list):
        return []
    eligible = []
    characterGroups = {"companions", "key_npcs", "side_npcs", "minor_npcs"}
    nonDialogueCategories = {"item_description", "unclassified", "empty", "journal", "quest", "examine",
                             "biography", "bestiary", "character_help", "character_name", "item", "spell", "other"}
    for rawLineId in lineIds:
        lineId = str(rawLineId)
        line = LINE_BY_ID.get(lineId)
        if not line:
            continue
        isPlayer = line.get("speaker_id") == NAMELESS_PROFILE_ID
        lineGroup = str(line.get("group_id") or "")
        if category in nonDialogueCategories:
            continue
        if category == "player_response" and not isPlayer:
            continue
        if category == "npc_dialogue" and isPlayer:
            continue
        if category in characterGroups and lineGroup != category:
            continue
        if speakerId and str(line.get("speaker_id") or "") != speakerId:
            continue
        hasAudio = lineId in activeAudioIds
        isApproved = lineId in approvedIds
        if polishAudio != "all" and hasAudio != (polishAudio == "has_audio"):
            continue
        if status == "missing_audio" and hasAudio:
            continue
        if status == "approved" and not isApproved:
            continue
        if status == "to_review" and (not hasAudio or isApproved):
            continue
        if voiceStructure != "all" and not _sigilLineHasVoiceStructure(line, state, voiceStructure):
            continue
        eligible.append(lineId)
    return list(dict.fromkeys(eligible))


def _sigilManagedItem(
    item: dict[str, Any], state: dict[str, Any], customCategory: str | None,
    hybridRecords: dict[str, Any] | None = None,
) -> dict[str, Any]:
    categories = _sigilEffectiveCategories(item, customCategory)
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    lineIds = sources.get("project_polish_line_ids") if isinstance(sources.get("project_polish_line_ids"), list) else []
    managedLines = []
    for lineId in lineIds:
        line = LINE_BY_ID.get(str(lineId))
        if not line:
            continue
        viewed = line_view(line, state, hybrid_records=hybridRecords)
        managedLines.append({key: viewed.get(key) for key in (
            "id", "speaker_id", "speaker_name", "polish_text", "polish_text_missing", "status",
            "reviewable_audio", "generated_audio_url", "excluded", "silent_audio", "dubbing_protected",
            "voice_segments", "inline_voice_markup_supported", "strref", "original_audio_url",
            "original_dubbing", "replace_original", "hybrid_dubbing", "canonical_speaker_id",
        )})
    enSources = sources.get("en") if isinstance(sources.get("en"), list) else []
    en2Sources = sources.get("en2") if isinstance(sources.get("en2"), list) else []
    return {
        **item,
        "sources": {
            **sources,
            "en": _sigilSourceAudioRows("en", enSources, False),
            "en2": _sigilSourceAudioRows("en2", en2Sources, bool(enSources and en2Sources)),
        },
        "categories": categories,
        "custom_category": customCategory,
        "speakers": _sigilItemSpeakers(item),
        "managed_lines": managedLines,
        "source_match": _sigilSourceMatch(enSources, en2Sources),
        "source_game_text_match": {
            "en": _sigilSourceGameTextMatch(item.get("english_game_text"), enSources),
            "en2": _sigilSourceGameTextMatch(item.get("english_game_text"), en2Sources),
        },
        "en2_audio_ignored": bool(enSources and en2Sources),
    }


def _sigilSourceGameTextMatch(gameText: Any, sourceRows: list[Any]) -> bool | None:
    gameTextKey = revoiced_coverage.normalized_text(str(gameText or ""))
    sourceTextKeys = [
        revoiced_coverage.normalized_text(str(row.get("text") or ""))
        for row in sourceRows if isinstance(row, dict)
    ]
    sourceTextKeys = [textKey for textKey in sourceTextKeys if textKey]
    if not gameTextKey or not sourceTextKeys:
        return None
    return all(textKey == gameTextKey for textKey in sourceTextKeys)


def _sigilSourceAudioRows(source: str, rows: list[dict[str, Any]], ignored: bool) -> list[dict[str, Any]]:
    return [
        {
            **row,
            "audio_ignored": ignored,
            "audio_url": (
                f"/api/sigil/catalog/source-audio/{source}?path={quote(str(row['audio']['relative_path']), safe='/')}"
                if not ignored and isinstance(row.get("audio"), dict)
                and row["audio"].get("exists") and row["audio"].get("relative_path")
                else None
            ),
        }
        for row in rows
    ]


@app.post("/api/sigil/catalog/categories")
def setSigilCatalogCategory(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    strref = payload.get("strref")
    category = payload.get("category")
    allowedCategories = {"journal", "quest", "examine", "biography", "bestiary", "character_help", "item", "spell", "other", "unclassified"}
    catalogItem = next((item for item in _readSigilCatalog().get("items", []) if item.get("strref") == strref), None)
    if isinstance(strref, bool) or not isinstance(strref, int) or catalogItem is None:
        raise HTTPException(status_code=400, detail="Nieprawidłowy STRREF.")
    if category is not None and (not isinstance(category, str) or category not in allowedCategories):
        raise HTTPException(status_code=400, detail="Nieznany typ tekstu katalogu.")

    def updateCategory(current: dict[str, Any]) -> dict[str, Any]:
        categories = _sigilUpdatedContentMap(current, "sigil_categories", catalogItem, category, remove=category is None)
        return {**current, "sigil_categories": categories}

    updated = update_state(updateCategory)
    return {"strref": strref, "category": _sigilCatalogStateValue(updated, "sigil_categories", catalogItem)}


SIGIL_GENERATABLE_CATEGORIES = frozenset({
    "npc_dialogue", "item_description", "journal", "quest", "examine", "biography", "bestiary", "character_help", "spell",
    "item", "character_name", "ui_reference", "unclassified", "other",
})


def _sigilCatalogContentEligible(item: dict[str, Any], state: dict[str, Any]) -> bool:
    if _sigilCatalogIsTestContent(item):
        return False
    polishText = str(_sigilCatalogStateValue(
        state, "sigil_text_overrides", item, str(item.get("project_language_game_text") or ""),
    ))
    customCategory = _sigilCatalogCategoryOverride(item, state)
    if not has_polish_text(polishText):
        return False
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    projectLines = sources.get("project_polish_line_ids") if isinstance(sources.get("project_polish_line_ids"), list) else []
    if projectLines:
        return False
    categories = _sigilEffectiveCategories(item, customCategory)
    if not any(category in SIGIL_GENERATABLE_CATEGORIES for category in categories):
        return False
    return True


def _sigilCatalogNpcVoiceRoute(item: dict[str, Any]) -> str:
    contexts = item.get("contexts") if isinstance(item.get("contexts"), dict) else {}
    owner_rows = contexts.get("npc_dialogue_owners") if isinstance(contexts.get("npc_dialogue_owners"), list) else []
    candidates = [
        candidate
        for owner in owner_rows if isinstance(owner, dict)
        for candidate in (owner.get("candidates") if isinstance(owner.get("candidates"), list) else [])
        if isinstance(candidate, dict)
    ]
    direct_ids = {
        str(candidate.get("cre_resref") or "").strip().casefold()
        for candidate in candidates
        if str(candidate.get("cre_resref") or "").strip().casefold() in CHARACTER_BY_ID
    }
    if len(direct_ids) == 1:
        return next(iter(direct_ids))
    aliases = {
        "bezimienny": NAMELESS_PROFILE_ID, "namelessone": NAMELESS_PROFILE_ID,
        "morte": "morte", "anna": "annah", "annah": "annah", "dakkon": "dakkon",
        "nieslawa": "grace", "niesawa": "grace", "fallfromgrace": "grace", "ignus": "ignus",
        "nordom": "nordom", "vhailor": "vhail", "vhail": "vhail",
    }
    names = {
        re.sub(r"[^a-z0-9]", "", str(candidate.get("name") or "").casefold())
        for candidate in candidates
        if str(candidate.get("name") or "").strip()
    }
    area_actors = contexts.get("area_actor_contexts") if isinstance(contexts.get("area_actor_contexts"), list) else []
    names.update(
        re.sub(r"[^a-z0-9]", "", str(row.get("actor_name") or "").casefold())
        for row in area_actors
        if isinstance(row, dict) and str(row.get("actor_name") or "").strip()
    )
    routes = {aliases[name] for name in names if name in aliases}
    return next(iter(routes)) if len(routes) == 1 else ""


def _sigilCatalogDefaultVoiceRoute(item: dict[str, Any], state: dict[str, Any]) -> str:
    categories = _sigilEffectiveCategories(
        item, _sigilCatalogCategoryOverride(item, state),
    )
    if "npc_dialogue" in categories:
        return _sigilCatalogNpcVoiceRoute(item)
    category = _sigilCatalogReadAloudCategory(item, state)
    if category in {"journal", "quest"}:
        return NAMELESS_PROFILE_ID
    if category == "biography":
        speakers = {
            "namelessone": NAMELESS_PROFILE_ID, "morte": "morte", "annah": "annah",
            "dakkon": "dakkon", "fallfromgrace": "grace", "ignus": "ignus",
            "nordom": "nordom", "vhailor": "vhail",
        }
        contexts = item.get("contexts", {}).get("biographies", [])
        name = next((re.sub(r"[^a-z0-9]", "", str(context.get("character_name") or "").casefold()) for context in contexts
                     if isinstance(context, dict) and context.get("character_name")), "")
        if int(item.get("strref", -1)) == 38787 and not name:
            name = "namelessone"
        return speakers.get(name, "")
    return "narrator" if category in REVOICED_READ_ALOUD_CATEGORIES else ""


def _sigilCatalogResolvedVoiceRoute(item: dict[str, Any], state: dict[str, Any]) -> str:
    saved = _sigilCatalogStateValue(state, "sigil_voice_routes", item, "")
    resolved = saved if valid_voice_profile_id(saved) else _sigilCatalogDefaultVoiceRoute(item, state)
    return resolved if valid_voice_profile_id(resolved) else ""


def _sigilCatalogGenerationSkipReason(item: dict[str, Any] | None, state: dict[str, Any]) -> str:
    if item is None:
        return "Nie znaleziono wpisu w katalogu."
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    project_lines = sources.get("project_polish_line_ids") if isinstance(sources.get("project_polish_line_ids"), list) else []
    if project_lines:
        return "Wpis ma powiązaną kwestię projektu; audio generuje się przy tej kwestii."
    text = _sigilCatalogStateValue(
        state, "sigil_text_overrides", item, str(item.get("project_language_game_text") or ""),
    )
    if not has_polish_text(str(text or "")):
        return "Brak polskiego tekstu do wygenerowania."
    custom_category = _sigilCatalogStateValue(state, "sigil_categories", item)
    categories = _sigilEffectiveCategories(item, custom_category)
    if not any(category in SIGIL_GENERATABLE_CATEGORIES for category in categories):
        return "Kategoria wpisu nie obsługuje generowania audio."
    if not _sigilCatalogResolvedVoiceRoute(item, state):
        return "Nie rozpoznano profilu głosu dla tego wpisu."
    return "Wpis nie kwalifikuje się do generowania audio."


def _sigilCatalogGenerationItem(
    strref: int, state: dict[str, Any] | None = None, *, requirePolishText: bool = True,
) -> dict[str, Any]:
    item = next((row for row in _readSigilCatalog().get("items", []) if row.get("strref") == strref), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono wpisu katalogu Sigil.")
    currentState = state if state is not None else state_snapshot()
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    projectLines = sources.get("project_polish_line_ids") if isinstance(sources.get("project_polish_line_ids"), list) else []
    if projectLines:
        raise HTTPException(status_code=409, detail="Ten wpis ma kwestie projektu. Zarządzaj audio przy powiązanej kwestii.")
    if _sigilCatalogIsTestContent(item):
        raise HTTPException(status_code=409, detail="Wpis testowy nie może trafić do generowania audio.")
    if not _gameCatalogItemHasUsableText(item):
        raise HTTPException(status_code=409, detail="Wpis nie zawiera tekstu EN ani PL z gry.")
    if requirePolishText and not _sigilCatalogContentEligible(item, currentState):
        raise HTTPException(status_code=409, detail="Najpierw przypisz wpis do obsługiwanej kategorii treści.")
    return item


@app.put("/api/sigil/catalog/{strref}/polish-text")
def saveSigilCatalogPolishText(strref: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if strref < 0 or strref > 0xFFFFFF:
        raise HTTPException(status_code=400, detail="Nieprawidłowy STRREF.")
    item = _sigilCatalogGenerationItem(strref, requirePolishText=False)
    text = payload.get("text")
    if not isinstance(text, str):
        raise HTTPException(status_code=400, detail="Polski tekst ma nieprawidłowy format.")
    cleaned = text.strip()
    sourceText = str(item.get("project_language_game_text") or "")
    stateKey = _sigilCatalogStateKey(item)

    def updateText(current: dict[str, Any]) -> dict[str, Any]:
        nextOverrides = _sigilUpdatedContentMap(
            current, "sigil_text_overrides", item, cleaned,
            remove=not cleaned or cleaned == sourceText,
        )
        return {**current, "sigil_text_overrides": nextOverrides}

    updated = update_state(updateText)
    effectiveText = _sigilCatalogStateValue(updated, "sigil_text_overrides", item, sourceText)
    return {"strref": strref, "text": effectiveText, "overridden": stateKey in updated.get("sigil_text_overrides", {})}


@app.put("/api/sigil/catalog/{strref}/voice-route")
def setSigilCatalogVoiceRoute(strref: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    item = _sigilCatalogGenerationItem(strref)
    speakerId = payload.get("speaker_id")
    if not isinstance(speakerId, str) or not valid_voice_profile_id(speakerId):
        raise HTTPException(status_code=400, detail="Wybierz prawidłowy profil głosu.")
    update_state(lambda current: {
        **current,
        "sigil_voice_routes": _sigilUpdatedContentMap(current, "sigil_voice_routes", item, speakerId),
    })
    return {"strref": strref, "speaker_id": speakerId}


@app.put("/api/sigil/catalog/voice-route/bulk")
def setSigilCatalogVoiceRouteBulk(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    strrefs = payload.get("strrefs")
    speakerId = payload.get("speaker_id")
    if not isinstance(strrefs, list) or not strrefs or len(strrefs) > 20000:
        raise HTTPException(status_code=400, detail="Wybierz od 1 do 20 000 wpisów katalogu do przypisania głosu.")
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in strrefs):
        raise HTTPException(status_code=400, detail="Lista zawiera nieprawidłowy STRREF.")
    if not isinstance(speakerId, str) or not valid_voice_profile_id(speakerId):
        raise HTTPException(status_code=400, detail="Wybierz prawidłowy profil głosu.")

    items = {
        int(item["strref"]): item
        for item in _readSigilCatalog().get("items", [])
        if isinstance(item.get("strref"), int)
    }
    selected = list(dict.fromkeys(strrefs))
    currentState = state_snapshot()
    assignableItems = [
        items[strref] for strref in selected
        if strref in items
        and _sigilCatalogContentEligible(items[strref], currentState)
        and "player_response" not in _sigilEffectiveCategories(
            items[strref], _sigilCatalogStateValue(currentState, "sigil_categories", items[strref])
        )
        and _sigilCatalogReadAloudCategory(items[strref], currentState) in REVOICED_READ_ALOUD_CATEGORIES
    ]
    assignments = {_sigilCatalogStateKey(item): speakerId for item in assignableItems}
    legacyKeys = {
        str(int(item["strref"])) for item in assignableItems
        if _sigilCatalogStateKey(item) != str(int(item["strref"]))
    }

    def assign_routes(current: dict[str, Any]) -> dict[str, Any]:
        existingRoutes = current.get("sigil_voice_routes", {})
        retainedRoutes = {
            key: value for key, value in existingRoutes.items()
            if key not in legacyKeys
        } if isinstance(existingRoutes, dict) else {}
        return {**current, "sigil_voice_routes": {**retainedRoutes, **assignments}}

    if assignableItems:
        update_state(assign_routes)
    assignedStrrefs = {int(item["strref"]) for item in assignableItems}
    skipped = [
        {
            "strref": strref,
            "reason": (
                "odpowiedzi Bezimiennego obsługuje osobny panel"
                if strref in items and "player_response" in _sigilEffectiveCategories(
                    items[strref], _sigilCatalogStateValue(currentState, "sigil_categories", items[strref])
                )
                else "wpis nie ma generowalnego tekstu lub obsługiwanego typu odczytu"
            ),
        }
        for strref in selected if strref not in assignedStrrefs
    ]
    return {"speaker_id": speakerId, "updated": len(assignableItems), "skipped": skipped}


@app.get("/api/sigil/catalog/read-aloud/missing")
def getMissingSigilCatalogReadAloud() -> dict[str, Any]:
    state = state_snapshot()
    rows = canonical_package_lines()
    revoicedSelected, _ = revoiced_package_audio_selection(state, rows)
    candidates = sigil_catalog_read_aloud_candidate_refs(state, rows, revoicedSelected)
    readyItems = sigil_catalog_package_audio_selection(state, rows, revoicedSelected)
    readyRefs = {int(item["strref"]) for item in readyItems}
    missingRefs = sorted(candidates - readyRefs)
    itemsByRef = {
        int(item["strref"]): item for item in _readSigilCatalog().get("items", [])
        if isinstance(item.get("strref"), int)
    }
    byCategory = Counter(
        _sigilCatalogReadAloudCategory(itemsByRef[strref], state)
        for strref in missingRefs if strref in itemsByRef
    )
    return {
        "total": len(missingRefs),
        "strrefs": missingRefs,
        "by_category": dict(byCategory),
    }


@app.post("/api/sigil/catalog/voice-route/defaults")
def setSigilCatalogDefaultVoiceRoutes() -> dict[str, Any]:
    currentState = state_snapshot()
    catalogItems = {
        int(item["strref"]): item
        for item in _readSigilCatalog().get("items", [])
        if isinstance(item.get("strref"), int)
    }
    candidateRefs = sigil_catalog_read_aloud_candidate_refs(currentState, canonical_package_lines(), [])
    routes = currentState.get("sigil_voice_routes", {})
    assignments: dict[str, str] = {}
    updatedRefs: set[int] = set()
    preserved = 0
    skipped: list[dict[str, Any]] = []
    for strref in sorted(candidateRefs):
        item = catalogItems.get(strref)
        if item is None:
            skipped.append({"strref": strref, "reason": "wpis zniknął z katalogu"})
            continue
        existingRoute = _sigilCatalogStateValue(currentState, "sigil_voice_routes", item, "")
        if valid_voice_profile_id(existingRoute):
            preserved += 1
            continue
        speakerId = _sigilCatalogDefaultVoiceRoute(item, currentState)
        if not valid_voice_profile_id(speakerId):
            skipped.append({"strref": strref, "reason": "domyślny profil głosu nie istnieje"})
            continue
        assignments[_sigilCatalogStateKey(item)] = speakerId
        updatedRefs.add(strref)

    # Journal text is read aloud as the Nameless One, regardless of EN/EN2 source.
    for strref, item in catalogItems.items():
        if _sigilCatalogReadAloudCategory(item, currentState) != "journal":
            continue
        if _sigilCatalogStateValue(currentState, "sigil_voice_routes", item, "") != NAMELESS_PROFILE_ID:
            assignments[_sigilCatalogStateKey(item)] = NAMELESS_PROFILE_ID
            updatedRefs.add(strref)

    if assignments:
        def applyDefaults(current: dict[str, Any]) -> dict[str, Any]:
            existingRoutes = current.get("sigil_voice_routes", {})
            currentRoutes = existingRoutes if isinstance(existingRoutes, dict) else {}
            return {
                **current,
                "sigil_voice_routes": {**currentRoutes, **assignments},
            }

        update_state(applyDefaults)
    bySpeaker = Counter(assignments.values())
    return {
        "updated": len(updatedRefs),
        "updated_revoiced": 0,
        "preserved": preserved,
        "by_speaker": dict(bySpeaker),
        "skipped": skipped,
    }


@app.put("/api/sigil/catalog/{strref}/acting-direction")
def saveSigilCatalogActingDirection(strref: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    item = _sigilCatalogGenerationItem(strref)
    speakerId = payload.get("speaker_id")
    text = payload.get("text")
    intent = payload.get("intent", "neutral")
    delivery = payload.get("delivery", "neutral")
    customInstruction = payload.get("custom_instruction", "")
    if not isinstance(speakerId, str) or not valid_voice_profile_id(speakerId):
        raise HTTPException(status_code=400, detail="Wybierz prawidłowy profil głosu.")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(status_code=400, detail="Wpisz polski tekst.")
    if not isinstance(intent, str) or intent not in ACTING_INTENTS:
        raise HTTPException(status_code=400, detail="Nieznana intencja wypowiedzi.")
    if not isinstance(delivery, str) or delivery not in ACTING_DELIVERIES:
        raise HTTPException(status_code=400, detail="Nieznany sposób mówienia.")
    if not isinstance(customInstruction, str) or len(customInstruction) > MAX_ACTING_INSTRUCTION:
        raise HTTPException(status_code=400, detail=f"Własna instrukcja może mieć maksymalnie {MAX_ACTING_INSTRUCTION} znaków.")
    cleaned = text.strip()
    sourceText = str(item.get("project_language_game_text") or "")
    direction = {
        "speaker_id": speakerId, "text_sha256": text_hash(cleaned), "intent": intent,
        "delivery": delivery, "custom_instruction": customInstruction.strip(),
    }
    shouldRemove = intent == "neutral" and delivery == "neutral" and not customInstruction.strip()

    def transform(current: dict[str, Any]) -> dict[str, Any]:
        nextOverrides = _sigilUpdatedContentMap(
            current, "sigil_text_overrides", item, cleaned,
            remove=not cleaned or cleaned == sourceText,
        )
        directions = _sigilUpdatedContentMap(
            current, "sigil_acting_directions", item, direction, remove=shouldRemove,
        )
        return {
            **current, "sigil_text_overrides": nextOverrides,
            "sigil_voice_routes": _sigilUpdatedContentMap(current, "sigil_voice_routes", item, speakerId),
            "sigil_acting_directions": directions,
        }

    update_state(transform)
    return {"strref": strref, "speaker_id": speakerId, "text_sha256": direction["text_sha256"], "direction": None if shouldRemove else direction}


@app.post("/api/sigil/catalog/{strref}/polish-audio")
def generateSigilCatalogPolishAudio(strref: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    item = _sigilCatalogGenerationItem(strref)
    speakerId = payload.get("speaker_id")
    text = payload.get("text")
    if not isinstance(speakerId, str) or not valid_voice_profile_id(speakerId):
        raise HTTPException(status_code=400, detail="Wybierz prawidłowy profil głosu.")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(status_code=400, detail="Wpisz polski tekst.")
    cleaned = text.strip()
    if not has_polish_text(cleaned):
        raise HTTPException(status_code=400, detail="Tekst do audio nie może być placeholderem.")
    sourceText = str(item.get("project_language_game_text") or "")
    def save_generation_request(current: dict[str, Any]) -> dict[str, Any]:
        next_text_overrides = _sigilUpdatedContentMap(
            current, "sigil_text_overrides", item, cleaned,
            remove=cleaned == sourceText,
        )
        return {
            **current,
            "sigil_text_overrides": next_text_overrides,
            "sigil_voice_routes": _sigilUpdatedContentMap(current, "sigil_voice_routes", item, speakerId),
        }

    return _enqueue_sigil_catalog_content_job([strref], save_generation_request)


@app.post("/api/sigil/catalog/polish-audio/bulk")
def generateSigilCatalogPolishAudioBulk(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    strrefs = payload.get("strrefs")
    rawOverrides = payload.get("overrides", {})
    if not isinstance(strrefs, list) or not strrefs:
        raise HTTPException(status_code=400, detail="Zaznacz co najmniej jeden wpis katalogu do generowania.")
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in strrefs):
        raise HTTPException(status_code=400, detail="Lista zawiera nieprawidłowy STRREF.")
    if not isinstance(rawOverrides, dict):
        raise HTTPException(status_code=400, detail="Ustawienia zaznaczonych wpisów mają nieprawidłowy format.")
    selectedRefs = list(dict.fromkeys(strrefs))
    catalogItems = {
        int(item["strref"]): item for item in _readSigilCatalog().get("items", [])
        if isinstance(item.get("strref"), int)
    }
    catalogRefs = set(catalogItems)
    if any(strref not in catalogRefs for strref in selectedRefs):
        raise HTTPException(status_code=400, detail="Zaznaczenie zawiera wpis spoza katalogu Sigil.")
    overrides: dict[int, tuple[str, str]] = {}
    for key, value in rawOverrides.items():
        try:
            strref = int(key)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Ustawienia zawierają nieprawidłowy STRREF.") from None
        if strref not in selectedRefs or not isinstance(value, dict):
            raise HTTPException(status_code=400, detail=f"Nieprawidłowe ustawienia STRREF {strref}.")
        text = value.get("text")
        speakerId = value.get("speaker_id")
        if not isinstance(text, str) or not has_polish_text(text.strip()):
            raise HTTPException(status_code=400, detail=f"STRREF {strref}: wpisz polski tekst przed generowaniem.")
        if not isinstance(speakerId, str) or not valid_voice_profile_id(speakerId):
            raise HTTPException(status_code=400, detail=f"STRREF {strref}: wybierz prawidłowy profil głosu.")
        overrides[strref] = (text.strip(), speakerId)
    currentState = state_snapshot()
    defaultRoutes: dict[str, str] = {}
    for strref in selectedRefs:
        item = catalogItems[strref]
        if not _sigilCatalogContentEligible(item, currentState):
            continue
        if valid_voice_profile_id(_sigilCatalogStateValue(
            currentState, "sigil_voice_routes", item, "",
        )):
            continue
        route = _sigilCatalogDefaultVoiceRoute(item, currentState)
        if valid_voice_profile_id(route):
            defaultRoutes[_sigilCatalogStateKey(item)] = route

    def assign_visible_defaults(state: dict[str, Any]) -> dict[str, Any]:
        existing = state.get("sigil_voice_routes", {})
        routes = existing if isinstance(existing, dict) else {}
        textOverrides = state.get("sigil_text_overrides", {})
        textOverrides = textOverrides if isinstance(textOverrides, dict) else {}
        nextRoutes = {**routes, **defaultRoutes}
        nextTextOverrides = dict(textOverrides)
        for strref, (text, speakerId) in overrides.items():
            item = catalogItems[strref]
            updateState = {"sigil_text_overrides": nextTextOverrides, "sigil_voice_routes": nextRoutes}
            nextTextOverrides = _sigilUpdatedContentMap(
                updateState, "sigil_text_overrides", item, text,
                remove=text == str(item.get("project_language_game_text") or ""),
            )
            nextRoutes = _sigilUpdatedContentMap(updateState, "sigil_voice_routes", item, speakerId)
        return {**state, "sigil_text_overrides": nextTextOverrides, "sigil_voice_routes": nextRoutes}

    return _enqueue_sigil_catalog_content_job(selectedRefs, assign_visible_defaults)


def _enqueue_sigil_catalog_content_job(
    strrefs: list[int], state_update: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return _enqueue_sigil_generation_job(
        "sigil_catalog", len(strrefs), run_sigil_catalog_content_generation,
        lambda job_id, generation_state, cancel_event: (job_id, strrefs, generation_state, cancel_event),
        state_update,
        lambda state: _sigil_catalog_recovery_payload(strrefs, state),
    )


def _sigil_catalog_recovery_payload(strrefs: list[int], state: dict[str, Any]) -> dict[str, Any]:
    selectedRefs = {str(strref) for strref in strrefs}
    catalogItems = _readSigilCatalog().get("items", [])
    keys = selectedRefs | {
        _sigilCatalogStateKey(item)
        for item in catalogItems
        if isinstance(item.get("strref"), int) and str(int(item["strref"])) in selectedRefs
    }
    fields = ("sigil_categories", "sigil_text_overrides", "sigil_voice_routes", "sigil_acting_directions")
    return {
        "strrefs": strrefs.copy(),
        "generation_state": {
            field: {
                key: copy.deepcopy(value)
                for key, value in state.get(field, {}).items()
                if key in keys
            }
            for field in fields
        },
    }


def _generate_sigil_catalog_w4a8_batch(
    entries: list[tuple[dict[str, Any], str, str, dict[str, Any] | None]],
    generation_state: dict[str, Any], cancel_event: threading.Event,
    progress_callback: Callable[[int, int], None],
) -> list[dict[str, Any]]:
    if not GENERATION_LOCK.acquire(blocking=False):
        raise RuntimeError("Silnik audio jest zajęty.")
    task_started_at = perf_counter()
    try:
        model = load_selected_engine()
        if not isinstance(model, Drama3W4A8Adapter):
            raise RuntimeError("Batch katalogu wymaga aktywnego silnika Drama 3 W4A8.")
        speaker_ids = {speaker_id for _item, speaker_id, _text, _direction in entries}
        prepared_state = generation_state
        for speaker_id in sorted(speaker_ids):
            updated_state = ensure_voice_transcript(speaker_id, prepared_state)
            profile = updated_state.get("voice_profiles", {}).get(speaker_id)
            if isinstance(profile, dict):
                prepared_state = {
                    **prepared_state,
                    "voice_profiles": {**prepared_state.get("voice_profiles", {}), speaker_id: profile},
                }

        line_ids = [f"sigil-catalog-{int(item['strref'])}" for item, _speaker, _text, _direction in entries]
        lines = [
            {"id": line_id, "strref": int(item["strref"]), "speaker_name": speaker_id}
            for line_id, (item, speaker_id, _text, _direction) in zip(line_ids, entries, strict=True)
        ]
        segments_by_line = {
            line_id: [{
                "line_id": line_id,
                "segment_index": 0,
                "speaker_id": speaker_id,
                "text": text_value,
                **({"source_acting_cue": direction} if direction else {}),
            }]
            for line_id, (_item, speaker_id, text_value, direction) in zip(line_ids, entries, strict=True)
        }
        with ExitStack() as references, tempfile.TemporaryDirectory(prefix="sigil-w4a8-refs-") as cache_dir:
            @lru_cache(maxsize=None)
            def game_reference(key: str, archive: Path) -> Path:
                return references.enter_context(
                    synthesis_reference({"kind": "game_pl", "game_resref": key}, archive)
                )

            requests = _w4a8_generation_requests(
                lines, segments_by_line, prepared_state, model, game_reference, Path(cache_dir),
            )
            generation_started_at = perf_counter()
            outputs = model.generate_batch(requests, cancel_event=cancel_event, progress_callback=progress_callback)

        generation_elapsed = max(perf_counter() - generation_started_at, 0.001)
        task_duration_per_line = max(perf_counter() - task_started_at, 0.001) / max(1, len(entries))
        duration_per_line = generation_elapsed / max(1, len(entries))
        generated = []
        for line_id, (item, speaker_id, text_value, direction) in zip(line_ids, entries, strict=True):
            audio = outputs.get(line_id)
            if audio is None:
                raise RuntimeError(f"Batch W4A8 nie zwrócił audio dla STRREF {item['strref']}.")
            finished_audio = finish_generated_audio(audio, model.sample_rate)
            sample_id = uuid.uuid4().hex
            destination = VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav"
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(destination.stem + ".tmp.wav")
            try:
                sf.write(temporary, finished_audio, model.sample_rate, subtype="PCM_16", format="WAV")
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
            profile, _reference_path, _source = profile_reference(speaker_id, prepared_state)
            controls = voice_controls_for_speaker(
                speaker_id, normalized_voice_controls({}, profile.get("controls") if profile else None),
            )
            sample = {
                "id": sample_id, "text": text_value, "language": "pl", "engine_id": model.engine_id,
                "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "controls": controls, "preview": False, "generation_seconds": round(duration_per_line, 1),
                "purpose": "sigil-catalog-polish", "sigil_catalog_strref": int(item["strref"]),
                "sigil_catalog_content_id": _sigilCatalogStateKey(item), "text_sha256": text_hash(text_value),
                **({"acting_direction": direction} if direction else {}),
            }
            update_state(lambda current, speaker=speaker_id, row=sample: {
                **current,
                "voice_samples": {
                    **current["voice_samples"],
                    speaker: [*current["voice_samples"].get(speaker, []), row],
                },
            })
            record_runtime_stats("sample", {
                "files": 1, "seconds": duration_per_line, "task_seconds": task_duration_per_line,
                "audio_seconds": len(finished_audio) / model.sample_rate, "calls": 1,
            }, model.engine_id)
            generated.append({"strref": int(item["strref"]), "sample_id": sample_id, "speaker_id": speaker_id})
        return generated
    finally:
        GENERATION_LOCK.release()


def _enqueue_sigil_generation_job(
    kind: str,
    total: int,
    worker: Callable[..., None],
    worker_arguments: Callable[[str, dict[str, Any], threading.Event], tuple[Any, ...]],
    state_update: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    recovery_factory: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    with LOCAL_MODEL_OPERATION_LOCK:
        if LOCAL_MODEL_INSTALL_MANAGER.snapshot().get("status") in ACTIVE_INSTALL_STATES:
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji modelu przed generowaniem.")
        with JOB_LOCK:
            with MODEL_STATE_LOCK:
                if MODEL_STATUS["status"] == "unloading":
                    raise HTTPException(status_code=409, detail="Model jest wyłączany. Spróbuj ponownie za chwilę.")
            if project_jobs_active():
                raise HTTPException(status_code=409, detail="Generowanie, konwersja lub kompilacja już trwa.")
            previous_state = state_snapshot() if state_update is not None else None
            applied_state = update_state(state_update) if state_update is not None else None
            generation_state = state_snapshot()
            job_id = uuid.uuid4().hex
            cancel_event = threading.Event()
            JOBS[job_id] = {
                "id": job_id, "kind": kind, "state": "queued", "total": total,
                "completed": 0, "failed": 0, "current": None, "errors": [], "generated": [],
                "skipped": [], "started_at": time(), "total_tokens": None, "completed_tokens": 0,
            }
            if recovery_factory is not None:
                SIGIL_JOB_RECOVERY[job_id] = {"kind": kind, "payload": recovery_factory(generation_state)}
                try:
                    _persist_sigil_generation_jobs_locked()
                except OSError as error:
                    JOBS.pop(job_id, None)
                    SIGIL_JOB_RECOVERY.pop(job_id, None)
                    if previous_state is not None and applied_state is not None:
                        try:
                            _rollback_state_update_if_unchanged(previous_state, applied_state)
                        except OSError:
                            LOGGER.exception("Nie udało się cofnąć korekty stanu po błędzie kolejki %s.", job_id)
                    LOGGER.exception("Nie udało się zapisać zadania Sigil %s.", job_id)
                    raise HTTPException(status_code=503, detail="Nie udało się zapisać kolejki generowania. Spróbuj ponownie.") from error
            CANCEL_EVENTS[job_id] = cancel_event
            thread = threading.Thread(
                target=worker,
                args=worker_arguments(job_id, generation_state, cancel_event), daemon=True,
            )
            thread.start()
    return {"job_id": job_id, "total": total, "kind": kind}


def _persist_sigil_generation_jobs_locked() -> None:
    sigil_ids = [job_id for job_id, job in JOBS.items() if str(job.get("kind", "")).startswith("sigil_")]
    active_ids = [job_id for job_id in sigil_ids if JOBS[job_id].get("state") in ACTIVE_GENERATION_STATES]
    retained_ids = active_ids + [job_id for job_id in sigil_ids if job_id not in active_ids][-SIGIL_JOB_HISTORY_LIMIT:]
    retained_set = set(retained_ids)
    for job_id in sigil_ids:
        if job_id not in retained_set:
            SIGIL_JOB_RECOVERY.pop(job_id, None)
    payload = {
        job_id: {"job": JOBS[job_id], "recovery": SIGIL_JOB_RECOVERY.get(job_id)}
        for job_id in retained_ids
    }
    SIGIL_GENERATION_JOBS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = SIGIL_GENERATION_JOBS_PATH.with_suffix(".tmp")
    temporary_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    temporary_path.replace(SIGIL_GENERATION_JOBS_PATH)


def _persist_sigil_generation_job_locked(job_id: str) -> None:
    if job_id in SIGIL_JOB_RECOVERY:
        try:
            _persist_sigil_generation_jobs_locked()
        except OSError:
            LOGGER.exception("Nie udało się utrwalić postępu zadania Sigil %s.", job_id)


def _saved_sigil_generation_sample(
    state: dict[str, Any], purpose: str, strref: int, speaker_id: str, text: str,
    catalog_content_id: str | None = None,
) -> dict[str, Any] | None:
    strref_key = "sigil_catalog_strref" if purpose == "sigil-catalog-polish" else "revoiced_strref"
    expected_hash = text_hash(text)
    samples = state.get("voice_samples", {}).get(speaker_id, [])
    return next((
        sample for sample in reversed(samples)
        if sample.get("purpose") == purpose
        and sample.get(strref_key) == strref
        and sample.get("text") == text
        and (purpose != "sigil-catalog-polish" or sample.get("text_sha256") == expected_hash)
        and (purpose != "sigil-catalog-polish" or catalog_content_id is None
             or sample.get("sigil_catalog_content_id") == catalog_content_id)
    ), None)


def _generate_sigil_catalog_content_sample(
    strref: int, speaker_id: str, text: str, direction: dict[str, Any] | None,
) -> dict[str, Any]:
    item = next((candidate for candidate in _readSigilCatalog().get("items", [])
                 if candidate.get("strref") == strref), None)
    if item is None:
        raise ValueError(f"STRREF {strref}: wpis katalogu nie jest dostępny do generowania.")
    saved_sample = _saved_sigil_generation_sample(
        state_snapshot(), "sigil-catalog-polish", strref, speaker_id, text,
        _sigilCatalogStateKey(item),
    )
    if saved_sample:
        return {"id": saved_sample.get("id"), "speaker_id": speaker_id}
    return generate_voice_sample(speaker_id, {
        "text": text,
        "catalog_strref": strref,
        **({"performance_instruction": acting_instruction(direction), "acting_direction": direction} if direction else {}),
    })


def resume_sigil_generation_jobs() -> None:
    if not SIGIL_GENERATION_JOBS_PATH.is_file():
        return
    try:
        saved = json.loads(SIGIL_GENERATION_JOBS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        LOGGER.exception("Nie udało się odczytać zapisanych zadań Sigil.")
        return
    if not isinstance(saved, dict):
        LOGGER.error("Zapis zadań Sigil ma nieprawidłowy format.")
        return
    resumed: list[tuple[str, dict[str, Any], threading.Event]] = []
    with JOB_LOCK:
        for job_id, record in saved.items():
            if not isinstance(record, dict) or not isinstance(record.get("job"), dict):
                continue
            job = record["job"]
            recovery = record.get("recovery")
            if not str(job.get("kind", "")).startswith("sigil_"):
                continue
            if not isinstance(recovery, dict) or not isinstance(recovery.get("payload"), dict):
                JOBS[job_id] = job
                continue
            if job.get("state") in ACTIVE_GENERATION_STATES:
                if job.get("state") == "cancelling":
                    payload = recovery["payload"]
                    if job.get("kind") == "sigil_catalog":
                        scope = payload.get("strrefs", [])
                    elif job.get("kind") == "sigil_revoiced_batch":
                        scope = [
                            line.get("strref") for line in payload.get("lines", []) if isinstance(line, dict)
                        ] + [
                            item.get("strref") for item in payload.get("initial_skipped", []) if isinstance(item, dict)
                        ]
                    else:
                        scope = [payload.get("strref")]
                    accounted = {
                        item.get("strref") for item in (job.get("generated", []) + job.get("skipped", []))
                        if isinstance(item, dict)
                    }
                    pending = [value for value in scope if isinstance(value, int) and value not in accounted]
                    skipped = job.get("skipped", []) + [
                        {"strref": value, "reason": "przerwano przed wznowieniem aplikacji"}
                        for value in pending
                    ]
                    job = {
                        **job, "state": "cancelled", "current": None,
                        "completed": len(job.get("generated", [])) + len(skipped),
                        "failed": len(skipped), "skipped": skipped, "finished_at": time(),
                    }
                else:
                    job = {**job, "state": "queued", "current": None, "resumed_at": time()}
                    event = threading.Event()
                    resumed.append((job_id, job, event))
                    CANCEL_EVENTS[job_id] = event
            JOBS[job_id] = job
            SIGIL_JOB_RECOVERY[job_id] = recovery
        for job_id, job, event in resumed:
            recovery = SIGIL_JOB_RECOVERY[job_id]
            job_kind = job.get("kind")
            saved_payload = recovery["payload"]
            if job_kind == "sigil_catalog":
                strrefs = saved_payload.get("strrefs")
                generation_state = saved_payload.get("generation_state")
                if not isinstance(strrefs, list) or not isinstance(generation_state, dict):
                    JOBS[job_id] = {**job, "state": "failed", "errors": [{"message": "Nieprawidłowy zapis wznowienia katalogu."}], "finished_at": time()}
                    continue
                worker = run_sigil_catalog_content_generation
                arguments = (job_id, strrefs, generation_state, event)
            elif job_kind == "sigil_revoiced":
                strref = saved_payload.get("strref")
                speaker_id = saved_payload.get("speaker_id")
                text = saved_payload.get("text")
                if not isinstance(strref, int) or isinstance(strref, bool) or not isinstance(speaker_id, str) or not isinstance(text, str):
                    JOBS[job_id] = {**job, "state": "failed", "errors": [{"message": "Nieprawidłowy zapis wznowienia EN2."}], "finished_at": time()}
                    continue
                worker = run_sigil_revoiced_generation
                arguments = (job_id, strref, speaker_id, text, event)
            elif job_kind == "sigil_revoiced_batch":
                lines = saved_payload.get("lines")
                initial_skipped = saved_payload.get("initial_skipped")
                if (not isinstance(lines, list) or not isinstance(initial_skipped, list)
                        or any(not isinstance(line, dict) or not isinstance(line.get("strref"), int)
                               or isinstance(line.get("strref"), bool) or not isinstance(line.get("speaker_id"), str)
                               or not isinstance(line.get("text"), str) for line in lines)):
                    JOBS[job_id] = {**job, "state": "failed", "errors": [{"message": "Nieprawidłowy zapis wznowienia partii EN2."}], "finished_at": time()}
                    continue
                worker = run_sigil_revoiced_batch_generation
                arguments = (job_id, lines, initial_skipped, event)
            else:
                JOBS[job_id] = {**job, "state": "failed", "errors": [{"message": "Nieznany typ zadania Sigil."}], "finished_at": time()}
                continue
            threading.Thread(target=worker, args=arguments, daemon=True).start()
        _persist_sigil_generation_jobs_locked()


def run_sigil_catalog_content_generation(
    job_id: str, strrefs: list[int], generation_state: dict[str, Any], cancel_event: threading.Event,
) -> None:
    try:
        catalog = _readSigilCatalog()
    except Exception as error:
        LOGGER.exception("Nie udało się odczytać katalogu dla zadania %s.", job_id)
        with JOB_LOCK:
            if job_id in JOBS:
                JOBS[job_id] = {
                    **JOBS[job_id], "state": "failed", "failed": len(strrefs), "completed": len(strrefs),
                    "current": None, "errors": [{"message": str(error)[:240]}],
                    "skipped": [{"strref": value, "reason": str(error)[:240]} for value in strrefs],
                    "finished_at": time(),
                }
                _persist_sigil_generation_job_locked(job_id)
        return
    items = {int(item["strref"]): item for item in catalog.get("items", []) if isinstance(item.get("strref"), int)}
    generated: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    cancelled = False
    with JOB_LOCK:
        if job_id not in JOBS:
            return
        JOBS[job_id] = {**JOBS[job_id], "state": "running"}
        generated = copy.deepcopy(JOBS[job_id].get("generated", []))
        skipped = copy.deepcopy(JOBS[job_id].get("skipped", []))
        accounted = {int(item["strref"]) for item in generated + skipped if isinstance(item, dict) and isinstance(item.get("strref"), int)}
        pending = [strref for strref in strrefs if strref not in accounted]
    last_progress_persist_at = time()
    last_persisted_completed = len(generated) + len(skipped)

    def persist_progress_if_due(force: bool = False) -> None:
        nonlocal last_progress_persist_at, last_persisted_completed
        completed_count = len(generated) + len(skipped)
        if not force and completed_count - last_persisted_completed < 500 and time() - last_progress_persist_at < 20:
            return
        _persist_sigil_generation_job_locked(job_id)
        last_progress_persist_at = time()
        last_persisted_completed = completed_count

    with JOB_LOCK:
        persist_progress_if_due(force=True)
    live_state = state_snapshot()
    current_engine = live_state.get("tts_engine", "voxcpm2")
    if current_engine == W4A8_ENGINE_ID:
        batch_entries = []
        for strref in pending:
            item = items.get(strref)
            speaker_id = _sigilCatalogResolvedVoiceRoute(item, generation_state) if item else None
            text_value = _sigilCatalogStateValue(
                generation_state, "sigil_text_overrides", item,
                str(item.get("project_language_game_text") or "") if item else "",
            ) if item else ""
            if (not item or not _sigilCatalogContentEligible(item, generation_state)
                    or not valid_voice_profile_id(speaker_id) or not has_polish_text(str(text_value or ""))):
                skipped.append({"strref": strref, "reason": _sigilCatalogGenerationSkipReason(item, generation_state)})
                continue
            direction = sigil_catalog_acting_direction(generation_state, strref, speaker_id, text_value, item)
            saved_sample = _saved_sigil_generation_sample(
                live_state, "sigil-catalog-polish", strref, speaker_id, text_value,
                _sigilCatalogStateKey(item),
            )
            if saved_sample:
                generated.append({"strref": strref, "sample_id": saved_sample.get("id"), "speaker_id": speaker_id})
                continue
            batch_entries.append((item, speaker_id, text_value, direction))

        with JOB_LOCK:
            JOBS[job_id] = {
                **JOBS[job_id], "completed": len(generated) + len(skipped), "failed": len(skipped),
                "generated": generated.copy(), "skipped": skipped.copy(),
            }
            persist_progress_if_due()

        for batch_index in range(0, len(batch_entries), 4):
            if cancel_event.is_set():
                cancelled = True
                skipped.extend({"strref": int(item["strref"]), "reason": "przerwano przed wykonaniem"}
                               for item, _speaker, _text, _direction in batch_entries[batch_index:])
                break
            batch = batch_entries[batch_index:batch_index + 4]
            with JOB_LOCK:
                JOBS[job_id] = {**JOBS[job_id], "current": int(batch[0][0]["strref"])}

            def update_batch_progress(completed: int, total: int) -> None:
                with JOB_LOCK:
                    JOBS[job_id] = {
                        **JOBS[job_id], "runtime_completed": completed, "runtime_total": total,
                    }

            try:
                generated.extend(_generate_sigil_catalog_w4a8_batch(
                    batch, {**live_state, **generation_state}, cancel_event, update_batch_progress,
                ))
            except Exception:
                for item, speaker_id, text_value, direction in batch:
                    strref = int(item["strref"])
                    if cancel_event.is_set():
                        cancelled = True
                        skipped.append({"strref": strref, "reason": "przerwano przed wykonaniem"})
                        continue
                    try:
                        result = _generate_sigil_catalog_content_sample(
                            strref, speaker_id, text_value, direction,
                        )
                        generated.append({
                            "strref": strref,
                            "sample_id": result.get("id"),
                            "speaker_id": speaker_id,
                        })
                    except Exception as error:
                        skipped.append({"strref": strref, "reason": str(error)[:240]})
            with JOB_LOCK:
                JOBS[job_id] = {
                    **JOBS[job_id], "completed": len(generated) + len(skipped), "failed": len(skipped),
                    "current": None, "generated": generated.copy(), "skipped": skipped.copy(),
                }
                persist_progress_if_due()
    else:
        for pending_index, strref in enumerate(pending):
            if cancel_event.is_set():
                cancelled = True
                skipped.extend({"strref": remaining, "reason": "przerwano przed wykonaniem"} for remaining in pending[pending_index:])
                break
            with JOB_LOCK:
                JOBS[job_id] = {**JOBS[job_id], "current": strref}
            item = items.get(strref)
            try:
                current = generation_state
                speaker_id = _sigilCatalogResolvedVoiceRoute(item, current) if item else None
                text_value = _sigilCatalogStateValue(
                    current, "sigil_text_overrides", item,
                    str(item.get("project_language_game_text") or "") if item else "",
                ) if item else ""
                if (not item or not _sigilCatalogContentEligible(item, current)
                        or not valid_voice_profile_id(speaker_id) or not has_polish_text(str(text_value or ""))):
                    skipped.append({"strref": strref, "reason": _sigilCatalogGenerationSkipReason(item, current)})
                else:
                    direction = sigil_catalog_acting_direction(current, strref, speaker_id, text_value, item)
                    result = _generate_sigil_catalog_content_sample(
                        strref, speaker_id, text_value, direction,
                    )
                    generated.append({"strref": strref, "sample_id": result.get("id"), "speaker_id": speaker_id})
            except Exception as error:
                skipped.append({"strref": strref, "reason": str(error)[:240]})
            with JOB_LOCK:
                JOBS[job_id] = {
                    **JOBS[job_id], "completed": len(generated) + len(skipped), "failed": len(skipped),
                    "generated": generated.copy(), "skipped": skipped.copy(),
                }
                persist_progress_if_due()
    cancelled = cancelled or (cancel_event.is_set() and len(generated) + len(skipped) < len(strrefs))
    state = "cancelled" if cancelled else "completed_with_errors" if skipped else "completed"
    finished_at = time()
    with JOB_LOCK:
        if job_id in JOBS:
            JOBS[job_id] = {
                **JOBS[job_id], "state": state, "completed": len(generated) + len(skipped),
                "failed": len(skipped), "current": None, "generated": generated.copy(),
                "skipped": skipped.copy(), "finished_at": finished_at,
            }
            persist_progress_if_due(force=True)


@app.delete("/api/sigil/catalog/{strref}/polish-audio/{sample_id}")
def deleteSigilCatalogPolishAudio(strref: int, sample_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[a-f0-9]{32}", sample_id):
        raise HTTPException(status_code=400, detail="Nieprawidłowy identyfikator próbki.")
    state = state_snapshot()
    sampleMatch = next((
        (speakerId, sample)
        for speakerId, samples in state.get("voice_samples", {}).items()
        if valid_voice_profile_id(speakerId)
        for sample in samples
        if sample.get("id") == sample_id
        and sample.get("purpose") == "sigil-catalog-polish"
        and str(sample.get("sigil_catalog_strref")) == str(strref)
    ), None)
    if sampleMatch is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono próbki audio dla tego STRREF-u.")
    speakerId, _sample = sampleMatch
    samplePath = VOICE_SAMPLE_DIR / speakerId / f"{sample_id}.wav"
    sampleRoot = (VOICE_SAMPLE_DIR / speakerId).resolve()
    if samplePath.is_symlink() or samplePath.resolve().parent != sampleRoot or not samplePath.is_file():
        raise HTTPException(status_code=404, detail="Brak pliku audio tej próbki.")

    def removeSample(current: dict[str, Any]) -> dict[str, Any]:
        samples = current.get("voice_samples", {}).get(speakerId, [])
        if not any(
            candidate.get("id") == sample_id
            and candidate.get("purpose") == "sigil-catalog-polish"
            and str(candidate.get("sigil_catalog_strref")) == str(strref)
            for candidate in samples
        ):
            raise HTTPException(status_code=404, detail="Próbka została już usunięta.")
        usingProfiles = [
            profileSpeakerId
            for profileSpeakerId, profile in current.get("voice_profiles", {}).items()
            if profile.get("source_sample_id") == sample_id
            and (
                profile.get("source_sample_speaker_id") == speakerId
                or (profile.get("source_sample_speaker_id") is None and profileSpeakerId == speakerId)
            )
        ]
        if usingProfiles:
            raise HTTPException(
                status_code=409,
                detail="Próbka jest aktywnym źródłem głosu postaci. Najpierw zmień przypisanie głosu.",
            )
        remainingSamples = [candidate for candidate in samples if candidate.get("id") != sample_id]
        profiles = {
            profileSpeakerId: {**profile, "hifi_prompt_sample_id": None}
            if profile.get("hifi_prompt_sample_id") == sample_id else profile
            for profileSpeakerId, profile in current.get("voice_profiles", {}).items()
        }
        activeSamples = {
            key: value for key, value in current.get("sigil_active_catalog_samples", {}).items()
            if value != sample_id
        }
        return {
            **current,
            "voice_samples": {**current.get("voice_samples", {}), speakerId: remainingSamples},
            "voice_profiles": profiles,
            "sigil_active_catalog_samples": activeSamples,
        }

    update_state(removeSample)
    cleanupWarning = None
    try:
        samplePath.unlink(missing_ok=True)
    except OSError as error:
        cleanupWarning = str(error)
        LOGGER.exception("Usunięto próbkę katalogu %s ze stanu, ale nie udało się skasować WAV", sample_id)
    return {"deleted": True, "strref": strref, "sample_id": sample_id, "cleanup_warning": cleanupWarning}


@app.post("/api/sigil/catalog/{strref}/polish-audio/{sample_id}/approval")
def setSigilCatalogPolishAudioApproval(
    strref: int, sample_id: str, payload: dict[str, Any] = Body(...),
) -> dict[str, Any]:
    approved = payload.get("approved")
    if not isinstance(approved, bool) or not re.fullmatch(r"[a-f0-9]{32}", sample_id):
        raise HTTPException(status_code=400, detail="Nieprawidłowe zatwierdzenie próbki audio.")
    item = _sigilCatalogGenerationItem(strref)
    state = state_snapshot()
    currentText = _sigilCatalogStateValue(
        state, "sigil_text_overrides", item, str(item.get("project_language_game_text") or ""),
    )
    sampleMatch = next((
        (speakerId, sample)
        for speakerId, samples in state.get("voice_samples", {}).items()
        for sample in samples
        if sample.get("id") == sample_id
        and sample.get("purpose") == "sigil-catalog-polish"
        and sample.get("sigil_catalog_strref") == strref
        and _sigilCatalogSampleMatchesCurrentContent(sample, item, str(currentText))
    ), None)
    if sampleMatch is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono polskiej próbki katalogu.")
    speakerId, sample = sampleMatch
    if approved and sample.get("text_sha256") != text_hash(str(currentText)):
        raise HTTPException(status_code=409, detail="Tekst zmienił się po wygenerowaniu. Wygeneruj nowe audio przed zatwierdzeniem.")
    samplePath = VOICE_SAMPLE_DIR / speakerId / f"{sample_id}.wav"
    if samplePath.is_symlink() or samplePath.resolve().parent != (VOICE_SAMPLE_DIR / speakerId).resolve() or not samplePath.is_file():
        raise HTTPException(status_code=404, detail="Brak pliku audio tej próbki.")
    updatedSample = {**sample, "approved": approved}

    def updateApproval(current: dict[str, Any]) -> dict[str, Any]:
        return {
            **current,
            "voice_samples": {
                **current.get("voice_samples", {}),
                speakerId: [
                    updatedSample if candidate.get("id") == sample_id else candidate
                    for candidate in current.get("voice_samples", {}).get(speakerId, [])
                ],
            },
        }

    update_state(updateApproval)
    return {"strref": strref, "sample_id": sample_id, "approved": approved}


@app.put("/api/sigil/catalog/{strref}/polish-audio/{sample_id}/active")
def setSigilCatalogActivePolishAudio(strref: int, sample_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[a-f0-9]{32}", sample_id):
        raise HTTPException(status_code=400, detail="Nieprawidłowy identyfikator próbki.")
    item = _sigilCatalogGenerationItem(strref)
    state = state_snapshot()
    currentText = _sigilCatalogStateValue(
        state, "sigil_text_overrides", item, str(item.get("project_language_game_text") or ""),
    )
    sampleMatch = next((
        (speakerId, sample)
        for speakerId, samples in state.get("voice_samples", {}).items()
        if valid_voice_profile_id(speakerId)
        for sample in samples
        if sample.get("id") == sample_id and sample.get("purpose") == "sigil-catalog-polish"
        and sample.get("sigil_catalog_strref") == strref
        and _sigilCatalogSampleMatchesCurrentContent(sample, item, str(currentText))
        and sample.get("text_sha256") == text_hash(str(currentText))
    ), None)
    if sampleMatch is None:
        raise HTTPException(status_code=409, detail="Próbka nie należy do wpisu lub powstała z nieaktualnego tekstu.")
    speakerId, _sample = sampleMatch
    samplePath = VOICE_SAMPLE_DIR / speakerId / f"{sample_id}.wav"
    if samplePath.is_symlink() or samplePath.resolve().parent != (VOICE_SAMPLE_DIR / speakerId).resolve() or not samplePath.is_file():
        raise HTTPException(status_code=404, detail="Brak pliku audio tej próbki.")
    update_state(lambda current: {
        **current,
        "sigil_active_catalog_samples": _sigilUpdatedContentMap(
            current, "sigil_active_catalog_samples", item, sample_id,
        ),
    })
    return {"strref": strref, "sample_id": sample_id, "active": True}


@app.put("/api/sigil/catalog/polish-audio/approval")
def setSigilCatalogPolishAudioBulkApproval(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    strrefs = payload.get("strrefs")
    approved = payload.get("approved")
    if not isinstance(strrefs, list) or not strrefs or len(strrefs) > 20000:
        raise HTTPException(status_code=400, detail="Wybierz od 1 do 20 000 wpisów katalogu.")
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in strrefs):
        raise HTTPException(status_code=400, detail="Lista zawiera nieprawidłowy STRREF.")
    if not isinstance(approved, bool):
        raise HTTPException(status_code=400, detail="Nieprawidłowy stan zatwierdzenia audio.")
    selected = set(strrefs)
    catalog = _readSigilCatalog()
    items = {int(item["strref"]): item for item in catalog.get("items", []) if isinstance(item.get("strref"), int)}
    current = state_snapshot()
    nextSamples = {speakerId: list(samples) for speakerId, samples in current.get("voice_samples", {}).items()}
    nextActiveSamples = dict(current.get("sigil_active_catalog_samples", {}))
    updated = 0
    skippedSamples = 0
    sampleRefs: set[int] = set()
    updatedRefs: set[int] = set()
    skipReasons: dict[int, str] = {}
    approvedSampleIdsByRef: dict[int, list[str]] = {}
    revokedSampleIdsByRef: dict[int, set[str]] = {}
    for speakerId, samples in current.get("voice_samples", {}).items():
        if not valid_voice_profile_id(speakerId):
            continue
        sampleRoot = (VOICE_SAMPLE_DIR / speakerId).resolve()
        for sample in samples:
            strref = sample.get("sigil_catalog_strref")
            if strref not in selected or sample.get("purpose") != "sigil-catalog-polish":
                continue
            sampleRefs.add(strref)
            item = items.get(strref)
            effectiveText = _sigilCatalogStateValue(
                current, "sigil_text_overrides", item, str(item.get("project_language_game_text") or ""),
            ) if item else ""
            sampleId = sample.get("id")
            samplePath = VOICE_SAMPLE_DIR / speakerId / f"{sampleId}.wav"
            versionMatches = bool(item and _sigilCatalogSampleMatchesCurrentContent(sample, item, str(effectiveText)))
            belongsToCurrentEntry = bool(item and versionMatches)
            currentText = sample.get("text_sha256") == text_hash(str(effectiveText))
            validId = isinstance(sampleId, str) and re.fullmatch(r"[a-f0-9]{32}", sampleId)
            validPath = bool(validId and not samplePath.is_symlink() and samplePath.resolve().parent == sampleRoot and samplePath.is_file())
            valid = belongsToCurrentEntry and currentText and validPath
            if not valid:
                skippedSamples += 1
                skipReasons.setdefault(strref, (
                    "wpis katalogu zmienił się od wygenerowania próbki" if not belongsToCurrentEntry
                    else "audio nieaktualne względem tekstu" if not currentText
                    else "brak pliku audio próbki"
                ))
                continue
            nextSamples[speakerId] = [
                {**candidate, "approved": approved} if candidate.get("id") == sampleId else candidate
                for candidate in nextSamples.get(speakerId, [])
            ]
            if approved:
                approvedSampleIdsByRef.setdefault(strref, []).append(sampleId)
            else:
                revokedSampleIdsByRef.setdefault(strref, set()).add(sampleId)
            updated += 1
            updatedRefs.add(strref)
    activated = 0
    deactivated = 0
    for strref, sample_ids in approvedSampleIdsByRef.items():
        item = items.get(strref)
        if item is None:
            continue
        active_id = _sigilCatalogStateValue(current, "sigil_active_catalog_samples", item)
        if active_id in sample_ids:
            continue
        nextActiveSamples = _sigilUpdatedContentMap(
            {**current, "sigil_active_catalog_samples": nextActiveSamples},
            "sigil_active_catalog_samples", item, sample_ids[-1],
        )
        activated += 1
    for strref, sample_ids in revokedSampleIdsByRef.items():
        item = items.get(strref)
        if item is None:
            continue
        active_id = _sigilCatalogStateValue(current, "sigil_active_catalog_samples", item)
        if active_id not in sample_ids:
            continue
        nextActiveSamples.pop(_sigilCatalogStateKey(item), None)
        nextActiveSamples.pop(str(strref), None)
        deactivated += 1
    if updated or deactivated:
        update_state(lambda state: {
            **state,
            "voice_samples": nextSamples,
            "sigil_active_catalog_samples": nextActiveSamples,
        })
    skippedRefs = [
        {"strref": strref, "reason": skipReasons.get(strref, "brak aktualnego audio katalogu")}
        for strref in dict.fromkeys(strrefs)
        if strref not in updatedRefs
    ]
    return {
        "updated": updated, "skipped": len(skippedRefs), "skipped_samples": skippedSamples,
        "skipped_strrefs": skippedRefs, "approved": approved,
        "activated": activated, "deactivated": deactivated,
    }


@app.post("/api/sigil/catalog/line-ids")
def getSigilCatalogLineIds(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    strrefs = payload.get("strrefs")
    if not isinstance(strrefs, list) or not strrefs or len(strrefs) > 20000:
        raise HTTPException(status_code=400, detail="Wybierz od 1 do 20 000 wpisów katalogu.")
    if any(isinstance(strref, bool) or not isinstance(strref, int) or strref < 0 for strref in strrefs):
        raise HTTPException(status_code=400, detail="Lista zawiera nieprawidłowy STRREF.")
    selected = set(strrefs)
    lineIds = list(dict.fromkeys(line["id"] for line in LINES if line["strref"] in selected))
    if len(lineIds) > 20000:
        raise HTTPException(status_code=400, detail="Zaznaczenie obejmuje ponad 20 000 kwestii projektu. Zawęź filtry i wykonaj akcję partiami.")
    return {"line_ids": lineIds, "line_count": len(lineIds), "strref_count": len(selected)}


def _sigilItemSpeakers(item: dict[str, Any]) -> list[dict[str, str]]:
    speakers: dict[str, dict[str, str]] = {}
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    enSources = sources.get("en") if isinstance(sources.get("en"), list) else []
    for source in enSources:
        if not isinstance(source, dict) or not source.get("speaker_id"):
            continue
        speakerId = str(source["speaker_id"])
        character = CHARACTER_BY_ID.get(speakerId, {})
        speakers[speakerId] = {
            "speaker_id": speakerId,
            "speaker_name": str(character.get("speaker_name") or source.get("speaker_name") or speakerId),
            "group_id": str(character.get("group_id") or source.get("group_id") or ""),
            "group_name": str(character.get("group_name") or ""),
        }
    lineIds = sources.get("project_polish_line_ids") if isinstance(sources.get("project_polish_line_ids"), list) else []
    for lineId in lineIds:
        line = LINE_BY_ID.get(str(lineId))
        if not line or not line.get("speaker_id"):
            continue
        speakerId = str(line["speaker_id"])
        character = CHARACTER_BY_ID.get(speakerId, {})
        speakers[speakerId] = {
            "speaker_id": speakerId,
            "speaker_name": str(character.get("speaker_name") or line.get("speaker_name") or speakerId),
            "group_id": str(character.get("group_id") or line.get("group_id") or ""),
            "group_name": str(character.get("group_name") or line.get("group_name") or ""),
        }
    return list(speakers.values())


def _sigilCharacterIndex(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    characters: dict[str, dict[str, Any]] = {}
    for item in items:
        strref = int(item.get("strref", -1))
        sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
        speakerCategories: dict[str, set[str]] = {}
        for source in sources.get("en", []) if isinstance(sources.get("en"), list) else []:
            if not isinstance(source, dict) or not source.get("speaker_id"):
                continue
            speakerId = str(source["speaker_id"])
            groupId = str(source.get("group_id") or "")
            speakerCategories.setdefault(speakerId, set()).update({"npc_dialogue", groupId} - {""})
        lineIds = sources.get("project_polish_line_ids", [])
        for lineId in lineIds if isinstance(lineIds, list) else []:
            line = LINE_BY_ID.get(str(lineId))
            if not line or not line.get("speaker_id"):
                continue
            speakerId = str(line["speaker_id"])
            if speakerId == NAMELESS_PROFILE_ID:
                speakerCategories.setdefault(speakerId, set()).add("player_response")
                continue
            groupId = str(line.get("group_id") or "")
            speakerCategories.setdefault(speakerId, set()).update({"npc_dialogue", groupId} - {""})
        for speaker in _sigilItemSpeakers(item):
            speakerLineIds = frozenset(
                str(lineId) for lineId in lineIds if str(lineId) in LINE_BY_ID
                and LINE_BY_ID[str(lineId)].get("speaker_id") == speaker["speaker_id"]
            )
            previous = characters.get(speaker["speaker_id"], {
                **speaker, "strrefs": frozenset(), "categories": frozenset(), "project_line_ids": frozenset(),
            })
            characters = {
                **characters,
                speaker["speaker_id"]: {
                    **previous,
                    "strrefs": previous["strrefs"] | {strref},
                    "categories": previous["categories"] | speakerCategories.get(speaker["speaker_id"], set()),
                    "project_line_ids": previous["project_line_ids"] | speakerLineIds,
                },
            }
    return [
        {key: sorted(value) if key in {"categories", "strrefs"} else value for key, value in record.items()
         if key != "project_line_ids"}
        | {"total": len(record["strrefs"]), "project_line_count": len(record["project_line_ids"])}
        for record in sorted(characters.values(), key=lambda value: (
            str(value.get("group_name", "")).casefold(), str(value.get("speaker_name", "")).casefold(),
        ))
    ]


def _sigilGroupCounts(
    items: list[dict[str, Any]], customCategories: dict[str, str] | None = None,
    state: dict[str, Any] | None = None,
) -> dict[str, int]:
    groupNames = (
        "companions", "key_npcs", "side_npcs", "minor_npcs", "item", "item_description", "missing_polish",
        "spell", "journal", "quest", "examine", "biography", "bestiary", "character_help", "character_name", "other",
        "unclassified", "en2_only", "mod_only",
    )
    groups = {name: 0 for name in groupNames}
    sourceGroups = {name: 0 for name in groupNames}
    sourceAudioGroups = {
        name: {"en": set(), "en2": set()}
        for name in ("all", "npc_dialogue", "player_response", *groupNames)
    }
    itemNameDescriptionRefs: set[int] = set()
    for item in items:
        if (
            _sigilCatalogIsTestContent(item)
            or not _sigilCatalogHasUsableText(item, state)
            or _gameCatalogItemIsUnvoicedStandaloneName(item)
        ):
            continue
        sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
        enSources = sources.get("en") if isinstance(sources.get("en"), list) else []
        en2Sources = sources.get("en2") if isinstance(sources.get("en2"), list) else []
        speakerGroups = {speaker.get("group_id") for speaker in _sigilItemSpeakers(item)}
        for group in speakerGroups:
            if group in groups:
                groups[group] += 1
                sourceGroups[group] += 1
        for group in _sigilEffectiveCategories(item, None):
            if group in sourceGroups:
                sourceGroups[group] += 1
        categories = _sigilEffectiveCategories(item, (customCategories or {}).get(str(item.get("strref"))))
        itemAudioGroups = {"all", *categories}
        itemAudioGroups.update(group for group in speakerGroups if group in sourceAudioGroups)
        itemAudioGroups.update("npc_dialogue" for group in speakerGroups if group in {
            "companions", "key_npcs", "side_npcs", "minor_npcs",
        })
        if {"item", "item_description"}.intersection(categories):
            itemNameDescriptionRefs.add(int(item.get("strref", -1)))
        for group in categories:
            if group in groups:
                groups[group] += 1
        for sourceName, sourceRows in (("en", enSources), ("en2", [] if enSources else en2Sources)):
            for source in sourceRows:
                if not isinstance(source, dict):
                    continue
                audio = source.get("audio") if isinstance(source.get("audio"), dict) else {}
                relativePath = audio.get("relative_path")
                if audio.get("exists") is not True or not isinstance(relativePath, str) or not relativePath:
                    continue
                fileKey = relativePath.replace("\\", "/").casefold()
                for group in itemAudioGroups:
                    if group in sourceAudioGroups:
                        sourceAudioGroups[group][sourceName].add(fileKey)
    result = {
        "companion_strrefs": groups["companions"],
        "key_npc_strrefs": groups["key_npcs"],
        "side_npc_strrefs": groups["side_npcs"],
        "minor_npc_strrefs": groups["minor_npcs"],
        "item_strrefs": groups["item"],
        "item_description_strrefs": groups["item_description"],
        "spell_strrefs": groups["spell"],
        "journal_strrefs": groups["journal"],
        "quest_strrefs": groups["quest"],
        "examine_strrefs": groups["examine"],
        "biography_strrefs": groups["biography"],
        "bestiary_strrefs": groups["bestiary"],
        "character_help_strrefs": groups["character_help"],
        "character_name_strrefs": groups["character_name"],
        "other_content_strrefs": groups["other"],
        "unclassified_strrefs": groups["unclassified"],
        "en2_only_strrefs": groups["en2_only"],
        "mod_only_strrefs": groups["mod_only"],
        "item_name_description_strrefs": len(itemNameDescriptionRefs),
    }
    for group in groupNames:
        countKey = "other_content" if group == "other" else group
        result[f"{countKey}_source_strrefs"] = sourceGroups[group]
        result[f"{countKey}_manual_delta"] = groups[group] - sourceGroups[group]
    for group, audioCounts in sourceAudioGroups.items():
        for sourceName, files in audioCounts.items():
            result[f"{group}_{sourceName}_source_audio_files"] = len(files)
    return result


def _sigilGameNpcStatusIndex(
    gameNpcs: list[dict[str, Any]], items: list[dict[str, Any]],
    activeAudioIds: set[str], approvedIds: set[str],
    revoicedAudioByStrref: dict[int, list[dict[str, Any]]],
    sigilAudioByStrref: dict[int, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    itemsByDlg: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        contexts = item.get("contexts") if isinstance(item.get("contexts"), dict) else {}
        for dlg in contexts.get("npc_dialogues", []):
            itemsByDlg.setdefault(str(dlg).upper(), []).append(item)
    return [_sigilGameNpcRecordCounts(
        npc, itemsByDlg.get(str(npc.get("dialog_resref", "")).upper(), []),
        activeAudioIds, approvedIds, revoicedAudioByStrref, sigilAudioByStrref,
    ) for npc in gameNpcs]


def _sigilGameNpcRecordCounts(
    npc: dict[str, Any], relatedItems: list[dict[str, Any]],
    activeAudioIds: set[str], approvedIds: set[str],
    revoicedAudioByStrref: dict[int, list[dict[str, Any]]],
    sigilAudioByStrref: dict[int, list[dict[str, Any]]],
) -> dict[str, Any]:
    totals = {
        "generated_refs": set(), "approved_refs": set(), "project_lines": set(),
        "project_audio": set(), "project_approved": set(), "audio_files": set(),
        "audio_approved": set(), "en_files": set(), "en2_files": set(),
        "voice_strrefs": set(), "voice_project_lines": set(),
    }
    for item in relatedItems:
        counts = _sigilGameNpcItemCounts(item, activeAudioIds, approvedIds, revoicedAudioByStrref, sigilAudioByStrref)
        for key in totals:
            totals[key].update(counts[key])
    return npc | {
        "dialogue_strref_count": len({int(item.get("strref", -1)) for item in relatedItems}),
        "project_line_count": len(totals["project_lines"]),
        "generated_strrefs": len(totals["generated_refs"]),
        "approved_strrefs": len(totals["approved_refs"]),
        "polish_audio_files": len(totals["audio_files"]),
        "approved_audio_files": len(totals["audio_approved"]),
        "project_active_audio_files": len(totals["project_audio"]),
        "project_approved_audio_files": len(totals["project_approved"]),
        "en_source_audio_files": len(totals["en_files"]),
        "en2_source_audio_files": len(totals["en2_files"]),
        "project_voice_profiles": _sigilGameNpcVoiceProfiles(
            totals["voice_strrefs"], totals["voice_project_lines"],
        ),
    }


def _sigilGameNpcVoiceProfiles(
    strrefsByVoice: set[tuple[str, int]], linesByVoice: set[tuple[str, str]],
) -> list[dict[str, Any]]:
    speakerIds = {speakerId for speakerId, _ in strrefsByVoice | linesByVoice}
    return [{
        "speaker_id": speakerId,
        "speaker_name": "Narrator" if speakerId == NARRATOR_PROFILE_ID
        else CHARACTER_BY_ID.get(speakerId, {}).get("speaker_name", speakerId),
        "strref_count": sum(owner == speakerId for owner, _ in strrefsByVoice),
        "project_line_count": sum(owner == speakerId for owner, _ in linesByVoice),
    } for speakerId in sorted(speakerIds)]


def _sigilGameNpcItemCounts(
    item: dict[str, Any], activeAudioIds: set[str], approvedIds: set[str],
    revoicedAudioByStrref: dict[int, list[dict[str, Any]]],
    sigilAudioByStrref: dict[int, list[dict[str, Any]]],
) -> dict[str, set[Any]]:
    strref = int(item.get("strref", -1))
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    enRows = sources.get("en") if isinstance(sources.get("en"), list) else []
    en2Rows = sources.get("en2") if isinstance(sources.get("en2"), list) else []
    lineIds = {lineId for lineId in sources.get("project_polish_line_ids", []) if isinstance(lineId, str) and lineId}
    activeLines = lineIds & activeAudioIds
    approvedLines = lineIds & approvedIds
    catalogSamples = sigilAudioByStrref.get(strref, [])
    revoicedSamples = revoicedAudioByStrref.get(strref, []) if not enRows and en2Rows else []
    sampleIds = {sample["id"] for sample in [*catalogSamples, *revoicedSamples]
                 if isinstance(sample.get("id"), str) and sample["id"]}
    approvedSampleIds = {sample["id"] for sample in [*catalogSamples, *revoicedSamples]
                         if isinstance(sample.get("id"), str) and sample["id"]
                         and (sample.get("approved_current") is True or sample.get("approved") is True)}
    generated = bool(activeLines or revoicedSamples) or any(sample.get("text_current") is True for sample in catalogSamples)
    approved = bool(approvedLines) or any(sample.get("approved") is True for sample in revoicedSamples) \
        or any(sample.get("approved_current") is True for sample in catalogSamples)
    sourceRows = enRows if enRows else en2Rows
    sourceFiles = {
        str(audio["relative_path"]).replace("\\", "/").casefold()
        for row in sourceRows
        if (audio := row.get("audio") if isinstance(row.get("audio"), dict) else {}).get("exists") is True
        and isinstance(audio.get("relative_path"), str) and audio["relative_path"]
    }
    profileIds = {
        str(row.get("speaker_id")) for row in enRows
        if isinstance(row.get("speaker_id"), str) and valid_voice_profile_id(str(row["speaker_id"]))
    }
    voiceStrrefs = {(speakerId, strref) for speakerId in profileIds}
    voiceLines = {
        (str(LINE_BY_ID[lineId]["speaker_id"]), lineId)
        for lineId in lineIds if lineId in LINE_BY_ID
        and valid_voice_profile_id(str(LINE_BY_ID[lineId].get("speaker_id") or ""))
    }
    profileIds.update(speakerId for speakerId, _ in voiceLines)
    voiceStrrefs.update((speakerId, strref) for speakerId in profileIds)
    return {
        "generated_refs": {strref} if generated else set(),
        "approved_refs": {strref} if approved else set(),
        "project_lines": lineIds,
        "project_audio": activeLines,
        "project_approved": approvedLines,
        "audio_files": activeLines | sampleIds,
        "audio_approved": approvedLines | approvedSampleIds,
        "en_files": sourceFiles if enRows else set(),
        "en2_files": sourceFiles if not enRows else set(),
        "voice_strrefs": voiceStrrefs,
        "voice_project_lines": voiceLines,
    }


def _sigilStatusCounts(
    items: list[dict[str, Any]], activeAudioIds: set[str], approvedIds: set[str],
    customCategories: dict[str, str] | None = None,
    revoicedAudioByStrref: dict[int, list[dict[str, Any]]] | None = None,
    sigilAudioByStrref: dict[int, list[dict[str, Any]]] | None = None,
    playerResponseGeneratedRefs: set[int] | None = None,
    playerResponseApprovedRefs: set[int] | None = None,
    allProjectLines: list[dict[str, Any]] | None = None,
    state: dict[str, Any] | None = None,
) -> dict[str, int]:
    groups = (
        "all", "npc_dialogue", "companions", "key_npcs", "side_npcs", "minor_npcs",
        "player_response", "item_description", "missing_polish", "unclassified", "empty", "en2_only", "mod_only", "journal", "quest",
        "examine", "biography", "bestiary", "character_help", "character_name", "item", "spell", "other",
    )
    counts = {group: {"generated": set(), "approved": set()} for group in groups}
    lineCounts = {group: {"lines": set(), "audio": set(), "approved": set()} for group in groups}
    revoicedCounts = {group: {"audio": set(), "approved": set()} for group in groups}
    catalogAudioCounts = {group: {"audio": set(), "approved": set()} for group in groups}
    for item in items:
        if (
            _sigilCatalogIsTestContent(item)
            or not _sigilCatalogHasUsableText(item, state)
            or _gameCatalogItemIsUnvoicedStandaloneName(item)
        ):
            continue
        strref = int(item.get("strref", -1))
        itemCategories = _sigilEffectiveCategories(item, (customCategories or {}).get(str(strref)))
        if _sigilHiddenReferenceCategories(itemCategories):
            continue
        sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
        lineIds = sources.get("project_polish_line_ids") if isinstance(sources.get("project_polish_line_ids"), list) else []
        enSources = sources.get("en") if isinstance(sources.get("en"), list) else []
        en2Sources = sources.get("en2") if isinstance(sources.get("en2"), list) else []
        revoicedSamples = (revoicedAudioByStrref or {}).get(strref, []) if not enSources and en2Sources else []
        catalogSamples = (sigilAudioByStrref or {}).get(strref, [])
        itemGroups = {"all", *itemCategories}
        for sample in catalogSamples:
            sampleId = sample.get("id")
            if not isinstance(sampleId, str) or not sampleId:
                continue
            for category in itemGroups:
                if category not in catalogAudioCounts:
                    continue
                catalogAudioCounts[category]["audio"].add(sampleId)
                if sample.get("text_current") is True:
                    counts[category]["generated"].add(strref)
                if sample.get("approved_current") is True:
                    catalogAudioCounts[category]["approved"].add(sampleId)
                    counts[category]["approved"].add(strref)
        for sample in revoicedSamples:
            sampleId = sample.get("id")
            if not isinstance(sampleId, str) or not sampleId:
                continue
            for category in itemGroups:
                if category not in revoicedCounts:
                    continue
                revoicedCounts[category]["audio"].add(sampleId)
                counts[category]["generated"].add(strref)
                if sample.get("approved") is True:
                    revoicedCounts[category]["approved"].add(sampleId)
                    counts[category]["approved"].add(strref)
        for lineId in lineIds:
            if not isinstance(lineId, str) or not lineId or lineId not in LINE_BY_ID:
                continue
            line = LINE_BY_ID[lineId]
            lineGroup = str(line.get("group_id") or "")
            lineCategories = {"all"}
            if line.get("speaker_id") == NAMELESS_PROFILE_ID:
                lineCategories.add("player_response")
            else:
                lineCategories.add("npc_dialogue")
                if lineGroup in lineCounts:
                    lineCategories.add(lineGroup)
            lineCategories.update(category for category in itemCategories if category in lineCounts)
            for category in lineCategories:
                lineCounts[category]["lines"].add(lineId)
                if lineId in activeAudioIds:
                    lineCounts[category]["audio"].add(lineId)
                    counts[category]["generated"].add(strref)
                if lineId in approvedIds:
                    lineCounts[category]["approved"].add(lineId)
                    counts[category]["approved"].add(strref)
    # Project lines can exist without a matching TLK/EN catalog STRREF. Keep them
    # in project status totals and classify what the manifest can identify.
    for line in allProjectLines or []:
        lineId = line.get("id")
        if not isinstance(lineId, str) or not lineId:
            continue
        try:
            strref = int(line.get("strref"))
        except (TypeError, ValueError):
            continue
        lineGroup = str(line.get("group_id") or "")
        lineCategories = {"all"}
        if line.get("speaker_id") == NAMELESS_PROFILE_ID:
            lineCategories.add("player_response")
        else:
            lineCategories.add("npc_dialogue")
            if lineGroup in lineCounts:
                lineCategories.add(lineGroup)
        for category in lineCategories:
            lineCounts[category]["lines"].add(lineId)
            if lineId in activeAudioIds:
                lineCounts[category]["audio"].add(lineId)
                counts[category]["generated"].add(strref)
            if lineId in approvedIds:
                lineCounts[category]["approved"].add(lineId)
                counts[category]["approved"].add(strref)
    counts["player_response"]["generated"].update(playerResponseGeneratedRefs or set())
    counts["player_response"]["approved"].update(playerResponseApprovedRefs or set())
    counts["all"]["generated"].update(playerResponseGeneratedRefs or set())
    counts["all"]["approved"].update(playerResponseApprovedRefs or set())
    for item in items:
        strref = int(item.get("strref", -1))
        itemCategories = _sigilEffectiveCategories(item, (customCategories or {}).get(str(strref)))
        if "player_response" not in itemCategories or _sigilHiddenReferenceCategories(itemCategories):
            continue
        for category in itemCategories:
            if category not in counts:
                continue
            if strref in (playerResponseGeneratedRefs or set()):
                counts[category]["generated"].add(strref)
            if strref in (playerResponseApprovedRefs or set()):
                counts[category]["approved"].add(strref)
    statusCounts = {
        f"{group}_{status}_strrefs": len(values[status])
        for group, values in counts.items()
        for status in ("generated", "approved")
    }
    lineStatusCounts = {
        key: len(values[field])
        for group, values in lineCounts.items()
        for field, key in (
            ("lines", f"{group}_project_lines"),
            ("audio", f"{group}_active_audio_files"),
            ("approved", f"{group}_approved_project_lines"),
        )
    }
    revoicedStatusCounts = {
        key: len(values[field])
        for group, values in revoicedCounts.items()
        for field, key in (
            ("audio", f"{group}_revoiced_audio_files"),
            ("approved", f"{group}_approved_revoiced_audio_files"),
        )
    }
    catalogAudioStatusCounts = {
        key: len(values[field])
        for group, values in catalogAudioCounts.items()
        for field, key in (
            ("audio", f"{group}_sigil_catalog_audio_files"),
            ("approved", f"{group}_approved_sigil_catalog_audio_files"),
        )
    }
    return statusCounts | lineStatusCounts | revoicedStatusCounts | catalogAudioStatusCounts


def _sigilNamelessRevoicedStrrefs(
    items: list[dict[str, Any]], customCategories: dict[str, str],
    revoicedAudioByStrref: dict[int, list[dict[str, Any]]],
) -> tuple[set[int], set[int]]:
    generated: set[int] = set()
    approved: set[int] = set()
    for item in items:
        strref = int(item.get("strref", -1))
        sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
        enSources = sources.get("en") if isinstance(sources.get("en"), list) else []
        en2Sources = sources.get("en2") if isinstance(sources.get("en2"), list) else []
        if enSources or not en2Sources or "player_response" not in _sigilEffectiveCategories(
            item, customCategories.get(str(strref)),
        ):
            continue
        samples = revoicedAudioByStrref.get(strref, [])
        if any(isinstance(sample.get("id"), str) and sample.get("id") for sample in samples):
            generated.add(strref)
        if any(sample.get("approved") is True for sample in samples):
            approved.add(strref)
    return generated, approved


def _sigilUniqueStrrefCount(*groups: set[int]) -> int:
    return len(set().union(*groups))


def _sigilAudioSampleInventoryKey(
    *audioIndexes: dict[int, list[dict[str, Any]]],
) -> frozenset[tuple[int, str, bool, bool]]:
    return frozenset(
        (
            strref,
            sampleId,
            sample.get("approved") is True or sample.get("approved_current") is True,
            sample.get("text_current") is True,
        )
        for audioIndex in audioIndexes
        for strref, samples in audioIndex.items()
        for sample in samples
        if isinstance(sample.get("id"), str)
        for sampleId in (sample["id"],)
    )


def _sigilStateMapCacheKey(state: dict[str, Any], *fields: str) -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    return tuple(
        (
            field,
            tuple(sorted(
                (str(key), str(value))
                for key, value in values.items()
                if isinstance(key, (str, int)) and isinstance(value, str)
            )) if isinstance((values := state.get(field)), dict) else (),
        )
        for field in fields
    )


def _sigilCatalogCategoryOverrides(items: list[dict[str, Any]], state: dict[str, Any]) -> dict[str, str]:
    global SIGIL_CATEGORY_OVERRIDES_CACHE
    cacheKey = (
        SIGIL_CATALOG_PATH.stat().st_mtime_ns,
        _sigilStateMapCacheKey(state, "sigil_categories", "revoiced_categories"),
    )
    with SIGIL_CATEGORY_OVERRIDES_CACHE_LOCK:
        if SIGIL_CATEGORY_OVERRIDES_CACHE and SIGIL_CATEGORY_OVERRIDES_CACHE[0] == cacheKey:
            return SIGIL_CATEGORY_OVERRIDES_CACHE[1]
    overrides = {
        str(item.get("strref")): category
        for item in items
        if isinstance((category := _sigilCatalogStateValue(state, "sigil_categories", item)), str)
    }
    validCategories = {
        "npc_dialogue", "player_response", "item", "item_description", "spell", "journal", "quest",
        "examine", "biography", "bestiary", "other", "unclassified",
    }
    categoryAliases = {"dialogue": "npc_dialogue", "restored_dialogue": "npc_dialogue"}
    itemsByStrref = {str(item.get("strref")): item for item in items}
    for rawStrref, rawCategory in state.get("revoiced_categories", {}).items():
        strref = str(rawStrref)
        item = itemsByStrref.get(strref)
        if strref in overrides or not item or not isinstance(rawCategory, str):
            continue
        sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
        enSources = sources.get("en") if isinstance(sources.get("en"), list) else []
        en2Sources = sources.get("en2") if isinstance(sources.get("en2"), list) else []
        category = categoryAliases.get(rawCategory, rawCategory)
        if enSources or not en2Sources or category not in validCategories:
            continue
        overrides[strref] = category
    with SIGIL_CATEGORY_OVERRIDES_CACHE_LOCK:
        SIGIL_CATEGORY_OVERRIDES_CACHE = (cacheKey, overrides)
    return overrides


def _sigilCatalogFilterIndex(items: list[dict[str, Any]]) -> dict[str, Any]:
    categories: dict[str, set[int]] = {}
    groups: dict[str, set[int]] = {}
    speakers: dict[str, set[int]] = {}
    dialogs: dict[str, set[int]] = {}
    itemsByStrref: dict[int, dict[str, Any]] = {}
    for item in items:
        strref = item.get("strref")
        if type(strref) is not int:
            continue
        itemsByStrref[strref] = item
        for category in item.get("categories", []):
            categories.setdefault(str(category), set()).add(strref)
        for speaker in _sigilItemSpeakers(item):
            speakerId = str(speaker.get("speaker_id") or "")
            groupId = str(speaker.get("group_id") or "")
            if speakerId:
                speakers.setdefault(speakerId, set()).add(strref)
            if groupId:
                groups.setdefault(groupId, set()).add(strref)
        contexts = item.get("contexts") if isinstance(item.get("contexts"), dict) else {}
        for dialog in contexts.get("npc_dialogues", []):
            dialogs.setdefault(str(dialog).upper(), set()).add(strref)
    return {
        "categories": {key: frozenset(value) for key, value in categories.items()},
        "groups": {key: frozenset(value) for key, value in groups.items()},
        "speakers": {key: frozenset(value) for key, value in speakers.items()},
        "dialogs": {key: frozenset(value) for key, value in dialogs.items()},
        "items_by_strref": itemsByStrref,
    }


def _sigilCatalogFilterCandidates(
    catalog: dict[str, Any], category: str, contentType: str, speakerId: str,
    gameDlg: str, customCategories: dict[str, str],
) -> list[dict[str, Any]]:
    items = catalog.get("items", [])
    index = catalog.get("filter_index")
    if not isinstance(index, dict):
        return items
    constraints: list[set[int] | frozenset[int]] = []
    if category != "all":
        lookup = "groups" if category in {"companions", "key_npcs", "side_npcs", "minor_npcs"} else "categories"
        refs = set(index.get(lookup, {}).get(category, ()))
        refs.update(int(strref) for strref, value in customCategories.items() if value == category and strref.isdecimal())
        constraints.append(refs)
    if contentType != "all":
        refs = set(index.get("categories", {}).get(contentType, ()))
        refs.update(int(strref) for strref, value in customCategories.items() if value == contentType and strref.isdecimal())
        constraints.append(refs)
    if speakerId:
        constraints.append(index.get("speakers", {}).get(speakerId, frozenset()))
    if gameDlg:
        constraints.append(index.get("dialogs", {}).get(gameDlg.upper(), frozenset()))
    if not constraints:
        return items
    matchingRefs = set(min(constraints, key=len))
    for refs in constraints:
        if refs is not matchingRefs:
            matchingRefs.intersection_update(refs)
    itemIndex = index.get("items_by_strref", {})
    return [itemIndex[strref] for strref in sorted(matchingRefs) if strref in itemIndex]


def _sigilCatalogAuditedItems(
    items: list[dict[str, Any]], state: dict[str, Any], customCategories: dict[str, str],
    activeAudioIds: set[str], revoicedAudioByStrref: dict[int, list[dict[str, Any]]],
    sigilAudioByStrref: dict[int, list[dict[str, Any]]], namelessGeneratedRefs: set[int],
) -> list[dict[str, Any]]:
    global SIGIL_AUDITED_CACHE
    catalogModified = SIGIL_CATALOG_PATH.stat().st_mtime_ns
    with PROJECT_AUDIO_STATUS_LOCK:
        audioRevision = PROJECT_AUDIO_STATUS_REVISION
    cacheKey = (
        catalogModified,
        _sigilStateMapCacheKey(state, "sigil_categories", "revoiced_categories", "sigil_text_overrides"),
        audioRevision, frozenset(activeAudioIds), frozenset(namelessGeneratedRefs),
        _sigilAudioSampleInventoryKey(revoicedAudioByStrref, sigilAudioByStrref),
    )
    with SIGIL_AUDITED_CACHE_LOCK:
        if SIGIL_AUDITED_CACHE and SIGIL_AUDITED_CACHE[0] == cacheKey:
            return SIGIL_AUDITED_CACHE[1]
    audited = []
    for item in items:
        if _sigilCatalogIsTestContent(item) or not _sigilCatalogHasUsableText(item, state):
            continue
        customCategory = customCategories.get(str(item.get("strref")))
        hasSavedAudio = _sigilCatalogHasSavedAudio(
            item, activeAudioIds, revoicedAudioByStrref, sigilAudioByStrref, namelessGeneratedRefs,
        )
        hasConfirmedSource = _sigilCatalogHasConfirmedGameSource(
            item, customCategory, requirePolishText=False,
        )
        hasEnglishAudio = _sigilCatalogHasIndexedEnglishAudio(item)
        hasUsefulEnglishAudio = hasEnglishAudio and _sigilCatalogHasUsefulEnglishSourceText(item)
        hasReadablePolishText = (
            _sigilCatalogReadAloudCategory(item, state) in REVOICED_READ_ALOUD_CATEGORIES
            and _sigilCatalogHasUsableText(item, state)
        )
        hasGameText = _gameCatalogItemHasUsableText(item)
        if not (hasSavedAudio or hasConfirmedSource or hasUsefulEnglishAudio or hasReadablePolishText or hasGameText):
            continue
        audited.append(item | {
            "categories": _sigilCatalogDisplayCategories(item, customCategory, state),
            "_sigil_audited": True,
            "_sigil_has_saved_audio": hasSavedAudio,
            "_sigil_has_confirmed_source": hasConfirmedSource,
            "_sigil_has_english_audio": hasEnglishAudio,
        })
    with SIGIL_AUDITED_CACHE_LOCK:
        SIGIL_AUDITED_CACHE = (cacheKey, audited)
    return audited


def _sigilEffectiveCategories(item: dict[str, Any], customCategory: str | None = None) -> list[str]:
    categories = list(item.get("categories", []))
    if not customCategory:
        return categories
    categories = [category for category in categories if category != "unclassified"]
    if customCategory not in categories:
        categories.append(customCategory)
    return categories


SIGIL_GAME_CONTEXT_KEYS = (
    "npc_dialogues", "player_responses", "item_descriptions", "spell_descriptions", "journal_entries",
    "examine_regions", "biographies", "runtime_quests", "runtime_bestiary", "character_help",
    "character_names", "area_actor_contexts",
)


def _sigilCatalogHasGameContext(item: dict[str, Any]) -> bool:
    contexts = item.get("contexts") if isinstance(item.get("contexts"), dict) else {}
    return any(contexts.get(key) for key in SIGIL_GAME_CONTEXT_KEYS)


def _sigilCatalogIsEn2OnlyOutsideGame(item: dict[str, Any]) -> bool:
    categories = item.get("categories") if isinstance(item.get("categories"), list) else []
    return "en2_only" in categories and not _sigilCatalogHasGameContext(item)


def _sigilHiddenReferenceCategories(categories: list[str]) -> bool:
    return categories == ["empty"]


def _sigilCatalogHasUsableText(item: dict[str, Any], state: dict[str, Any] | None = None) -> bool:
    currentState = state if isinstance(state, dict) else {}
    projectText = str(item.get("project_language_game_text") or "").strip()
    override = _sigilCatalogStateValue(
        currentState, "sigil_text_overrides", item, projectText,
    )
    overrideText = str(override or "").strip()
    if overrideText and not has_polish_text(overrideText):
        return False
    if has_polish_text(overrideText):
        return True
    if projectText and not has_polish_text(projectText):
        return False
    if _gameCatalogItemHasUsableText(item):
        return True
    effectiveState = currentState if isinstance(currentState.get("polish_text_overrides"), dict) else {
        **currentState, "polish_text_overrides": {},
    }
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    lineIds = sources.get("project_polish_line_ids") if isinstance(sources.get("project_polish_line_ids"), list) else []
    return any(
        (line := LINE_BY_ID.get(str(lineId))) is not None
        and has_polish_text(effective_polish_text(line, effectiveState))
        for lineId in lineIds
    )


def _sigilCatalogHasConfirmedGameSource(
    item: dict[str, Any], customCategory: str | None = None, requirePolishText: bool = True,
) -> bool:
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    en2Sources = sources.get("en2") if isinstance(sources.get("en2"), list) else []
    hasEnglishText = bool(str(item.get("english_game_text") or "").strip()) or any(
        isinstance(source, dict) and bool(str(source.get("text") or "").strip())
        for source in en2Sources
    )
    if not hasEnglishText:
        return False
    if requirePolishText and not has_polish_text(str(item.get("project_language_game_text") or "")):
        return False
    categories = [customCategory] if customCategory else _sigilEffectiveCategories(item)
    contexts = item.get("contexts") if isinstance(item.get("contexts"), dict) else {}
    journalRows = contexts.get("journal_entries") if isinstance(contexts.get("journal_entries"), list) else []
    hasQuestJournalSource = any(
        isinstance(row, dict) and row.get("kind") in {"quest_unsolved", "quest_solved"}
        for row in journalRows
    )
    return any(
        (category == "npc_dialogue" and bool(contexts.get("npc_dialogues")))
        or (category == "player_response" and bool(contexts.get("player_responses")))
        or (category == "item_description" and _sigilContextHasKind(
            contexts, "item_descriptions", {"description", "identified_description"},
        ))
        or (category == "spell" and _sigilContextHasKind(contexts, "spell_descriptions", {"spell_description"}))
        or (category == "journal" and bool(journalRows))
        or (category == "quest" and (bool(contexts.get("runtime_quests")) or hasQuestJournalSource))
        or (category == "examine" and bool(contexts.get("examine_regions")))
        or (category == "biography" and bool(contexts.get("biographies")))
        or (category == "bestiary" and (
            bool(contexts.get("runtime_bestiary")) or _sigilCatalogHasMatchingEn2ReadAloudAudio(item)
        ))
        or (category == "character_help" and bool(contexts.get("character_help")))
        for category in categories
    )


def _sigilCatalogHasIndexedEnglishAudio(item: dict[str, Any]) -> bool:
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    return any(
        isinstance(source, dict)
        and isinstance(source.get("audio"), dict)
        and source["audio"].get("exists") is True
        for key in ("en", "en2")
        for source in (sources.get(key) if isinstance(sources.get(key), list) else [])
    )


def _sigilCatalogHasUsefulEnglishSourceText(item: dict[str, Any]) -> bool:
    if has_polish_text(str(item.get("english_game_text") or "")):
        return True
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    return any(
        isinstance(source, dict) and has_polish_text(str(source.get("text") or ""))
        for key in ("en", "en2")
        for source in (sources.get(key) if isinstance(sources.get(key), list) else [])
    )


def _sigilCatalogDisplayCategories(
    item: dict[str, Any], customCategory: str | None = None, state: dict[str, Any] | None = None,
) -> list[str]:
    categories = _sigilEffectiveCategories(item, customCategory)
    if "en2_only" in categories and _sigilCatalogHasGameContext(item):
        categories = [category for category in categories if category != "en2_only"]
    if customCategory:
        projectText = str(_sigilCatalogStateValue(
            state or {}, "sigil_text_overrides", item, item.get("project_language_game_text") or "",
        ) or "")
        if (
            not has_polish_text(projectText)
            and "missing_polish" not in categories
        ):
            categories.append("missing_polish")
        return categories
    if (
        _sigilCatalogHasConfirmedGameSource(item, customCategory, requirePolishText=False)
        or not _sigilCatalogHasIndexedEnglishAudio(item)
        or _sigilCatalogIsNameOnly(item)
        or "ui_reference" in categories
    ):
        return categories
    if "en2_only" in categories and not has_polish_text(str(item.get("project_language_game_text") or "")):
        return ["en2_only", "missing_polish"]
    if not _sigilCatalogHasUsefulEnglishSourceText(item):
        return categories
    return ["unclassified", *([] if has_polish_text(str(item.get("project_language_game_text") or "")) else ["missing_polish"])]


def _sigilCatalogHasEn2ReadAloudSource(item: dict[str, Any]) -> bool:
    if not _sigilCatalogHasConfirmedGameSource(item):
        return False
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    if sources.get("en") or not isinstance(sources.get("en2"), list):
        return False
    return any(
        isinstance(source, dict)
        and source.get("group_id") == "read_aloud"
        and isinstance(source.get("audio"), dict)
        and source["audio"].get("exists") is True
        and isinstance(source.get("resref"), str)
        and bool(re.fullmatch(r"[A-Za-z0-9_]{1,8}", source["resref"]))
        for source in sources["en2"]
    )


def _sigilCatalogHasMatchingEn2ReadAloudAudio(item: dict[str, Any]) -> bool:
    englishText = str(item.get("english_game_text") or "").strip()
    if not englishText or not has_polish_text(englishText):
        return False
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    en2Sources = sources.get("en2") if isinstance(sources.get("en2"), list) else []
    return any(
        isinstance(source, dict)
        and source.get("group_id") == "read_aloud"
        and isinstance(source.get("audio"), dict)
        and source["audio"].get("exists") is True
        and str(source.get("text") or "").strip() == englishText
        for source in en2Sources
    )


def _sigilCatalogIsNameOnly(item: dict[str, Any]) -> bool:
    contexts = item.get("contexts") if isinstance(item.get("contexts"), dict) else {}
    categories = item.get("categories") if isinstance(item.get("categories"), list) else []
    itemRows = contexts.get("item_descriptions") if isinstance(contexts.get("item_descriptions"), list) else []
    spellRows = contexts.get("spell_descriptions") if isinstance(contexts.get("spell_descriptions"), list) else []
    hasNameReference = "character_name" in categories or bool(contexts.get("character_names")) or any(
        isinstance(row, dict) and row.get("kind") in {"name", "identified_name"}
        for row in itemRows
    ) or any(isinstance(row, dict) and row.get("kind") == "spell_name" for row in spellRows)
    hasSpokenOrReadableContent = any(contexts.get(key) for key in (
        "npc_dialogues", "player_responses", "journal_entries", "examine_regions", "biographies",
        "runtime_quests", "runtime_bestiary", "character_help",
    )) or _sigilContextHasKind(contexts, "item_descriptions", {"description", "identified_description"}) \
        or _sigilContextHasKind(contexts, "spell_descriptions", {"spell_description"})
    return hasNameReference and not hasSpokenOrReadableContent


def _sigilContextHasKind(contexts: dict[str, Any], key: str, kinds: set[str]) -> bool:
    rows = contexts.get(key) if isinstance(contexts.get(key), list) else []
    return any(isinstance(row, dict) and row.get("kind") in kinds for row in rows)


def _sigilCatalogHasSavedAudio(
    item: dict[str, Any], activeAudioIds: set[str],
    revoicedAudioByStrref: dict[int, list[dict[str, Any]]],
    sigilAudioByStrref: dict[int, list[dict[str, Any]]],
    namelessGeneratedRefs: set[int],
) -> bool:
    strref = item.get("strref")
    if not isinstance(strref, int):
        return False
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    projectLineIds = sources.get("project_polish_line_ids") if isinstance(sources.get("project_polish_line_ids"), list) else []
    return (
        any(lineId in activeAudioIds for lineId in projectLineIds)
        or bool(revoicedAudioByStrref.get(strref))
        or bool(sigilAudioByStrref.get(strref))
        or strref in namelessGeneratedRefs
    )


def _sigilCharacterAudioIndex(items: list[dict[str, Any]]) -> dict[str, Any]:
    lineLocations = {}
    generatedIds = set()
    for item in items:
        if not _gameCatalogItemHasUsableText(item):
            continue
        sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
        lineIds = sources.get("project_polish_line_ids") if isinstance(sources.get("project_polish_line_ids"), list) else []
        generatedIds.update(str(lineId) for lineId in item.get("project_polish_audio_line_ids", []))
        strref = int(item.get("strref", -1))
        for rawLineId in lineIds:
            lineId = str(rawLineId)
            line = LINE_BY_ID.get(lineId)
            speakerId = str(line.get("speaker_id") or "") if line else ""
            if not speakerId:
                continue
            lineLocations[lineId] = (speakerId, strref)
    return {"line_locations": lineLocations, "generated_line_ids": frozenset(generatedIds)}


def _sigilCharacterSourceAudioIndex(items: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    validRows = sorted(set(_sigilCharacterSourceAudioRows(items)))
    return {
        speakerId: _sigilCharacterSourceAudioCounts(speakerRows)
        for speakerId, speakerRows in groupby(validRows, key=lambda row: row[0])
    }


def _sigilCharacterSourceAudioCounts(
    speakerRows: Iterator[tuple[str, str, str]],
) -> dict[str, int]:
    rows = tuple(speakerRows)
    return {
        sourceName: len({path for _, rowSource, path in rows if rowSource == sourceName})
        for sourceName in ("en", "en2")
    }


def _sigilCharacterSourceAudioRows(items: list[dict[str, Any]]) -> Iterator[tuple[str, str, str]]:
    for item in items:
        if not _gameCatalogItemHasUsableText(item):
            continue
        sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
        enSources = sources.get("en") if isinstance(sources.get("en"), list) else []
        en2Sources = sources.get("en2") if isinstance(sources.get("en2"), list) else []
        for sourceName, sourceRows in (("en", enSources), ("en2", [] if enSources else en2Sources)):
            for source in sourceRows:
                details = _sigilCharacterSourceAudioDetails(source)
                if details:
                    yield details[0], sourceName, details[1]


def _sigilCharacterSourceAudioDetails(source: Any) -> tuple[str, str] | None:
    if not isinstance(source, dict) or not isinstance(source.get("speaker_id"), str) or not source["speaker_id"]:
        return None
    audio = source.get("audio") if isinstance(source.get("audio"), dict) else {}
    relativePath = audio.get("relative_path")
    if audio.get("exists") is not True or not isinstance(relativePath, str) or not relativePath:
        return None
    return source["speaker_id"], relativePath.replace("\\", "/").casefold()


def _sigilCharacterStatusIndex(
    characterIndex: list[dict[str, Any]], lineStatusIndex: dict[str, Any],
    activeAudioIds: set[str], approvedIds: set[str], items: list[dict[str, Any]],
    revoicedAudioByStrref: dict[int, list[dict[str, Any]]],
    sigilAudioByStrref: dict[int, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    sourceAudioBySpeaker = _sigilCharacterSourceAudioIndex(items)
    lineLocations = lineStatusIndex.get("line_locations", {})
    generatedRows = [lineLocations[lineId] for lineId in activeAudioIds if lineId in lineLocations]
    approvedRows = [lineLocations[lineId] for lineId in approvedIds if lineId in lineLocations]
    savedIds = set(lineStatusIndex.get("generated_line_ids", ()))
    staleRows = [lineLocations[lineId] for lineId in savedIds - activeAudioIds if lineId in lineLocations]
    generatedRows.sort()
    approvedRows.sort()
    generatedBySpeaker = {
        speakerId: frozenset(strref for _, strref in speakerRows)
        for speakerId, speakerRows in groupby(generatedRows, key=lambda row: row[0])
    }
    approvedBySpeaker = {
        speakerId: frozenset(strref for _, strref in speakerRows)
        for speakerId, speakerRows in groupby(approvedRows, key=lambda row: row[0])
    }
    staleStrrefsBySpeaker = {
        speakerId: frozenset(strref for _, strref in speakerRows)
        for speakerId, speakerRows in groupby(sorted(staleRows), key=lambda row: row[0])
    }
    staleFilesBySpeaker: dict[str, int] = {}
    for lineId in savedIds - activeAudioIds:
        location = lineLocations.get(lineId)
        if location:
            staleFilesBySpeaker[location[0]] = staleFilesBySpeaker.get(location[0], 0) + 1
    generatedLinesBySpeaker: dict[str, int] = {}
    approvedLinesBySpeaker: dict[str, int] = {}
    generatedRevoicedBySpeaker: dict[str, set[int]] = {}
    approvedRevoicedBySpeaker: dict[str, set[int]] = {}
    revoicedFilesBySpeaker: dict[str, int] = {}
    generatedSigilBySpeaker: dict[str, set[int]] = {}
    approvedSigilBySpeaker: dict[str, set[int]] = {}
    sigilFilesBySpeaker: dict[str, int] = {}
    strrefsBySpeaker = {
        str(character["speaker_id"]): set(character.get("strrefs", []))
        for character in characterIndex
    }
    for lineId in activeAudioIds:
        location = lineLocations.get(lineId)
        if location:
            generatedLinesBySpeaker[location[0]] = generatedLinesBySpeaker.get(location[0], 0) + 1
    for lineId in approvedIds:
        location = lineLocations.get(lineId)
        if location:
            approvedLinesBySpeaker[location[0]] = approvedLinesBySpeaker.get(location[0], 0) + 1
    indexedCharacters = {str(character["speaker_id"]): character for character in characterIndex}
    for item in items:
        strref = int(item.get("strref", -1))
        for sample in sigilAudioByStrref.get(strref, []):
            speakerId = sample.get("speaker_id")
            sampleId = sample.get("id")
            if not isinstance(speakerId, str) or not isinstance(sampleId, str):
                continue
            strrefsBySpeaker.setdefault(speakerId, set()).add(strref)
            if speakerId not in indexedCharacters:
                character = CHARACTER_BY_ID.get(speakerId)
                specialName = "Bezimienny" if speakerId == NAMELESS_PROFILE_ID else "Narrator"
                specialGroup = "player_response" if speakerId == NAMELESS_PROFILE_ID else "special"
                indexedCharacters[speakerId] = {
                    "speaker_id": speakerId,
                    "speaker_name": str(character.get("speaker_name") if character else specialName),
                    "group_id": str(character.get("group_id") if character else specialGroup),
                    "group_name": str(character.get("group_name") if character else "Głos specjalny"),
                    "total": 0,
                    "project_line_count": 0,
                    "strrefs": [],
                }
            if sample.get("text_current") is True:
                generatedSigilBySpeaker.setdefault(speakerId, set()).add(strref)
            if sample.get("approved_current") is True:
                approvedSigilBySpeaker.setdefault(speakerId, set()).add(strref)
            sigilFilesBySpeaker[speakerId] = sigilFilesBySpeaker.get(speakerId, 0) + 1
        sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
        enSources = sources.get("en") if isinstance(sources.get("en"), list) else []
        en2Sources = sources.get("en2") if isinstance(sources.get("en2"), list) else []
        if enSources or not en2Sources:
            continue
        for sample in revoicedAudioByStrref.get(strref, []):
            speakerId = sample.get("speaker_id")
            sampleId = sample.get("id")
            if not isinstance(speakerId, str) or not isinstance(sampleId, str):
                continue
            strrefsBySpeaker.setdefault(speakerId, set()).add(strref)
            if speakerId not in indexedCharacters:
                character = CHARACTER_BY_ID.get(speakerId)
                specialName = "Bezimienny" if speakerId == NAMELESS_PROFILE_ID else "Narrator"
                specialGroup = "player_response" if speakerId == NAMELESS_PROFILE_ID else "special"
                indexedCharacters[speakerId] = {
                    "speaker_id": speakerId,
                    "speaker_name": str(character.get("speaker_name") if character else specialName),
                    "group_id": str(character.get("group_id") if character else specialGroup),
                    "group_name": str(character.get("group_name") if character else "Głos specjalny"),
                    "total": 0,
                    "project_line_count": 0,
                    "strrefs": [],
                }
            generatedRevoicedBySpeaker.setdefault(speakerId, set()).add(strref)
            if sample.get("approved") is True:
                approvedRevoicedBySpeaker.setdefault(speakerId, set()).add(strref)
            revoicedFilesBySpeaker[speakerId] = revoicedFilesBySpeaker.get(speakerId, 0) + 1
    return [
        {key: value for key, value in character.items() if key != "strrefs"} | {
            "generated": len(generatedBySpeaker.get(str(character["speaker_id"]), frozenset()) | generatedRevoicedBySpeaker.get(str(character["speaker_id"]), set()) | generatedSigilBySpeaker.get(str(character["speaker_id"]), set())),
            "approved": len(approvedBySpeaker.get(str(character["speaker_id"]), frozenset()) | approvedRevoicedBySpeaker.get(str(character["speaker_id"]), set()) | approvedSigilBySpeaker.get(str(character["speaker_id"]), set())),
            "generated_project_lines": generatedLinesBySpeaker.get(str(character["speaker_id"]), 0),
            "approved_project_lines": approvedLinesBySpeaker.get(str(character["speaker_id"]), 0),
            "revoiced_audio_files": revoicedFilesBySpeaker.get(str(character["speaker_id"]), 0),
            "sigil_catalog_audio_files": sigilFilesBySpeaker.get(str(character["speaker_id"]), 0),
            "en_source_audio_files": sourceAudioBySpeaker.get(str(character["speaker_id"]), {}).get("en", 0),
            "en2_source_audio_files": sourceAudioBySpeaker.get(str(character["speaker_id"]), {}).get("en2", 0),
            "stale_audio_files": staleFilesBySpeaker.get(str(character["speaker_id"]), 0),
            "stale_strrefs": len(staleStrrefsBySpeaker.get(str(character["speaker_id"]), frozenset())),
            "active_audio_files": generatedLinesBySpeaker.get(str(character["speaker_id"]), 0) + revoicedFilesBySpeaker.get(str(character["speaker_id"]), 0) + sigilFilesBySpeaker.get(str(character["speaker_id"]), 0),
            "total": max(int(character.get("total", 0)), len(strrefsBySpeaker.get(str(character["speaker_id"]), set()))),
        }
        for character in sorted(indexedCharacters.values(), key=lambda value: (
            str(value.get("group_name", "")).casefold(), str(value.get("speaker_name", "")).casefold(),
        ))
    ]


def _catalogSourceHasAudio(rows: Any) -> bool:
    if not isinstance(rows, list):
        return False
    return any(
        isinstance(row, dict)
        and isinstance(row.get("audio"), dict)
        and bool(row["audio"].get("exists"))
        for row in rows
    )


def _sigilItemHasAudio(item: dict[str, Any], activeAudioIds: set[str] | frozenset[str] | None) -> bool:
    lineIds = (item.get("sources") or {}).get("project_polish_line_ids", [])
    if not isinstance(lineIds, list):
        return False
    return any(str(lineId) in (activeAudioIds or set()) for lineId in lineIds)


def _readSigilCatalog() -> dict[str, Any]:
    global SIGIL_CATALOG_CACHE
    modified_ns = SIGIL_CATALOG_PATH.stat().st_mtime_ns
    with SIGIL_CATALOG_CACHE_LOCK:
        if SIGIL_CATALOG_CACHE and SIGIL_CATALOG_CACHE[0] == modified_ns:
            return SIGIL_CATALOG_CACHE[1]
        catalog = json.loads(SIGIL_CATALOG_PATH.read_text(encoding="utf-8"))
        if not isinstance(catalog, dict) or not isinstance(catalog.get("items"), list):
            raise ValueError("Nieprawidłowy format katalogu.")
        if any(not isinstance(item, dict) for item in catalog["items"]):
            raise ValueError("Katalog zawiera nieprawidłowy wpis.")
        catalog = {
            **catalog,
            "characters": _sigilCharacterIndex(catalog["items"]),
            "line_status_index": _sigilCharacterAudioIndex(catalog["items"]),
            "filter_index": _sigilCatalogFilterIndex(catalog["items"]),
        }
        SIGIL_CATALOG_CACHE = (modified_ns, catalog)
        return catalog


@app.post("/api/sigil/catalog/rebuild")
def rebuildSigilCatalog() -> dict[str, Any]:
    if not SIGIL_SCAN_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Skan katalogu Sigil już trwa.")
    try:
        return _performSigilCatalogRebuild()
    except (OSError, ValueError, KeyError, struct.error) as error:
        raise HTTPException(status_code=400, detail=f"Nie udało się zbudować katalogu: {error}") from error
    finally:
        SIGIL_SCAN_LOCK.release()


def _performSigilCatalogRebuild() -> dict[str, Any]:
    global SIGIL_CATALOG_CACHE
    from app.catalog_inventory import buildCatalogArtifacts, writeCatalogInventory, writeGameCatalog
    report, catalog = buildCatalogArtifacts(CONFIG_PATH)
    writeCatalogInventory(report, SIGIL_INVENTORY_PATH)
    writeGameCatalog(catalog, SIGIL_CATALOG_PATH)
    with SIGIL_AUDIO_STATUS_LOCK:
        SIGIL_AUDIO_STATUS_PENDING.clear()
        SIGIL_AUDIO_STATUS_OVERRIDES.clear()
    with SIGIL_CATALOG_CACHE_LOCK:
        SIGIL_CATALOG_CACHE = None
    return {"ready": True, "summary": catalog["summary"], "game_root": str(GAME_ROOT_AT_START)}


@app.post("/api/sigil/catalog/runtime-import")
def importSigilRuntimeCatalog(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not SIGIL_SCAN_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Skan katalogu Sigil już trwa.")
    try:
        logText = payload.get("log_text")
        if not isinstance(logText, str) or not logText.strip():
            raise HTTPException(status_code=400, detail="Wybierz log z eksportem runtime Sigil.")
        if len(logText) > 20 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Log eksportu runtime przekracza limit 20 MB.")
        from app.sigil_runtime_catalog import parse_runtime_catalog_log, runtime_game_fingerprint, validate_runtime_catalog_strrefs
        data = parse_runtime_catalog_log(logText)
        englishTlk = GAME_ROOT_AT_START / "lang" / "en_US" / "dialog.tlk"
        validate_runtime_catalog_strrefs(data, len(read_tlk(englishTlk)))
        document = {"game_fingerprint": runtime_game_fingerprint(GAME_ROOT_AT_START), "data": data}
        from scripts.build_dialogue_manifest import write_text_atomically
        write_text_atomically(SIGIL_RUNTIME_CATALOG_PATH, json.dumps(document, ensure_ascii=False, indent=2) + "\n")
        result = _performSigilCatalogRebuild()
        return {
            **result,
            "runtime_import": {
                "quests": len(data["quests"]),
                "quest_entries": sum(len(quest["entries"]) for quest in data["quests"]),
                "bestiary_entries": len(data["bestiary"]),
                "bestiary_descriptions": sum(len(creature["descriptions"]) for creature in data["bestiary"]),
                "character_help_entries": len(data.get("character_help", [])),
            },
        }
    except HTTPException:
        raise
    except (OSError, ValueError, KeyError, struct.error) as error:
        raise HTTPException(status_code=400, detail=f"Nie udało się zaimportować eksportu runtime: {error}") from error
    finally:
        SIGIL_SCAN_LOCK.release()


def audio_library_entry(
    line: dict[str, Any],
    state: dict[str, Any],
    marker: dict[str, Any] | None = None,
    audio_path: Path | None = None,
) -> dict[str, Any] | None:
    marker = marker if marker is not None else read_audio_marker(line)
    try:
        generated_root = GENERATED_DIR.resolve()
        expected_parent = generated_path(line).parent.resolve()
        expected_parent.relative_to(generated_root)
    except (OSError, RuntimeError, ValueError):
        return None
    audio = audio_path if audio_path is not None else active_generated_path(line, marker)
    audio_stats = safe_generated_audio_stat(audio, generated_root, expected_parent)
    if audio_stats is None:
        inventory = generated_audio_file_inventory([line], allow_internal_symlinks=True)
        audio = active_generated_path_from_inventory(line, marker, inventory)
        audio_stats = safe_generated_audio_stat(audio, generated_root, expected_parent)
    if audio_stats is None:
        return None
    try:
        variants = audio_storage_variants(line, marker, audio)
    except (OSError, RuntimeError, ValueError):
        variants = []
    return {
        "id": line["id"],
        "strref": line["strref"],
        "speaker_id": line["speaker_id"],
        "speaker_name": line["speaker_name"],
        "group_id": line["group_id"],
        "group_name": line["group_name"],
        "approved": line["id"] in state["approved_ids"],
        "silent": is_silent_strref(line, state),
        "active_file": audio.name,
        "format": audio.suffix.lower().lstrip("."),
        "size_bytes": audio_stats.st_size,
        "variants": variants,
    }


def safe_generated_audio_stat(
    path: Path,
    generated_root: Path,
    expected_parent: Path,
) -> os.stat_result | None:
    try:
        resolved_path = path.resolve()
        resolved_path.relative_to(generated_root)
        if resolved_path.parent != expected_parent:
            return None
        metadata = resolved_path.stat(follow_symlinks=False)
    except (OSError, RuntimeError, ValueError):
        return None
    return metadata if stat.S_ISREG(metadata.st_mode) else None


def audio_library_directory_format_index(directory: Path) -> dict[str, frozenset[str]]:
    formats: dict[str, set[str]] = {}
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                if not entry.is_file(follow_symlinks=False):
                    continue
                filename = entry.name
                stem = Path(filename).stem
                line_id = stem if stem in LINE_BY_ID else stem.split(".variant-", 1)[0]
                line = LINE_BY_ID.get(line_id)
                path = audio_artifact_path(line, filename) if line else None
                if not path or not path.is_file():
                    continue
                formats[line_id] = formats.get(line_id, set()) | {path.suffix.lower().lstrip(".")}
    except OSError:
        return {}
    return {line_id: frozenset(file_formats) for line_id, file_formats in formats.items()}


def audio_library_format_indexes(lines: list[dict[str, Any]]) -> dict[Path, dict[str, frozenset[str]]]:
    directories = {generated_path(line).parent for line in lines}
    return {directory: audio_library_directory_format_index(directory) for directory in directories}


def audio_library_has_format(
    line: dict[str, Any],
    active_audio: Path,
    marker: dict[str, Any] | None,
    file_format: str,
    directory_formats: dict[str, frozenset[str]],
) -> bool:
    if active_audio.suffix.lower().lstrip(".") == file_format:
        return True
    if file_format in directory_formats.get(line["id"], frozenset()):
        return True
    storage = (marker or {}).get("audio_storage")
    if not isinstance(storage, dict):
        return False
    variants = storage.get("variants")
    if not isinstance(variants, list):
        return False
    for variant in variants:
        if not isinstance(variant, dict):
            continue
        path = audio_artifact_path(line, variant.get("filename"))
        if path and path.suffix.lower().lstrip(".") == file_format and path.is_file():
            return True
    return False


def validate_audio_library_formats(file_format: str | None, exclude_format: str | None = None) -> None:
    supported = {"wav", "flac", "ogg"}
    if file_format and file_format not in supported:
        raise HTTPException(status_code=400, detail="Nieobsługiwany format pliku audio.")
    if exclude_format and exclude_format not in supported:
        raise HTTPException(status_code=400, detail="Nieobsługiwany format pliku audio do pominięcia.")
    if file_format and exclude_format:
        raise HTTPException(status_code=400, detail="Nie można jednocześnie uwzględnić i wykluczyć formatu audio.")


@app.get("/api/audio/library")
def audio_library(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    speaker_id: str | None = None,
    group_id: str | None = None,
    q: str = Query(default="", max_length=160),
    file_format: str | None = Query(default=None, alias="format", max_length=4),
    sort_by: str = Query(default="default", alias="sort", max_length=16),
    scan_id: str | None = Query(default=None, min_length=32, max_length=32),
    refresh_audio_status: bool = False,
) -> dict[str, Any]:
    if refresh_audio_status:
        invalidate_project_audio_status_cache()
    validate_audio_library_formats(file_format)
    if sort_by not in {"default", "format_asc", "format_desc"}:
        raise HTTPException(status_code=400, detail="Nieobsługiwany sposób sortowania biblioteki audio.")
    if scan_id and not re.fullmatch(r"[0-9a-f]{32}", scan_id):
        raise HTTPException(status_code=400, detail="Nieprawidłowy identyfikator skanowania biblioteki.")
    if speaker_id and speaker_id != NARRATOR_PROFILE_ID and speaker_id not in CHARACTER_BY_ID:
        raise HTTPException(status_code=400, detail="Nieznany identyfikator postaci.")
    if group_id and group_id not in LINES_BY_GROUP:
        raise HTTPException(status_code=400, detail="Nieznana grupa postaci.")
    query = q.strip().casefold()
    state = state_snapshot()
    format_candidates = [line for line in LINES if (not speaker_id or line["speaker_id"] == speaker_id) and (not group_id or line["group_id"] == group_id)]
    format_indexes = audio_library_format_indexes(format_candidates) if file_format else {}
    matching: list[tuple[dict[str, Any], dict[str, Any], Path]] = []
    if scan_id:
        with AUDIO_LIBRARY_PROGRESS_LOCK:
            now = time()
            for key, value in list(AUDIO_LIBRARY_PROGRESS.items()):
                if value.get("state") == "running":
                    AUDIO_LIBRARY_PROGRESS[key] = {**value, "state": "cancelled", "updated_at": now}
            expired = [key for key, value in AUDIO_LIBRARY_PROGRESS.items() if value.get("state") != "running" and now - value.get("updated_at", now) > 60]
            for key in expired:
                AUDIO_LIBRARY_PROGRESS.pop(key, None)
            AUDIO_LIBRARY_PROGRESS[scan_id] = {"state": "running", "scanned": 0, "total": len(LINES), "matched": 0, "updated_at": now}
    scan_cancelled = False
    try:
        audio_index = audio_library_audio_index(scan_id)
        for scanned, (line, marker, active_audio) in enumerate(audio_index, start=1):
            if scan_id and scanned % 100 == 1:
                with AUDIO_LIBRARY_PROGRESS_LOCK:
                    scan_cancelled = AUDIO_LIBRARY_PROGRESS.get(scan_id, {}).get("state") == "cancelled"
                if scan_cancelled:
                    break
            try:
                matches_filters = not (
                    (speaker_id and line["speaker_id"] != speaker_id)
                    or (group_id and line["group_id"] != group_id)
                    or (query and query not in f"{line['speaker_name']} {line['strref']} {line['english_text']} {effective_polish_text(line, state)}".casefold())
                )
                if matches_filters:
                    directory_formats = format_indexes.get(active_audio.parent, {})
                    matches_format = not file_format or audio_library_has_format(line, active_audio, marker, file_format, directory_formats)
                    if matches_format:
                        matching.append((line, marker, active_audio))
            finally:
                if scan_id and (scanned % 100 == 0 or scanned == len(audio_index)):
                    with AUDIO_LIBRARY_PROGRESS_LOCK:
                        current_progress = AUDIO_LIBRARY_PROGRESS.get(scan_id, {})
                        scan_cancelled = current_progress.get("state") == "cancelled"
                        if not scan_cancelled:
                            progress_scanned = round(scanned * len(LINES) / max(1, len(audio_index)))
                            AUDIO_LIBRARY_PROGRESS[scan_id] = {"state": "running", "scanned": progress_scanned, "total": len(LINES), "matched": len(matching), "updated_at": time()}
        if scan_id:
            with AUDIO_LIBRARY_PROGRESS_LOCK:
                scan_cancelled = scan_cancelled or AUDIO_LIBRARY_PROGRESS.get(scan_id, {}).get("state") == "cancelled"
        if scan_cancelled:
            raise HTTPException(status_code=409, detail="Wczytywanie listy zostało zastąpione nowszym filtrowaniem.")
    except Exception:
        with AUDIO_LIBRARY_PROGRESS_LOCK:
            cancelled = AUDIO_LIBRARY_PROGRESS.get(scan_id, {}).get("state") == "cancelled" if scan_id else False
        if scan_id and not scan_cancelled and not cancelled:
            with AUDIO_LIBRARY_PROGRESS_LOCK:
                AUDIO_LIBRARY_PROGRESS[scan_id] = {"state": "failed", "scanned": 0, "total": len(LINES), "matched": 0, "updated_at": time()}
        raise
    if sort_by == "format_asc":
        matching.sort(key=lambda item: (item[2].suffix.lower().lstrip("."), item[0]["speaker_name"].casefold(), str(item[0]["strref"]).casefold()))
    elif sort_by == "format_desc":
        matching.sort(key=lambda item: (item[2].suffix.lower().lstrip("."), item[0]["speaker_name"].casefold(), str(item[0]["strref"]).casefold()), reverse=True)
    total = len(matching)
    start = (page - 1) * page_size
    entries = [audio_library_entry(line, state, marker, audio) for line, marker, audio in matching[start:start + page_size]]
    if scan_id:
        with AUDIO_LIBRARY_PROGRESS_LOCK:
            if AUDIO_LIBRARY_PROGRESS.get(scan_id, {}).get("state") == "cancelled":
                raise HTTPException(status_code=409, detail="Wczytywanie listy zostało zastąpione nowszym filtrowaniem.")
            AUDIO_LIBRARY_PROGRESS[scan_id] = {"state": "completed", "scanned": len(LINES), "total": len(LINES), "matched": total, "updated_at": time()}
    return {"items": [entry for entry in entries if entry], "page": page, "page_size": page_size, "total": total, "pages": max(1, math.ceil(total / page_size))}


@app.get("/api/audio/library/progress/{scan_id}")
def audio_library_progress(scan_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{32}", scan_id):
        raise HTTPException(status_code=400, detail="Nieprawidłowy identyfikator skanowania biblioteki.")
    with AUDIO_LIBRARY_PROGRESS_LOCK:
        progress = AUDIO_LIBRARY_PROGRESS.get(scan_id)
        if not progress:
            raise HTTPException(status_code=404, detail="Nie znaleziono postępu wczytywania biblioteki.")
        return {key: value for key, value in progress.items() if key != "updated_at"}


@app.get("/api/audio/library/selection")
def audio_library_selection(
    speaker_id: str | None = None,
    group_id: str | None = None,
    q: str = Query(default="", max_length=160),
    file_format: str | None = Query(default=None, alias="format", max_length=4),
    exclude_format: str | None = Query(default=None, max_length=4),
) -> dict[str, Any]:
    validate_audio_library_formats(file_format, exclude_format)
    if speaker_id and speaker_id != NARRATOR_PROFILE_ID and speaker_id not in CHARACTER_BY_ID:
        raise HTTPException(status_code=400, detail="Nieznany identyfikator postaci.")
    if group_id and group_id not in LINES_BY_GROUP:
        raise HTTPException(status_code=400, detail="Nieznana grupa postaci.")
    query = q.strip().casefold()
    state = state_snapshot()
    format_candidates = [line for line in LINES if (not speaker_id or line["speaker_id"] == speaker_id) and (not group_id or line["group_id"] == group_id)]
    format_indexes = audio_library_format_indexes(format_candidates) if file_format or exclude_format else {}
    ids = []
    for line, marker, audio_path in audio_library_audio_index():
        if speaker_id and line["speaker_id"] != speaker_id:
            continue
        if group_id and line["group_id"] != group_id:
            continue
        if query and query not in f"{line['speaker_name']} {line['strref']} {line['english_text']} {effective_polish_text(line, state)}".casefold():
            continue
        directory_formats = format_indexes.get(audio_path.parent, {})
        if file_format and not audio_library_has_format(line, audio_path, marker, file_format, directory_formats):
            continue
        if exclude_format and audio_library_has_format(line, audio_path, marker, exclude_format, directory_formats):
            continue
        ids.append(line["id"])
    if len(ids) > 20000:
        raise HTTPException(status_code=413, detail="Zakres zawiera zbyt wiele plików do jednego zaznaczenia.")
    return {"ids": ids, "total": len(ids)}


def normalize_audio_version_deletion_items(raw_items: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_items, list) or not raw_items or len(raw_items) > MAX_AUDIO_VERSION_DELETION_ITEMS:
        raise HTTPException(status_code=400, detail=f"Wskaż od 1 do {MAX_AUDIO_VERSION_DELETION_ITEMS} wersji audio.")
    normalized = []
    seen = set()
    for raw_item in raw_items:
        if not isinstance(raw_item, dict):
            raise HTTPException(status_code=400, detail="Nieprawidłowa pozycja wersji audio.")
        line_id = raw_item.get("line_id")
        filename = raw_item.get("filename")
        line = LINE_BY_ID.get(line_id) if isinstance(line_id, str) else None
        path = audio_artifact_path(line, filename) if line else None
        if not line or not path:
            raise HTTPException(status_code=400, detail="Wskazana wersja audio ma nieprawidłowy identyfikator.")
        key = (line_id, filename)
        if key in seen:
            continue
        seen.add(key)
        normalized.append({"line_id": line_id, "filename": filename})
    if not normalized:
        raise HTTPException(status_code=400, detail="Nie wybrano wersji audio do usunięcia.")
    return normalized


def marker_after_audio_version_deletion(line: dict[str, Any], marker: dict[str, Any], filename: str, active_filename: str) -> dict[str, Any]:
    storage = marker.get("audio_storage")
    if isinstance(storage, dict):
        variants = [item for item in storage.get("variants", []) if isinstance(item, dict) and item.get("filename") != filename]
        next_storage = {**storage, "active_file": active_filename, "variants": variants}
    else:
        variants = [
            {key: item[key] for key in ("filename", "format", "quality", "sample_rate", "created_at") if key in item}
            for item in audio_storage_variants(line, marker)
            if item["filename"] not in {filename, active_filename}
        ]
        next_storage = {"active_file": active_filename, "variants": variants}
    return {**marker, "audio_storage": next_storage}


def delete_audio_version_file(item: dict[str, Any], job_id: str) -> int:
    line = LINE_BY_ID[item["line_id"]]
    filename = item["filename"]
    marker = read_audio_marker(line)
    path = audio_artifact_path(line, filename)
    active_path = active_generated_path(line, marker)
    variants = audio_storage_variants(line, marker)
    if not path or not path.is_file() or not any(variant["filename"] == filename for variant in variants):
        raise RuntimeError("Wersja zniknęła lub nie jest już widoczna w bibliotece.")
    if active_path.name == filename:
        raise RuntimeError("Aktywna wersja jest chroniona. Ustaw inną wersję aktywną i ponów operację.")
    generated_root = GENERATED_DIR.resolve()
    trash_dir = (generated_root / ".trash" / job_id).resolve()
    if not trash_dir.is_relative_to(generated_root):
        raise RuntimeError("Nieprawidłowa ścieżka robocza usuwania audio.")
    trash_dir.mkdir(parents=True, exist_ok=True)
    staged_path = trash_dir / f"{uuid.uuid4().hex}{path.suffix.lower()}"
    bytes_removed = path.stat().st_size
    next_marker = marker_after_audio_version_deletion(line, marker, filename, active_path.name)
    os.replace(path, staged_path)
    try:
        write_audio_marker(line, next_marker)
        staged_path.unlink()
    except Exception:
        if staged_path.exists():
            try:
                write_audio_marker(line, marker)
            finally:
                os.replace(staged_path, path)
        raise
    try:
        trash_dir.rmdir()
        trash_dir.parent.rmdir()
    except OSError:
        pass
    return bytes_removed


def update_audio_version_deletion_job(job_id: str, updates: dict[str, Any]) -> None:
    with JOB_LOCK:
        current = AUDIO_VERSION_DELETION_JOBS.get(job_id)
        if current:
            AUDIO_VERSION_DELETION_JOBS[job_id] = {**current, **updates}


def run_audio_version_deletion(job_id: str, items: list[dict[str, Any]]) -> None:
    errors = []
    deleted_count = 0
    bytes_removed = 0
    try:
        with GENERATION_LOCK:
            update_audio_version_deletion_job(job_id, {"state": "running"})
            for index, item in enumerate(items, start=1):
                update_audio_version_deletion_job(job_id, {"current": {"line_id": item["line_id"], "filename": item["filename"]}})
                try:
                    bytes_removed += delete_audio_version_file(item, job_id)
                    deleted_count += 1
                except Exception as error:
                    errors.append({"line_id": item["line_id"], "filename": item["filename"], "message": str(error)})
                    LOGGER.exception("Nie udało się usunąć wersji audio %s dla kwestii %s.", item["filename"], item["line_id"])
                update_audio_version_deletion_job(job_id, {"completed": index, "deleted": deleted_count, "failed": len(errors), "bytes_removed": bytes_removed, "errors": errors[-100:]})
        final_state = "completed_with_errors" if errors else "completed"
        update_audio_version_deletion_job(job_id, {"state": final_state, "current": None, "finished_at": time()})
    except Exception as error:
        LOGGER.exception("Zadanie usuwania wersji audio %s zakończyło się błędem.", job_id)
        update_audio_version_deletion_job(job_id, {"state": "failed", "current": None, "error": str(error), "finished_at": time()})


def update_audio_version_selection_job(job_id: str, updates: dict[str, Any]) -> None:
    with JOB_LOCK:
        current = AUDIO_VERSION_SELECTION_JOBS.get(job_id)
        if current:
            AUDIO_VERSION_SELECTION_JOBS[job_id] = {**current, **updates}


def run_audio_version_selection(job_id: str) -> None:
    selected_items = []
    selected_bytes = 0
    try:
        update_audio_version_selection_job(job_id, {"state": "running"})
        for index, line in enumerate(LINES, start=1):
            marker = read_audio_marker(line)
            for variant in audio_storage_variants(line, marker):
                if variant["active"]:
                    continue
                selected_items.append({"line_id": line["id"], "filename": variant["filename"], "size_bytes": variant["size_bytes"]})
                selected_bytes += variant["size_bytes"]
                if len(selected_items) > MAX_AUDIO_VERSION_DELETION_ITEMS:
                    raise ValueError(f"Projekt ma ponad {MAX_AUDIO_VERSION_DELETION_ITEMS} nieaktywnych wersji; zaznacz je na kilku stronach.")
            if index % MAX_AUDIO_VERSION_SELECTION_UPDATES == 0 or index == len(LINES):
                update_audio_version_selection_job(job_id, {"completed": index, "selected": len(selected_items), "bytes_selected": selected_bytes})
        update_audio_version_selection_job(job_id, {"state": "completed", "completed": len(LINES), "selected": len(selected_items), "bytes_selected": selected_bytes, "items": selected_items, "finished_at": time()})
    except Exception as error:
        LOGGER.exception("Nie udało się zebrać nieaktywnych wersji audio do zaznaczenia.")
        update_audio_version_selection_job(job_id, {"state": "failed", "items": [], "error": str(error), "finished_at": time()})


@app.post("/api/audio/versions/selections")
def start_audio_version_selection() -> dict[str, Any]:
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Zakończ generowanie, konwersję, usuwanie lub kompilację przed skanowaniem wersji.")
        if any(job["state"] in {"queued", "running"} for job in AUDIO_VERSION_SELECTION_JOBS.values()):
            raise HTTPException(status_code=409, detail="Skanowanie nieaktywnych wersji już trwa.")
        for job_id in list(AUDIO_VERSION_SELECTION_JOBS):
            del AUDIO_VERSION_SELECTION_JOBS[job_id]
        job_id = uuid.uuid4().hex
        AUDIO_VERSION_SELECTION_JOBS[job_id] = {"id": job_id, "state": "queued", "total": len(LINES), "completed": 0, "selected": 0, "items": [], "started_at": time()}
    try:
        threading.Thread(target=run_audio_version_selection, args=(job_id,), daemon=True, name="audio-version-selection").start()
    except RuntimeError as error:
        with JOB_LOCK:
            AUDIO_VERSION_SELECTION_JOBS.pop(job_id, None)
        raise HTTPException(status_code=503, detail="Nie udało się uruchomić skanowania wersji audio.") from error
    return {"job_id": job_id, "total": len(LINES)}


@app.get("/api/audio/versions/selections/active")
def active_audio_version_selection() -> dict[str, Any] | None:
    with JOB_LOCK:
        job = next(
            (job for job in reversed(list(AUDIO_VERSION_SELECTION_JOBS.values())) if job.get("state") in {"queued", "running"}),
            None,
        )
        return {key: copy.deepcopy(value) for key, value in job.items() if key != "items"} if job else None


@app.get("/api/audio/versions/selections/{job_id}")
def audio_version_selection_status(job_id: str) -> dict[str, Any]:
    with JOB_LOCK:
        job = AUDIO_VERSION_SELECTION_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania skanowania wersji audio.")
        result = {key: copy.deepcopy(value) for key, value in job.items() if key != "items"}
        if job.get("state") == "completed":
            result["items"] = copy.deepcopy(job.get("items", []))
        return result


@app.post("/api/audio/versions/deletions")
def start_audio_version_deletion(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Zakończ generowanie, konwersję lub kompilację przed usuwaniem wersji audio.")
        items = normalize_audio_version_deletion_items(payload.get("items"))
        job_id = uuid.uuid4().hex
        AUDIO_VERSION_DELETION_JOBS[job_id] = {"id": job_id, "state": "queued", "total": len(items), "completed": 0, "deleted": 0, "failed": 0, "bytes_removed": 0, "errors": [], "started_at": time()}
    try:
        threading.Thread(target=run_audio_version_deletion, args=(job_id, items), daemon=True, name="audio-version-deletion").start()
    except RuntimeError as error:
        with JOB_LOCK:
            AUDIO_VERSION_DELETION_JOBS.pop(job_id, None)
        raise HTTPException(status_code=503, detail="Nie udało się uruchomić zadania usuwania wersji audio.") from error
    return {"job_id": job_id, "total": len(items)}


@app.get("/api/audio/versions/deletions/active")
def active_audio_version_deletion() -> dict[str, Any] | None:
    with JOB_LOCK:
        job = next(
            (job for job in reversed(list(AUDIO_VERSION_DELETION_JOBS.values())) if job.get("state") in {"queued", "running"}),
            None,
        )
        return copy.deepcopy(job) if job else None


@app.get("/api/audio/versions/deletions/{job_id}")
def audio_version_deletion_status(job_id: str) -> dict[str, Any]:
    with JOB_LOCK:
        job = AUDIO_VERSION_DELETION_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania usuwania wersji audio.")
        return copy.deepcopy(job)


@app.post("/api/audio/{line_id}/active")
def set_active_audio_variant(line_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    filename = payload.get("filename")
    if not line:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    path = audio_artifact_path(line, filename)
    if not path or not path.is_file() or not any(item["filename"] == filename for item in audio_storage_variants(line)):
        raise HTTPException(status_code=400, detail="Wybierz zapisany wariant tego nagrania.")
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Nie można zmienić aktywnego pliku podczas trwania operacji.")
        marker = read_audio_marker(line)
        storage = marker.get("audio_storage") if isinstance(marker.get("audio_storage"), dict) else {}
        next_marker = {**marker, "audio_storage": {**storage, "active_file": filename}}
        if storage.get("active_file") != filename:
            next_marker.pop("model_audio", None)
            update_state(lambda current: {**current, "approved_ids": [item for item in current["approved_ids"] if item != line_id]})
        write_audio_marker(line, next_marker)
    return {"id": line_id, "active_file": filename, "format": path.suffix.lower().lstrip(".")}


def resolve_audio_conversion_lines(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    scope = payload.get("scope")
    skipped = 0
    if scope == "selected":
        requested = payload.get("ids")
        if not isinstance(requested, list) or not requested or len(requested) > 20000 or any(not isinstance(item, str) or item not in LINE_BY_ID for item in requested):
            raise HTTPException(status_code=400, detail="Wskaż prawidłowe kwestie do konwersji.")
        candidates = [LINE_BY_ID[line_id] for line_id in dict.fromkeys(requested)]
    elif scope == "speaker":
        speaker_id = payload.get("speaker_id")
        if not isinstance(speaker_id, str) or speaker_id not in CHARACTER_BY_ID:
            raise HTTPException(status_code=400, detail="Wskaż prawidłową postać.")
        candidates = LINES_BY_CHARACTER[speaker_id]
    elif scope == "group":
        group_id = payload.get("group_id")
        if not isinstance(group_id, str) or group_id not in LINES_BY_GROUP:
            raise HTTPException(status_code=400, detail="Wskaż prawidłową grupę postaci.")
        candidates = LINES_BY_GROUP[group_id]
    elif scope == "project":
        candidates = LINES
    elif scope == "missing_ogg":
        audio_index = audio_library_audio_index()
        indexed_lines = [(line, marker, active_audio) for line, marker, active_audio in audio_index]
        format_indexes = audio_library_format_indexes([line for line, _marker, _active_audio in indexed_lines])
        candidates = [
            line for line, marker, active_audio in indexed_lines
            if not audio_library_has_format(
                line, active_audio, marker, "ogg", format_indexes.get(active_audio.parent, {}),
            )
        ]
        skipped = len(LINES) - len(candidates)
    else:
        raise HTTPException(status_code=400, detail="Nieobsługiwany zakres konwersji.")
    state = state_snapshot()
    # File existence checks run in the background worker so a whole-project request returns immediately and reports skipped files through live progress.
    eligible = [line for line in candidates if not is_silent_strref(line, state)]
    return eligible, skipped + len(candidates) - len(eligible)


def converted_variant_filename(line: dict[str, Any], audio_format: str) -> str:
    return f"{line['id']}.variant-{uuid.uuid4().hex[:12]}.{audio_format}"


def nameless_audio_missing_ogg() -> tuple[list[dict[str, Any]], int]:
    items = []
    skipped = 0
    records_by_ref = state_snapshot().get("nameless_responses", {})
    if not isinstance(records_by_ref, dict):
        return items, skipped
    for raw_ref, records in records_by_ref.items():
        if not str(raw_ref).isdigit() or not isinstance(records, list):
            continue
        for version in records:
            version_id = version.get("id") if isinstance(version, dict) else None
            if not isinstance(version_id, str) or not re.fullmatch(r"[a-f0-9]{32}", version_id):
                continue
            strref = int(raw_ref)
            source = safe_nameless_record_path(strref, version_id)
            if not source.is_file() or nameless_ogg_is_current(source):
                skipped += 1
                continue
            items.append({"strref": strref, "version": version_id, "source": source})
    return items, skipped


def nameless_audio_selected_ogg(raw_items: Any) -> tuple[list[dict[str, Any]], int]:
    if not isinstance(raw_items, list) or not 1 <= len(raw_items) <= 50000:
        raise HTTPException(400, "Wybierz od 1 do 50 000 wersji Bezimiennego do konwersji.")
    state = state_snapshot()
    records = state.get("nameless_responses", {})
    selected: list[dict[str, Any]] = []
    skipped = 0
    seen: set[tuple[int, str]] = set()
    for item in raw_items:
        if (not isinstance(item, dict) or type(item.get("strref")) is not int or item["strref"] < 0
                or not isinstance(item.get("version"), str) or not re.fullmatch(r"[a-f0-9]{32}", item["version"])):
            raise HTTPException(400, "Lista zawiera nieprawidłową wersję odpowiedzi.")
        strref, version = item["strref"], item["version"]
        key = (strref, version)
        if key in seen:
            continue
        seen.add(key)
        if not any(record.get("id") == version for record in records.get(str(strref), [])):
            raise HTTPException(404, f"Nie znaleziono wersji STRREF {strref}.")
        source = safe_nameless_record_path(strref, version)
        if not source.is_file() or nameless_ogg_is_current(source):
            skipped += 1
            continue
        selected.append({"strref": strref, "version": version, "source": source})
    return selected, skipped


def run_audio_conversion(
    job_id: str, lines: list[dict[str, Any]], profile: dict[str, str], mode: str,
    skipped: int, cancel_event: threading.Event, nameless_items: list[dict[str, Any]] | None = None,
) -> None:
    nameless_items = nameless_items or []
    total = len(lines) + len(nameless_items)
    with AUDIO_CONVERSION_LOCK:
        AUDIO_CONVERSION_JOBS[job_id] = {**AUDIO_CONVERSION_JOBS[job_id], "state": "running"}
    LOGGER.info("Konwersja audio %s: rozpoczęto, plików %s (dialogi %s, Bezimienny %s), tryb %s.", job_id, total, len(lines), len(nameless_items), mode)
    try:
        with GENERATION_LOCK:
            for index, line in enumerate(lines, start=1):
                if cancel_event.is_set():
                    break
                with AUDIO_CONVERSION_LOCK:
                    AUDIO_CONVERSION_JOBS[job_id] = {**AUDIO_CONVERSION_JOBS[job_id], "current_line_id": line["id"], "stage": "scanning"}
                source = active_generated_path(line)
                if not source.is_file():
                    with AUDIO_CONVERSION_LOCK:
                        current = AUDIO_CONVERSION_JOBS[job_id]
                        AUDIO_CONVERSION_JOBS[job_id] = {**current, "completed": current["completed"] + 1, "skipped": current["skipped"] + 1}
                    continue
                with AUDIO_CONVERSION_LOCK:
                    AUDIO_CONVERSION_JOBS[job_id] = {**AUDIO_CONVERSION_JOBS[job_id], "stage": "converting"}
                filename = converted_variant_filename(line, profile["format"]) if mode == "variant" else f"{line['id']}.{profile['format']}"
                destination = audio_artifact_path(line, filename)
                temporary = None
                backup_paths: list[tuple[Path, Path]] = []
                output_installed = False
                try:
                    if destination is None:
                        raise RuntimeError("Nie udało się przygotować bezpiecznej ścieżki docelowej.")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    temporary = destination.with_name(destination.stem + ".tmp-" + uuid.uuid4().hex[:8] + destination.suffix)
                    conversion = convert_audio_file(source, temporary, profile)
                    if cancel_event.is_set():
                        temporary.unlink(missing_ok=True)
                        break
                    next_variants = []
                    marker = read_audio_marker(line)
                    storage = marker.get("audio_storage") if isinstance(marker.get("audio_storage"), dict) else {}
                    existing_variants = [item for item in storage.get("variants", []) if isinstance(item, dict)]
                    old_active_name = storage.get("active_file") or generated_path(line).name
                    old_active_path = audio_artifact_path(line, old_active_name)
                    if mode == "replace":
                        backups_to_make = []
                        for old_path in (source, destination):
                            if old_path.is_file() and all(old_path != prior for prior in backups_to_make):
                                backups_to_make.append(old_path)
                        for old_path in backups_to_make:
                            backup_name = converted_variant_filename(line, old_path.suffix.lower().lstrip("."))
                            backup_path = audio_artifact_path(line, backup_name)
                            if backup_path is None:
                                raise RuntimeError("Nie udało się przygotować kopii poprzedniego pliku.")
                            old_path.replace(backup_path)
                            backup_paths.append((backup_path, old_path))
                            next_variants.append({"filename": backup_name, "format": old_path.suffix.lower().lstrip("."), "quality": "backup", "sample_rate": "source", "created_at": time()})
                        for item in existing_variants:
                            if item.get("filename") not in {old_active_name, *(backup.name for backup, _ in backup_paths)}:
                                next_variants.append(item)
                    else:
                        next_variants = list(existing_variants)
                        if old_active_name and not any(item.get("filename") == old_active_name for item in next_variants):
                            if old_active_path and old_active_path.is_file():
                                next_variants.append({"filename": old_active_name, "format": old_active_path.suffix.lower().lstrip("."), "quality": "previous", "sample_rate": "source", "created_at": time()})
                    if destination.exists():
                        destination.unlink()
                    temporary.replace(destination)
                    output_installed = True
                    next_variants = [item for item in next_variants if item.get("filename") != filename]
                    next_variants.append({"filename": filename, "format": profile["format"], "quality": profile["quality"], "sample_rate": profile["sample_rate"], "created_at": time()})
                    marker_data = {**marker, "audio_storage": {"active_file": filename, "variants": next_variants}}
                    write_audio_marker(line, marker_data)
                    with AUDIO_CONVERSION_LOCK:
                        current = AUDIO_CONVERSION_JOBS[job_id]
                        AUDIO_CONVERSION_JOBS[job_id] = {**current, "completed": current["completed"] + 1, "bytes_before": current["bytes_before"] + conversion["source_bytes"], "bytes_after": current["bytes_after"] + conversion["output_bytes"], "current_line_id": None}
                except Exception as error:
                    if temporary is not None:
                        temporary.unlink(missing_ok=True)
                    if output_installed and destination and destination.exists():
                        destination.unlink()
                    for backup_path, original_path in reversed(backup_paths):
                        if backup_path.exists() and not original_path.exists():
                            backup_path.replace(original_path)
                    with AUDIO_CONVERSION_LOCK:
                        current = AUDIO_CONVERSION_JOBS[job_id]
                        AUDIO_CONVERSION_JOBS[job_id] = {**current, "completed": current["completed"] + 1, "failed": current["failed"] + 1, "errors": [*current["errors"], {"line_id": line["id"], "message": str(error)}][-50:], "current_line_id": None}
                    LOGGER.exception("Konwersja audio %s: błąd dla STRREF %s.", job_id, line["strref"])
                else:
                    LOGGER.info("Konwersja audio %s: [%s/%s] STRREF %s gotowe.", job_id, index, total, line["strref"])
            for index, item in enumerate(nameless_items, start=len(lines) + 1):
                if cancel_event.is_set():
                    break
                source = item["source"]
                destination = source.with_suffix(".ogg")
                with AUDIO_CONVERSION_LOCK:
                    AUDIO_CONVERSION_JOBS[job_id] = {
                        **AUDIO_CONVERSION_JOBS[job_id],
                        "current_line_id": f"nameless:{item['strref']}", "stage": "converting",
                    }
                temporary = destination.with_name(destination.stem + ".tmp-" + uuid.uuid4().hex[:8] + ".ogg")
                try:
                    if nameless_ogg_is_current(source):
                        with AUDIO_CONVERSION_LOCK:
                            current = AUDIO_CONVERSION_JOBS[job_id]
                            AUDIO_CONVERSION_JOBS[job_id] = {
                                **current, "completed": current["completed"] + 1,
                                "skipped": current["skipped"] + 1, "current_line_id": None,
                            }
                        continue
                    conversion = convert_audio_file(source, temporary, profile)
                    if cancel_event.is_set():
                        temporary.unlink(missing_ok=True)
                        break
                    os.replace(temporary, destination)
                    with AUDIO_CONVERSION_LOCK:
                        current = AUDIO_CONVERSION_JOBS[job_id]
                        AUDIO_CONVERSION_JOBS[job_id] = {
                            **current, "completed": current["completed"] + 1,
                            "bytes_before": current["bytes_before"] + conversion["source_bytes"],
                            "bytes_after": current["bytes_after"] + conversion["output_bytes"],
                            "current_line_id": None,
                        }
                    LOGGER.info(
                        "Konwersja audio %s: [%s/%s] odpowiedź Bezimiennego STRREF %s gotowa.",
                        job_id, index, total, item["strref"],
                    )
                except Exception as error:
                    temporary.unlink(missing_ok=True)
                    with AUDIO_CONVERSION_LOCK:
                        current = AUDIO_CONVERSION_JOBS[job_id]
                        AUDIO_CONVERSION_JOBS[job_id] = {
                            **current, "completed": current["completed"] + 1,
                            "failed": current["failed"] + 1,
                            "errors": [*current["errors"], {
                                "line_id": f"nameless:{item['strref']}", "message": str(error),
                            }][-50:], "current_line_id": None,
                        }
                    LOGGER.exception("Konwersja audio %s: błąd odpowiedzi Bezimiennego STRREF %s.", job_id, item["strref"])
            with AUDIO_CONVERSION_LOCK:
                current = AUDIO_CONVERSION_JOBS[job_id]
                state = "cancelled" if cancel_event.is_set() else "completed_with_errors" if current["failed"] else "completed"
                AUDIO_CONVERSION_JOBS[job_id] = {**current, "state": state, "stage": "finished", "current_line_id": None, "finished_at": time()}
            LOGGER.info("Konwersja audio %s: %s, zakończono %s/%s plików.", job_id, state, AUDIO_CONVERSION_JOBS[job_id]["completed"], total)
    except Exception as error:
        with AUDIO_CONVERSION_LOCK:
            AUDIO_CONVERSION_JOBS[job_id] = {**AUDIO_CONVERSION_JOBS[job_id], "state": "failed", "stage": "finished", "errors": [{"message": str(error)}], "finished_at": time()}
        LOGGER.exception("Konwersja audio %s zakończyła się błędem.", job_id)
    finally:
        with AUDIO_CONVERSION_LOCK:
            AUDIO_CONVERSION_CANCEL_EVENTS.pop(job_id, None)


@app.post("/api/audio/conversions")
def start_audio_conversion(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    try:
        profile = normalize_audio_output_profile(payload.get("profile"))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    mode = payload.get("mode", "variant")
    if not isinstance(mode, str) or mode not in {"variant", "replace"}:
        raise HTTPException(status_code=400, detail="Wybierz zapis nowej wersji albo podmianę aktywnego pliku.")
    scope = payload.get("scope")
    if scope in {"missing_ogg", "nameless_selected"}:
        profile = {**profile, "format": "ogg"}
        mode = "variant"
    if scope == "nameless_selected":
        lines, skipped, nameless_items, nameless_skipped = [], 0, [], 0
    elif scope == "missing_ogg":
        lines, skipped = resolve_audio_conversion_lines(payload)
        nameless_items, nameless_skipped = [], 0
    else:
        lines, skipped = resolve_audio_conversion_lines(payload)
        nameless_items, nameless_skipped = [], 0
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Zakończ generowanie, konwersję lub kompilację przed rozpoczęciem nowej operacji.")
        if scope == "nameless_selected":
            nameless_items, nameless_skipped = nameless_audio_selected_ogg(payload.get("nameless_items"))
        elif scope == "missing_ogg":
            nameless_items, nameless_skipped = nameless_audio_missing_ogg()
        skipped += nameless_skipped
        total = len(lines) + len(nameless_items)
        if not total:
            detail = (
                "Wszystkie wygenerowane pliki mają już odpowiednik OGG."
                if scope == "missing_ogg"
                else "W wybranym zakresie nie ma wygenerowanych plików do konwersji."
            )
            raise HTTPException(status_code=409, detail=detail)
        with AUDIO_CONVERSION_LOCK:
            job_id = uuid.uuid4().hex
            cancel_event = threading.Event()
            AUDIO_CONVERSION_JOBS[job_id] = {"id": job_id, "state": "queued", "stage": "queued", "total": total, "completed": 0, "skipped": skipped, "failed": 0, "bytes_before": 0, "bytes_after": 0, "profile": profile, "mode": mode, "current_line_id": None, "errors": [], "started_at": time()}
            AUDIO_CONVERSION_CANCEL_EVENTS[job_id] = cancel_event
        threading.Thread(target=run_audio_conversion, args=(job_id, lines, profile, mode, skipped, cancel_event, nameless_items), daemon=True).start()
    return {"job_id": job_id, "total": total, "skipped": skipped}


@app.get("/api/audio/conversions/{job_id}")
def audio_conversion_status(job_id: str) -> dict[str, Any]:
    with AUDIO_CONVERSION_LOCK:
        job = AUDIO_CONVERSION_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania konwersji audio.")
        return copy.deepcopy(job)


@app.post("/api/audio/conversions/{job_id}/cancel")
def cancel_audio_conversion(job_id: str) -> dict[str, Any]:
    with AUDIO_CONVERSION_LOCK:
        job = AUDIO_CONVERSION_JOBS.get(job_id)
        event = AUDIO_CONVERSION_CANCEL_EVENTS.get(job_id)
        if not job or not event:
            raise HTTPException(status_code=404, detail="Nie znaleziono aktywnego zadania konwersji audio.")
        event.set()
        AUDIO_CONVERSION_JOBS[job_id] = {**job, "state": "cancelling"}
        return copy.deepcopy(AUDIO_CONVERSION_JOBS[job_id])


@app.middleware("http")
async def protect_local_mutations(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if not is_local_mutation_origin(request, origin):
            return PlainTextResponse("Cross-origin mutation rejected.", status_code=403)
    response = await call_next(request)
    if response.headers.get("content-type", "").startswith("application/json"):
        response.headers["content-type"] = "application/json; charset=utf-8"
    return response


@app.get("/")
def home() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


def _stream_progress_response(
    request: Request,
    calculate: Callable[[Callable[..., None]], Any],
    thread_name: str,
) -> StreamingResponse:
    events: Queue = Queue()
    finished = object()
    cancelled = threading.Event()

    def report_progress(completed: int, total: int, detail: str | None = None) -> None:
        if cancelled.is_set():
            raise InterruptedError("Startup request was cancelled.")
        event = {"type": "progress", "completed": completed, "total": total}
        if detail:
            event["detail"] = detail
        events.put(event)

    def worker() -> None:
        try:
            try:
                parameters = inspect.signature(calculate).parameters.values()
                accepts_progress = any(
                    parameter.kind in {parameter.POSITIONAL_ONLY, parameter.POSITIONAL_OR_KEYWORD, parameter.VAR_POSITIONAL}
                    for parameter in parameters
                )
            except (TypeError, ValueError):
                accepts_progress = True
            result = calculate(report_progress) if accepts_progress else calculate()  # type: ignore[call-arg]
            if not cancelled.is_set():
                events.put({"type": "complete", "result": result})
        except InterruptedError:
            pass
        except Exception:
            LOGGER.exception("Startup progress task failed: %s", thread_name)
            if not cancelled.is_set():
                events.put({"type": "error", "message": "Nie udało się wczytać danych modułu."})
        finally:
            events.put(finished)

    threading.Thread(target=worker, name=thread_name, daemon=True).start()

    async def stream_events():
        try:
            yield "data: " + json.dumps({"type": "progress", "completed": 0, "total": 1}) + "\n\n"
            while not await request.is_disconnected():
                try:
                    event = await asyncio.to_thread(events.get, True, 0.25)
                except Empty:
                    yield ": keep-alive\n\n"
                    continue
                if event is finished:
                    break
                yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
        finally:
            cancelled.set()

    return StreamingResponse(
        stream_events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/summary")
def summary(include_model_counts: bool = True) -> dict[str, Any]:
    return _summary_data(include_model_counts=include_model_counts)


def _summary_data(progress_callback=None, include_model_counts: bool = True) -> dict[str, Any]:
    if progress_callback:
        progress_callback(0, 1, "Odczytuję stan projektu")
    state = state_snapshot()
    approved_ids = set(state["approved_ids"])
    package_lines = tuple(canonical_package_lines())
    progress_total = len(LINES) * 2 + len(package_lines) + 1 + int(include_model_counts)
    progress_batch = max(1, progress_total // 100)
    if progress_callback:
        progress_callback(1, progress_total, "Indeksuję pliki audio")
    audio_statuses = project_audio_status_index(
        state,
        summary_only=True,
        progress_callback=lambda completed, index_total: progress_callback(
            1 + round(completed * len(LINES) / max(1, index_total)),
            progress_total,
            f"Indeksuję pliki audio: {completed:,} / {index_total:,}".replace(",", " "),
        ) if progress_callback else None,
    )
    group_names = (("companions", "Towarzysze"), ("key_npcs", "Ważni NPC"), ("side_npcs", "NPC poboczni"), ("minor_npcs", "NPC pomniejsi"))
    group_counts = {group_id: {"total": 0, "generated": 0, "approved": 0, "to_review": 0} for group_id, _ in group_names}
    generated = 0
    approved = 0
    to_review = 0
    completed = 0
    saved_audio_count = 0
    silent_count = 0
    for line_index, line in enumerate(LINES, start=1):
        audio_status = audio_statuses[line["id"]]
        saved = audio_status["saved"]
        current = audio_status["current"]
        is_approved = audio_status.get("approved", saved and line["id"] in approved_ids)
        ready = current or is_approved
        is_pending = saved and not is_approved
        silent = is_silent_strref(line, state)
        silent_count += silent
        generated += ready
        approved += is_approved
        to_review += is_pending
        completed += ready or silent
        saved_audio_count += saved
        counts = group_counts.get(line["group_id"])
        if counts is not None:
            counts["total"] += 1
            counts["generated"] += ready
            counts["approved"] += is_approved
            counts["to_review"] += is_pending
        progress_done = 1 + len(LINES) + line_index
        if progress_callback and (progress_done % progress_batch == 0 or progress_done == progress_total):
            progress_callback(progress_done, progress_total, f"Podsumowuję dialogi: {line_index:,} / {len(LINES):,}".replace(",", " "))
    queued = sum(status in {"queued", "generating"} for status in LINE_JOB_STATUS.values())
    group_stats = [{"id": group_id, "name": group_name, **group_counts[group_id]} for group_id, group_name in group_names]
    excluded = excluded_strrefs(state)
    missing_strrefs = set()
    long_resref_count = 0
    for package_index, line in enumerate(package_lines, start=1):
        if line["strref"] not in excluded and not has_polish_text(effective_polish_text(line, state)) and not is_silent_strref(line, state):
            missing_strrefs.add(line["strref"])
        long_resref_count += len(str(line.get("resref") or "")) > 8
        progress_done = 1 + len(LINES) * 2 + package_index
        if progress_callback and (progress_done % progress_batch == 0 or progress_done == progress_total):
            progress_callback(progress_done, progress_total, f"Sprawdzam kompletność paczki: {package_index:,} / {len(package_lines):,}".replace(",", " "))
    result = {
        "total": len(LINES),
        "characters": len(CHARACTER_BY_ID),
        "generated": generated,
        "to_review": to_review,
        "completed": completed,
        "approved": approved,
        "selected": len(state["selected_ids"]),
        "queued": queued,
        "group_stats": group_stats,
        "conflicting_strrefs": MANIFEST["summary"]["conflicting_strrefs"],
        "missing_polish_text": len(missing_strrefs),
        "saved_polish_audio": saved_audio_count,
        "silent": silent_count,
        "long_resref_count": long_resref_count,
        "selected_engine": state.get("tts_engine", "voxcpm2"),
    }
    if include_model_counts:
        if progress_callback:
            progress_callback(progress_total - 1, progress_total, "Zliczam nagrania według modeli")
        result["model_audio_counts"] = model_audio_catalog()
    if progress_callback:
        progress_callback(progress_total, progress_total, "Podsumowanie gotowe")
    return result


@app.get("/api/summary/progress")
async def summary_with_progress(request: Request) -> StreamingResponse:
    include_model_counts = request.query_params.get("include_model_counts", "true").casefold() != "false"
    return _stream_progress_response(
        request,
        lambda progress: _summary_data(progress, include_model_counts=include_model_counts),
        "startup-summary",
    )


@app.get("/api/report")
def report() -> dict[str, Any]:
    report_path = MANIFEST_PATH.with_name("dialogues-report.json")
    if not report_path.is_file():
        return {"summary": MANIFEST["summary"], "conflicts": []}
    return json.loads(report_path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _cached_revoiced_coverage(signature: tuple[tuple[str, int, int], ...]) -> dict[str, Any]:
    del signature
    source_path = REVOICED_ROOT / "tra" / "voices.tra"
    if not source_path.is_file():
        return {"summary": {}, "items": [], "error": f"Nie znaleziono źródła PST Revoiced EE: {source_path}"}
    english_path = GAME_ROOT_AT_START / "lang" / "en_US" / "dialog.tlk"
    polish_path = GAME_ROOT_AT_START / "lang" / CONFIG.get("game", {}).get("language", "pl_PL") / "dialog.tlk"
    if not english_path.is_file() or not polish_path.is_file():
        missing = [str(path) for path in (english_path, polish_path) if not path.is_file()]
        return {"summary": {}, "items": [], "error": "Brak plików TLK: " + ", ".join(missing)}
    from scripts.build_dialogue_manifest import parse_tra

    dialogue_index = MANIFEST.get("dialogue_reference_index")
    if isinstance(dialogue_index, dict):
        normalized_dialogue_index = {int(key): value for key, value in dialogue_index.items()}
    else:
        normalized_dialogue_index = {}
        for line in MANIFEST.get("lines", []):
            if line.get("game_dialog_resources"):
                normalized_dialogue_index.setdefault(int(line["strref"]), line["game_dialog_resources"])
    result = revoiced_coverage.build_coverage_report(
        parse_tra(source_path),
        MANIFEST.get("lines", []),
        read_tlk(english_path, "cp1252"),
        read_tlk(polish_path),
        normalized_dialogue_index,
    )
    result["dialogue_index_complete"] = isinstance(dialogue_index, dict)
    result["_source_strrefs"] = frozenset(
        item["strref"] for item in result.get("items", [])
        if item.get("source") == "revoiced" and isinstance(item.get("strref"), int)
    )
    return result


def get_revoiced_coverage_report() -> dict[str, Any]:
    source_path = REVOICED_ROOT / "tra" / "voices.tra"
    english_path = GAME_ROOT_AT_START / "lang" / "en_US" / "dialog.tlk"
    polish_path = GAME_ROOT_AT_START / "lang" / CONFIG.get("game", {}).get("language", "pl_PL") / "dialog.tlk"
    fingerprint_paths = (source_path, english_path, polish_path, MANIFEST_PATH, GAME_ROOT_AT_START / "chitin.key")
    fingerprint = []
    for path in fingerprint_paths:
        try:
            stat_result = path.stat()
            fingerprint.append((str(path.resolve()), stat_result.st_mtime_ns, stat_result.st_size))
        except OSError:
            fingerprint.append((str(path.resolve()), -1, -1))
    return _cached_revoiced_coverage(tuple(fingerprint))


def revoiced_source_strrefs(report_data: dict[str, Any]) -> frozenset[int]:
    indexed = report_data.get("_source_strrefs")
    if isinstance(indexed, frozenset):
        return indexed
    return frozenset(
        item["strref"] for item in report_data.get("items", [])
        if item.get("source") == "revoiced" and isinstance(item.get("strref"), int)
    )


def _sigilEnglishSourceStrrefs(catalog: dict[str, Any] | None = None) -> frozenset[int]:
    if catalog is None and not SIGIL_CATALOG_PATH.is_file():
        return frozenset()
    sourceCatalog = catalog if catalog is not None else _readSigilCatalog()
    return frozenset(
        strref for item in sourceCatalog.get("items", [])
        if isinstance((strref := item.get("strref")), int)
        and isinstance(item.get("sources"), dict)
        and bool(item["sources"].get("en"))
    )


def _sigilCatalogEn2ReadAloudItem(strref: int, catalog: dict[str, Any] | None = None) -> dict[str, Any] | None:
    sourceCatalog = catalog if catalog is not None else _readSigilCatalog()
    item = next((row for row in sourceCatalog.get("items", []) if row.get("strref") == strref), None)
    return item if item and _sigilCatalogHasEn2ReadAloudSource(item) else None


def _sigilCatalogItemForStrref(strref: int) -> dict[str, Any] | None:
    return next((row for row in _readSigilCatalog().get("items", []) if row.get("strref") == strref), None)


def revoiced_voice_audio_index(
    state: dict[str, Any], catalog: dict[str, Any] | None = None,
) -> dict[int, list[dict[str, Any]]]:
    audio_by_strref: dict[int, list[dict[str, Any]]] = {}
    for speaker_id, samples in state.get("voice_samples", {}).items():
        if not valid_voice_profile_id(speaker_id):
            continue
        sample_root = (VOICE_SAMPLE_DIR / speaker_id).resolve()
        for sample in samples:
            strref = sample.get("revoiced_strref")
            sample_id = sample.get("id")
            if sample.get("purpose") != "revoiced-polish" or not isinstance(strref, int):
                continue
            if not isinstance(sample_id, str) or not re.fullmatch(r"[a-f0-9]{32}", sample_id):
                continue
            path = VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav"
            if path.is_symlink() or path.resolve().parent != sample_root or not path.is_file():
                continue
            audio_by_strref.setdefault(strref, []).append({
                **sample,
                "speaker_id": speaker_id,
                "source_kind": "voice_sample",
                "source_label": "próbka EN2",
                "audio_url": f"/api/voices/{speaker_id}/samples/{sample_id}/audio",
            })
    return audio_by_strref


def sigil_catalog_audio_index(state: dict[str, Any], catalog: dict[str, Any]) -> dict[int, list[dict[str, Any]]]:
    items = {int(item["strref"]): item for item in catalog.get("items", []) if isinstance(item.get("strref"), int)}
    audioByStrref: dict[int, list[dict[str, Any]]] = {}
    for speakerId, samples in state.get("voice_samples", {}).items():
        if not valid_voice_profile_id(speakerId):
            continue
        sampleRoot = (VOICE_SAMPLE_DIR / speakerId).resolve()
        for sample in samples:
            strref = sample.get("sigil_catalog_strref")
            sampleId = sample.get("id")
            if (sample.get("purpose") != "sigil-catalog-polish" or not isinstance(strref, int)
                    or not isinstance(sampleId, str) or not re.fullmatch(r"[a-f0-9]{32}", sampleId)):
                continue
            item = items.get(strref)
            if item is None or _sigilCatalogIsTestContent(item):
                continue
            path = VOICE_SAMPLE_DIR / speakerId / f"{sampleId}.wav"
            if path.is_symlink() or path.resolve().parent != sampleRoot or not path.is_file():
                continue
            effectiveText = _sigilCatalogStateValue(
                state, "sigil_text_overrides", item, str(item.get("project_language_game_text") or ""),
            )
            effectiveText = str(effectiveText)
            textCurrent = sample.get("text_sha256") == text_hash(effectiveText)
            if not _sigilCatalogSampleMatchesCurrentContent(sample, item, effectiveText):
                continue
            audioByStrref.setdefault(strref, []).append({
                **sample,
                "speaker_id": speakerId,
                "text_current": textCurrent,
                "approved_current": sample.get("approved") is True and textCurrent,
                "source_kind": "voice_sample",
                "source_label": "próbka projektu Sigil",
                "audio_url": f"/api/voices/{speakerId}/samples/{sampleId}/audio",
            })
    return audioByStrref


@app.get("/api/sigil/catalog/audio-history")
def getSigilCatalogAudioHistory(
    q: str = "", speaker_id: str = "", source: str = "all",
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    if len(q) > 200 or len(speaker_id) > 128:
        raise HTTPException(status_code=400, detail="Filtr historii audio jest za długi.")
    if source not in {"all", "dialogue", "en2", "nameless", "catalog"}:
        raise HTTPException(status_code=400, detail="Nieznane źródło historii audio.")
    state = state_snapshot()
    catalog = _readSigilCatalog()
    items = {int(item["strref"]): item for item in catalog.get("items", []) if isinstance(item.get("strref"), int)}
    rows = _sigilCatalogAudioHistoryRows(state, catalog, items, source)
    query = q.casefold().strip()
    rows = [row for row in rows if (not speaker_id or row.get("speaker_id") == speaker_id)
            and (not query or query in _sigilAudioHistorySearchText(row).casefold())]
    rows.sort(key=lambda row: (row["strref"], str(row.get("created_at", "")), row.get("id", "")), reverse=True)
    total = len(rows)
    start = (page - 1) * page_size
    return {"items": rows[start:start + page_size], "total": total, "page": page, "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size)}


def _sigilAudioHistorySearchText(row: dict[str, Any]) -> str:
    return " ".join(str(row.get(key) or "") for key in ("strref", "text", "english_text", "speaker_id", "speaker_name", "source_label"))


def _sigilCatalogAudioHistoryRows(
    state: dict[str, Any], catalog: dict[str, Any], items: dict[int, dict[str, Any]], source: str,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if source in {"all", "catalog"}:
        for strref, samples in sigil_catalog_audio_index(state, catalog).items():
            item = items.get(strref)
            if item is None or _sigilCatalogIsTestContent(item):
                continue
            for sample in samples:
                rows.append({
                    "strref": strref,
                    "text": _sigilCatalogStateValue(
                        state, "sigil_text_overrides", item, item.get("project_language_game_text", ""),
                    ),
                    "english_text": item.get("english_game_text", ""),
                    "speaker_name": sample.get("speaker_name") or CHARACTER_BY_ID.get(
                        sample.get("speaker_id", ""), {}).get("speaker_name", "Narrator" if sample.get("speaker_id") == "narrator" else sample.get("speaker_id", "")),
                    "source_kind": "catalog_sample", "source_label": "próbka katalogu",
                    "active": sample.get("id") == _sigilCatalogStateValue(
                        state, "sigil_active_catalog_samples", item,
                    ),
                    **sample,
                })
    if source in {"all", "dialogue"}:
        for line, _marker, _audio_path in audio_library_audio_index():
            strref = line.get("strref")
            if not isinstance(strref, int):
                continue
            current = current_generated_audio(line, state)
            rows.append({
                "id": line["id"], "strref": strref, "speaker_id": line.get("speaker_id", ""),
                "speaker_name": line.get("speaker_name", line.get("speaker_id", "")),
                "text": state.get("polish_text_overrides", {}).get(str(strref), line.get("polish_text", "")),
                "english_text": line.get("english_text", ""),
                "audio_url": f"/api/media/generated/{line['id']}", "source_kind": "project_dialogue",
                "source_label": "dialog projektu", "active": True, "text_current": current,
                "approved_current": current and line["id"] in set(state.get("approved_ids", [])),
                "created_at": line.get("generated_at", 0),
            })
    if source in {"all", "en2"}:
        for strref, samples in revoiced_voice_audio_index(state).items():
            item = items.get(strref)
            sources = item.get("sources", {}) if item else {}
            if (not item or _sigilCatalogIsTestContent(item)
                    or (sources.get("en") or []) or not (sources.get("en2") or [])):
                continue
            current_text = item.get("polish_text", item.get("project_language_game_text", ""))
            for sample in samples:
                text_current = sample.get("text") == current_text
                rows.append({
                    "strref": strref, "text": current_text, "english_text": item.get("english_game_text", ""),
                "speaker_name": sample.get("speaker_name") or CHARACTER_BY_ID.get(
                    sample.get("speaker_id", ""), {}).get("speaker_name", sample.get("speaker_id", "")),
                    "source_kind": "en2_polish", "source_label": "audio polskie EN2",
                    "active": False, "text_current": text_current,
                    "approved_current": sample.get("approved") is True and text_current,
                    **sample,
                })
    if source in {"all", "nameless"}:
        rows.extend(_sigilNamelessAudioHistoryRows(state, items))
    return rows


def _sigilNamelessAudioHistoryRows(state: dict[str, Any], items: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    if not any(isinstance(versions, list) and versions for versions in state.get("nameless_responses", {}).values()):
        return []
    inventory = nameless_audio_file_inventory()
    namelessRows = nameless_rows()
    rows = []
    for rawStrref, versions in state.get("nameless_responses", {}).items():
        if not str(rawStrref).isdigit():
            continue
        strref = int(rawStrref)
        sourceRow = namelessRows.get(strref)
        if sourceRow is None:
            continue
        item = items.get(strref, {})
        for version in versions:
            sampleId = version.get("id")
            if (not isinstance(sampleId, str) or not re.fullmatch(r"[a-f0-9]{32}", sampleId)
                    or (strref, sampleId) not in inventory):
                continue
            speakerId = nameless_voice_speaker({**sourceRow, "strref": strref}, state)
            speakerName = (CHARACTER_BY_ID.get(speakerId, {}).get("speaker_name")
                           or ("Bezimienny" if speakerId == NAMELESS_PROFILE_ID else speakerId))
            current = nameless_version_is_current(sourceRow, version, state)
            rows.append({
                "id": sampleId, "strref": strref, "speaker_id": speakerId, "speaker_name": speakerName,
                "text": version.get("text", sourceRow.get("polish", "")),
                "english_text": sourceRow.get("english", item.get("english_game_text", "")),
                "audio_url": f"/api/nameless/audio/{strref}/{sampleId}",
                "source_kind": "nameless_response", "source_label": "odpowiedź Bezimiennego",
                "active": False, "text_current": current,
                "approved_current": version.get("approved") is True and current,
                "created_at": version.get("created_at", 0),
            })
    return rows


@app.get("/api/revoiced/coverage")
def revoiced_coverage_report(
    scope: str = "all",
    compatibility: str = "all",
    group: str = "all",
    voice_use: str = "all",
    quote_structure: str = "all",
    dialog_resource: str = "all",
    audio_status: str = "all",
    q: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    if scope not in {"all", "dialogue", "read_aloud_candidate", "unclassified"}:
        raise HTTPException(status_code=400, detail="Nieprawidłowy zakres wpisów.")
    if compatibility not in {"all", "matched", "mixed", "text_differs", "missing", "project_only"}:
        raise HTTPException(status_code=400, detail="Nieprawidłowy filtr zgodności.")
    valid_groups = {"all", "dialogue", "restored_dialogue", "examine", "journal", "quest", "biography", "bestiary", "character_help", "item", "spell", "other", "unclassified"}
    if group not in valid_groups:
        raise HTTPException(status_code=400, detail="Nieprawidłowa grupa EN2.")
    if voice_use not in {"all", "dialogue", "read_aloud", "other", "unclassified"}:
        raise HTTPException(status_code=400, detail="Nieprawidłowe przeznaczenie wpisu.")
    if quote_structure not in {"all", "quoted", "no_quotes", "mixed"}:
        raise HTTPException(status_code=400, detail="Nieprawidłowa struktura tekstu.")
    if dialog_resource != "all" and not re.fullmatch(r"[A-Za-z0-9_]{1,16}", dialog_resource):
        raise HTTPException(status_code=400, detail="Nieprawidłowy identyfikator DLG.")
    if audio_status not in {"all", "missing", "has_audio"}:
        raise HTTPException(status_code=400, detail="Nieprawidłowy filtr polskiego audio.")
    report_data = get_revoiced_coverage_report()
    if report_data.get("error"):
        return {**report_data, "items": [], "total": 0, "page": page, "pages": 1}
    query = q.strip().casefold()
    state = state_snapshot()
    categories = state.get("revoiced_categories", {})
    voice_routes = state.get("revoiced_voice_routes", {})
    approved_audio_ids = set(state.get("approved_ids", []))
    catalog = _readSigilCatalog()
    en_source_strrefs = _sigilEnglishSourceStrrefs(catalog)
    audio_by_strref = revoiced_voice_audio_index(state, catalog)
    project_audio_by_text: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for line, _marker, audio_path in audio_library_audio_index():
        if not isinstance(line.get("strref"), int):
            continue
        english_key = revoiced_coverage.normalized_text(line.get("english_text"))
        polish_key = revoiced_coverage.normalized_text(effective_polish_text(line, state))
        if not english_key or not polish_key:
            continue
        project_audio_by_text.setdefault((english_key, polish_key), []).append({
            "id": line["id"],
            "speaker_id": line.get("speaker_id"),
            "speaker_name": line.get("speaker_name"),
            "engine_id": line.get("engine_id", ""),
            "approved": line["id"] in approved_audio_ids,
            "source_kind": "project_audio",
            "source_label": "audio z biblioteki projektu",
            "audio_url": f"/api/media/generated/{line['id']}",
            "source_strref": line["strref"],
            "source_resref": line.get("resref", ""),
            "match_method": "english_polish_text",
        })
    items = []
    for item in report_data.get("items", []):
        if item.get("source") == "revoiced":
            strref = str(item.get("strref"))
            item = {
                **item,
                "category": "dialogue" if item.get("dialog_resources") else categories.get(strref, item.get("category", "unclassified")),
                "voice_route": voice_routes.get(str(item.get("strref"))),
                "en2_audio_ignored": item.get("strref") in en_source_strrefs,
            }
            polish_key = revoiced_coverage.normalized_text(item.get("polish_text"))
            source_audio = [
                sample for sample in audio_by_strref.get(item.get("strref"), [])
                if polish_key and revoiced_coverage.normalized_text(sample.get("text")) == polish_key
            ]
            english_text = item.get("game_english_text") or item.get("source_english_text")
            text_key = (
                revoiced_coverage.normalized_text(english_text),
                polish_key,
            )
            project_audio = project_audio_by_text.get(text_key, []) if all(text_key) else []
            item["polish_audio"] = [*source_audio, *project_audio]
        items.append(item)
    if scope != "all":
        items = [item for item in items if item.get("scope") == scope]
    if group != "all":
        items = [item for item in items if item.get("category") == group]
    if voice_use != "all":
        items = [item for item in items if revoiced_entry_voice_use(item.get("category")) == voice_use]
    if quote_structure != "all":
        items = [item for item in items if revoiced_text_structure(str(item.get("polish_text", ""))) == quote_structure]
    if dialog_resource != "all":
        items = [item for item in items if dialog_resource in item.get("dialog_resources", [])]
    if compatibility != "all":
        items = [item for item in items if item.get("project_coverage") == compatibility]
    if audio_status != "all":
        items = [
            item for item in items
            if item.get("source") == "revoiced"
            and bool(item.get("polish_audio")) == (audio_status == "has_audio")
        ]
    if query:
        items = [
            item for item in items
            if query in str(item.get("strref", "")).casefold()
            or query in str(item.get("source_english_text", "")).casefold()
            or query in str(item.get("game_english_text", "")).casefold()
            or query in str(item.get("polish_text", "")).casefold()
        ]
    total = len(items)
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    start = (page - 1) * page_size
    dialog_counts: dict[str, int] = {}
    for entry in report_data.get("items", []):
        if entry.get("source") != "revoiced":
            continue
        for resource in entry.get("dialog_resources", []):
            dialog_counts[resource] = dialog_counts.get(resource, 0) + 1
    return {
        "summary": report_data.get("summary", {}),
        "dialog_groups": [{"resource": resource, "count": count} for resource, count in sorted(dialog_counts.items())],
        "dialogue_index_complete": report_data.get("dialogue_index_complete", False),
        "items": items[start : start + page_size],
        "total": total,
        "page": page,
        "pages": pages,
    }


def revoiced_entry_voice_use(category: str | None) -> str:
    if category in REVOICED_DIALOGUE_CATEGORIES:
        return "dialogue"
    if category in REVOICED_READ_ALOUD_CATEGORIES:
        return "read_aloud"
    if category == "other":
        return "other"
    return "unclassified"


@app.get("/api/revoiced/coverage/selectable")
def revoiced_coverage_selectable(
    scope: str = "all",
    compatibility: str = "all",
    group: str = "all",
    voice_use: str = "all",
    quote_structure: str = "all",
    dialog_resource: str = "all",
    audio_status: str = "all",
    q: str = "",
) -> dict[str, Any]:
    valid_scopes = {"all", "dialogue", "read_aloud_candidate", "unclassified"}
    valid_compatibility = {"all", "matched", "mixed", "text_differs", "missing", "project_only"}
    valid_groups = {"all", "dialogue", "restored_dialogue", "examine", "journal", "quest", "biography", "bestiary", "character_help", "item", "spell", "other", "unclassified"}
    if scope not in valid_scopes or compatibility not in valid_compatibility or group not in valid_groups or voice_use not in {"all", "dialogue", "read_aloud", "other", "unclassified"} or quote_structure not in {"all", "quoted", "no_quotes", "mixed"} or (dialog_resource != "all" and not re.fullmatch(r"[A-Za-z0-9_]{1,16}", dialog_resource)) or audio_status not in {"all", "missing", "has_audio"}:
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry wyboru EN2.")
    report_data = get_revoiced_coverage_report()
    if report_data.get("error"):
        return {"items": [], "total": 0, "skipped_missing_polish_text": 0, "skipped_unclassified": 0}
    state = state_snapshot()
    categories = state.get("revoiced_categories", {})
    voice_routes = state.get("revoiced_voice_routes", {})
    catalog = _readSigilCatalog()
    en_source_strrefs = _sigilEnglishSourceStrrefs(catalog)
    voice_audio_by_strref = {
        strref: {
            polish_key
            for sample in samples
            if (polish_key := revoiced_coverage.normalized_text(sample.get("text")))
        }
        for strref, samples in revoiced_voice_audio_index(state, catalog).items()
    }
    project_audio_text_keys = {
        (
            revoiced_coverage.normalized_text(line.get("english_text")),
            revoiced_coverage.normalized_text(effective_polish_text(line, state)),
        )
        for line, _marker, _audio_path in audio_library_audio_index()
        if revoiced_coverage.normalized_text(line.get("english_text"))
        and revoiced_coverage.normalized_text(effective_polish_text(line, state))
    }
    query = q.strip().casefold()
    result = []
    skipped_missing_polish_text = 0
    skipped_unclassified = 0
    for source_item in report_data.get("items", []):
        if source_item.get("source") != "revoiced":
            continue
        strref = source_item.get("strref")
        category = "dialogue" if source_item.get("dialog_resources") else categories.get(str(strref), source_item.get("category", "unclassified"))
        item = {**source_item, "category": category}
        if scope != "all" and item.get("scope") != scope:
            continue
        if group != "all" and category != group:
            continue
        if voice_use != "all" and revoiced_entry_voice_use(category) != voice_use:
            continue
        if quote_structure != "all" and revoiced_text_structure(str(source_item.get("polish_text", ""))) != quote_structure:
            continue
        if dialog_resource != "all" and dialog_resource not in source_item.get("dialog_resources", []):
            continue
        if compatibility != "all" and item.get("project_coverage") != compatibility:
            continue
        if query and not any(query in str(item.get(key, "")).casefold() for key in ("strref", "source_english_text", "game_english_text", "polish_text")):
            continue
        if category == "unclassified" and item.get("scope") != "dialogue":
            skipped_unclassified += 1
            continue
        text = str(item.get("polish_text") or "").strip()
        if not text:
            skipped_missing_polish_text += 1
            continue
        polish_key = revoiced_coverage.normalized_text(text)
        english_key = revoiced_coverage.normalized_text(item.get("game_english_text") or item.get("source_english_text"))
        has_project_audio = (english_key, polish_key) in project_audio_text_keys
        if strref in en_source_strrefs:
            continue
        has_audio = polish_key in voice_audio_by_strref.get(strref, set()) or has_project_audio
        if audio_status != "all" and has_audio != (audio_status == "has_audio"):
            continue
        result.append({"strref": strref, "text": text, "speaker_id": voice_routes.get(str(strref))})
    return {
        "items": result,
        "total": len(result),
        "skipped_missing_polish_text": skipped_missing_polish_text,
        "skipped_unclassified": skipped_unclassified,
    }


@app.post("/api/revoiced/{strref}/voice-route")
def set_revoiced_voice_route(strref: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    catalogItem = _sigilCatalogEn2ReadAloudItem(strref)
    if catalogItem is None and strref not in revoiced_source_strrefs(get_revoiced_coverage_report()):
        raise HTTPException(status_code=404, detail="Nie znaleziono wpisu PST Revoiced EE.")
    if strref in _sigilEnglishSourceStrrefs():
        raise HTTPException(status_code=409, detail="To STRREF ma źródło EN. Audio EN2 jest pomijane.")
    speaker_id = payload.get("speaker_id")
    if not isinstance(speaker_id, str) or not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=400, detail="Wybierz prawidłowy profil głosu.")
    update_state(lambda current: {
        **current,
        "revoiced_voice_routes": {**current.get("revoiced_voice_routes", {}), str(strref): speaker_id},
    })
    return {"strref": strref, "speaker_id": speaker_id}


def revoiced_speech_segments(text: str, quoted_speaker_id: str) -> list[dict[str, str]]:
    quote_pattern = re.compile(r"„([^”]*)”|“([^”]*)”|«([^»]*)»|\"([^\"]*)\"")
    segments: list[dict[str, str]] = []
    cursor = 0
    for match in quote_pattern.finditer(text):
        outside = text[cursor:match.start()].strip()
        quoted = next((part for part in match.groups() if part is not None), "").strip()
        if outside:
            segments.append({"speaker_id": "narrator", "text": outside})
        if quoted:
            segments.append({"speaker_id": quoted_speaker_id, "text": quoted})
        cursor = match.end()
    trailing = text[cursor:].strip()
    if trailing:
        segments.append({"speaker_id": "narrator", "text": trailing})
    return segments or [{"speaker_id": "narrator", "text": text.strip()}]


def sigil_revoiced_speech_segments(strref: int, text: str, speaker_id: str) -> list[dict[str, str]]:
    item = _sigilCatalogEn2ReadAloudItem(strref)
    if item and _sigilCatalogReadAloudCategory(item, state_snapshot()) == "biography":
        return [{"speaker_id": speaker_id, "text": text.strip()}]
    return revoiced_speech_segments(text, speaker_id)


def split_revoiced_generation_segments(segments: list[dict[str, str]]) -> list[dict[str, str]]:
    chunks: list[dict[str, str]] = []
    for segment in segments:
        paragraphs = re.split(r"\n\s*\n+", segment["text"].strip())
        for paragraph in paragraphs:
            if not paragraph.strip():
                continue
            for chunk in split_text_for_synthesis(paragraph, max_chars=MAX_SAMPLE_TEXT):
                safe_chunks = [chunk]
                if len(chunk) > MAX_SAMPLE_TEXT:
                    safe_chunks = [chunk[start:start + MAX_SAMPLE_TEXT] for start in range(0, len(chunk), MAX_SAMPLE_TEXT)]
                chunks.extend({**segment, "text": part} for part in safe_chunks if part.strip())
    return chunks


def revoiced_text_structure(text: str) -> str:
    segments = revoiced_speech_segments(text, "quoted-speaker")
    has_quoted = any(segment["speaker_id"] == "quoted-speaker" for segment in segments)
    has_narration = any(segment["speaker_id"] == "narrator" for segment in segments)
    if has_quoted and has_narration:
        return "mixed"
    return "quoted" if has_quoted else "no_quotes"


REVOICED_CATEGORIES = {"restored_dialogue", "examine", "journal", "quest", "biography", "bestiary", "character_help", "item", "spell", "other", "unclassified"}


@app.post("/api/revoiced/{strref}/category")
def set_revoiced_category(strref: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    category = payload.get("category")
    report_data = get_revoiced_coverage_report()
    item = next((entry for entry in report_data.get("items", []) if entry.get("source") == "revoiced" and entry.get("strref") == strref), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono wpisu PST Revoiced EE.")
    if item.get("dialog_resources"):
        raise HTTPException(status_code=409, detail="Wpisy z DLG należą do grupy dialogów.")
    if not isinstance(category, str) or category not in REVOICED_CATEGORIES:
        raise HTTPException(status_code=400, detail="Nieprawidłowa kategoria EN2.")
    update_state(lambda current: {
        **current,
        "revoiced_categories": {**current.get("revoiced_categories", {}), str(strref): category},
    })
    return {"strref": strref, "category": category}


@app.get("/api/revoiced/{strref}/audio")
def revoiced_english_audio(strref: int) -> Response:
    report_data = get_revoiced_coverage_report()
    item = next((entry for entry in report_data.get("items", []) if entry.get("source") == "revoiced" and entry.get("strref") == strref), None)
    if item is not None and strref in _sigilEnglishSourceStrrefs():
        raise HTTPException(status_code=409, detail="To STRREF ma źródło EN. Audio EN2 jest pomijane.")
    if item is None or not isinstance(item.get("resref"), str) or not re.fullmatch(r"[A-Za-z0-9_]{1,8}", item["resref"]):
        raise HTTPException(status_code=404, detail="Nie znaleziono angielskiego audio EN2.")
    audio_root = (REVOICED_ROOT / "audio").resolve()
    audio_path = (audio_root / f"{item['resref']}.WAV").resolve()
    if audio_path.parent != audio_root or not audio_path.is_file():
        raise HTTPException(status_code=404, detail="Brak pliku audio EN2.")
    return FileResponse(audio_path, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@app.post("/api/revoiced/{strref}/polish-audio")
def generate_revoiced_polish_audio(strref: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    report_data = get_revoiced_coverage_report()
    catalogItem = _sigilCatalogItemForStrref(strref)
    if catalogItem and _sigilCatalogIsNameOnly(catalogItem):
        raise HTTPException(status_code=409, detail="Nazwa przedmiotu, zaklęcia lub postaci nie jest kwestią do czytania.")
    if strref not in revoiced_source_strrefs(report_data) and _sigilCatalogEn2ReadAloudItem(strref) is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono wpisu PST Revoiced EE.")
    if strref in _sigilEnglishSourceStrrefs():
        raise HTTPException(status_code=409, detail="To STRREF ma źródło EN. Audio EN2 jest pomijane.")
    speaker_id = payload.get("speaker_id")
    text = str(payload.get("text", "")).strip()
    if not isinstance(speaker_id, str) or not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=400, detail="Wybierz postać z aktywnym profilem głosu.")
    if not text:
        raise HTTPException(status_code=400, detail="Wpisz polski tekst do wygenerowania.")
    segments = split_revoiced_generation_segments(sigil_revoiced_speech_segments(strref, text, speaker_id))
    results = []
    quote_speaker_id = speaker_id if any(segment["speaker_id"] != "narrator" for segment in segments) else "narrator"
    try:
        for segment in segments:
            generated = generate_voice_sample(segment["speaker_id"], {"text": segment["text"], "revoiced_strref": strref})
            results.append((segment, {**generated, "speaker_id": segment["speaker_id"]}))
        update_state(lambda current: {
            **current,
            "revoiced_voice_routes": {**current.get("revoiced_voice_routes", {}), str(strref): quote_speaker_id},
        })
        if len(results) == 1:
            return {**results[0][1], "revoiced_strref": strref, "speaker_segments": segments}
        return combine_revoiced_voice_segments(strref, text, quote_speaker_id, results)
    except Exception:
        cleanup_revoiced_segment_samples(results)
        raise


@app.post("/api/sigil/revoiced/{strref}/polish-audio")
def enqueue_sigil_revoiced_polish_audio(strref: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    report_data = get_revoiced_coverage_report()
    catalogItem = _sigilCatalogItemForStrref(strref)
    if catalogItem and _sigilCatalogIsNameOnly(catalogItem):
        raise HTTPException(status_code=409, detail="Nazwa przedmiotu, zaklęcia lub postaci nie jest kwestią do czytania.")
    if strref not in revoiced_source_strrefs(report_data) and _sigilCatalogEn2ReadAloudItem(strref) is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono wpisu PST Revoiced EE.")
    if strref in _sigilEnglishSourceStrrefs():
        raise HTTPException(status_code=409, detail="To STRREF ma źródło EN. Audio EN2 jest pomijane.")
    speaker_id = payload.get("speaker_id")
    text = payload.get("text")
    if not isinstance(speaker_id, str) or not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=400, detail="Wybierz postać z aktywnym profilem głosu.")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(status_code=400, detail="Wpisz polski tekst.")
    cleaned = text.strip()
    return _enqueue_sigil_generation_job(
        "sigil_revoiced", 1, run_sigil_revoiced_generation,
        lambda job_id, _state, cancel_event: (job_id, strref, speaker_id, cleaned, cancel_event),
        recovery_factory=lambda _state: {"strref": strref, "speaker_id": speaker_id, "text": cleaned},
    )


@app.post("/api/sigil/revoiced/polish-audio/bulk")
def enqueue_sigil_revoiced_polish_audio_bulk(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    strrefs = payload.get("strrefs")
    overrides = payload.get("overrides", {})
    if not isinstance(strrefs, list) or not strrefs or len(strrefs) > 20000:
        raise HTTPException(status_code=400, detail="Wybierz od 1 do 20 000 wpisów EN2 do generowania.")
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in strrefs):
        raise HTTPException(status_code=400, detail="Lista zawiera nieprawidłowy STRREF.")
    if not isinstance(overrides, dict):
        raise HTTPException(status_code=400, detail="Korekty tekstu i głosu mają nieprawidłowy format.")
    selected = list(dict.fromkeys(strrefs))
    state = state_snapshot()
    report = get_revoiced_coverage_report()
    if report.get("error"):
        raise HTTPException(status_code=503, detail="Nie udało się odczytać indeksu EN2.")
    catalog = _readSigilCatalog()
    lines, skipped = _resolve_sigil_revoiced_batch(selected, overrides, report, state, catalog)
    return _enqueue_sigil_generation_job(
        "sigil_revoiced_batch", len(selected), run_sigil_revoiced_batch_generation,
        lambda job_id, _generation_state, cancel_event: (job_id, lines, skipped, cancel_event),
        recovery_factory=lambda _state: {"lines": copy.deepcopy(lines), "initial_skipped": copy.deepcopy(skipped)},
    )


def _resolve_sigil_revoiced_batch(
    strrefs: list[int], overrides: dict[str, Any], report: dict[str, Any],
    state: dict[str, Any], catalog: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    report_items = {
        item["strref"]: item for item in report.get("items", [])
        if item.get("source") == "revoiced" and isinstance(item.get("strref"), int)
    }
    catalog_items = {
        item["strref"]: item for item in catalog.get("items", [])
        if isinstance(item.get("strref"), int)
    }
    en_strrefs = _sigilEnglishSourceStrrefs(catalog)
    en2_strrefs = revoiced_source_strrefs(report)
    audio_by_strref = revoiced_voice_audio_index(state, catalog)
    lines: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for strref in strrefs:
        reason, line = _resolve_sigil_revoiced_batch_line(
            strref, overrides.get(str(strref)), report_items, catalog_items,
            en_strrefs, en2_strrefs, state, audio_by_strref,
        )
        if line:
            lines.append(line)
        elif reason:
            skipped.append({"strref": strref, "reason": reason})
    return lines, skipped


def _resolve_sigil_revoiced_batch_line(
    strref: int, override: Any, report_items: dict[int, dict[str, Any]],
    catalog_items: dict[int, dict[str, Any]], en_strrefs: frozenset[int],
    en2_strrefs: frozenset[int], state: dict[str, Any],
    audio_by_strref: dict[int, list[dict[str, Any]]],
) -> tuple[str, dict[str, Any] | None]:
    if strref in en_strrefs:
        return "EN ma pierwszeństwo; wpis EN2 pominięto.", None
    source = report_items.get(strref)
    item = catalog_items.get(strref)
    if not item:
        return "Brak wpisu w źródle EN2.", None
    if _sigilCatalogIsNameOnly(item):
        return "Nazwa przedmiotu, zaklęcia lub postaci nie jest kwestią do czytania.", None
    catalogReadAloud = _sigilCatalogHasEn2ReadAloudSource(item)
    if (strref not in en2_strrefs or not source) and not catalogReadAloud:
        return "Brak wpisu w źródle EN2.", None
    source = source or {
        "dialog_resources": [],
        "scope": "read_aloud",
        "category": _sigilCatalogReadAloudCategory(item, state),
        "polish_text": item.get("project_language_game_text", ""),
    }
    details = _sigilRevoicedItemAudio(item, state, audio_by_strref)
    value = override if isinstance(override, dict) else {}
    text = value.get("text") if "text" in value else details.get("revoiced_polish_text") or source.get("polish_text") or ""
    speaker_id = value.get("speaker_id") or details.get("revoiced_voice_route") or next(
        (speaker.get("speaker_id") for speaker in item.get("speakers", []) if valid_voice_profile_id(speaker.get("speaker_id"))),
        NARRATOR_PROFILE_ID,
    )
    if not isinstance(text, str) or not text.strip():
        return "Brak polskiego tekstu.", None
    if not isinstance(speaker_id, str) or not valid_voice_profile_id(speaker_id):
        return "Brak prawidłowego przypisanego głosu.", None
    return "", {"strref": strref, "speaker_id": speaker_id, "text": text.strip()}


def _generate_revoiced_polish_audio_with_short_output_retry(
    strref: int, payload: dict[str, Any],
) -> dict[str, Any]:
    try:
        return generate_revoiced_polish_audio(strref, payload)
    except HTTPException as error:
        detail = str(error.detail)
        if error.status_code != 500 or "pusty lub zbyt krótki plik audio" not in detail:
            raise
    return generate_revoiced_polish_audio(strref, payload)


def run_sigil_revoiced_batch_generation(
    job_id: str, lines: list[dict[str, Any]], initial_skipped: list[dict[str, Any]],
    cancel_event: threading.Event,
) -> None:
    with JOB_LOCK:
        if job_id not in JOBS:
            return
        job = JOBS[job_id]
        job_total = int(job.get("total", 0))
        generated = copy.deepcopy(job.get("generated", []))
        skipped_by_ref = {
            int(item["strref"]): item
            for item in [*initial_skipped, *job.get("skipped", [])]
            if isinstance(item, dict) and isinstance(item.get("strref"), int)
        }
        accounted = {int(item["strref"]) for item in generated if isinstance(item, dict) and isinstance(item.get("strref"), int)} | set(skipped_by_ref)
        pending = [line for line in lines if line.get("strref") not in accounted]
        skipped = list(skipped_by_ref.values())
        JOBS[job_id] = {
            **job, "state": "running", "completed": len(generated) + len(skipped),
            "failed": len(skipped), "generated": generated.copy(), "skipped": skipped.copy(),
        }
        _persist_sigil_generation_job_locked(job_id)
    cancelled = False
    for index, line in enumerate(pending):
        if cancel_event.is_set():
            cancelled = True
            skipped.extend({"strref": entry["strref"], "reason": "przerwano przed wykonaniem"} for entry in pending[index:])
            break
        strref = int(line["strref"])
        with JOB_LOCK:
            if job_id not in JOBS:
                return
            JOBS[job_id] = {**JOBS[job_id], "current": strref}
        try:
            saved_sample = _saved_sigil_generation_sample(
                state_snapshot(), "revoiced-polish", strref, str(line["speaker_id"]), str(line["text"]),
            )
            result = saved_sample or _generate_revoiced_polish_audio_with_short_output_retry(strref, {
                "speaker_id": line["speaker_id"], "text": line["text"],
            })
            generated.append({
                "strref": strref, "sample_id": result.get("id"),
                "speaker_id": result.get("speaker_id", line["speaker_id"]),
            })
        except Exception as error:
            skipped.append({"strref": strref, "reason": str(error)[:240]})
        with JOB_LOCK:
            if job_id not in JOBS:
                return
            JOBS[job_id] = {
                **JOBS[job_id], "completed": len(generated) + len(skipped), "failed": len(skipped),
                "generated": generated.copy(), "skipped": skipped.copy(),
            }
            _persist_sigil_generation_job_locked(job_id)
    if cancel_event.is_set() and len(generated) + len(skipped) < job_total:
        cancelled = True
    final_state = "cancelled" if cancelled else "completed_with_errors" if skipped else "completed"
    with JOB_LOCK:
        if job_id in JOBS:
            JOBS[job_id] = {
                **JOBS[job_id], "state": final_state, "current": None,
                "completed": len(generated) + len(skipped), "failed": len(skipped),
                "generated": generated.copy(), "skipped": skipped.copy(), "finished_at": time(),
            }
            _persist_sigil_generation_job_locked(job_id)


def run_sigil_revoiced_generation(
    job_id: str, strref: int, speaker_id: str, text: str, cancel_event: threading.Event,
) -> None:
    with JOB_LOCK:
        if job_id not in JOBS:
            return
        if cancel_event.is_set():
            JOBS[job_id] = {
                **JOBS[job_id], "state": "cancelled", "completed": 1, "failed": 1,
                "skipped": [{"strref": strref, "reason": "przerwano przed wykonaniem"}], "finished_at": time(),
            }
            _persist_sigil_generation_job_locked(job_id)
            return
        JOBS[job_id] = {**JOBS[job_id], "state": "running", "current": strref}
        _persist_sigil_generation_job_locked(job_id)
    try:
        saved_sample = _saved_sigil_generation_sample(state_snapshot(), "revoiced-polish", strref, speaker_id, text)
        if saved_sample:
            generated = [{"strref": strref, "sample_id": saved_sample.get("id"), "speaker_id": speaker_id}]
        else:
            result = _generate_revoiced_polish_audio_with_short_output_retry(
                strref, {"speaker_id": speaker_id, "text": text},
            )
            generated = [{"strref": strref, "sample_id": result.get("id"), "speaker_id": result.get("speaker_id", speaker_id)}]
        state = "completed"
        skipped: list[dict[str, Any]] = []
    except Exception as error:
        generated = []
        skipped = [{"strref": strref, "reason": str(error)[:240]}]
        state = "completed_with_errors"
    with JOB_LOCK:
        if job_id in JOBS:
            JOBS[job_id] = {
                **JOBS[job_id], "state": state, "completed": 1, "failed": len(skipped), "current": None,
                "generated": generated, "skipped": skipped, "finished_at": time(),
            }
            _persist_sigil_generation_job_locked(job_id)


def combine_revoiced_voice_segments(
    strref: int, text: str, quoted_speaker_id: str,
    results: list[tuple[dict[str, str], dict[str, Any]]],
) -> dict[str, Any]:
    import numpy as np

    arrays = []
    sample_rate = None
    engine_id = ""
    for _segment, result in results:
        speaker_id = str(result["speaker_id"])
        sample_path = VOICE_SAMPLE_DIR / speaker_id / f"{result['id']}.wav"
        with sf.SoundFile(sample_path) as source:
            if sample_rate is not None and source.samplerate != sample_rate:
                raise HTTPException(status_code=409, detail="Części kwestii mają różną częstotliwość audio. Wybierz jeden silnik i spróbuj ponownie.")
            sample_rate = source.samplerate
            arrays.append(source.read(dtype="float32", always_2d=True))
        engine_id = engine_id or str(result.get("engine_id", ""))
    if not sample_rate or not arrays:
        raise HTTPException(status_code=500, detail="Nie udało się połączyć części kwestii.")
    silence = np.zeros((int(sample_rate * 0.12), arrays[0].shape[1]), dtype=np.float32)
    combined = np.concatenate([part for index, audio in enumerate(arrays) for part in (([silence, audio] if index else [audio]))], axis=0)
    final_speaker = quoted_speaker_id
    state = state_snapshot()
    profile = state.get("voice_profiles", {}).get(final_speaker) or default_reference(final_speaker, state) or {}
    controls = voice_controls_for_speaker(final_speaker, profile.get("controls", project_default_voice_controls(final_speaker, state)))
    sample_id = uuid.uuid4().hex
    destination = VOICE_SAMPLE_DIR / final_speaker / f"{sample_id}.wav"
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.stem + ".tmp.wav")
    sf.write(temporary, combined, sample_rate, subtype="PCM_16", format="WAV")
    temporary.replace(destination)
    sample = {
        "id": sample_id, "text": text, "language": "pl", "engine_id": engine_id,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "controls": controls, "purpose": "revoiced-polish", "revoiced_strref": strref,
        "speaker_segments": [dict(segment) for segment, _result in results],
        "quote_speaker_id": quoted_speaker_id,
    }
    try:
        update_state(lambda current: {
            **current,
            "voice_samples": {**current["voice_samples"], final_speaker: [*current["voice_samples"].get(final_speaker, []), sample]},
        })
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    cleanup_revoiced_segment_samples(results)
    return {**sample, "speaker_id": final_speaker, "audio_url": f"/api/voices/{final_speaker}/samples/{sample_id}/audio", "revoiced_strref": strref}


def cleanup_revoiced_segment_samples(results: list[tuple[dict[str, str], dict[str, Any]]]) -> None:
    sample_ids = {(str(result.get("speaker_id", "")), str(result.get("id", ""))) for _segment, result in results}
    if not sample_ids:
        return
    update_state(lambda current: {
        **current,
        "voice_samples": {
            speaker_id: [sample for sample in samples if (speaker_id, str(sample.get("id", ""))) not in sample_ids]
            for speaker_id, samples in current.get("voice_samples", {}).items()
        },
    })
    for speaker_id, sample_id in sample_ids:
        if re.fullmatch(r"[a-f0-9]{32}", sample_id) and valid_voice_profile_id(speaker_id):
            (VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav").unlink(missing_ok=True)


@app.post("/api/revoiced/{strref}/polish-audio/{sample_id}/approval")
def set_revoiced_polish_audio_approval(strref: int, sample_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    approved = payload.get("approved")
    if not isinstance(approved, bool) or not re.fullmatch(r"[a-f0-9]{32}", sample_id):
        raise HTTPException(status_code=400, detail="Nieprawidłowe zatwierdzenie próbki audio.")
    state = state_snapshot()
    physical_sample_ids = {
        str(sample.get("id")) for sample in revoiced_voice_audio_index(state).get(strref, [])
    }
    sample_match = next((
        (speaker_id, sample)
        for speaker_id, samples in state.get("voice_samples", {}).items()
        for sample in samples
        if sample.get("id") == sample_id
        and sample.get("purpose") == "revoiced-polish"
        and sample.get("revoiced_strref") == strref
        and sample_id in physical_sample_ids
    ), None)
    if sample_match is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono fizycznego pliku polskiego audio dla tego STRREF.")
    speaker_id, sample = sample_match
    updated_sample = {**sample, "approved": approved}
    update_state(lambda current: {
        **current,
        "voice_samples": {
            **current.get("voice_samples", {}),
            speaker_id: [updated_sample if item.get("id") == sample_id else item for item in current.get("voice_samples", {}).get(speaker_id, [])],
        },
    })
    return {"strref": strref, "sample_id": sample_id, "approved": approved}


@app.put("/api/sigil/revoiced/polish-audio/approval")
def set_sigil_revoiced_polish_audio_bulk_approval(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    raw_strrefs = payload.get("strrefs")
    approved = payload.get("approved")
    if not isinstance(raw_strrefs, list) or not raw_strrefs or len(raw_strrefs) > 20000:
        raise HTTPException(status_code=400, detail="Wybierz od 1 do 20 000 STRREF-ów.")
    if not isinstance(approved, bool) or any(not isinstance(value, int) or isinstance(value, bool) or value < 0 for value in raw_strrefs):
        raise HTTPException(status_code=400, detail="Nieprawidłowy zakres zatwierdzania polskiego audio.")
    strrefs = list(dict.fromkeys(raw_strrefs))
    changed_sample_keys: set[tuple[str, str]] = set()
    already_available: set[int] = set()
    skipped: list[dict[str, Any]] = []
    catalog = _readSigilCatalog()
    catalog_items = {
        int(item["strref"]): item for item in catalog.get("items", [])
        if isinstance(item.get("strref"), int)
    }

    def apply(current: dict[str, Any]) -> dict[str, Any]:
        nonlocal changed_sample_keys, already_available, skipped
        samples_by_strref: dict[int, list[tuple[str, dict[str, Any]]]] = {strref: [] for strref in strrefs}
        physical_sample_ids = {
            str(sample.get("id"))
            for samples in revoiced_voice_audio_index(current, catalog).values()
            for sample in samples
        }
        for speaker_id, samples in current.get("voice_samples", {}).items():
            for sample in samples:
                strref = sample.get("revoiced_strref")
                if (sample.get("purpose") == "revoiced-polish" and strref in samples_by_strref
                        and str(sample.get("id", "")) in physical_sample_ids):
                    samples_by_strref[strref].append((speaker_id, sample))
        skipped = []
        already_available = set()
        changed_sample_keys = set()
        active_audio_ids, _approved_ids = _sigilAudioStatusSets(catalog, current)
        sigil_audio = sigil_catalog_audio_index(current, catalog)
        for strref in strrefs:
            if not samples_by_strref[strref]:
                item = catalog_items.get(strref)
                if item and _sigilCatalogHasSavedAudio(
                    item, active_audio_ids, revoiced_voice_audio_index(current, catalog),
                    sigil_audio, set(),
                ):
                    already_available.add(strref)
                else:
                    skipped.append({"strref": strref, "reason": "Brak polskiego audio."})
            else:
                samples = samples_by_strref[strref]
                targets = samples if not approved else [max(
                    samples, key=lambda entry: str(entry[1].get("created_at", "")),
                )]
                changed_sample_keys.update(
                    (speaker_id, str(sample.get("id", ""))) for speaker_id, sample in targets
                )
        if not changed_sample_keys:
            return current
        target_keys = changed_sample_keys
        return {
            **current,
            "voice_samples": {
                speaker_id: [
                    {**sample, "approved": approved}
                    if (speaker_id, str(sample.get("id", ""))) in target_keys
                    and sample.get("purpose") == "revoiced-polish"
                    else sample
                    for sample in samples
                ]
                for speaker_id, samples in current.get("voice_samples", {}).items()
            },
        }

    updated_state = update_state(apply)
    updated_sample_count = sum(
        1 for speaker_id, samples in updated_state.get("voice_samples", {}).items()
        for sample in samples
        if (speaker_id, str(sample.get("id", ""))) in changed_sample_keys
        and sample.get("purpose") == "revoiced-polish"
        and sample.get("approved") is approved
    )
    return {
        "updated": updated_sample_count,
        "already_available": sorted(already_available),
        "skipped": skipped,
    }


def revoiced_package_audio_selection(
    state: dict[str, Any], rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    report_data = get_revoiced_coverage_report()
    if report_data.get("error"):
        return [], 0
    occupied_refs = {int(line["strref"]) for line in rows}
    occupied_refs.update(nameless_rows())
    excluded = excluded_strrefs(state)
    approved_by_ref: dict[int, list[tuple[str, dict[str, Any]]]] = {}
    for speaker_id, samples in state.get("voice_samples", {}).items():
        for sample in samples:
            strref = sample.get("revoiced_strref")
            if (sample.get("purpose") == "revoiced-polish" and sample.get("approved") is True
                    and isinstance(strref, int)):
                approved_by_ref.setdefault(strref, []).append((speaker_id, sample))
    selected = []
    missing_audio = 0
    root = VOICE_SAMPLE_DIR.resolve()
    for item in report_data.get("items", []):
        strref = item.get("strref")
        if (item.get("source") != "revoiced" or item.get("matches_game_tlk") is not True
                or not isinstance(strref, int) or strref < 0 or strref > 0xFFFFFF
                or strref in occupied_refs or strref in excluded):
            continue
        category = "dialogue" if item.get("dialog_resources") else state.get("revoiced_categories", {}).get(str(strref), item.get("category", "unclassified"))
        if category not in REVOICED_DIALOGUE_CATEGORIES | REVOICED_READ_ALOUD_CATEGORIES:
            continue
        versions = approved_by_ref.get(strref, [])
        if not versions:
            continue
        speaker_id, sample = max(versions, key=lambda pair: str(pair[1].get("created_at", "")))
        if not valid_voice_profile_id(speaker_id):
            missing_audio += 1
            continue
        sample_id = sample.get("id")
        if not isinstance(sample_id, str) or not re.fullmatch(r"[a-f0-9]{32}", sample_id):
            missing_audio += 1
            continue
        speaker_root = (VOICE_SAMPLE_DIR / speaker_id).resolve()
        path = speaker_root / f"{sample_id}.wav"
        try:
            resolved_path = path.resolve(strict=True)
        except OSError:
            missing_audio += 1
            continue
        if path.is_symlink() or not speaker_root.is_relative_to(root) or resolved_path.parent != speaker_root or not resolved_path.is_file():
            missing_audio += 1
            continue
        resref = f"VV{strref}"
        if not re.fullmatch(r"[A-Za-z0-9_]{1,8}", resref):
            missing_audio += 1
            continue
        selected.append({
            "strref": strref,
            "resref": resref,
            "category": category,
            "speaker_id": speaker_id,
            "sample_id": sample_id,
            "text": str(sample.get("text", "")).strip(),
            "source": resolved_path,
        })
    return selected, missing_audio


def sigil_revoiced_read_aloud_package_selection(
    state: dict[str, Any], rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    selected, _ = revoiced_package_audio_selection(state, rows)
    return [item for item in selected if item.get("category") in REVOICED_READ_ALOUD_CATEGORIES]


def sigil_catalog_package_audio_selection(
    state: dict[str, Any], rows: list[dict[str, Any]], revoiced_selected: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    catalog = _readSigilCatalog()
    items = [item for item in catalog.get("items", []) if isinstance(item.get("strref"), int)]
    items_by_ref = {int(item["strref"]): item for item in items}
    occupied_refs = {int(line["strref"]) for line in rows}
    occupied_refs.update(int(item["strref"]) for item in revoiced_selected)
    audio_by_ref = sigil_catalog_audio_index(state, catalog)
    revoiced_audio_by_ref = revoiced_voice_audio_index(state, catalog)
    selected = []
    root = VOICE_SAMPLE_DIR.resolve()
    candidate_refs = sorted(audio_by_ref.keys() | revoiced_audio_by_ref.keys())
    for strref in candidate_refs:
        if strref in occupied_refs:
            continue
        item = items_by_ref.get(strref)
        if item is None or not _sigilCatalogContentEligible(item, state):
            continue
        category_override = _sigilCatalogCategoryOverride(item, state)
        categories = _sigilEffectiveCategories(item, category_override)
        if "player_response" in categories:
            continue
        category = _sigilCatalogReadAloudCategory(item, state)
        if category not in REVOICED_READ_ALOUD_CATEGORIES:
            continue
        active_id = _sigilCatalogStateValue(state, "sigil_active_catalog_samples", item)
        approved_current = [
            entry for entry in audio_by_ref.get(strref, [])
            if entry.get("approved_current") is True
        ]
        sample = next((entry for entry in approved_current if entry.get("id") == active_id), None)
        if sample is None:
            sample = max(approved_current, key=lambda entry: str(entry.get("created_at", "")), default=None)
        text = str(_sigilCatalogStateValue(
            state, "sigil_text_overrides", item, item.get("project_language_game_text") or "",
        )).strip()
        if sample is None:
            current_revoiced = [
                entry for entry in revoiced_audio_by_ref.get(strref, [])
                if entry.get("approved") is True and str(entry.get("text") or "").strip() == text
            ]
            sample = max(current_revoiced, key=lambda entry: str(entry.get("created_at", "")), default=None)
        if sample is None:
            continue
        speaker_id = str(sample.get("speaker_id") or "")
        sample_id = str(sample.get("id") or "")
        speaker_root = (VOICE_SAMPLE_DIR / speaker_id).resolve()
        sample_path = VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav"
        try:
            resolved_path = sample_path.resolve(strict=True)
        except OSError:
            continue
        if (sample_path.is_symlink() or not speaker_root.is_relative_to(root)
                or resolved_path.parent != speaker_root or not resolved_path.is_file()):
            continue
        if not text:
            continue
        selected.append({
            "strref": strref,
            "resref": f"VT{strref}",
            "category": category,
            "speaker_id": speaker_id,
            "sample_id": sample_id,
            "text": text,
            "source": resolved_path,
            "source_kind": "sigil_catalog",
        })
    return selected


def sigil_catalog_read_aloud_candidate_refs(
    state: dict[str, Any], rows: list[dict[str, Any]], revoiced_selected: list[dict[str, Any]],
) -> set[int]:
    occupied_refs = {int(line["strref"]) for line in rows}
    occupied_refs.update(int(item["strref"]) for item in revoiced_selected)
    candidates = set()
    for item in _readSigilCatalog().get("items", []):
        strref = item.get("strref")
        if not isinstance(strref, int) or strref in occupied_refs or not _sigilCatalogContentEligible(item, state):
            continue
        categoryOverride = _sigilCatalogCategoryOverride(item, state)
        categories = _sigilEffectiveCategories(
            item, categoryOverride if isinstance(categoryOverride, str) else None,
        )
        if "player_response" in categories:
            continue
        if _sigilCatalogReadAloudCategory(item, state) not in REVOICED_READ_ALOUD_CATEGORIES:
            continue
        text = str(_sigilCatalogStateValue(
            state, "sigil_text_overrides", item, item.get("project_language_game_text") or "",
        )).strip()
        if has_polish_text(text):
            candidates.add(strref)
    return candidates


def _sigilCatalogReadAloudCategory(item: dict[str, Any], state: dict[str, Any]) -> str:
    if _sigilCatalogIsTestContent(item):
        return ""
    category_order = ("journal", "quest", "examine", "biography", "bestiary", "character_help", "item", "spell", "other")
    categoryOverride = _sigilCatalogCategoryOverride(item, state)
    categories = _sigilEffectiveCategories(
        item, categoryOverride if isinstance(categoryOverride, str) else None,
    )
    if "item_description" in categories:
        return "item"
    return next((value for value in category_order if value in categories), "other" if categories else "")


def _sigilCatalogIsTestContent(item: dict[str, Any]) -> bool:
    textCandidates = [str(item.get("english_game_text") or "")]
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    for language in ("en", "en2"):
        rows = sources.get(language) if isinstance(sources.get(language), list) else []
        textCandidates.extend(
            str(row.get("text") or "") for row in rows if isinstance(row, dict)
        )
    return any(SIGIL_TEST_AUDIO_TEXT_PATTERN.match(text) for text in textCandidates)


def _sigilCatalogCategoryOverride(item: dict[str, Any], state: dict[str, Any]) -> str | None:
    category = _sigilCatalogStateValue(state, "sigil_categories", item)
    if not isinstance(category, str) or not category:
        category = _sigilCatalogStateValue(state, "revoiced_categories", item)
    return category if isinstance(category, str) and category else None


def revoiced_audio_snapshot(selected: list[dict[str, Any]]) -> list[tuple[int, str, int, int, int, str]]:
    snapshot = []
    for item in selected:
        path = item["source"]
        try:
            stat = path.stat()
        except OSError:
            signature_text = f"{item.get('category', '')}\0{item['text']}"
            snapshot.append((item["strref"], str(path), -1, -1, -1, hashlib.sha256(signature_text.encode("utf-8")).hexdigest()))
            continue
        signature_text = f"{item.get('category', '')}\0{item['text']}"
        snapshot.append((item["strref"], str(path), stat.st_size, stat.st_mtime_ns, getattr(stat, "st_ino", 0), hashlib.sha256(signature_text.encode("utf-8")).hexdigest()))
    return snapshot


def nameless_package_readiness(
    state: dict[str, Any], selected: list[tuple[int, Path]] | None = None,
    include_weidu_exe: bool = True, rows_data: dict[int, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if rows_data is not None:
        rows, available = rows_data, selected or []
    elif selected is None:
        rows, available = package_nameless_selection(state)
    else:
        rows, available = nameless_rows(), selected
    eligible_refs = {
        ref for ref, row in rows.items()
        if nameless_response_is_eligible({**row, "strref": ref}, state)
        and nameless_text_is_speakable(row.get("polish"))
    }
    included_refs = {ref for ref, _path in available if ref in eligible_refs}
    missing_refs = sorted(eligible_refs - included_refs)
    blockers = []
    warnings = []
    if missing_refs:
        warnings.append({
            "code": "missing_nameless_audio", "count": len(missing_refs),
            "message": "Brakujące odpowiedzi Bezimiennego zostaną pominięte w paczce.",
            "strrefs": missing_refs,
        })
    blockers.extend(package_installer_blockers(include_weidu_exe))
    return {
        "total": len(eligible_refs), "included": len(included_refs), "excluded": 0, "silent": 0,
        "protected_originals": 0, "missing_text": 0, "missing_audio": len(missing_refs),
        "missing_audio_strrefs": missing_refs[:50], "ready": not blockers, "blockers": blockers,
        "warnings": warnings,
    }


def package_scope_readiness(package_scope: str, audio_source: str, include_weidu_exe: bool, package_sections: Collection[str] | None = None) -> dict[str, Any]:
    if package_scope == "characters":
        include_weidu_exe = True
    state = {**state_snapshot(), "package_audio_source": package_audio_source(audio_source)}
    if package_scope == "nameless":
        return nameless_package_readiness(state, include_weidu_exe=include_weidu_exe)
    if package_scope == "sigil":
        return sigil_package_readiness(state, include_weidu_exe)
    if package_scope == "full":
        return full_package_readiness(state, include_weidu_exe)
    if package_scope == "custom":
        return selected_package_readiness(state, package_sections or (), include_weidu_exe)
    return package_readiness(state, include_weidu_exe=include_weidu_exe, include_revoiced=False)


def sigil_package_readiness(state: dict[str, Any], include_weidu_exe: bool) -> dict[str, Any]:
    rows = [line for line in canonical_package_lines() if line["strref"] not in excluded_strrefs(state)]
    revoiced_selected = sigil_revoiced_read_aloud_package_selection(state, rows)
    catalog_candidates = sigil_catalog_read_aloud_candidate_refs(state, rows, revoiced_selected)
    catalog_selected = sigil_catalog_package_audio_selection(state, rows, revoiced_selected)
    selected = [*revoiced_selected, *catalog_selected]
    occupied_refs = {int(line["strref"]) for line in rows}
    excluded = excluded_strrefs(state)
    revoiced_candidate_categories = {}
    for item in get_revoiced_coverage_report().get("items", []):
        strref = item.get("strref")
        if (item.get("source") != "revoiced" or item.get("matches_game_tlk") is not True
                or not isinstance(strref, int) or strref in occupied_refs or strref in excluded):
            continue
        category = "dialogue" if item.get("dialog_resources") else state.get("revoiced_categories", {}).get(
            str(strref), item.get("category", "unclassified"),
        )
        if category in REVOICED_READ_ALOUD_CATEGORIES:
            revoiced_candidate_categories[strref] = category
    revoiced_candidates = set(revoiced_candidate_categories)
    candidates = revoiced_candidates | catalog_candidates
    items_by_ref = {
        int(item["strref"]): item
        for item in _readSigilCatalog().get("items", [])
        if isinstance(item.get("strref"), int)
    }
    candidate_categories = {
        strref: _sigilCatalogReadAloudCategory(items_by_ref[strref], state)
        for strref in candidates if strref in items_by_ref
    }
    candidate_categories.update({
        strref: category for strref, category in revoiced_candidate_categories.items()
        if strref not in items_by_ref
    })
    missing = max(0, len(candidates) - len(selected))
    ready_refs = {int(item["strref"]) for item in selected if isinstance(item.get("strref"), int)}
    blockers = package_installer_blockers(include_weidu_exe)
    warnings = []
    if not selected:
        blockers.append({"code": "empty_sigil_package", "count": 1, "message": "Brak zatwierdzonych aktywnych nagrań Sigil V2 do zbudowania paczki."})
    if selected and not pst_forever_runtime_ready():
        blockers.append({"code": "missing_pst_forever_runtime", "count": 1, "message": "Zbuduj i przygotuj wbudowany runtime odczytu PST:EE. Uruchom scripts/build_pst_forever_runtime.ps1."})
    if missing:
        warnings.append({"code": "sigil_catalog_read_aloud_missing", "count": missing,
                         "message": "Wpisy bez zaakceptowanego odczytu zostaną pominięte w paczce.",
                         "strrefs": sorted(candidates - ready_refs)})
    return {
        "total": len(candidates), "included": len(selected), "sigil_catalog_included": len(selected),
        "sigil_catalog_read_aloud": len(selected), "sigil_catalog_read_aloud_candidates": len(candidates),
        "sigil_catalog_read_aloud_missing": missing,
        "read_aloud_categories": package_read_aloud_category_summary(candidate_categories, selected),
        "native_runtime_included": bool(selected), "native_runtime_ready": pst_forever_runtime_ready(),
        "ready": not blockers, "blockers": blockers, "warnings": warnings,
    }


def full_package_readiness(
    state: dict[str, Any], include_weidu_exe: bool,
    nameless_selected: list[tuple[int, Path]] | None = None,
    nameless_rows_data: dict[int, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    readiness = package_readiness(state, include_weidu_exe=include_weidu_exe, include_revoiced=True)
    nameless = nameless_package_readiness(
        state, nameless_selected, include_weidu_exe=False, rows_data=nameless_rows_data,
    )
    blockers = [*readiness["blockers"], *nameless["blockers"]]
    warnings = [*readiness.get("warnings", []), *nameless.get("warnings", [])]
    excluded = excluded_strrefs(state)
    return readiness | {
        "dialogue_unique_strrefs": readiness["included"],
        "dialogue_project_lines": sum(line["strref"] not in excluded for line in LINES),
        "nameless_total": nameless["total"],
        "nameless_included": nameless["included"],
        "nameless_missing_audio": nameless["missing_audio"],
        "nameless_missing_audio_strrefs": nameless["missing_audio_strrefs"],
        "ready": readiness["ready"] and nameless["ready"],
        "blockers": blockers,
        "warnings": warnings,
    }


def selected_package_readiness(
    state: dict[str, Any], package_sections: Collection[str], include_weidu_exe: bool,
) -> dict[str, Any]:
    sections = set(package_sections)
    if sections == set(PACKAGE_SECTION_ORDER):
        return full_package_readiness(state, include_weidu_exe)
    group_ids = {"companions", "key_npcs", "side_npcs", "minor_npcs"} if "characters" in sections else set()
    dialogue = package_readiness(state, include_weidu_exe=include_weidu_exe, group_ids=group_ids)
    nameless = nameless_package_readiness(state, include_weidu_exe=False) if "nameless" in sections else None
    sigil = sigil_package_readiness(state, include_weidu_exe=False) if "sigil" in sections else None
    en2_selected: list[dict[str, Any]] = []
    en2_missing = 0
    if "en2" in sections:
        en2_selected, en2_missing = revoiced_package_audio_selection(state, canonical_package_lines())
        en2_selected = [item for item in en2_selected if item.get("category") in REVOICED_DIALOGUE_CATEGORIES]
    blockers = [*dialogue["blockers"], *(nameless or {}).get("blockers", []), *(sigil or {}).get("blockers", [])]
    warnings = [*dialogue.get("warnings", []), *(nameless or {}).get("warnings", []), *(sigil or {}).get("warnings", [])]
    if en2_missing:
        warnings.append({"code": "en2_missing_audio", "count": en2_missing, "message": "Brakujące nagrania EN2 zostaną pominięte w paczce."})
    included = int(dialogue["included"]) + int((nameless or {}).get("included", 0)) + int((sigil or {}).get("included", 0)) + len(en2_selected)
    return {
        **dialogue,
        "total": int(dialogue["total"]) + int((nameless or {}).get("total", 0)) + int((sigil or {}).get("total", 0)) + len(en2_selected) + en2_missing,
        "included": included,
        "ready": not blockers,
        "blockers": blockers,
        "warnings": warnings,
        "dialogue_unique_strrefs": dialogue.get("dialogue_unique_strrefs", dialogue["included"]),
        "dialogue_project_lines": dialogue["included"],
        "nameless_total": int((nameless or {}).get("total", 0)),
        "nameless_included": int((nameless or {}).get("included", 0)),
        "nameless_missing_audio": int((nameless or {}).get("missing_audio", 0)),
        "nameless_missing_audio_strrefs": (nameless or {}).get("missing_audio_strrefs", []),
        "revoiced_included": len(en2_selected),
        "revoiced_read_aloud": 0,
        "sigil_catalog_included": int((sigil or {}).get("sigil_catalog_included", 0)),
        "sigil_catalog_read_aloud": int((sigil or {}).get("sigil_catalog_read_aloud", 0)),
        "sigil_catalog_read_aloud_candidates": int((sigil or {}).get("sigil_catalog_read_aloud_candidates", 0)),
        "sigil_catalog_read_aloud_missing": int((sigil or {}).get("sigil_catalog_read_aloud_missing", 0)),
        "native_runtime_ready": bool((sigil or {}).get("native_runtime_ready", False)),
    }


@app.get("/api/package/readiness")
def get_package_readiness(audio_source: str = "active", include_weidu_exe: bool = True, package_scope: str = "full", package_sections: str | None = None) -> dict[str, Any]:
    if package_scope not in {"full", "characters", "nameless", "sigil", "custom"}:
        raise HTTPException(400, "Nieobsługiwany zakres paczki.")
    sections = validate_package_sections(package_sections.split(",")) if package_sections is not None else None
    if package_scope == "custom" and sections is None:
        raise HTTPException(400, "Dla własnego zakresu przekaż wybrane sekcje paczki.")
    return package_scope_readiness(package_scope, audio_source, include_weidu_exe, sections)


@app.get("/api/package/readiness/progress")
async def package_readiness_with_progress(request: Request, include_weidu_exe: bool = True) -> StreamingResponse:
    package_scope = request.query_params.get("package_scope", "full")
    if package_scope not in {"full", "characters", "nameless", "sigil", "custom"}:
        raise HTTPException(400, "Nieobsługiwany zakres paczki.")
    sections_value = request.query_params.get("package_sections")
    sections = validate_package_sections(sections_value.split(",")) if sections_value is not None else None
    if package_scope == "custom" and sections is None:
        raise HTTPException(400, "Dla własnego zakresu przekaż wybrane sekcje paczki.")
    return _stream_progress_response(
        request,
            lambda progress: package_scope_readiness(package_scope, request.query_params.get("audio_source", "active"), include_weidu_exe, sections),
        "startup-package-readiness",
    )


@app.get("/api/package/releases")
def get_package_releases() -> dict[str, Any]:
    with PACKAGE_RELEASE_LOCK, package_release_process_lock():
        releases = package_release_history()
    checked_releases = [{**release, "archive_check": package_release_archive_check(release)} for release in releases]
    return {"releases": sorted(checked_releases, key=lambda item: str(item.get("created_at") or ""), reverse=True)}


def package_release_archive_check(release: dict[str, Any]) -> dict[str, Any]:
    package_scope = release.get("package_scope", "full")
    archive_roots = {"full": "PST_PL_Voices", "custom": "PST_PL_Voices", "characters": "PST_PL_Characters", "nameless": "PST_Nameless", "sigil": "PST_Sigil_V2"}
    root_name = archive_roots.get(package_scope)
    archive_name = release.get("archive")
    archive_pattern = rf"{re.escape(root_name)}_\d{{8}}_\d{{6}}_\d{{6}}\.zip" if root_name else None
    if not isinstance(archive_name, str) or not archive_pattern or not re.fullmatch(archive_pattern, archive_name):
        return {"status": "invalid", "archive_exists": False, "missing_files": 0, "size_mismatches": 0, "message": "Nieprawidłowa nazwa archiwum."}
    package_root = PACKAGE_DIR.resolve()
    archive_path = (package_root / archive_name).resolve()
    if archive_path.parent != package_root:
        return {"status": "invalid", "archive_exists": False, "missing_files": 0, "size_mismatches": 0, "message": "Archiwum wskazuje poza folder paczek."}
    if not archive_path.is_file():
        return {"status": "missing", "archive_exists": False, "missing_files": 0, "size_mismatches": 0, "message": "Brak ZIP-a w folderze paczek."}
    try:
        archive_size = archive_path.stat().st_size
        with zipfile.ZipFile(archive_path) as archive:
            infos = archive.infolist()
            info_by_name = {item.filename: item for item in infos}
            if release.get("include_weidu_exe", release.get("installer_type") == "launcher") and MOD_LAUNCHER_NAME not in info_by_name:
                return {"status": "incomplete", "archive_exists": True, "archive_size": archive_size,
                        "missing_files": 1, "size_mismatches": 0,
                        "message": "W ZIP-ie brakuje launchera Rust PST Voices."}
            manifest_name = f"{root_name}/release-manifest.json"
            manifest_info = info_by_name.get(manifest_name)
            if manifest_info is None or manifest_info.file_size > 32 * 1024 * 1024:
                return {"status": "invalid", "archive_exists": True, "archive_size": archive_size, "missing_files": 0, "size_mismatches": 0, "message": "Brak manifestu lub przekracza dozwolony rozmiar."}
            manifest = json.loads(archive.read(manifest_name).decode("utf-8"))
            if not isinstance(manifest, dict) or manifest.get("version") != release.get("version") or manifest.get("package_scope", "full") != package_scope or not isinstance(manifest.get("files"), list):
                return {"status": "invalid", "archive_exists": True, "archive_size": archive_size, "missing_files": 0, "size_mismatches": 0, "message": "Manifest nie odpowiada danym wydania."}
            expected_sections = release.get("package_sections", package_sections_for_scope(package_scope))
            archived_sections = manifest.get("package_sections", package_sections_for_scope(package_scope))
            if archived_sections != expected_sections:
                return {"status": "invalid", "archive_exists": True, "archive_size": archive_size,
                        "missing_files": 0, "size_mismatches": 0,
                        "message": "Sekcje w manifeście nie odpowiadają wydaniu."}
            missing_files = 0
            size_mismatches = 0
            for entry in manifest["files"]:
                if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or type(entry.get("bytes")) is not int or entry["bytes"] < 0:
                    return {"status": "invalid", "archive_exists": True, "archive_size": archive_size, "missing_files": 0, "size_mismatches": 0, "message": "Manifest zawiera nieprawidłową listę plików."}
                member_path = PurePosixPath(entry["path"])
                if member_path.is_absolute() or ".." in member_path.parts or not member_path.parts:
                    return {"status": "invalid", "archive_exists": True, "archive_size": archive_size, "missing_files": 0, "size_mismatches": 0, "message": "Manifest zawiera nieprawidłową ścieżkę pliku."}
                member = info_by_name.get(member_path.as_posix())
                if member is None:
                    missing_files += 1
                elif member.file_size != entry["bytes"]:
                    size_mismatches += 1
    except (OSError, zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError, RuntimeError):
        return {"status": "invalid", "archive_exists": True, "missing_files": 0, "size_mismatches": 0, "message": "ZIP lub manifest jest uszkodzony."}
    if "bytes" in release and type(release["bytes"]) is int and archive_size != release["bytes"]:
        return {"status": "invalid", "archive_exists": True, "archive_size": archive_size, "missing_files": missing_files, "size_mismatches": size_mismatches, "message": "Rozmiar ZIP-a różni się od zapisanego wydania."}
    if missing_files or size_mismatches:
        parts = []
        if missing_files:
            parts.append(f"Brak {missing_files} pliku w ZIP-ie." if missing_files == 1 else f"Brak {missing_files} plików w ZIP-ie.")
        if size_mismatches:
            parts.append(f"Niezgodny rozmiar {size_mismatches} pliku." if size_mismatches == 1 else f"Niezgodny rozmiar {size_mismatches} plików.")
        return {"status": "incomplete", "archive_exists": True, "archive_size": archive_size, "missing_files": missing_files, "size_mismatches": size_mismatches, "message": " ".join(parts)}
    return {"status": "ok", "archive_exists": True, "archive_size": archive_size, "missing_files": 0, "size_mismatches": 0, "message": "ZIP i wszystkie pliki z manifestu są obecne."}


@app.delete("/api/package/releases/{release_id}")
def delete_package_release(release_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{32}", release_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono wydania moda.")
    try:
        publish_lock = package_build_publish_lock(release_id)
        with publish_lock:
            with PACKAGE_RELEASE_LOCK, package_release_process_lock():
                releases = package_release_history()
                release = next((item for item in releases if item.get("id") == release_id), None)
                if release is None:
                    raise HTTPException(status_code=404, detail="Nie znaleziono wydania moda.")
                package_scope = release.get("package_scope", "full")
                archive_name = release.get("archive")
                archive_pattern = {
                    "full": r"PST_PL_Voices_\d{8}_\d{6}_\d{6}\.zip",
                    "custom": r"PST_PL_Voices_\d{8}_\d{6}_\d{6}\.zip",
                    "characters": r"PST_PL_Characters_\d{8}_\d{6}_\d{6}\.zip",
                    "nameless": r"PST_Nameless_\d{8}_\d{6}_\d{6}\.zip",
                    "sigil": r"PST_Sigil_V2_\d{8}_\d{6}_\d{6}\.zip",
                }.get(package_scope)
                if not isinstance(archive_name, str) or not archive_pattern or not re.fullmatch(archive_pattern, archive_name):
                    raise HTTPException(status_code=409, detail="Nieprawidłowa nazwa archiwum w historii wydania.")
                PACKAGE_DIR.mkdir(parents=True, exist_ok=True)
                package_root = PACKAGE_DIR.resolve()
                archive_path = (package_root / archive_name).resolve()
                if archive_path.parent != package_root:
                    raise HTTPException(status_code=409, detail="Archiwum wydania znajduje się poza folderem paczek.")
                if archive_path.exists() and not archive_path.is_file():
                    raise HTTPException(status_code=409, detail="Plik archiwum wydania nie jest zwykłym plikiem.")
                quarantined_path = package_root / f".deleting-{release_id}-{archive_name}"
                if quarantined_path.exists():
                    raise HTTPException(status_code=409, detail="Archiwum tego wydania jest już usuwane.")
                archive_moved = False
                try:
                    if archive_path.is_file():
                        os.replace(archive_path, quarantined_path)
                        archive_moved = True
                    write_package_release_history([item for item in releases if item.get("id") != release_id])
                except Exception as error:
                    if archive_moved and quarantined_path.exists():
                        os.replace(quarantined_path, archive_path)
                    if isinstance(error, HTTPException):
                        raise
                    raise HTTPException(status_code=500, detail="Nie udało się bezpiecznie usunąć wydania moda.") from error
                if archive_moved:
                    try:
                        quarantined_path.unlink()
                    except OSError:
                        LOGGER.warning("Nie udało się usunąć archiwum tymczasowego wydania %s", release_id, exc_info=True)
                return {"deleted": True, "release_id": release_id, "archive_deleted": archive_moved}
    except HTTPException:
        raise
    except OSError as error:
        raise HTTPException(status_code=500, detail="Nie udało się usunąć wydania moda.") from error


@app.post("/api/package/open-folder")
def open_package_folder() -> dict[str, str]:
    try:
        project_root = ROOT.resolve()
        package_directory = PACKAGE_DIR.resolve()
        package_directory.relative_to(project_root)
        package_directory.mkdir(parents=True, exist_ok=True)
        package_directory = PACKAGE_DIR.resolve()
        package_directory.relative_to(project_root)
    except (OSError, RuntimeError, ValueError) as error:
        raise HTTPException(status_code=400, detail="Nieprawidłowa ścieżka folderu wydań moda.") from error
    command = ["explorer", str(package_directory)] if os.name == "nt" else ["xdg-open", str(package_directory)]
    try:
        subprocess.Popen(command, cwd=project_root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as error:
        raise HTTPException(status_code=500, detail=f"Nie udało się otworzyć folderu moda: {error}") from error
    return {"path": str(package_directory)}


@app.get("/api/package/jobs")
def get_package_build_jobs(since: float | None = None, version: str | None = None, request_id: str | None = None) -> dict[str, Any]:
    with JOB_LOCK:
        refresh_package_jobs()
        states = {"queued", "running", "cancelling", "failed", "cancelled"}
        if since is not None or request_id is not None:
            states.add("completed")
        jobs = [copy.deepcopy(job) for job in PACKAGE_JOBS.values() if job.get("state") in states]
        if since is not None:
            jobs = [job for job in jobs if float(job.get("queued_at", 0)) >= since]
        if version:
            jobs = [job for job in jobs if job.get("version") == version]
        if request_id:
            jobs = [job for job in jobs if job.get("client_request_id") == request_id]
    jobs.sort(key=lambda job: float(job.get("queued_at", 0)), reverse=True)
    return {"jobs": jobs}


@app.post("/api/package/build")
def start_package_build(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    client_request_id = payload.get("client_request_id")
    if client_request_id is not None and (not isinstance(client_request_id, str) or not re.fullmatch(r"[0-9a-f]{32}", client_request_id)):
        raise HTTPException(status_code=400, detail="Nieprawidłowy identyfikator żądania kompilacji.")
    release = validate_package_release(payload)
    startup_state = state_snapshot()
    package_lines = canonical_package_lines()
    excluded = excluded_strrefs(startup_state)
    included_total = sum(line["strref"] not in excluded for line in package_lines)
    package_scope = release["package_scope"]
    package_sections = set(release["package_sections"])
    if package_scope == "full":
        build_rows = [line for line in package_lines if line["strref"] not in excluded]
        revoiced_selected, _ = revoiced_package_audio_selection(startup_state, build_rows)
        scoped_state = {**startup_state, "package_audio_source": release["audio_source"]}
        sigil_catalog_selected = sigil_catalog_package_audio_selection(scoped_state, build_rows, revoiced_selected)
        nameless_rows_data, nameless_selected = package_nameless_selection(scoped_state)
        nameless_readiness = nameless_package_readiness(
            scoped_state, nameless_selected, release["include_weidu_exe"], nameless_rows_data,
        )
        if not nameless_readiness["ready"]:
            raise HTTPException(409, detail="Paczka nie jest gotowa: " + "; ".join(
                blocker["message"] for blocker in nameless_readiness["blockers"]
            ))
        included_total += len(revoiced_selected) + len(sigil_catalog_selected) + len(nameless_selected)
    if package_scope == "nameless":
        protected_total = 0
        scoped_state = {**startup_state, "package_audio_source": release["audio_source"]}
        nameless_readiness = nameless_package_readiness(scoped_state, include_weidu_exe=release["include_weidu_exe"])
        if not nameless_readiness["ready"]:
            raise HTTPException(409, detail="Paczka nie jest gotowa: " + "; ".join(
                blocker["message"] for blocker in nameless_readiness["blockers"]
            ))
        included_total = nameless_readiness["included"]
    if package_scope == "sigil":
        scoped_state = {**startup_state, "package_audio_source": release["audio_source"]}
        sigil_readiness = sigil_package_readiness(scoped_state, release["include_weidu_exe"])
        if not sigil_readiness["ready"]:
            raise HTTPException(409, detail="Paczka nie jest gotowa: " + "; ".join(
                blocker["message"] for blocker in sigil_readiness["blockers"]
            ))
        included_total = sigil_readiness["included"]
    if package_scope == "custom":
        scoped_state = {**startup_state, "package_audio_source": release["audio_source"]}
        selected_readiness = selected_package_readiness(scoped_state, package_sections, release["include_weidu_exe"])
        if not selected_readiness["ready"]:
            raise HTTPException(409, detail="Paczka nie jest gotowa: " + "; ".join(
                blocker["message"] for blocker in selected_readiness["blockers"]
            ))
        included_total = selected_readiness["included"]
    protected_total = sum(line["strref"] in ORIGINAL_SOUNDS and line["strref"] not in {int(value) for value in startup_state.get("replace_original_strrefs", [])} for line in package_lines)
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Generowanie, konwersja lub kompilacja już trwa.")
        job_id = uuid.uuid4().hex
        PACKAGE_JOBS[job_id] = {
            "id": job_id,
            "state": "queued",
            "stage": "queued",
            "queued_at": time(),
            "client_request_id": client_request_id,
            "total": included_total,
            "protected_originals": protected_total,
            "completed": 0,
            "nameless_completed": 0,
            "nameless_total": 0,
            "event_count": 1,
            "events": [{
                "id": 1,
                "time": datetime.now().astimezone().strftime("%H:%M:%S"),
                "level": "info",
                "message": f"Zadanie przyjęte. Zachowam {protected_total} oryginalnych kwestii z polskim dubbingiem.",
            }],
            **release,
        }
        try:
            persist_package_job(PACKAGE_JOBS[job_id])
            start_package_worker(job_id)
        except Exception as error:
            PACKAGE_JOBS.pop(job_id, None)
            try:
                package_job_file_path(job_id).unlink(missing_ok=True)
                package_job_file_path(job_id).with_suffix(".lock").unlink(missing_ok=True)
            except OSError:
                LOGGER.warning("Nie udało się usunąć niedokończonego wpisu zadania %s", job_id, exc_info=True)
            LOGGER.exception("Nie udało się uruchomić kompilacji paczki %s", job_id)
            raise HTTPException(status_code=503, detail="Nie udało się uruchomić zadania budowania moda.") from error
    return {"job_id": job_id, "total": included_total}


@app.get("/api/package/build/{job_id}")
def package_build_status(job_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono zadania kompilacji.")
    with JOB_LOCK:
        job = read_package_job(job_id) or PACKAGE_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania kompilacji.")
        job = recover_interrupted_package_job(job)
        if package_job_cancel_path(job_id).is_file() and job.get("state") in {"queued", "running"}:
            job = {**job, "state": "cancelling"}
        PACKAGE_JOBS[job_id] = job
        return copy.deepcopy(job)


@app.post("/api/package/build/{job_id}/cancel")
def cancel_package_build(job_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono zadania kompilacji.")
    with package_build_publish_lock(job_id):
        with JOB_LOCK:
            job = read_package_job(job_id) or PACKAGE_JOBS.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Nie znaleziono zadania kompilacji.")
            job = recover_interrupted_package_job(job)
            if job.get("state") == "cancelling":
                return copy.deepcopy(job)
            if job.get("state") not in {"queued", "running"}:
                raise HTTPException(status_code=409, detail="Można anulować tylko kompilację, która jeszcze trwa.")
            if job.get("stage") == "publishing":
                raise HTTPException(status_code=409, detail="Wydanie jest już publikowane i nie można go teraz anulować.")
            try:
                package_job_cancel_path(job_id).write_text("cancel\n", encoding="ascii")
            except OSError as error:
                raise HTTPException(status_code=500, detail="Nie udało się przekazać żądania anulowania kompilacji.") from error
            cancelling = {**job, "state": "cancelling", "cancel_requested_at": time()}
            PACKAGE_JOBS[job_id] = cancelling
            persist_package_job(cancelling)
            return copy.deepcopy(cancelling)


@app.delete("/api/package/build/{job_id}")
def delete_package_build_job(job_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono zadania kompilacji.")
    with JOB_LOCK:
        job = read_package_job(job_id) or PACKAGE_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania kompilacji.")
        job = recover_interrupted_package_job(job)
        if job.get("state") in {"queued", "running", "cancelling"}:
            raise HTTPException(status_code=409, detail="Najpierw anuluj trwającą kompilację.")
        if job.get("state") not in {"failed", "cancelled"}:
            raise HTTPException(status_code=409, detail="Można usunąć tylko nieudaną albo anulowaną kompilację.")
        if package_process_is_running(job.get("worker_pid")):
            raise HTTPException(status_code=409, detail="Proces kompilacji jeszcze kończy pracę. Spróbuj ponownie za chwilę.")
        work_dir = (PACKAGE_DIR / f".build-{job_id}").resolve()
        if work_dir.parent != PACKAGE_DIR.resolve():
            raise HTTPException(status_code=400, detail="Nieprawidłowa ścieżka katalogu kompilacji.")
        try:
            if work_dir.is_dir():
                shutil.rmtree(work_dir)
            package_job_file_path(job_id).unlink(missing_ok=True)
            package_job_file_path(job_id).with_suffix(".lock").unlink(missing_ok=True)
            (package_jobs_directory() / f"{job_id}.log").unlink(missing_ok=True)
            package_job_cancel_path(job_id).unlink(missing_ok=True)
            package_job_publish_lock_path(job_id).unlink(missing_ok=True)
        except OSError as error:
            raise HTTPException(status_code=500, detail="Nie udało się usunąć danych nieudanej kompilacji.") from error
        PACKAGE_JOBS.pop(job_id, None)
        return {"deleted": True, "job_id": job_id}


@app.get("/api/package/download/{filename}")
def download_package(filename: str) -> FileResponse:
    if not re.fullmatch(r"(?:PST_PL_Voices|PST_PL_Characters|PST_Nameless|PST_Sigil_V2)_\d{8}_\d{6}_\d{6}\.zip", filename):
        raise HTTPException(status_code=400, detail="Nieprawidłowa nazwa paczki.")
    path = (PACKAGE_DIR / filename).resolve()
    if path.parent != PACKAGE_DIR.resolve() or not path.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono gotowej paczki.")
    return FileResponse(path, filename=filename, media_type="application/zip")


def _characters_roster_data(progress_callback: Callable[..., None] | None = None) -> dict[str, Any]:
    state = dialogue_state_snapshot(exclude_nameless_state=True)
    mod_root = _resolve_mod_root()
    voice_root = _resolve_voice_root()
    voice_sample_root = _resolve_voice_sample_root()
    excluded = excluded_strrefs(state)
    selected_ids = set(state["selected_ids"])
    selectable_audio_lines = [
        line for lines in LINES_BY_CHARACTER.values() for line in lines
        if line_is_selectable_for_package(line, state, excluded)
    ]
    selectable_ids = {line["id"] for line in selectable_audio_lines}
    total = len(MANIFEST["characters"])
    progress_total = total * 2
    if progress_callback:
        progress_callback(0, progress_total, "Przygotowuję listę postaci i kwestii.")
    audio_statuses = project_audio_status_index(
        state,
        LINES,
        progress_callback=lambda completed, index_total: progress_callback(
            round(completed * total / max(1, index_total)), progress_total,
            f"Sprawdzam audio: {completed:,} / {index_total:,} kwestii.".replace(",", " "),
        ) if progress_callback else None,
    )
    characters = []
    for index, character in enumerate(MANIFEST["characters"], start=1):
        speaker_id = character["speaker_id"]
        lines = LINES_BY_CHARACTER[speaker_id]
        package_lines = canonical_character_lines(speaker_id)
        profile, profile_path, _ = profile_reference(
            speaker_id, state, resolved_mod_root=mod_root, resolved_voice_root=voice_root,
            resolved_voice_sample_root=voice_sample_root,
        )
        characters.append({
            **character,
            **counts_for_lines(
                lines, state, excluded, audio_statuses=audio_statuses,
                precomputed_selectable_ids=selectable_ids,
            ),
            "silent_total": sum(is_silent_strref(line, state) for line in lines),
            "package_total": len(package_lines),
            "package_selectable": sum(line["id"] in selectable_ids for line in package_lines),
            "package_selected": sum(line["id"] in selected_ids for line in package_lines),
            "character_selected": sum(line["id"] in selected_ids for line in lines),
            "reference_review": voice_reference_review_summary(speaker_id, profile, profile_path),
        })
        if progress_callback:
            progress_callback(total + index, progress_total, f"Zliczam obsadę: {index} / {total} postaci.")
    narrator, narrator_path, _ = profile_reference(
        NARRATOR_PROFILE_ID, state, resolved_mod_root=mod_root, resolved_voice_root=voice_root,
        resolved_voice_sample_root=voice_sample_root,
    )
    return {
        "characters": characters,
        "narrator_review": voice_reference_review_summary(NARRATOR_PROFILE_ID, narrator, narrator_path),
    }


def voice_reference_review_summary(speaker_id: str, profile: dict[str, Any] | None, path: Path | None) -> dict[str, str]:
    if not profile or not path:
        status = "narrator_unassigned" if speaker_id == NARRATOR_PROFILE_ID else "missing"
        return {"status": status, "message": "Brak dostępnej próbki audio."}
    if profile.get("reference_confirmed_by_user") is True:
        return {"status": "user_confirmed", "message": "Próbka została odsłuchana i potwierdzona przez użytkownika."}
    if profile and profile.get("kind") == "game_pl":
        status = "game_pl" if path else "missing"
        return {"status": status, "message": "Polskie nagranie z gry wymaga odsłuchu." if path else "Brak polskiego archiwum voice.bif."}
    if speaker_id == NARRATOR_PROFILE_ID:
        if profile.get("kind") == "mod":
            return {"status": "narrator_mod_reference", "message": "Głos narratora używa nagrania z moda; sprawdź jego dopasowanie."}
        if LINE_BY_ID.get(profile.get("source_line_id", "")) or profile.get("trim_accepted_by_user"):
            return {"status": "trimmed_accepted", "message": "Wycinek został zaakceptowany jako próbka głosu narratora."}
        return {"status": "uploaded_unchecked", "message": "Własna próbka narratora wymaga odsłuchu."}
    if profile.get("kind") == "upload":
        if LINE_BY_ID.get(profile.get("source_line_id", "")) or profile.get("trim_accepted_by_user"):
            return {"status": "trimmed_accepted", "message": "Wycinek został zaakceptowany jako próbka głosu postaci."}
        return {"status": "uploaded_unchecked", "message": "Własna próbka wymaga odsłuchu."}
    line = LINE_BY_ID.get(profile.get("line_id", ""))
    if not line:
        return {"status": "missing", "message": "Nie można odnaleźć kwestii źródłowej próbki."}
    quality = reference_line_quality(speaker_id, line)
    return {"status": quality["status"], "message": quality["message"]}


def _characters_data(progress_callback: Callable[[int, int], None] | None = None) -> list[dict[str, Any]]:
    result = []
    state = state_snapshot()
    mod_root = _resolve_mod_root()
    voice_root = _resolve_voice_root()
    voice_sample_root = _resolve_voice_sample_root()
    excluded = excluded_strrefs(state)
    selected_ids = set(state["selected_ids"])
    selectable_audio_lines = [
        line for lines in LINES_BY_CHARACTER.values() for line in lines
        if line_is_selectable_for_package(line, state, excluded)
    ]
    selectable_ids = {line["id"] for line in selectable_audio_lines}
    total = len(MANIFEST["characters"])
    progress_total = total * 2
    if progress_callback:
        progress_callback(0, progress_total)
    audio_statuses = project_audio_status_index(
        state,
        selectable_audio_lines,
        progress_callback=lambda completed, index_total: progress_callback(round(completed * total / max(1, index_total)), progress_total) if progress_callback else None,
    )
    for index, character in enumerate(MANIFEST["characters"], start=1):
        speaker_id = character["speaker_id"]
        lines = LINES_BY_CHARACTER[speaker_id]
        package_lines = canonical_character_lines(speaker_id)
        profile, profile_path, _ = profile_reference(
            speaker_id, state, resolved_mod_root=mod_root, resolved_voice_root=voice_root,
            resolved_voice_sample_root=voice_sample_root,
        )
        reference_quality = reference_audit(speaker_id, profile, profile_path)
        roster_audit = {key: value for key, value in reference_quality.items() if key != "english_text"}
        result.append(
            {
                **character,
                **counts_for_lines(
                    lines, state, excluded, audio_statuses=audio_statuses,
                    precomputed_selectable_ids=selectable_ids,
                ),
                "silent_total": sum(is_silent_strref(line, state) for line in lines),
                "package_total": len(package_lines),
                "package_selectable": sum(line["id"] in selectable_ids for line in package_lines),
                "package_selected": sum(line["id"] in selected_ids for line in package_lines),
                "character_selected": sum(line["id"] in selected_ids for line in lines),
                "voice_reference": {**profile, "controls": normalized_voice_controls({}, profile.get("controls"))} if profile else None,
                "voice_reference_url": f"/api/media/voice/{speaker_id}" if profile_path else None,
                "voice_reference_audit": roster_audit,
                "hifi_prompt_sample_id": (state["voice_profiles"].get(speaker_id) or {}).get("hifi_prompt_sample_id"),
                "pronunciation_enabled": (state["voice_profiles"].get(speaker_id) or {}).get("pronunciation_enabled", True),
                "profile_is_custom": speaker_id in state["voice_profiles"] and not state["voice_profiles"][speaker_id].get("uses_default_reference"),
                "voice_samples": samples_for_character(speaker_id, state),
                "suggested_sample_text": suggested_voice_sample_text(speaker_id, lines, state),
            }
        )
        if progress_callback:
            progress_callback(total + index, progress_total)
    return result


def _hybrid_record_items(state: dict[str, Any] | None = None) -> dict[str, Any]:
    records = hybrid_dubbing.read_transcriptions(HYBRID_RECORDS_PATH)["items"]
    legacy_line_ids = [line_id for line_id, record in records.items() if isinstance(record, dict) and "unmatched_source_words" not in record]
    if not legacy_line_ids:
        return records
    state = state if state is not None else state_snapshot()
    normalized = dict(records)
    for line_id in legacy_line_ids:
        record = records[line_id]
        line = LINE_BY_ID.get(line_id)
        source_words = record.get("words")
        analyzable_words = isinstance(source_words, list) and all(
            isinstance(word, dict) and isinstance(word.get("text"), str) for word in source_words
        )
        usable_word_count = sum(bool(word["text"].strip()) for word in source_words) if analyzable_words else 0
        if not line or not analyzable_words or usable_word_count == 0:
            normalized[line_id] = {
                **record, "unmatched_source_words": [],
                "unmatched_source_words_unknown": True,
                "unmatched_source_words_acknowledged": False,
            }
            continue
        proposal = hybrid_dubbing.propose_hybrid_segments(
            effective_polish_text(line, state), source_words,
            speaker_id=line.get("canonical_speaker_id") or line["speaker_id"],
        )
        normalized[line_id] = {
            **record,
            "unmatched_source_words": proposal["unmatched_source_words"],
            "unmatched_source_words_unknown": False,
            "unmatched_source_words_acknowledged": False,
        }
    return normalized


def _hybrid_source_mismatch_requires_ack(record: dict[str, Any]) -> bool:
    return bool(record.get("unmatched_source_words") or record.get("unmatched_source_words_unknown"))


def _hybrid_batch_data(recover: bool = False) -> dict[str, Any]:
    global HYBRID_BATCH_STATE
    with HYBRID_BATCH_LOCK:
        with interprocess_file_lock(HYBRID_QUEUE_LOCK_PATH):
            state = hybrid_dubbing.read_queue(HYBRID_QUEUE_PATH, set(LINE_BY_ID))
            if not recover:
                HYBRID_BATCH_STATE = state
                return copy.deepcopy(state)
            recovered_jobs = {}
            for job_id, job in state["jobs"].items():
                if job.get("state") not in {"queued", "running", "cancelling"}:
                    recovered_jobs[job_id] = job
                    continue
                items = [
                    {**item, "state": "queued", "stage": "queued", "percent": 0}
                    if item.get("state") in {"running", "queued"} else item
                    for item in job["items"]
                ]
                recovered_jobs[job_id] = {
                    **job, "items": items, "state": "queued", "stage": "recovered",
                    "message": "Wznowiono kolejkę po ponownym uruchomieniu aplikacji.",
                    "current_line_id": None, "current_item": None,
                }
            updated_state = {**state, "jobs": recovered_jobs}
            if recovered_jobs != state["jobs"]:
                updated_state = hybrid_dubbing.write_queue(HYBRID_QUEUE_PATH, updated_state)
            HYBRID_BATCH_STATE = updated_state
            return copy.deepcopy(HYBRID_BATCH_STATE)


def _persist_hybrid_batch(job_id: str, transform: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
    global HYBRID_BATCH_STATE
    with HYBRID_BATCH_LOCK:
        with interprocess_file_lock(HYBRID_QUEUE_LOCK_PATH):
            state = hybrid_dubbing.read_queue(HYBRID_QUEUE_PATH, set(LINE_BY_ID))
            job = state["jobs"].get(job_id)
            if not job:
                raise RuntimeError("Nie znaleziono kolejki dubbingu hybrydowego.")
            updated = {**transform(copy.deepcopy(job)), "updated_at": time()}
            jobs = {**state["jobs"], job_id: updated}
            terminal = {"completed", "partial", "failed", "cancelled", "interrupted"}
            terminal_jobs = sorted(
                (item for item in jobs.values() if item.get("state") in terminal),
                key=lambda item: float(item.get("updated_at", 0)), reverse=True,
            )
            retained = {item["id"] for item in terminal_jobs[:10]}
            jobs = {key: item for key, item in jobs.items() if item.get("state") not in terminal or key in retained}
            updated_state = {**state, "jobs": jobs}
            updated_state = hybrid_dubbing.write_queue(HYBRID_QUEUE_PATH, updated_state)
            HYBRID_BATCH_STATE = updated_state
            return copy.deepcopy(updated)


def _hybrid_queue_snapshot() -> dict[str, Any]:
    state = _hybrid_batch_data()
    jobs = sorted(state["jobs"].values(), key=lambda item: float(item.get("created_at", 0)), reverse=True)
    active = next((job for job in jobs if job.get("state") in {"queued", "running", "cancelling"}), None)
    return {"active": active, "jobs": jobs[:30]}


def _hybrid_line_preflight(operation: str, line_ids: list[str]) -> list[dict[str, Any]]:
    records = _hybrid_record_items()
    state = state_snapshot()
    result = []
    for line_id in line_ids:
        line = LINE_BY_ID.get(line_id)
        reason = None
        if not line:
            reason = "Nie znaleziono kwestii w lokalnym indeksie."
        elif line["strref"] not in ORIGINAL_SOUNDS:
            reason = "Ta kwestia nie ma polskiego nagrania z gry."
        elif not has_polish_text(effective_polish_text(line, state)):
            reason = "Brakuje polskiego tekstu kwestii."
        else:
            record = records.get(line_id, {})
            if operation == "transcribe" and record.get("state") in {"needs_review", "ready", "candidate", "promoted"} and not record.get("unmatched_source_words_unknown"):
                reason = "Ta kwestia ma już zapisane rozpoznanie. Otwórz je do sprawdzenia."
            elif operation == "compose":
                confirmed_error = record.get("state") == "error" and record.get("segments_confirmed_at")
                if record.get("state") != "ready" and not confirmed_error:
                    reason = "Najpierw sprawdź i potwierdź podział tej kwestii."
                elif _hybrid_source_mismatch_requires_ack(record) and not record.get("unmatched_source_words_acknowledged"):
                    reason = "Rozpoznano dodatkowe słowa z oryginału. Potwierdź świadomie, że mają zostać pominięte."
                elif not any(segment.get("source") == "ai" for segment in record.get("segments", [])):
                    reason = "W tej kwestii nie ma fragmentu do wygenerowania przez AI."
        result.append({"line_id": line_id, "strref": line.get("strref") if line else None, "eligible": reason is None, "reason": reason})
    if operation == "transcribe" and not hybrid_dubbing.model_directory_status(HYBRID_ASR_MODEL_PATH)["ready"]:
        return [{**item, "eligible": False, "reason": "Brakuje lokalnych wag Whisper large-v3-turbo."} for item in result]
    return result


def _update_hybrid_batch_from_child(child_id: str, update: dict[str, Any]) -> None:
    with HYBRID_DUBBING_LOCK:
        parent_id = HYBRID_BATCH_CHILDREN.get(child_id)
    if not parent_id:
        return
    def transform(job: dict[str, Any]) -> dict[str, Any]:
        child = HYBRID_DUBBING_JOBS.get(child_id, {})
        line_id = child.get("line_id")
        items = [
            {**item, "stage": update.get("stage", item.get("stage")), "percent": int(update.get("percent", 0)), "message": update.get("message", "")}
            if item.get("line_id") == line_id and item.get("state") == "running" else item
            for item in job["items"]
        ]
        current_index = next((index for index, item in enumerate(items) if item.get("line_id") == line_id), 0)
        current_percent = int(update.get("percent", 0))
        finished_count = sum(item.get("state") in {"completed", "failed", "skipped", "cancelled"} for item in items)
        return {
            **job, "items": items, "current_line_id": line_id, "current_item": current_index + 1,
            "stage": update.get("stage", job.get("stage")),
            "percent": min(99, round((finished_count + current_percent / 100) / max(1, len(items)) * 100)),
            "message": update.get("message") or "Przetwarzam kwestię…",
        }
    _persist_hybrid_batch(parent_id, transform)


def _start_hybrid_batch_worker() -> None:
    global HYBRID_BATCH_THREAD
    _hybrid_batch_data()
    with HYBRID_BATCH_LOCK:
        if HYBRID_BATCH_THREAD and HYBRID_BATCH_THREAD.is_alive():
            return
        state = HYBRID_BATCH_STATE or {"jobs": {}}
        if not any(job.get("state") in {"queued", "running", "cancelling"} for job in state["jobs"].values()):
            return
        HYBRID_BATCH_THREAD = threading.Thread(target=_run_hybrid_batch_worker_owned, daemon=True, name="hybrid-batch-worker")
        HYBRID_BATCH_THREAD.start()


def _run_hybrid_batch_worker_owned() -> None:
    try:
        with interprocess_file_lock(HYBRID_WORKER_LOCK_PATH):
            global HYBRID_BATCH_STATE
            HYBRID_BATCH_STATE = None
            _hybrid_batch_data(recover=True)
            _run_hybrid_batch_worker()
    except Exception:
        LOGGER.exception("Pracownik kolejki dubbingu hybrydowego zatrzymał się po błędzie.")


def _run_hybrid_batch_worker() -> None:
    while True:
        snapshot = _hybrid_queue_snapshot()
        job = next((item for item in snapshot["jobs"] if item.get("state") == "queued"), None)
        if not job:
            return
        job_id = job["id"]
        _persist_hybrid_batch(job_id, lambda current: {**current, "state": "running", "stage": "queued", "message": "Przygotowuję następną kwestię."})
        _run_hybrid_batch_job(job_id)


def _run_hybrid_batch_job(job_id: str, transcriber: hybrid_dubbing.LocalWhisperTranscriber | None = None) -> None:
    job = _hybrid_queue_snapshot()["active"]
    if not job or job.get("id") != job_id:
        return
    batch_cancel = HYBRID_BATCH_CANCEL_EVENTS.setdefault(job_id, threading.Event())
    operation = job["operation"]
    for index, item in enumerate(job["items"]):
        if item.get("state") != "queued":
            continue
        if batch_cancel.is_set() or job.get("cancel_requested"):
            break
        line_id = item["line_id"]
        preflight = _hybrid_line_preflight(operation, [line_id])[0]
        if not preflight["eligible"]:
            _persist_hybrid_batch(job_id, lambda current, i=index, reason=preflight["reason"]: {
                **current, "items": [{**row, "state": "skipped", "error": reason} if n == i else row for n, row in enumerate(current["items"])],
                "skipped": current.get("skipped", 0) + 1,
            })
            continue
        while project_jobs_active(include_hybrid_batch=False) and not batch_cancel.is_set():
            _persist_hybrid_batch(job_id, lambda current: {**current, "stage": "waiting_for_engine", "message": "Czekam na wolny silnik audio…"})
            sleep(1)
        if batch_cancel.is_set():
            break
        line = LINE_BY_ID[line_id]
        child_id = uuid.uuid4().hex
        cancel_event = threading.Event()
        child_job = {"id": child_id, "line_id": line_id, "strref": line["strref"], "state": "running", "stage": "starting", "percent": 0, "message": "Przygotowuję lokalne zadanie.", "started_at": time(), "updated_at": time()}
        with HYBRID_DUBBING_LOCK:
            HYBRID_DUBBING_JOBS[child_id] = child_job
            HYBRID_DUBBING_CANCEL_EVENTS[child_id] = cancel_event
            HYBRID_BATCH_CHILDREN[child_id] = job_id
        _persist_hybrid_batch(job_id, lambda current, i=index, cid=child_id, lid=line_id: {
            **current, "current_line_id": lid, "current_item": i + 1,
            "items": [{**row, "state": "running", "stage": "starting", "percent": 0} if n == i else row for n, row in enumerate(current["items"])],
            "message": f"{operation == 'transcribe' and 'Rozpoznaję' or 'Generuję brakujące fragmenty'} · STRREF {line['strref']}.",
        })
        cancel_watch_stop = threading.Event()
        cancel_watch = threading.Thread(
            target=_watch_hybrid_batch_cancel,
            args=(job_id, cancel_event, cancel_watch_stop),
            daemon=True,
            name=f"hybrid-cancel-watch-{job_id[:8]}",
        )
        cancel_watch.start()
        try:
            if operation == "transcribe":
                _run_hybrid_transcription(child_id, line_id, cancel_event, transcriber)
            else:
                record = _hybrid_record_items().get(line_id, {})
                if record.get("state") == "error" and record.get("segments_confirmed_at"):
                    _save_hybrid_record(line_id, {**record, "state": "ready", "error": None})
                _run_hybrid_composition(child_id, line_id, cancel_event)
        finally:
            cancel_watch_stop.set()
            cancel_watch.join(timeout=1)
        with HYBRID_DUBBING_LOCK:
            child_state = HYBRID_DUBBING_JOBS.get(child_id, {}).get("state", "failed")
            HYBRID_BATCH_CHILDREN.pop(child_id, None)
        item_state = "completed" if child_state == "completed" else "cancelled" if child_state == "cancelled" else "failed"
        error = HYBRID_DUBBING_JOBS.get(child_id, {}).get("message") if item_state == "failed" else None
        _persist_hybrid_batch(job_id, lambda current, i=index, result=item_state, detail=error: {
            **current, "items": [{**row, "state": result, "percent": 100 if result == "completed" else row.get("percent", 0), "error": detail} if n == i else row for n, row in enumerate(current["items"])],
            result: current.get(result, 0) + 1,
            "current_line_id": None,
        })
        current = _hybrid_batch_data()["jobs"].get(job_id, {})
        if current.get("cancel_current_requested"):
            _persist_hybrid_batch(job_id, lambda value: {
                **value,
                "cancel_current_requested": False,
                "state": "cancelling" if value.get("cancel_requested") else "running",
                "stage": "cancelling" if value.get("cancel_requested") else "queued",
            })
        if current.get("cancel_requested"):
            break
    current = _hybrid_batch_data()["jobs"].get(job_id, {})
    if current.get("cancel_requested"):
        final_state = "cancelled"
    elif any(item.get("state") == "queued" for item in current.get("items", [])):
        final_state = "queued"
    elif current.get("failed") or current.get("skipped"):
        final_state = "partial"
    else:
        final_state = "completed"
    _persist_hybrid_batch(job_id, lambda value: {
        **value, "state": final_state, "stage": final_state, "percent": 100 if final_state != "queued" else value.get("percent", 0),
        "message": {"completed": "Kolejka zakończona.", "partial": "Kolejka zakończona z pominiętymi lub błędnymi kwestiami.", "cancelled": "Kolejkę przerwano.", "queued": "Pozostałe pozycje czekają na ponowienie."}.get(final_state, "Kolejka zakończona."),
        "finished_at": time() if final_state != "queued" else None,
    })
    HYBRID_BATCH_CANCEL_EVENTS.pop(job_id, None)


def _watch_hybrid_batch_cancel(job_id: str, cancel_event: threading.Event, stop_event: threading.Event) -> None:
    while not stop_event.wait(0.25):
        job = _hybrid_batch_data().get("jobs", {}).get(job_id, {})
        if job.get("cancel_requested") or job.get("cancel_current_requested"):
            cancel_event.set()
            return


def _hybrid_candidate_directory(line_id: str, *, create: bool = False) -> Path:
    if not isinstance(line_id, str) or line_id not in LINE_BY_ID:
        raise ValueError("Nieprawidłowy katalog lokalnego kandydata hybrydowego.")
    root = HYBRID_CANDIDATE_DIR.resolve()
    directory = (root / line_id).resolve()
    if not directory.is_relative_to(root):
        raise ValueError("Nieprawidłowy katalog lokalnego kandydata hybrydowego.")
    if create:
        directory.mkdir(parents=True, exist_ok=True)
        directory = directory.resolve()
        if not directory.is_relative_to(root):
            raise ValueError("Nieprawidłowy katalog lokalnego kandydata hybrydowego.")
    return directory


def _prune_hybrid_candidate_files(line_id: str, keep_candidate_id: str | None = None) -> None:
    try:
        directory = _hybrid_candidate_directory(line_id)
    except ValueError:
        return
    if not directory.is_dir():
        return
    keep_name = f"{keep_candidate_id}.wav" if keep_candidate_id else None
    for candidate_path in directory.glob("*.wav"):
        if candidate_path.name == keep_name or candidate_path.resolve().parent != directory:
            continue
        try:
            candidate_path.unlink()
        except OSError as error:
            LOGGER.warning("Nie udało się usunąć zastąpionego kandydata hybrydowego %s: %s", candidate_path.name, error)


def _save_hybrid_record(line_id: str, record: dict[str, Any]) -> dict[str, Any]:
    with HYBRID_DUBBING_LOCK:
        data = hybrid_dubbing.read_transcriptions(HYBRID_RECORDS_PATH)
        updated_record = {**record, "updated_at": datetime.now().astimezone().isoformat()}
        updated = {**data, "items": {**data["items"], line_id: updated_record}}
        hybrid_dubbing.write_transcriptions(HYBRID_RECORDS_PATH, updated)
        return copy.deepcopy(updated_record)


def _hybrid_job_update(job_id: str, **updates: Any) -> dict[str, Any]:
    with HYBRID_DUBBING_LOCK:
        job = HYBRID_DUBBING_JOBS.get(job_id)
        if not job:
            raise RuntimeError("Nie znaleziono zadania hybrydowego dubbingu.")
        updated = {**job, **updates, "updated_at": datetime.now().astimezone().isoformat()}
        HYBRID_DUBBING_JOBS[job_id] = updated
    _update_hybrid_batch_from_child(job_id, updated)
    return copy.deepcopy(updated)


def _hybrid_line(line_id: str) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    if not line or line["strref"] not in ORIGINAL_SOUNDS:
        raise HTTPException(status_code=404, detail="Ta kwestia nie ma polskiego nagrania z gry.")
    return line


def _hybrid_line_job_active(line_id: str) -> bool:
    with HYBRID_DUBBING_LOCK:
        return any(
            job.get("line_id") == line_id and job.get("state") in ACTIVE_GENERATION_STATES
            for job in HYBRID_DUBBING_JOBS.values()
        )


def _run_hybrid_transcription(job_id: str, line_id: str, cancel_event: threading.Event, transcriber: hybrid_dubbing.LocalWhisperTranscriber | None = None) -> None:
    line = LINE_BY_ID[line_id]
    try:
        if cancel_event.is_set():
            _hybrid_job_update(job_id, state="cancelled", stage="cancelled", finished_at=time())
            return
        state = state_snapshot()
        text = effective_polish_text(line, state)
        resref = ORIGINAL_SOUNDS[line["strref"]]
        source_wav = game_voices.wav(GAME_ROOT_AT_START, resref)
        duration = sf.info(io.BytesIO(source_wav)).duration
        if not math.isfinite(duration) or duration <= 0 or duration > 60 or len(source_wav) > hybrid_dubbing.MAX_SOURCE_AUDIO_BYTES:
            raise ValueError("Oryginalny plik musi mieć maksymalnie 60 sekund i 16 MB.")
        model_status = hybrid_dubbing.model_directory_status(HYBRID_ASR_MODEL_PATH)
        if not model_status["ready"]:
            raise hybrid_dubbing.LocalModelUnavailable("Brakuje lokalnych wag Whisper. Skopiuj kompletny model large-v3-turbo do: " + str(HYBRID_ASR_MODEL_PATH))
        _hybrid_job_update(job_id, state="running", stage="transcription", percent=5, message="Wczytuję lokalny model Whisper.")
        record = {
            **_hybrid_record_items().get(line_id, {}),
            "state": "transcribing", "source_resref": resref,
            "source_sha256": hashlib.sha256(source_wav).hexdigest(),
            "target_sha256": text_hash(text), "model_id": HYBRID_ASR_MODEL_ID,
            "language": "pl", "created_at": datetime.now().astimezone().isoformat(),
        }
        _save_hybrid_record(line_id, record)
        if cancel_event.is_set():
            _hybrid_job_update(job_id, state="cancelled", stage="cancelled", finished_at=time())
            _save_hybrid_record(line_id, {**record, "state": "cancelled"})
            return
        progress_callback = lambda stage: _hybrid_job_update(
            job_id,
            stage=stage,
            percent=10 if stage == "loading_model" else 35,
            message="Wczytuję lokalny model Whisper." if stage == "loading_model" else "Rozpoznaję polski dubbing.",
        )
        result = (
            _asr_runtime().transcribe(source_wav, progress_callback=progress_callback)
            if transcriber is None
            else transcriber.transcribe(source_wav, progress_callback=progress_callback)
        )
        if cancel_event.is_set():
            _hybrid_job_update(job_id, state="cancelled", stage="cancelled", finished_at=time())
            _save_hybrid_record(line_id, {**record, "state": "cancelled"})
            return
        proposal = hybrid_dubbing.propose_hybrid_segments(
            text, result["words"], speaker_id=line.get("canonical_speaker_id") or line["speaker_id"],
        )
        completed = {
            **record, "state": "needs_review", "duration": duration,
            "fingerprint": hybrid_dubbing.source_fingerprint(source_wav, text, HYBRID_ASR_MODEL_ID),
            "transcript": result["text"], "words": result["words"],
            "timestamp_method": result["timestamp_method"], **proposal,
        }
        _save_hybrid_record(line_id, completed)
        _hybrid_job_update(job_id, state="completed", stage="review", percent=100, message="Transkrypcja gotowa do sprawdzenia.", result={"line_id": line_id}, finished_at=time())
    except Exception as error:
        LOGGER.exception("Transkrypcja polskiego dubbingu nie powiodła się dla STRREF %s.", line["strref"])
        failed = {**_hybrid_record_items().get(line_id, {}), "state": "error", "error": str(error)[:800]}
        _save_hybrid_record(line_id, failed)
        _hybrid_job_update(job_id, state="failed", stage="error", message=str(error)[:800], finished_at=time())


def _run_hybrid_composition(job_id: str, line_id: str, cancel_event: threading.Event) -> None:
    line = LINE_BY_ID[line_id]
    record = _hybrid_record_items().get(line_id, {})
    try:
        state = state_snapshot()
        text = effective_polish_text(line, state)
        resref = ORIGINAL_SOUNDS[line["strref"]]
        source_wav = game_voices.wav(GAME_ROOT_AT_START, resref)
        fingerprint = hybrid_dubbing.source_fingerprint(source_wav, text, HYBRID_ASR_MODEL_ID)
        if record.get("state") != "ready" or record.get("fingerprint") != fingerprint:
            raise RuntimeError("Zapisany podział jest nieaktualny. Ponownie przeanalizuj lub zatwierdź kwestię.")
        if _hybrid_source_mismatch_requires_ack(record) and not record.get("unmatched_source_words_acknowledged"):
            raise RuntimeError("Dodatkowe słowa z nagrania nie zostały świadomie rozstrzygnięte.")
        segments = hybrid_dubbing.validate_hybrid_segments(record.get("segments"), duration=float(record.get("duration", 0)))
        if not segments:
            raise RuntimeError("Podział kwestii jest nieprawidłowy.")
        ai_segments = [segment for segment in segments if segment["source"] == "ai"]
        if not ai_segments:
            raise RuntimeError("Wszystkie słowa pochodzą z nagrania gry. Nie ma fragmentów do wygenerowania.")
        generated_audio: dict[int, tuple[Any, int]] = {}
        _hybrid_job_update(job_id, state="running", stage="loading_tts", percent=1, message="Czekam na silnik audio.", total=len(ai_segments), completed=0)
        with GENERATION_LOCK:
            if cancel_event.is_set():
                raise GenerationCancelled()
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
            engine_id = state.get("tts_engine", "voxcpm2")
            model = load_selected_engine()
            for index, segment in enumerate(segments):
                if segment["source"] != "ai":
                    continue
                if cancel_event.is_set():
                    raise GenerationCancelled()
                speaker_id = segment["speaker_id"]
                profile, reference_path, _ = profile_reference(speaker_id, state)
                if not profile or not reference_path:
                    raise RuntimeError("Brakuje aktywnego głosu dla: " + ("narratora" if speaker_id == NARRATOR_PROFILE_ID else CHARACTER_BY_ID.get(speaker_id, {}).get("speaker_name", speaker_id)))
                prompt_path, prompt_transcript = (drama3_reference(speaker_id, profile, state)
                                                  if engine_id in DRAMA3_ENGINE_IDS
                                                  else hifi_prompt_reference(speaker_id, profile, state))
                with synthesis_reference(profile, reference_path) as local_reference:
                    options = engine_generation_options(engine_id, model, speech_text_for_speaker(segment["text"], speaker_id, state), {**profile, "drama3_settings": state.get("drama3_settings", {})}, local_reference, prompt_path=prompt_path, prompt_transcript=prompt_transcript)
                    rendered = tracked_generate(model, "dialogue", options, job_id, cancel_event)
                import numpy

                samples = numpy.asarray(rendered, dtype=numpy.float32).reshape(-1)
                if samples.size < max(1, round(model.sample_rate * 0.1)):
                    raise RuntimeError("Silnik zwrócił pusty lub zbyt krótki brakujący fragment.")
                generated_audio[index] = (samples, model.sample_rate)
                estimated_duration = sum(
                    float(segment["end"]) - float(segment["start"])
                    if segment["source"] == "game"
                    else len(generated_audio[position][0]) / generated_audio[position][1]
                    for position, segment in enumerate(segments)
                    if segment["source"] == "game" or position in generated_audio
                ) + max(0, len(segments) - 1) * 0.08
                if estimated_duration > hybrid_dubbing.MAX_CANDIDATE_DURATION_SECONDS:
                    raise RuntimeError("Wynik przekroczył limit 120 sekund. Skróć podział i spróbuj ponownie.")
                completed_count = len(generated_audio)
                _hybrid_job_update(job_id, stage="synthesis", percent=round(completed_count * 85 / len(ai_segments)), completed=completed_count, current_text=segment["text"][:120])
        _hybrid_job_update(job_id, stage="composition", percent=90, message="Łączę zachowane i wygenerowane fragmenty.")
        candidate = hybrid_dubbing.compose_candidate_wav(source_wav, segments, generated_audio)
        if len(candidate) > 16 * 1024 * 1024:
            raise ValueError("Złożony kandydat przekracza limit 16 MB.")
        candidate_root = HYBRID_CANDIDATE_DIR.resolve()
        existing_bytes = sum(
            path.stat().st_size
            for path in candidate_root.rglob("*.wav")
            if path.is_file() and path.resolve().is_relative_to(candidate_root)
        ) if candidate_root.is_dir() else 0
        if existing_bytes + len(candidate) > HYBRID_CANDIDATE_STORAGE_LIMIT:
            raise ValueError("Lokalne kandydaty zajmują już 512 MB. Przejmij lub usuń wcześniejsze kandydaty przed kolejnym składaniem.")
        candidate_id = uuid.uuid4().hex
        candidate_directory = _hybrid_candidate_directory(line_id, create=True)
        destination = candidate_directory / f"{candidate_id}.wav"
        temporary = destination.with_name(destination.stem + ".tmp.wav")
        try:
            temporary.write_bytes(candidate)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
        updated_record = {
            **record, "state": "candidate", "candidate_id": candidate_id,
            "candidate_sha256": hashlib.sha256(candidate).hexdigest(),
            "candidate_size": len(candidate), "candidate_duration": sf.info(io.BytesIO(candidate)).duration,
            "engine_id": engine_id, "voice_signature": generation_signature(line, text, state),
            "manifest_segments": segments, "error": None,
        }
        try:
            _save_hybrid_record(line_id, updated_record)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        _prune_hybrid_candidate_files(line_id, candidate_id)
        _hybrid_job_update(job_id, state="completed", stage="review", percent=100, message="Kandydat hybrydowy gotowy do odsłuchu.", result={"line_id": line_id}, finished_at=time())
    except GenerationCancelled:
        _save_hybrid_record(line_id, {**record, "state": "ready"})
        _hybrid_job_update(job_id, state="cancelled", stage="cancelled", message="Składanie przerwano.", finished_at=time())
    except Exception as error:
        LOGGER.exception("Składanie hybrydowego audio nie powiodło się dla STRREF %s.", line["strref"])
        _save_hybrid_record(line_id, {**record, "state": "error", "error": str(error)[:800]})
        _hybrid_job_update(job_id, state="failed", stage="error", message=str(error)[:800], finished_at=time())


def _asr_runtime() -> AsrModelRuntime:
    model_path = HYBRID_ASR_MODEL_PATH.expanduser().resolve()
    key = str(model_path)
    with ASR_RUNTIME_LOCK:
        runtime = ASR_MODEL_RUNTIMES.get(key)
        if runtime is None:
            runtime = AsrModelRuntime(model_path, operation_lock=GENERATION_LOCK)
            ASR_MODEL_RUNTIMES[key] = runtime
        return runtime


@app.get("/api/game-dubbing/status")
def game_dubbing_status() -> dict[str, Any]:
    with HYBRID_DUBBING_LOCK:
        active_job = next((copy.deepcopy(job) for job in HYBRID_DUBBING_JOBS.values() if job["state"] in ACTIVE_GENERATION_STATES), None)
    return {
        "asr_model": _asr_runtime().status(),
        "offline": True,
        "active": active_job,
    }


@app.post("/api/game-dubbing/model/install")
def install_game_dubbing_model() -> dict[str, Any]:
    result = install_local_model("whisper")
    return {**result, "model": _asr_runtime().status()}


@app.post("/api/game-dubbing/model/cancel")
def cancel_game_dubbing_model_install() -> dict[str, Any]:
    result = cancel_local_model_installation("whisper")
    return {**result, "model": _asr_runtime().status()}


@app.post("/api/game-dubbing/model/load")
def load_game_dubbing_model() -> dict[str, Any]:
    with LOCAL_MODEL_OPERATION_LOCK:
        if LOCAL_MODEL_INSTALL_MANAGER.snapshot().get("status") in ACTIVE_INSTALL_STATES:
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji modelu przed wczytaniem Whisper.")
        result = _asr_runtime().start_load()
        if not result["accepted"] and result.get("state") == "missing":
            raise HTTPException(status_code=409, detail="Najpierw pobierz lokalny model Whisper.")
        return {**result, "model": _asr_runtime().status()}


@app.post("/api/game-dubbing/model/unload")
def unload_game_dubbing_model() -> dict[str, Any]:
    return {**_asr_runtime().unload(), "model": _asr_runtime().status()}


@app.get("/api/game-dubbing/lines")
def game_dubbing_lines(
    status: str = "all",
    speaker_id: str = "",
    group_id: str = "",
    q: str = Query("", max_length=160),
    sort: str = "strref",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
) -> dict[str, Any]:
    allowed_statuses = {"all", "unprocessed", "needs_review", "ready", "queued", "running", "candidate", "promoted", "stale", "error"}
    if status not in allowed_statuses:
        raise HTTPException(status_code=400, detail="Nieznany status dubbingu hybrydowego.")
    if sort not in {"status", "strref", "character", "review"}:
        raise HTTPException(status_code=400, detail="Nieznane sortowanie kwestii dubbingu hybrydowego.")
    state = state_snapshot()
    records = _hybrid_record_items()
    queue = _hybrid_queue_snapshot()
    queued_lines = {
        item.get("line_id"): item.get("state")
        for job in queue["jobs"] if job.get("state") in {"queued", "running", "cancelling"}
        for item in job.get("items", []) if item.get("state") in {"queued", "running"}
    }
    needle = q.strip().casefold()
    lines = []
    status_counts = {value: 0 for value in allowed_statuses if value != "all"}
    for line in sorted(LINE_BY_ID.values(), key=lambda item: int(item["strref"])):
        if line["strref"] not in ORIGINAL_SOUNDS or (speaker_id and line["speaker_id"] != speaker_id) or (group_id and line.get("group_id") != group_id):
            continue
        record = records.get(line["id"], {})
        current_text = effective_polish_text(line, state)
        record_status = record.get("state") or "unprocessed"
        if record.get("target_sha256") and record.get("target_sha256") != text_hash(current_text):
            record_status = "stale"
        if line["id"] in queued_lines:
            record_status = "queued" if queued_lines[line["id"]] == "queued" else "running"
        if record_status not in status_counts:
            record_status = "error" if record.get("state") == "error" else "unprocessed"
        status_counts[record_status] += 1
        if status != "all" and record_status != status:
            continue
        if needle:
            search_text = " ".join((str(line["strref"]), ORIGINAL_SOUNDS[line["strref"]], line.get("speaker_name", ""), line.get("english_text", ""), current_text, record.get("transcript", ""))).casefold()
            if needle not in search_text:
                continue
        lines.append((line, record, record_status))
    priority = {"needs_review": 0, "stale": 1, "error": 2, "unprocessed": 3, "ready": 4, "candidate": 5, "promoted": 6, "queued": 7, "running": 8}
    if sort in {"status", "review"}:
        lines.sort(key=lambda entry: (priority.get(entry[2], 99), int(entry[0]["strref"])))
    elif sort == "character":
        lines.sort(key=lambda entry: (str(entry[0].get("speaker_name", "")).casefold(), int(entry[0]["strref"])))
    total = len(lines)
    start = (page - 1) * page_size
    page_lines = lines[start:start + page_size]
    return {
        "items": [
            {**line_view(line, state, records), "hybrid_status": row_status, "hybrid_error": record.get("error"), "hybrid_match_ratio": record.get("match_ratio")}
            for line, record, row_status in page_lines
        ],
        "page": page, "page_size": page_size, "total": total,
        "pages": max(1, (total + page_size - 1) // page_size), "status_counts": status_counts,
        "model": _asr_runtime().status(),
        "offline": True,
    }


@app.get("/api/game-dubbing/queue")
def get_game_dubbing_queue() -> dict[str, Any]:
    return _hybrid_queue_snapshot()


@app.post("/api/game-dubbing/preflight")
def preflight_game_dubbing_batch(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    operation = payload.get("operation")
    line_ids = payload.get("line_ids")
    if operation not in {"transcribe", "compose"} or not isinstance(line_ids, list) or not line_ids:
        raise HTTPException(status_code=400, detail="Wybierz działanie i co najmniej jedną kwestię.")
    if len(line_ids) > HYBRID_BATCH_MAX_ITEMS or any(not isinstance(value, str) or len(value) > 160 for value in line_ids):
        raise HTTPException(status_code=400, detail=f"Jedna kolejka może zawierać maksymalnie {HYBRID_BATCH_MAX_ITEMS} kwestii.")
    if len(set(line_ids)) != len(line_ids):
        raise HTTPException(status_code=400, detail="Lista zawiera powtórzone kwestie.")
    return {"operation": operation, "items": _hybrid_line_preflight(operation, line_ids)}


@app.post("/api/game-dubbing/queue")
def create_game_dubbing_batch(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    global HYBRID_BATCH_STATE
    operation = payload.get("operation")
    line_ids = payload.get("line_ids")
    if operation not in {"transcribe", "compose"} or not isinstance(line_ids, list) or not line_ids:
        raise HTTPException(status_code=400, detail="Wybierz działanie i co najmniej jedną kwestię.")
    if len(line_ids) > HYBRID_BATCH_MAX_ITEMS or any(not isinstance(value, str) or len(value) > 160 for value in line_ids):
        raise HTTPException(status_code=400, detail=f"Jedna kolejka może zawierać maksymalnie {HYBRID_BATCH_MAX_ITEMS} kwestii.")
    if len(set(line_ids)) != len(line_ids):
        raise HTTPException(status_code=400, detail="Lista zawiera powtórzone kwestie.")
    if project_jobs_active():
        raise HTTPException(status_code=409, detail="Poczekaj na zakończenie innego zadania projektu.")
    items = _hybrid_line_preflight(operation, line_ids)
    blocked = [item for item in items if not item["eligible"]]
    if blocked:
        return JSONResponse(status_code=409, content={"detail": "Część kwestii nie jest gotowa do tej operacji.", "items": items})
    job_id = uuid.uuid4().hex
    now = time()
    job = {
        "id": job_id, "operation": operation, "state": "queued", "stage": "queued",
        "message": "Kolejka została dodana.", "items": [
            {"line_id": item["line_id"], "strref": item["strref"], "state": "queued", "stage": "queued", "percent": 0}
            for item in items
        ],
        "total": len(items), "completed": 0, "failed": 0, "skipped": 0,
        "created_at": now, "updated_at": now, "percent": 0,
    }
    with HYBRID_BATCH_LOCK:
        with interprocess_file_lock(HYBRID_QUEUE_LOCK_PATH):
            state = hybrid_dubbing.read_queue(HYBRID_QUEUE_PATH, set(LINE_BY_ID))
            if any(value.get("state") in {"queued", "running", "cancelling"} for value in state["jobs"].values()):
                raise HTTPException(status_code=409, detail="Kolejka hybrydowa już działa. Poczekaj na jej zakończenie.")
            jobs = {**state["jobs"], job_id: job}
            terminal_jobs = sorted(
                (item for item in jobs.values() if item.get("state") in {"completed", "partial", "failed", "cancelled", "interrupted"}),
                key=lambda item: float(item.get("updated_at", 0)), reverse=True,
            )
            retained = {item["id"] for item in terminal_jobs[:10]}
            jobs = {key: item for key, item in jobs.items() if item.get("state") not in {"completed", "partial", "failed", "cancelled", "interrupted"} or key in retained}
            updated_state = {**state, "jobs": jobs}
            updated_state = hybrid_dubbing.write_queue(HYBRID_QUEUE_PATH, updated_state)
            HYBRID_BATCH_STATE = updated_state
            HYBRID_BATCH_CANCEL_EVENTS[job_id] = threading.Event()
    _start_hybrid_batch_worker()
    return {"job": job}


@app.post("/api/game-dubbing/queue/{job_id}/cancel")
def cancel_game_dubbing_batch(job_id: str, payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    mode = payload.get("mode", "all")
    if mode not in {"current", "all"}:
        raise HTTPException(status_code=400, detail="Nieznany tryb anulowania kolejki.")
    state = _hybrid_batch_data()
    job = state["jobs"].get(job_id)
    if not job or job.get("state") not in {"queued", "running", "cancelling"}:
        raise HTTPException(status_code=404, detail="Nie znaleziono aktywnej kolejki.")
    if mode == "all":
        HYBRID_BATCH_CANCEL_EVENTS.setdefault(job_id, threading.Event()).set()
    child_id = next((child for child, parent in HYBRID_BATCH_CHILDREN.items() if parent == job_id), None)
    if mode == "current" and not child_id and not job.get("current_line_id"):
        raise HTTPException(status_code=409, detail="Nie ma aktywnej kwestii do przerwania. Możesz anulować całą kolejkę.")
    if child_id:
        with HYBRID_DUBBING_LOCK:
            cancel_event = HYBRID_DUBBING_CANCEL_EVENTS.get(child_id)
            if cancel_event:
                cancel_event.set()
    def update(current: dict[str, Any]) -> dict[str, Any]:
        items = [
            {**item, "state": "cancelled", "stage": "cancelled", "error": "Anulowano przed rozpoczęciem."}
            if mode == "all" and item.get("state") == "queued" else item
            for item in current["items"]
        ]
        return {
            **current, "items": items,
            "cancel_requested": current.get("cancel_requested", False) or mode == "all",
            "cancel_current_requested": mode == "current",
            "state": "cancelling", "stage": "cancelling",
            "message": "Kończę bieżący fragment…" if mode == "current" else "Przerywam bieżącą kwestię i pozostałe zadania…",
        }
    return _persist_hybrid_batch(job_id, update)


@app.post("/api/game-dubbing/queue/{job_id}/retry")
def retry_game_dubbing_batch(job_id: str, payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    state = _hybrid_batch_data()
    prior = state["jobs"].get(job_id)
    if not prior or prior.get("state") not in {"partial", "failed", "cancelled", "interrupted"}:
        raise HTTPException(status_code=409, detail="Tę kolejkę można ponowić dopiero po jej zakończeniu.")
    requested_ids = payload.get("line_ids")
    retryable = [item["line_id"] for item in prior["items"] if item.get("state") in {"failed", "cancelled", "interrupted", "queued"}]
    line_ids = requested_ids if isinstance(requested_ids, list) else retryable
    if not line_ids or len(line_ids) > HYBRID_BATCH_MAX_ITEMS:
        raise HTTPException(status_code=400, detail="Nie ma kwestii do ponowienia albo przekroczono limit kolejki.")
    return create_game_dubbing_batch({"operation": prior["operation"], "line_ids": line_ids})


@app.get("/api/game-dubbing/jobs/{job_id}")
def game_dubbing_job(job_id: str) -> dict[str, Any]:
    with HYBRID_DUBBING_LOCK:
        job = HYBRID_DUBBING_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Nie znaleziono lokalnego zadania dubbingu.")
        return copy.deepcopy(job)


@app.post("/api/game-dubbing/jobs/{job_id}/cancel")
def cancel_game_dubbing_job(job_id: str) -> dict[str, Any]:
    with HYBRID_DUBBING_LOCK:
        job = HYBRID_DUBBING_JOBS.get(job_id)
        event = HYBRID_DUBBING_CANCEL_EVENTS.get(job_id)
        if not job or not event or job["state"] not in ACTIVE_GENERATION_STATES:
            raise HTTPException(status_code=404, detail="Nie znaleziono aktywnego zadania lokalnego dubbingu.")
        event.set()
        updated = {**job, "state": "cancelling", "stage": "cancelling", "updated_at": datetime.now().astimezone().isoformat()}
        HYBRID_DUBBING_JOBS[job_id] = updated
        return copy.deepcopy(updated)


@app.post("/api/game-dubbing/{line_id}/transcribe")
def start_game_dubbing_transcription(line_id: str) -> dict[str, Any]:
    line = _hybrid_line(line_id)
    model_status = hybrid_dubbing.model_directory_status(HYBRID_ASR_MODEL_PATH)
    if not model_status["ready"]:
        raise HTTPException(status_code=409, detail="Brakuje lokalnego modelu Whisper. Umieść kompletne wagi large-v3-turbo w lokalnym katalogu: " + str(HYBRID_ASR_MODEL_PATH))
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie bieżącej generacji, konwersji lub kompilacji.")
        with HYBRID_DUBBING_LOCK:
            if any(job["state"] in ACTIVE_GENERATION_STATES for job in HYBRID_DUBBING_JOBS.values()):
                raise HTTPException(status_code=409, detail="Trwa już lokalne zadanie dubbingu.")
            job_id = uuid.uuid4().hex
            cancel_event = threading.Event()
            job = {"id": job_id, "line_id": line_id, "strref": line["strref"], "state": "queued", "stage": "queued", "percent": 0, "message": "Przyjęto lokalną transkrypcję.", "started_at": time(), "updated_at": time()}
            HYBRID_DUBBING_JOBS[job_id] = job
            HYBRID_DUBBING_CANCEL_EVENTS[job_id] = cancel_event
        threading.Thread(target=_run_hybrid_transcription, args=(job_id, line_id, cancel_event), daemon=True, name=f"hybrid-asr-{job_id[:8]}").start()
    return {"job_id": job_id, "state": "queued", "line_id": line_id}


@app.put("/api/game-dubbing/{line_id}/transcription")
def save_game_dubbing_transcription(line_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    with JOB_LOCK:
        with HYBRID_DUBBING_LOCK:
            return _save_game_dubbing_transcription_locked(line_id, payload)


def _save_game_dubbing_transcription_locked(line_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    line = _hybrid_line(line_id)
    if _hybrid_line_job_active(line_id):
        raise HTTPException(status_code=409, detail="Nie można zmieniać podziału, gdy przetwarzana jest ta kwestia.")
    record = _hybrid_record_items().get(line_id)
    if not isinstance(record, dict) or record.get("state") not in {"needs_review", "ready", "candidate", "promoted", "error"}:
        raise HTTPException(status_code=409, detail="Najpierw wykonaj lokalną transkrypcję tej kwestii.")
    state = state_snapshot()
    target_text = effective_polish_text(line, state)
    if record.get("target_sha256") != text_hash(target_text):
        raise HTTPException(status_code=409, detail="Polski tekst zmienił się od transkrypcji. Uruchom ją ponownie.")
    transcript = payload.get("transcript", record.get("transcript", ""))
    if not isinstance(transcript, str) or len(transcript) > 4000:
        raise HTTPException(status_code=400, detail="Transkrypcja może mieć maksymalnie 4000 znaków.")
    segments = hybrid_dubbing.validate_hybrid_segments(payload.get("segments"), duration=float(record.get("duration", 0)))
    if not segments:
        raise HTTPException(status_code=400, detail="Sprawdź zakresy czasu, tekst i źródło każdego segmentu.")
    character_speaker_id = line.get("canonical_speaker_id") or line["speaker_id"]
    if any(
        (segment["role"] == "narrator" and segment["speaker_id"] != NARRATOR_PROFILE_ID)
        or (segment["role"] == "character" and segment["speaker_id"] != character_speaker_id)
        for segment in segments
    ):
        raise HTTPException(status_code=400, detail="Segment wskazuje głos, którego nie używa ta kwestia.")
    if not hybrid_dubbing.segments_match_target(segments, target_text):
        raise HTTPException(status_code=400, detail="Tekst segmentów musi zachować wszystkie słowa polskiej kwestii w oryginalnej kolejności.")
    confirm = payload.get("confirm_segments", False)
    if not isinstance(confirm, bool):
        raise HTTPException(status_code=400, detail="Pole confirm_segments musi być wartością logiczną.")
    acknowledge_unmatched = payload.get("acknowledge_unmatched_source_words", False)
    if not isinstance(acknowledge_unmatched, bool):
        raise HTTPException(status_code=400, detail="Potwierdzenie pominięcia dodatkowych słów musi być wartością logiczną.")
    if confirm and _hybrid_source_mismatch_requires_ack(record) and not acknowledge_unmatched:
        raise HTTPException(status_code=409, detail="Nagranie zawiera dodatkowe słowa spoza polskiego tekstu. Odsłuchaj je i potwierdź świadomie ich pominięcie.")
    if confirm and not any(segment["source"] == "ai" for segment in segments):
        raise HTTPException(status_code=409, detail="Wszystkie słowa są już w dubbingu z gry. Nie ma brakującego tekstu do wygenerowania.")
    updated = _save_hybrid_record(line_id, {
        **record, "transcript": transcript.strip(), "segments": segments,
        "state": "ready" if confirm else "needs_review", "candidate_id": None,
        "unmatched_source_words_acknowledged": acknowledge_unmatched,
        "candidate_sha256": None, "candidate_size": None,
        "candidate_duration": None, "error": None,
        "segments_confirmed_at": datetime.now().astimezone().isoformat() if confirm else record.get("segments_confirmed_at"),
    })
    _prune_hybrid_candidate_files(line_id)
    return updated


@app.get("/api/game-dubbing/{line_id}/candidate/audio")
def game_dubbing_candidate_audio(line_id: str) -> FileResponse:
    line = _hybrid_line(line_id)
    record = _hybrid_record_items().get(line_id, {})
    candidate_id = record.get("candidate_id")
    try:
        candidate_directory = _hybrid_candidate_directory(line_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    path = (candidate_directory / f"{candidate_id}.wav").resolve() if isinstance(candidate_id, str) else None
    if not path or path.parent != candidate_directory or not path.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono kandydata hybrydowego audio.")
    return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@app.delete("/api/game-dubbing/{line_id}/candidate")
def delete_game_dubbing_candidate(line_id: str) -> dict[str, Any]:
    with JOB_LOCK:
        with HYBRID_DUBBING_LOCK:
            return _delete_game_dubbing_candidate_locked(line_id)


def _delete_game_dubbing_candidate_locked(line_id: str) -> dict[str, Any]:
    _hybrid_line(line_id)
    if _hybrid_line_job_active(line_id):
        raise HTTPException(status_code=409, detail="Poczekaj na zakończenie zadania tej kwestii przed usunięciem kandydata.")
    record = _hybrid_record_items().get(line_id, {})
    candidate_id = record.get("candidate_id")
    if not isinstance(candidate_id, str) or record.get("state") == "promoted":
        raise HTTPException(status_code=404, detail="Nie znaleziono roboczego kandydata do usunięcia.")
    try:
        candidate_dir = _hybrid_candidate_directory(line_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    candidate_path = (candidate_dir / f"{candidate_id}.wav").resolve()
    if candidate_path.parent != candidate_dir:
        raise HTTPException(status_code=404, detail="Nie znaleziono lokalnego kandydata.")
    try:
        candidate_path.unlink(missing_ok=True)
    except OSError as error:
        raise HTTPException(status_code=500, detail="Nie udało się usunąć lokalnego kandydata.") from error
    if record.get("state") == "candidate":
        next_state = "ready" if record.get("segments") and record.get("target_sha256") else "needs_review"
    else:
        next_state = record.get("state", "needs_review")
    updated = {
        **record, "state": next_state,
        "candidate_id": None, "candidate_sha256": None, "candidate_size": None,
        "candidate_duration": None, "manifest_segments": None,
    }
    _save_hybrid_record(line_id, updated)
    _prune_hybrid_candidate_files(line_id)
    return updated


@app.post("/api/game-dubbing/{line_id}/compose")
def compose_game_dubbing(line_id: str) -> dict[str, Any]:
    line = _hybrid_line(line_id)
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie bieżącego zadania.")
        record = _hybrid_record_items().get(line_id, {})
        if record.get("state") != "ready":
            raise HTTPException(status_code=409, detail="Najpierw popraw i potwierdź transkrypcję oraz podział źródeł.")
        if _hybrid_source_mismatch_requires_ack(record) and not record.get("unmatched_source_words_acknowledged"):
            raise HTTPException(status_code=409, detail="Dodatkowe słowa z nagrania nie zostały świadomie rozstrzygnięte.")
        with HYBRID_DUBBING_LOCK:
            job_id = uuid.uuid4().hex
            cancel_event = threading.Event()
            HYBRID_DUBBING_JOBS[job_id] = {"id": job_id, "line_id": line_id, "strref": line["strref"], "state": "queued", "stage": "queued", "percent": 0, "message": "Przyjęto składanie kandydata.", "started_at": time(), "updated_at": time()}
            HYBRID_DUBBING_CANCEL_EVENTS[job_id] = cancel_event
        threading.Thread(target=_run_hybrid_composition, args=(job_id, line_id, cancel_event), daemon=True, name=f"hybrid-mix-{job_id[:8]}").start()
    return {"job_id": job_id, "state": "queued", "line_id": line_id}


@app.post("/api/game-dubbing/{line_id}/promote")
def promote_game_dubbing_candidate(line_id: str) -> dict[str, Any]:
    line = _hybrid_line(line_id)
    record = _hybrid_record_items().get(line_id, {})
    if record.get("state") != "candidate" or not isinstance(record.get("candidate_id"), str):
        raise HTTPException(status_code=409, detail="Najpierw utwórz i odsłuchaj kandydata hybrydowego.")
    if _hybrid_source_mismatch_requires_ack(record) and not record.get("unmatched_source_words_acknowledged"):
        raise HTTPException(status_code=409, detail="Ten starszy kandydat nie ma potwierdzonej kompletności transkrypcji. Ponownie rozpoznaj nagranie, sprawdź podział i wygeneruj kandydata jeszcze raz.")
    state = state_snapshot()
    target_text = effective_polish_text(line, state)
    source_wav = game_voices.wav(GAME_ROOT_AT_START, ORIGINAL_SOUNDS[line["strref"]])
    if record.get("fingerprint") != hybrid_dubbing.source_fingerprint(source_wav, target_text, HYBRID_ASR_MODEL_ID):
        raise HTTPException(status_code=409, detail="Źródło lub tekst zmieniły się od utworzenia kandydata. Utwórz go ponownie.")
    if record.get("voice_signature") != generation_signature(line, target_text, state):
        raise HTTPException(status_code=409, detail="Ustawienia użytego głosu zmieniły się od utworzenia kandydata. Utwórz go ponownie.")
    try:
        candidate_dir = _hybrid_candidate_directory(line_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    candidate_path = (candidate_dir / f"{record['candidate_id']}.wav").resolve()
    if candidate_path.parent != candidate_dir or not candidate_path.is_file() or hashlib.sha256(candidate_path.read_bytes()).hexdigest() != record.get("candidate_sha256"):
        raise HTTPException(status_code=409, detail="Plik kandydata jest niekompletny lub zmieniony.")
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie bieżącego zadania.")
        current_state = state_snapshot()
        current_text = effective_polish_text(line, current_state)
        if current_text != target_text or record.get("fingerprint") != hybrid_dubbing.source_fingerprint(source_wav, current_text, HYBRID_ASR_MODEL_ID):
            raise HTTPException(status_code=409, detail="Tekst lub źródło zmieniły się podczas kontroli. Utwórz kandydata ponownie.")
        if record.get("voice_signature") != generation_signature(line, current_text, current_state):
            raise HTTPException(status_code=409, detail="Ustawienia użytego głosu zmieniły się podczas kontroli. Utwórz kandydata ponownie.")
        profile = normalize_audio_output_profile(current_state.get("audio_output_profile", DEFAULT_AUDIO_OUTPUT_PROFILE))
        filename = audio_artifact_filename(line, profile, variant=True)
        destination = audio_artifact_path(line, filename)
        if not destination:
            raise HTTPException(status_code=500, detail="Nie udało się przygotować bezpiecznego pliku audio.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.stem + ".tmp" + destination.suffix)
        try:
            audio, sample_rate = sf.read(candidate_path, dtype="float32")
            write_audio_file(audio, sample_rate, temporary, profile)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
        marker = update_audio_storage_marker(line, filename, profile, preserve_active=True)
        marker_data = {
            **marker,
            "generation_sha256": generation_signature(line, target_text, current_state),
            "hybrid_candidate_id": record["candidate_id"],
            "hybrid_fingerprint": record["fingerprint"],
            "hybrid_segments": record["manifest_segments"],
        }
        marker_data.pop("model_audio", None)
        write_audio_marker(line, marker_data)
        replacement_refs = {int(value) for value in current_state.get("replace_original_strrefs", [])}
        replacement_refs.add(line["strref"])
        updated_state = update_state(lambda current: {
            **current,
            "replace_original_strrefs": sorted(replacement_refs),
            "approved_ids": [item_id for item_id in current["approved_ids"] if item_id != line_id],
        })
        _save_hybrid_record(line_id, {**record, "state": "promoted", "active_filename": filename})
        _prune_hybrid_candidate_files(line_id)
    return line_view(line, updated_state)


def _dialogue_query_dependencies() -> DialogueQueryDependencies:
    return DialogueQueryDependencies(
        lines=LINES,
        lines_by_character=LINES_BY_CHARACTER,
        lines_by_group=LINES_BY_GROUP,
        original_sounds=ORIGINAL_SOUNDS,
        search_index=DIALOGUE_SEARCH_INDEX,
        project_audio_status_index=project_audio_status_index,
        is_silent_strref=is_silent_strref,
        line_voice_structure=line_voice_structure,
        effective_polish_text=effective_polish_text,
        has_polish_text=has_polish_text,
        dialogue_search_matches=dialogue_search_matches,
    )


@contextmanager
def game_audio_errors() -> Iterator[None]:
    try:
        yield
    except OSError as error:
        raise HTTPException(503, "Sprawdź folder gry, polskie archiwum voice.bif i dostępność FFmpeg.") from error
    except ValueError as error:
        raise HTTPException(400, "Nieprawidłowe nagranie lub archiwum gry.") from error
    except RuntimeError as error:
        raise HTTPException(503, "Nie udało się odczytać nagrania. Sprawdź FFmpeg.") from error


@contextmanager
def synthesis_reference(profile: dict[str, Any], path: Path) -> Iterator[Path]:
    if profile.get("kind") != "game_pl":
        yield path
        return
    with tempfile.TemporaryDirectory(prefix="pst-reference-") as directory:
        target = Path(directory).resolve() / "reference.wav"
        if target.is_relative_to(ROOT.resolve()):
            raise RuntimeError("Katalog tymczasowy musi znajdować się poza projektem.")
        target.write_bytes(game_voices.wav(GAME_ROOT_AT_START, profile["game_resref"]))
        yield target


@app.get("/api/voices/{speaker_id}/reference-options")
def get_voice_reference_options(
    speaker_id: str,
    include_all: bool = Query(default=False),
    query: str = Query(default="", max_length=160),
    offset: int = Query(default=0, ge=0, le=100000),
    limit: int = Query(default=60, ge=1, le=100),
) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    if include_all or speaker_id == NARRATOR_PROFILE_ID:
        return {"speaker_id": speaker_id, **reference_audio_catalog(speaker_id, query, offset, limit)}
    return {"speaker_id": speaker_id, "options": reference_candidates(speaker_id)}


@app.get("/api/voices/{speaker_id}/reference-audio")
def get_voice_reference_audio(
    speaker_id: str,
    query: str = Query(default="", max_length=160),
    offset: int = Query(default=0, ge=0, le=100000),
    limit: int = Query(default=60, ge=1, le=100),
) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    return reference_audio_catalog(speaker_id, query, offset, limit)


@app.post("/api/voices/{speaker_id}/upload")
async def upload_voice_reference(
    speaker_id: str,
    file: UploadFile = File(...),
    transcript: str = Form(""),
    mode: str = Form("controlled"),
    accent: str = Form("polish"),
    pitch: str = Form("natural"),
    reference_language_value: str = Form("en", alias="reference_language"),
    timbre: str = Form(""),
    style: str = Form(""),
    inference_steps: int = Form(DEFAULT_GLOBAL_INFERENCE_STEPS),
    cfg_value: float = Form(2.0),
    normalize: bool = Form(False),
    retry_badcase: bool = Form(True),
    retry_badcase_max_times: int = Form(DEFAULT_VOICE_CONTROLS["retry_badcase_max_times"]),
    retry_badcase_ratio_threshold: float = Form(6.0),
    reverb_steps: int = Form(8),
    reverb_speed: float = Form(1.0),
    reverb_remasking: bool = Form(True),
) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    source_language = reference_language({"reference_language": reference_language_value})
    controls = voice_controls_for_speaker(speaker_id, normalized_voice_controls({"mode": mode, "accent": accent, "pitch": pitch, "timbre": timbre, "style": style, "inference_steps": inference_steps, "cfg_value": cfg_value, "normalize": normalize, "retry_badcase": retry_badcase, "retry_badcase_max_times": retry_badcase_max_times, "retry_badcase_ratio_threshold": retry_badcase_ratio_threshold, "reverb_steps": reverb_steps, "reverb_speed": reverb_speed, "reverb_remasking": reverb_remasking}))
    if len(transcript) > 4000:
        raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_VOICE_SUFFIXES:
        raise HTTPException(status_code=400, detail="Wgraj próbkę WAV, OGG lub FLAC.")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Próbka głosu przekracza limit 50 MB.")
    try:
        metadata = sf.info(io.BytesIO(data))
        if (
            metadata.frames <= 0
            or not 8000 <= metadata.samplerate <= 96000
            or not 1 <= metadata.channels <= 2
            or metadata.frames / metadata.samplerate > 600
        ):
            raise ValueError("Nieprawidłowa długość albo częstotliwość próbki.")
    except Exception as error:
        raise HTTPException(status_code=400, detail="Plik nie jest poprawnym audio WAV, OGG ani FLAC.") from error

    with LOCAL_VOICE_IMPORT_LOCK:
        VOICE_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"{speaker_id}-{uuid.uuid4().hex[:10]}{suffix}"
        destination = VOICE_DIR / filename
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        temporary.write_bytes(data)
        temporary.replace(destination)

        def transform(state: dict[str, Any]) -> dict[str, Any]:
            profile = {"kind": "upload", "filename": filename, "transcript": transcript.strip(), "reference_language": source_language, "controls": controls}
            return {**state, "voice_profiles": {**state["voice_profiles"], speaker_id: profile}}

        update_state(transform)
    return voice_profile_view(speaker_id)


@app.post("/api/voices/{speaker_id}/samples/import")
async def import_voice_sample(
    speaker_id: str,
    file: UploadFile = File(...),
    sample_name: str = Form("", max_length=120),
    activate: bool = Form(False),
    transcript: str = Form(""),
    reference_language_value: str = Form("pl", alias="reference_language"),
) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    transcript = transcript.strip()
    sample_name = sample_name.strip() or Path(file.filename or "próbka audio").stem[:120]
    if not sample_name or len(sample_name) > 120:
        raise HTTPException(status_code=400, detail="Nazwa próbki musi mieć od 1 do 120 znaków.")
    if len(transcript) > 4000:
        raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
    language = reference_language({"reference_language": reference_language_value})
    state = state_snapshot()
    current_profile = state["voice_profiles"].get(speaker_id) or {"controls": project_default_voice_controls(speaker_id)}
    if activate and state.get("tts_engine") == "reverb" and not transcript:
        raise HTTPException(status_code=409, detail="Dla Reverb wpisz dokładną transkrypcję próbki przed ustawieniem jej jako aktywnego głosu.")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_VOICE_SUFFIXES:
        raise HTTPException(status_code=400, detail="Wgraj próbkę WAV, OGG lub FLAC.")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Próbka głosu przekracza limit 50 MB.")
    try:
        with sf.SoundFile(io.BytesIO(data)) as source:
            if source.frames <= 0 or not 8000 <= source.samplerate <= 96000 or not 1 <= source.channels <= 2 or source.frames / source.samplerate > 600:
                raise ValueError("Nieprawidłowa długość albo częstotliwość próbki.")
            expected_frames = source.frames
            sample_rate = source.samplerate
            channel_count = source.channels
    except Exception as error:
        raise HTTPException(status_code=400, detail="Plik nie jest poprawnym audio WAV, OGG ani FLAC.") from error

    sample_id = uuid.uuid4().hex
    sample_directory = VOICE_SAMPLE_DIR / speaker_id
    sample_directory.mkdir(parents=True, exist_ok=True)
    destination = sample_directory / f"{sample_id}.wav"
    temporary = destination.with_suffix(".tmp.wav")
    try:
        frames_written = 0
        with sf.SoundFile(io.BytesIO(data)) as source, sf.SoundFile(temporary, mode="w", samplerate=sample_rate, channels=channel_count, format="WAV", subtype="PCM_16") as normalized:
            while True:
                chunk = source.read(65536, dtype="float32", always_2d=True)
                if not len(chunk):
                    break
                normalized.write(chunk)
                frames_written += len(chunk)
        if frames_written != expected_frames:
            raise ValueError("Nie udało się odczytać całego audio.")
        temporary.replace(destination)
    except Exception as error:
        temporary.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="Nie udało się zapisać próbki audio.") from error

    sample = {
        "id": sample_id,
        "name": sample_name,
        "text": transcript,
        "language": language,
        "origin": "external",
        "filename": Path(file.filename or "próbka audio").name[:160],
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "controls": voice_controls_for_speaker(speaker_id, current_profile.get("controls", project_default_voice_controls(speaker_id))),
    }

    activation_filename = f"{speaker_id}-{uuid.uuid4().hex[:10]}.wav" if activate else ""
    activation_path = VOICE_DIR / activation_filename if activate else None
    try:
        with LOCAL_VOICE_IMPORT_LOCK:
            if activation_path:
                VOICE_DIR.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(destination, activation_path)

            def append_imported_sample(current: dict[str, Any]) -> dict[str, Any]:
                next_state = {**current, "voice_samples": {**current["voice_samples"], speaker_id: [*current["voice_samples"].get(speaker_id, []), sample]}}
                if not activate:
                    return next_state
                current_profile = current["voice_profiles"].get(speaker_id) or {"controls": project_default_voice_controls(speaker_id)}
                profile = {
                    "kind": "upload", "filename": activation_filename,
                    "transcript": transcript, "reference_language": language,
                    "controls": voice_controls_for_speaker(speaker_id, current_profile.get("controls", project_default_voice_controls(speaker_id))),
                    "source_sample_id": sample_id,
                }
                return {**next_state, "voice_profiles": {**current["voice_profiles"], speaker_id: profile}}

            update_state(append_imported_sample)
    except Exception:
        destination.unlink(missing_ok=True)
        if activation_path:
            activation_path.unlink(missing_ok=True)
        raise
    return {
        "speaker_id": speaker_id,
        "activated": activate,
        "sample": {**sample, "audio_url": f"/api/voices/{speaker_id}/samples/{sample_id}/audio"},
        "voice_samples": samples_for_character(speaker_id),
    }


@app.post("/api/voices/{speaker_id}/samples/current")
def save_active_voice_sample(speaker_id: str) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    state = state_snapshot()
    profile, source_path, transcript = profile_reference(speaker_id, state)
    if profile and profile.get("kind") == "game_pl":
        raise HTTPException(400, "Nagrania z gry służą wyłącznie jako wzorce do syntezy.")
    if not profile or not source_path or not source_path.is_file():
        raise HTTPException(status_code=400, detail="Ta postać nie ma aktywnego nagrania, które można dodać do biblioteki.")
    active_sample_id = profile.get("source_sample_id")
    active_sample = next((sample for sample in state["voice_samples"].get(speaker_id, []) if sample["id"] == active_sample_id), None) if profile.get("source_sample_speaker_id") in (None, speaker_id) else None
    if active_sample:
        return {**active_sample, "audio_url": f"/api/voices/{speaker_id}/samples/{active_sample_id}/audio"}

    sample_id = uuid.uuid4().hex
    sample_directory = VOICE_SAMPLE_DIR / speaker_id
    sample_directory.mkdir(parents=True, exist_ok=True)
    destination = sample_directory / f"{sample_id}.wav"
    temporary = destination.with_name(destination.stem + ".tmp.wav")
    try:
        with sf.SoundFile(source_path) as source:
            duration = source.frames / source.samplerate
            if source.frames <= 0 or not 8000 <= source.samplerate <= 96000 or not 1 <= source.channels <= 2 or duration > 600:
                raise ValueError("Nieprawidłowa długość albo parametry nagrania.")
            with sf.SoundFile(temporary, mode="w", samplerate=source.samplerate, channels=source.channels, format="WAV", subtype="PCM_16") as normalized:
                while True:
                    chunk = source.read(65536, dtype="float32", always_2d=True)
                    if not len(chunk):
                        break
                    normalized.write(chunk)
        temporary.replace(destination)
    except Exception as error:
        temporary.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Nie udało się dodać aktywnego nagrania do biblioteki audio.") from error

    sample = {
        "id": sample_id,
        "text": transcript or "",
        "language": profile.get("reference_language", "en"),
        "origin": "active-reference",
        "filename": Path(profile.get("filename") or "aktywna-próbka").name[:160],
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "controls": voice_controls_for_speaker(speaker_id, profile.get("controls", project_default_voice_controls(speaker_id, state))),
    }
    source_identity = (profile.get("kind"), profile.get("line_id"), profile.get("filename"), profile.get("transcript", ""), profile.get("reference_language", "en"), profile.get("controls"), profile.get("source_sample_speaker_id"), profile.get("source_sample_id"))

    def append_active_sample(current: dict[str, Any]) -> dict[str, Any]:
        latest_profile = current["voice_profiles"].get(speaker_id) or default_reference(speaker_id, current)
        latest_identity = (latest_profile.get("kind"), latest_profile.get("line_id"), latest_profile.get("filename"), latest_profile.get("transcript", ""), latest_profile.get("reference_language", "en"), latest_profile.get("controls"), latest_profile.get("source_sample_speaker_id"), latest_profile.get("source_sample_id")) if latest_profile else None
        if latest_identity != source_identity:
            raise HTTPException(status_code=409, detail="Aktywny głos zmienił się podczas zapisywania do biblioteki. Spróbuj ponownie.")
        current_profile = current["voice_profiles"].get(speaker_id) or profile
        next_profile = {**{key: value for key, value in current_profile.items() if key != "source_sample_speaker_id"}, "source_sample_id": sample_id}
        return {
            **current,
            "voice_profiles": {**current["voice_profiles"], speaker_id: next_profile},
            "voice_samples": {**current["voice_samples"], speaker_id: [*current["voice_samples"].get(speaker_id, []), sample]},
        }

    try:
        update_state(append_active_sample)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return {**sample, "audio_url": f"/api/voices/{speaker_id}/samples/{sample_id}/audio"}


@app.post("/api/voices/{speaker_id}/trim")
def trim_voice_reference(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    start_seconds = payload.get("start_seconds")
    end_seconds = payload.get("end_seconds")
    if (
        isinstance(start_seconds, bool)
        or isinstance(end_seconds, bool)
        or not isinstance(start_seconds, (int, float))
        or not isinstance(end_seconds, (int, float))
    ):
        raise HTTPException(status_code=400, detail="Podaj poprawny wycinek audio o długości od 1 do 30 sekund.")
    try:
        start_seconds = float(start_seconds)
        end_seconds = float(end_seconds)
    except (OverflowError, TypeError, ValueError) as error:
        raise HTTPException(status_code=400, detail="Podaj poprawny wycinek audio o długości od 1 do 30 sekund.") from error
    if not math.isfinite(start_seconds) or not math.isfinite(end_seconds) or start_seconds < 0 or end_seconds <= start_seconds or end_seconds - start_seconds > 30:
        raise HTTPException(status_code=400, detail="Podaj poprawny wycinek audio o długości od 1 do 30 sekund.")
    if end_seconds - start_seconds < 1:
        raise HTTPException(status_code=400, detail="Wycinek musi mieć co najmniej 1 sekundę.")

    state = state_snapshot()
    current = state["voice_profiles"].get(speaker_id) or default_reference(speaker_id)
    profile, active_path, _ = profile_reference(speaker_id, state)
    source_line_id = payload.get("source_line_id")
    source_audio_id = payload.get("source_audio_id")
    if not source_line_id and not source_audio_id and profile and profile.get("kind") == "game_pl":
        raise HTTPException(400, "Nagrania z gry służą wyłącznie jako wzorce do syntezy.")
    if not current and speaker_id == NARRATOR_PROFILE_ID and (source_line_id or source_audio_id):
        current = {"kind": "missing", "controls": project_default_voice_controls(speaker_id)}
    if not current or (not source_line_id and not source_audio_id and (not profile or not active_path)):
        raise HTTPException(status_code=400, detail="Ta postać nie ma dostępnego audio, z którego można wyciąć fragment.")
    source_line = None
    if source_audio_id:
        match = next(((line, path) for line, _marker, path in audio_library_audio_index() if line.get("id") == str(source_audio_id)), None)
        if not match:
            raise HTTPException(status_code=404, detail="Nie znaleziono wybranego pliku w bibliotece audio.")
        source_line, source_path = match
        generated_root = GENERATED_DIR.resolve()
        if speaker_id != NARRATOR_PROFILE_ID and source_line["speaker_id"] != speaker_id:
            raise HTTPException(status_code=400, detail="Wybierz próbkę należącą do wybranego profilu głosu.")
        if source_path.is_symlink() or not source_path.resolve().is_relative_to(generated_root) or not source_path.is_file():
            raise HTTPException(status_code=404, detail="Nie znaleziono bezpiecznego pliku audio do wycięcia.")
    elif source_line_id:
        source_line = LINE_BY_ID.get(str(source_line_id))
        if not source_line or (speaker_id != NARRATOR_PROFILE_ID and source_line["speaker_id"] != speaker_id) or not source_line.get("original_audio"):
            message = "Wybierz nagranie moda z oryginalnym audio." if speaker_id == NARRATOR_PROFILE_ID else "Wybrane nagranie musi należeć do tej postaci i mieć oryginalne audio."
            raise HTTPException(status_code=400, detail=message)
        source_path = (MOD_ROOT / source_line["original_audio"]).resolve()
        if not source_path.is_relative_to(MOD_ROOT.resolve()) or not source_path.is_file():
            raise HTTPException(status_code=404, detail="Nie znaleziono oryginalnego nagrania tej kwestii.")
    else:
        source_path = active_path
        if not profile or not source_path:
            raise HTTPException(status_code=400, detail="Ta postać nie ma dostępnego audio, z którego można wyciąć fragment.")
        if current.get("kind") == "mod":
            source_line = LINE_BY_ID.get(current.get("line_id", ""))
            if not source_line or (speaker_id != NARRATOR_PROFILE_ID and source_line["speaker_id"] != speaker_id):
                raise HTTPException(status_code=400, detail="Wybrane audio nie należy do tej postaci.")
        elif current.get("kind") != "upload":
            raise HTTPException(status_code=400, detail="Aktywna próbka nie może być źródłem wycinka.")

    transcript = str(payload.get("transcript", "")).strip()
    if len(transcript) > 4000:
        raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
    controls = voice_controls_for_speaker(speaker_id, normalized_voice_controls(payload, current.get("controls")))
    try:
        with sf.SoundFile(source_path) as source:
            sample_rate = source.samplerate
            if not 8000 <= sample_rate <= 96000 or not 1 <= source.channels <= 2:
                raise HTTPException(status_code=400, detail="Audio źródłowe musi mieć częstotliwość 8–96 kHz i maksymalnie dwa kanały.")
            start_frame = int(round(start_seconds * sample_rate))
            end_frame = int(round(end_seconds * sample_rate))
            if start_frame < 0 or end_frame > source.frames or end_frame <= start_frame:
                raise HTTPException(status_code=400, detail="Podany zakres wykracza poza długość wybranego nagrania.")
            source.seek(start_frame)
            audio = source.read(end_frame - start_frame, dtype="float32", always_2d=True)
            if len(audio) != end_frame - start_frame:
                raise HTTPException(status_code=400, detail="Nie udało się odczytać całego zaznaczonego fragmentu.")
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=400, detail="Nie udało się odczytać wybranego pliku audio.") from error

    filename = f"{speaker_id}-{uuid.uuid4().hex[:10]}-trim.wav"
    destination = VOICE_DIR / filename
    temporary = destination.with_suffix(".wav.tmp")
    active_profile = state["voice_profiles"].get(speaker_id) or default_reference(speaker_id)
    trimmed_profile = {
        "kind": "upload",
        "filename": filename,
        "transcript": transcript,
        "reference_language": "en" if source_line else (active_profile.get("reference_language", "en") if active_profile else "en"),
        "controls": controls,
        "trim_accepted_by_user": True,
        "source_start_seconds": start_seconds,
        "source_end_seconds": end_seconds,
    }
    if source_line:
        trimmed_profile["source_line_id"] = source_line["id"]
    source_identity = (
        (
            active_profile.get("kind"),
            active_profile.get("line_id"),
            active_profile.get("filename"),
            active_profile.get("transcript", ""),
            active_profile.get("controls"),
        )
        if active_profile
        else None
    )

    def activate_trimmed_profile(state: dict[str, Any]) -> dict[str, Any]:
        latest = state["voice_profiles"].get(speaker_id) or default_reference(speaker_id)
        latest_identity = (
            (
                latest.get("kind"),
                latest.get("line_id"),
                latest.get("filename"),
                latest.get("transcript", ""),
                latest.get("controls"),
            )
            if latest
            else None
        )
        if latest_identity != source_identity:
            raise HTTPException(status_code=409, detail="Aktywna próbka zmieniła się podczas wycinania. Wybierz zakres ponownie.")
        return {**state, "voice_profiles": {**state["voice_profiles"], speaker_id: trimmed_profile}}

    with LOCAL_VOICE_IMPORT_LOCK:
        VOICE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            sf.write(temporary, audio, sample_rate, format="WAV", subtype="PCM_16")
            temporary.replace(destination)
        except Exception as error:
            temporary.unlink(missing_ok=True)
            raise HTTPException(status_code=500, detail="Nie udało się zapisać wyciętego nagrania.") from error
        try:
            update_state(activate_trimmed_profile)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
    return voice_profile_view(speaker_id)


@app.get("/api/voices/{speaker_id}")
def get_voice_profile(speaker_id: str) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono profilu głosu.")
    return voice_profile_view(speaker_id)


def voice_profile_view(speaker_id: str, include_audio_counts: bool = False) -> dict[str, Any]:
    state = state_snapshot()
    profile, path, transcript = profile_reference(speaker_id, state)
    if speaker_id == NARRATOR_PROFILE_ID and not profile:
        profile = {"kind": "missing", "transcript": "", "controls": project_default_voice_controls(speaker_id)}
    profile_view = {**profile, "controls": voice_controls_for_speaker(speaker_id, profile.get("controls"))} if profile else None
    audit = reference_audit(speaker_id, profile, path)
    audit["confirmed_by_user"] = bool(profile and profile.get("reference_confirmed_by_user"))
    if audit["confirmed_by_user"]:
        audit["message"] = "Próbka została odsłuchana i potwierdzona. " + str(audit.get("message", ""))
    result = {
        "speaker_id": speaker_id,
        "speaker_name": "Narrator" if speaker_id == NARRATOR_PROFILE_ID else "Bezimienny" if speaker_id == NAMELESS_PROFILE_ID else CHARACTER_BY_ID[speaker_id]["speaker_name"],
        "voice_reference": profile_view,
        "drama3_reference_tuning": normalize_reference_tuning(state.get("drama3_reference_tuning", {}).get(speaker_id, {})),
        "drama3_reference_gender": normalize_reference_gender(state.get("drama3_reference_gender", {}).get(speaker_id, {})),
        "reference_audit": audit,
        "transcript": transcript or "",
        "reference_language": profile.get("reference_language", "en") if profile else "en",
        "profile_is_custom": bool(profile and not profile.get("uses_default_reference")),
        "suggested_sample_text": suggested_voice_sample_text(
            speaker_id, LINES if speaker_id == NARRATOR_PROFILE_ID else LINES_BY_CHARACTER.get(speaker_id, []), state
        ),
        "audio_url": f"/api/media/voice/{speaker_id}" if path else None,
        "voice_samples": samples_for_character(speaker_id),
        "hifi_prompt_sample_id": (state["voice_profiles"].get(speaker_id) or {}).get("hifi_prompt_sample_id"),
        "pronunciation_enabled": (state["voice_profiles"].get(speaker_id) or {}).get("pronunciation_enabled", True),
    }
    if include_audio_counts and speaker_id in LINES_BY_CHARACTER:
        result["audio_counts"] = counts_for_lines(LINES_BY_CHARACTER[speaker_id], state)
    return result


def nameless_rows() -> dict[int, dict]:
    global NAMELESS_CATALOG_CACHE
    try:
        catalog = player_responses.catalog_for_root(GAME_ROOT_AT_START)
        with NAMELESS_CATALOG_CACHE_LOCK:
            mapped = NAMELESS_CATALOG_CACHE[1] if NAMELESS_CATALOG_CACHE and NAMELESS_CATALOG_CACHE[0] is catalog else None
        if mapped is None:
            mapped = {}
            for ref, row in catalog.items():
                contexts = []
                all_speakers = set()
                all_speaker_ids = set()
                for context in row.get("contexts", []):
                    dialogue_id = str(context.get("dialogue") or "").upper()
                    mapped_speakers = sorted(NAMELESS_DIALOGUE_RESOURCE_SPEAKERS.get(dialogue_id, set())
                                             | NAMELESS_DIALOGUE_RESOURCE_SPEAKERS.get("D" + dialogue_id, set()))
                    mapped_speaker_ids = sorted(NAMELESS_DIALOGUE_RESOURCE_SPEAKER_IDS.get(dialogue_id, set())
                                                | NAMELESS_DIALOGUE_RESOURCE_SPEAKER_IDS.get("D" + dialogue_id, set()))
                    all_speakers.update(mapped_speakers)
                    all_speaker_ids.update(mapped_speaker_ids)
                    contexts.append({**context, "mapped_speakers": mapped_speakers, "mapped_speaker_ids": mapped_speaker_ids})
                mapped[ref] = {**row, "contexts": contexts, "dialogue_context_speakers": sorted(all_speakers),
                               "dialogue_context_speaker_ids": sorted(all_speaker_ids)}
            with NAMELESS_CATALOG_CACHE_LOCK:
                NAMELESS_CATALOG_CACHE = (catalog, mapped)
        with STATE_LOCK:
            overrides = copy.deepcopy(STATE.get("nameless_text_overrides", {}))
        if not overrides:
            return mapped
        return {ref: nameless_effective_row(row, {"nameless_text_overrides": overrides}) for ref, row in mapped.items()}
    except (OSError, ValueError, struct.error) as error:
        raise HTTPException(503, "Nie można odczytać katalogu odpowiedzi gry.") from error


def nameless_effective_row(row: dict, state: dict) -> dict:
    text = state.get("nameless_text_overrides", {}).get(str(row.get("strref")))
    return row if not isinstance(text, str) else {**row, "polish": text}


def nameless_effective_rows(state: dict | None = None) -> dict[int, dict]:
    snapshot = state or state_snapshot()
    return {
        ref: nameless_effective_row(row, snapshot)
        for ref, row in nameless_rows().items()
    }


@app.put("/api/nameless/text/{strref}")
def set_nameless_text(strref: int, payload: dict = Body(...)) -> dict:
    if strref not in nameless_rows():
        raise HTTPException(404, "Nie znaleziono odpowiedzi.")
    text = payload.get("text")
    if not isinstance(text, str) or len(text) > 4000 or not text.strip():
        raise HTTPException(400, "Tekst polski musi mieć od 1 do 4000 znaków.")
    cleaned = text.strip()
    if not nameless_text_is_speakable(cleaned):
        raise HTTPException(400, "Tekst musi zawierać słowa lub cyfry, a nie placeholder audio.")
    source_text = str(player_responses.catalog_for_root(GAME_ROOT_AT_START)[strref].get("polish") or "").strip()

    def update_text(current: dict) -> dict:
        overrides = current.get("nameless_text_overrides", {})
        if cleaned == source_text:
            next_overrides = {key: value for key, value in overrides.items() if key != str(strref)}
        else:
            next_overrides = {**overrides, str(strref): cleaned}
        return {**current, "nameless_text_overrides": next_overrides}

    updated = update_state(update_text)
    return {"strref": strref, "text": updated.get("nameless_text_overrides", {}).get(str(strref), cleaned)}


def nameless_response_is_eligible(row: dict, state: dict) -> bool:
    if is_npc_owned_nameless_strref(row.get("strref")):
        return False
    if row.get("has_tokens"):
        return False
    if not (row.get("shared_with_npc") or row.get("uncertain_context")):
        return True
    ref = str(row.get("strref", ""))
    return state.get("nameless_response_overrides", {}).get(ref) is True


def nameless_text_is_speakable(text: Any) -> bool:
    if not isinstance(text, str):
        return False
    normalized = text.strip().casefold()
    return has_polish_text(normalized) and any(character.isalnum() for character in normalized)


def is_npc_owned_nameless_strref(strref: Any) -> bool:
    if strref is None:
        return False
    try:
        return int(strref) in NPC_OWNED_NAMELESS_STRREFS
    except (TypeError, ValueError):
        return False


def nameless_text_structure(row: dict) -> str:
    segments = line_voice_segments({"speaker_id": NAMELESS_PROFILE_ID}, str(row.get("polish", "")))
    roles = {segment["role"] for segment in segments}
    if roles == {"narrator", "character"}:
        return "mixed"
    return "quoted" if "character" in roles else "narration"


def nameless_voice_options(row: dict) -> list[dict[str, str]]:
    structure = nameless_text_structure(row)
    speaker_ids = {speaker_id for context in row.get("contexts", [])
                   for speaker_id in context.get("mapped_speaker_ids", []) if speaker_id in CHARACTER_BY_ID}
    if structure == "narration":
        speaker_ids = {NARRATOR_PROFILE_ID}
    else:
        speaker_ids.discard(NARRATOR_PROFILE_ID)
        speaker_ids.add(NAMELESS_PROFILE_ID)
    options = [{"id": speaker_id, "label": (
        "Narrator" if speaker_id == NARRATOR_PROFILE_ID else
        "Bezimienny" if speaker_id == NAMELESS_PROFILE_ID else
        CHARACTER_BY_ID[speaker_id]["speaker_name"]
    )} for speaker_id in speaker_ids]
    return sorted(options, key=lambda option: (option["id"] not in {NARRATOR_PROFILE_ID, NAMELESS_PROFILE_ID}, option["label"].casefold()))


def nameless_voice_speaker(row: dict, state: dict) -> str:
    assigned = nameless_explicit_voice_assignment(row, state)
    if nameless_voice_is_allowed(row, assigned):
        return assigned
    return NARRATOR_PROFILE_ID if nameless_text_structure(row) == "narration" else NAMELESS_PROFILE_ID


def nameless_explicit_voice_assignment(row: dict, state: dict) -> str:
    assigned = state.get("nameless_voice_assignments", {}).get(str(row["strref"]))
    return assigned if nameless_voice_is_allowed(row, assigned) else "auto"


def nameless_voice_is_allowed(row: dict, speaker_id: str | None) -> bool:
    structure = nameless_text_structure(row)
    if structure == "narration":
        return speaker_id == NARRATOR_PROFILE_ID
    if speaker_id == NARRATOR_PROFILE_ID:
        return False
    return speaker_id == NAMELESS_PROFILE_ID or speaker_id in CHARACTER_BY_ID


def nameless_synthesis_segments(row: dict, state: dict) -> list[dict[str, Any]]:
    speaker_id = nameless_voice_speaker(row, state)
    synthetic_line = {
        "id": f"nameless-{row['strref']}", "speaker_id": speaker_id,
        "canonical_speaker_id": speaker_id,
        "speaker_name": "Narrator" if speaker_id == NARRATOR_PROFILE_ID else CHARACTER_BY_ID.get(speaker_id, {}).get("speaker_name", "Bezimienny"),
        "english_text": row.get("english", ""),
    }
    segments = line_synthesis_segments(synthetic_line, row["polish"], state.get("tts_engine", "voxcpm2"))
    direction = nameless_direction(state, row["strref"])
    return [{**segment, "source_acting_cue": direction} for segment in segments]


def nameless_routed_segments(row: dict, state: dict) -> list[dict[str, Any]]:
    speaker_id = nameless_voice_speaker(row, state)
    return line_voice_segments({"speaker_id": speaker_id}, row["polish"])


def nameless_speech_plan_signature(
    row: dict, state: dict, profile_signatures: dict[str, dict[str, Any] | None] | None = None,
) -> str:
    segments = nameless_routed_segments(row, state)
    speaker_ids = sorted({segment.get("speaker_id", NARRATOR_PROFILE_ID) for segment in segments})
    payload = {
        "text": row["polish"], "segments": segments,
        "profiles": {
            speaker_id: profile_signatures[speaker_id]
            if profile_signatures is not None and speaker_id in profile_signatures
            else voice_profile_signature(speaker_id, state)
            for speaker_id in speaker_ids
        },
        "engine": state.get("tts_engine", "voxcpm2"),
        "direction": nameless_direction(state, row["strref"]),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def nameless_version_is_current(
    row: dict, version: dict, state: dict,
    profile_signatures: dict[str, dict[str, Any] | None] | None = None,
) -> bool:
    engine = version.get("engine", state.get("tts_engine", "voxcpm2"))
    current_state = state if engine == state.get("tts_engine", "voxcpm2") else {**state, "tts_engine": engine}
    signature_cache = profile_signatures if current_state is state else None
    if version.get("text") != row.get("polish"):
        return False
    if version.get("approved") is True:
        return True
    return version.get("speech_plan_signature") == nameless_speech_plan_signature(row, current_state, signature_cache)


def nameless_profile_signatures(rows: dict[int, dict], state: dict, refs: Collection[int]) -> dict[str, dict[str, Any] | None]:
    speaker_ids = {
        segment.get("speaker_id", NARRATOR_PROFILE_ID)
        for ref in refs if ref in rows
        for segment in nameless_routed_segments({**rows[ref], "strref": ref}, state)
    }
    return {speaker_id: voice_profile_signature(speaker_id, state) for speaker_id in speaker_ids}


@app.put("/api/nameless/voice/{strref}")
def set_nameless_response_voice(strref: int, payload: dict = Body(...)) -> dict:
    row = nameless_rows().get(strref)
    speaker_id = payload.get("speaker_id")
    if not row:
        raise HTTPException(404, "Nie znaleziono odpowiedzi.")
    if not isinstance(speaker_id, str):
        raise HTTPException(400, "Wybierz głos narratora, Bezimiennego albo postaci dialogu.")
    if speaker_id != "auto" and not nameless_voice_is_allowed(row, speaker_id):
        raise HTTPException(400, "Wybrany głos nie pasuje do dostępnych postaci tej odpowiedzi.")
    def update(current):
        assignments = dict(current.get("nameless_voice_assignments", {}))
        if speaker_id == "auto":
            assignments.pop(str(strref), None)
        else:
            assignments[str(strref)] = speaker_id
        return {**current, "nameless_voice_assignments": assignments}
    update_state(update)
    state = state_snapshot()
    return {"strref": strref, "speaker_id": nameless_voice_speaker(row, state), "automatic": speaker_id == "auto"}


@app.put("/api/nameless/attribution/{strref}")
def set_nameless_response_attribution(strref: int, payload: dict = Body(...)) -> dict:
    include = payload.get("include")
    if not isinstance(include, bool):
        raise HTTPException(400, "Wybierz, czy uwzględnić tę kwestię jako odpowiedź Bezimiennego.")
    row = nameless_rows().get(strref)
    if not row:
        raise HTTPException(404, "Nie znaleziono odpowiedzi.")
    if is_npc_owned_nameless_strref(strref):
        raise HTTPException(409, "Ta kwestia należy do postaci NPC i nie może być przypisana Bezimiennemu.")
    if row.get("has_tokens") or not (row.get("shared_with_npc") or row.get("uncertain_context")):
        raise HTTPException(409, "Ta kwestia nie kwalifikuje się do ręcznego przypisania.")
    def update(current):
        overrides = dict(current.get("nameless_response_overrides", {}))
        if include:
            overrides[str(strref)] = True
        else:
            overrides.pop(str(strref), None)
        return {**current, "nameless_response_overrides": overrides}
    update_state(update)
    return {"strref": strref, "included": include, "context_speakers": row["dialogue_context_speakers"]}


@app.get("/api/nameless/reviewable-refs")
def list_reviewable_nameless_refs(query: str = "", speaker: str = "", dialogue: str = "", status: str = "all", structure: str = "all", assignment: str = "all") -> dict:
    if status not in {"all", "missing", "has_audio", "outdated", "review", "approved", "uncertain"} or structure not in {"all", "mixed", "narration", "quoted"} or assignment not in {"all", "unassigned", "assigned"}:
        raise HTTPException(400, "Nieprawidłowe filtry odpowiedzi.")
    snapshot = state_snapshot()
    rows = filtered_nameless_responses(query, speaker, dialogue, status, structure, assignment)
    refs = [row["strref"] for row in rows
            if (row.get("uncertain_context") or row.get("shared_with_npc")) and not row.get("has_tokens")
            and not is_npc_owned_nameless_strref(row.get("strref"))
            and snapshot.get("nameless_response_overrides", {}).get(str(row["strref"])) is not True]
    return {"total": len(refs), "refs": refs}


@app.put("/api/nameless/attribution")
def set_nameless_response_attribution_bulk(payload: dict = Body(...)) -> dict:
    refs, include = payload.get("strrefs"), payload.get("include")
    if not isinstance(refs, list) or not 1 <= len(refs) <= 50000 or not isinstance(include, bool):
        raise HTTPException(400, "Podaj od 1 do 50 000 kwestii oraz decyzję uwzględnienia.")
    if any(type(ref) is not int or ref < 0 for ref in refs):
        raise HTTPException(400, "Lista zawiera nieprawidłowe StrRefy.")
    rows = nameless_rows()
    eligible = [ref for ref in dict.fromkeys(refs)
                if ref in rows and (rows[ref].get("uncertain_context") or rows[ref].get("shared_with_npc"))
                and not rows[ref].get("has_tokens") and not is_npc_owned_nameless_strref(ref)]
    def update(current):
        overrides = dict(current.get("nameless_response_overrides", {}))
        for ref in eligible:
            if include:
                overrides[str(ref)] = True
            else:
                overrides.pop(str(ref), None)
        return {**current, "nameless_response_overrides": overrides}
    update_state(update)
    return {"updated": len(eligible), "skipped": len(set(refs) - set(eligible)), "included": include}


def nameless_record_path(strref: int, version: str) -> Path:
    if strref < 0 or not re.fullmatch(r"[a-f0-9]{32}", version):
        raise HTTPException(400, "Nieprawidłowa wersja odpowiedzi.")
    return STATE_PATH.parent / "nameless-audio" / str(strref) / f"{version}.wav"


def safe_nameless_record_path(strref: int, version: str) -> Path:
    if type(strref) is not int or strref < 0 or not isinstance(version, str) or not re.fullmatch(r"[a-f0-9]{32}", version):
        raise HTTPException(400, "Nieprawidłowy identyfikator nagrania Bezimiennego.")
    root = STATE_PATH.parent / "nameless-audio"
    source = nameless_record_path(strref, version)
    ogg = source.with_suffix(".ogg")
    if root.is_symlink() or source.parent.is_symlink() or source.is_symlink() or ogg.is_symlink():
        raise HTTPException(400, "Ścieżka pliku odpowiedzi jest nieprawidłowa.")
    try:
        resolved_root = root.resolve()
        if not source.resolve().is_relative_to(resolved_root) or not ogg.resolve().is_relative_to(resolved_root):
            raise HTTPException(400, "Ścieżka pliku odpowiedzi jest nieprawidłowa.")
    except (OSError, RuntimeError) as error:
        raise HTTPException(400, "Nie można sprawdzić ścieżki pliku odpowiedzi.") from error
    return source


def nameless_audio_file_inventory(refresh: bool = False) -> set[tuple[int, str]]:
    audio_root = STATE_PATH.parent / "nameless-audio"
    if refresh:
        return set(_scanNamelessAudioFileInventory(audio_root))
    cache_bucket = int(time() // NAMELESS_AUDIO_INVENTORY_CACHE_SECONDS)
    with NAMELESS_AUDIO_INVENTORY_CACHE_LOCK:
        return set(_cachedNamelessAudioFileInventory(str(audio_root), cache_bucket))


@lru_cache(maxsize=2)
def _cachedNamelessAudioFileInventory(audio_root_path: str, cache_bucket: int) -> frozenset[tuple[int, str]]:
    del cache_bucket
    return frozenset(_scanNamelessAudioFileInventory(Path(audio_root_path)))


def _clearNamelessAudioFileInventoryCache() -> None:
    with NAMELESS_AUDIO_INVENTORY_CACHE_LOCK:
        _cachedNamelessAudioFileInventory.cache_clear()


def _scanNamelessAudioFileInventory(audio_root: Path) -> set[tuple[int, str]]:
    records: set[tuple[int, str]] = set()
    try:
        if not stat.S_ISDIR(os.stat(audio_root, follow_symlinks=False).st_mode):
            return records
        with os.scandir(audio_root) as directories:
            for record_dir in directories:
                if not record_dir.name.isdigit() or not record_dir.is_dir(follow_symlinks=False):
                    continue
                try:
                    with os.scandir(record_dir.path) as files:
                        for audio_file in files:
                            version = audio_file.name.removesuffix(".wav")
                            if audio_file.name.endswith(".wav") and audio_file.is_file(follow_symlinks=False) \
                                    and re.fullmatch(r"[a-f0-9]{32}", version):
                                records.add((int(record_dir.name), version))
                except OSError:
                    continue
    except OSError:
        return set()
    return records


@lru_cache(maxsize=1)
def _cachedNamelessProjectTexts(path: str, modifiedNs: int, sizeBytes: int) -> dict[int, str]:
    del modifiedNs, sizeBytes
    return dict(enumerate(read_tlk(Path(path))))


def nameless_current_project_texts() -> dict[int, str]:
    language = str(CONFIG.get("game", {}).get("language", "pl_PL"))
    path = GAME_ROOT_AT_START / "lang" / language / "dialog.tlk"
    try:
        fingerprint = path.stat()
    except OSError:
        return {}
    return _cachedNamelessProjectTexts(str(path.resolve()), fingerprint.st_mtime_ns, fingerprint.st_size)


def nameless_audio_file_entries(strref: int, version: str) -> list[dict[str, Any]]:
    base = safe_nameless_record_path(strref, version)
    files = []
    for audio_format, path in (("wav", base), ("ogg", base.with_suffix(".ogg"))):
        if not path.is_file():
            continue
        files.append({
            "format": audio_format,
            "size_bytes": path.stat().st_size,
            "current": audio_format != "ogg" or nameless_ogg_is_current(base),
            "audio_url": f"/api/nameless/audio/{strref}/{version}?format={audio_format}",
        })
    return files


def nameless_ogg_is_current(source: Path) -> bool:
    ogg = source.with_suffix(".ogg")
    if not source.is_file() or not ogg.is_file():
        return False
    try:
        if ogg.stat().st_mtime_ns < source.stat().st_mtime_ns:
            return False
        with ogg.open("rb") as audio_file:
            return audio_file.read(4) == b"OggS"
    except OSError:
        return False


def nameless_package_audio_path(source: Path) -> Path:
    return source.with_suffix(".ogg") if nameless_ogg_is_current(source) else source


def nameless_voice_signature(state: dict) -> str:
    signature = voice_profile_signature(NAMELESS_PROFILE_ID, state)
    return hashlib.sha256(json.dumps(signature, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@app.put("/api/nameless/direction/{strref}")
def set_nameless_direction(strref: int, payload: dict = Body(...)) -> dict:
    if strref not in nameless_rows():
        raise HTTPException(404, "Nie znaleziono odpowiedzi.")
    intent, delivery = payload.get("intent", "neutral"), payload.get("delivery", "neutral")
    instruction = payload.get("custom_instruction", "")
    if not isinstance(intent, str) or not isinstance(delivery, str) or intent not in ACTING_INTENTS or delivery not in ACTING_DELIVERIES or not isinstance(instruction, str) or len(instruction) > MAX_ACTING_INSTRUCTION:
        raise HTTPException(400, "Nieprawidłowe ustawienia wykonania.")
    direction = {"intent": intent, "delivery": delivery, "custom_instruction": instruction}
    update_state(lambda current: {**current, "nameless_directions": {**current.get("nameless_directions", {}), str(strref): direction}})
    return direction


def nameless_direction(state: dict, strref: int) -> dict:
    return state.get("nameless_directions", {}).get(str(strref), {})


def filtered_nameless_responses(
    query: str, speaker: str, dialogue: str, status: str, structure: str = "all", assignment: str = "all",
    only_strref: int | None = None,
) -> list[dict]:
    rows = nameless_rows()
    snapshot = state_snapshot()
    records = snapshot.get("nameless_responses", {})
    engine = snapshot.get("tts_engine", "voxcpm2")
    query_folded, speaker_folded, dialogue_folded = query.casefold(), speaker.casefold(), dialogue.casefold()
    candidates = []
    for ref, row in rows.items():
        if only_strref is not None and ref != only_strref:
            continue
        if not nameless_text_is_speakable(row.get("polish")):
            continue
        text_structure = nameless_text_structure(row)
        if structure != "all" and text_structure != structure:
            continue
        if status == "uncertain" and not (row["shared_with_npc"] or row.get("uncertain_context")):
            continue
        voice_assignment = nameless_explicit_voice_assignment({**row, "strref": ref}, snapshot)
        if assignment == "unassigned" and voice_assignment != "auto":
            continue
        if assignment == "assigned" and voice_assignment == "auto":
            continue
        if speaker_folded and not any(speaker_folded in name.casefold()
                                      for ctx in row["contexts"] for name in [*ctx["speakers"], *ctx.get("mapped_speakers", [])]):
            continue
        if dialogue_folded and not any(dialogue_folded in ctx["dialogue"].casefold() for ctx in row["contexts"]):
            continue
        resref = f"PN{ref:06X}"
        if query_folded and query_folded not in f"{ref} {resref} {row['polish']} {row['english']}".casefold():
            continue
        candidates.append((ref, row, text_structure, voice_assignment))
    candidate_refs = {ref for ref, _, _, _ in candidates}
    refs_by_engine: dict[str, set[int]] = {}
    for ref, versions in records.items():
        if not str(ref).isdigit() or int(ref) not in candidate_refs:
            continue
        for version in versions:
            version_engine = version.get("engine")
            if version_engine in TTS_ENGINES:
                refs_by_engine.setdefault(version_engine, set()).add(int(ref))
    states_by_engine = {
        version_engine: snapshot if version_engine == engine else {**snapshot, "tts_engine": version_engine}
        for version_engine in refs_by_engine
    }
    signatures_by_engine = {
        version_engine: nameless_profile_signatures(rows, states_by_engine[version_engine], refs)
        for version_engine, refs in refs_by_engine.items()
    }
    filtered = []
    for ref, row, text_structure, voice_assignment in candidates:
        versions = records.get(str(ref), [])
        active_engine_versions = [v for v in versions if v.get("engine") == engine]
        matching = [v for v in active_engine_versions if nameless_version_is_current(row, v, snapshot, signatures_by_engine.get(engine))]
        current = next((v for v in reversed(matching) if v.get("approved")), None)
        state = "approved" if current else "review" if matching else "outdated" if active_engine_versions else "other_engine" if versions else "missing"
        if status == "has_audio" and state in {"missing", "other_engine"}:
            continue
        if status == "missing" and state not in {"missing", "other_engine"}:
            continue
        if status in {"outdated", "review", "approved"} and state != status:
            continue
        filtered.append({**row, "resref": f"PN{ref:06X}", "status": state, "text_structure": text_structure,
                         "text_ready": nameless_text_is_speakable(row.get("polish")),
                         "voice_speaker_id": nameless_voice_speaker({**row, "strref": ref}, snapshot),
                         "voice_assignment": voice_assignment,
                         "voice_options": nameless_voice_options(row),
                         "nameless_included": snapshot.get("nameless_response_overrides", {}).get(str(ref)) is True,
                         "nameless_selectable": nameless_response_is_eligible({**row, "strref": ref}, snapshot),
                         "direction": nameless_direction(snapshot, ref), "versions": [
                             {**v, "current": nameless_version_is_current(
                                  row, v, states_by_engine.get(v.get("engine"), snapshot), signatures_by_engine.get(v.get("engine"))),
                              "audio_url": f"/api/nameless/audio/{ref}/{v['id']}"} for v in versions]})
    filtered.sort(key=lambda row: row["strref"])
    return filtered


def _nameless_summary(total_count: int | None = None) -> dict:
    global NAMELESS_SUMMARY_CACHE
    catalog = _readSigilCatalog()
    catalogItems = catalog.get("items")
    catalogResponseItems = None
    if isinstance(catalogItems, list):
        catalogResponseItems = [
            item for item in catalogItems
            if "player_response" in item.get("categories", [])
            and has_polish_text(str(item.get("english_game_text") or ""))
            and has_polish_text(str(item.get("project_language_game_text") or ""))
        ]
    catalogTotal = int(catalog.get("summary", {}).get("player_response_strrefs", 0))
    resolvedTotalCount = total_count if total_count is not None else (
        len(catalogResponseItems) if catalogResponseItems is not None else catalogTotal
    )
    inventoryCacheBucket = int(time() // NAMELESS_AUDIO_INVENTORY_CACHE_SECONDS)
    with STATE_LOCK:
        state_identity = STATE
        with NAMELESS_SUMMARY_CACHE_LOCK:
            if (NAMELESS_SUMMARY_CACHE and NAMELESS_SUMMARY_CACHE[0] is state_identity
                    and NAMELESS_SUMMARY_CACHE[1] == inventoryCacheBucket):
                cachedSummary = NAMELESS_SUMMARY_CACHE[2]
                if cachedSummary.get("total") == resolvedTotalCount:
                    return cachedSummary
                refreshedSummary = {**cachedSummary, "total": resolvedTotalCount}
                NAMELESS_SUMMARY_CACHE = (state_identity, inventoryCacheBucket, refreshedSummary)
                return refreshedSummary
        state = state_identity
    models = {
        engine: {"generated": 0, "approved": 0, "active_audio_files": 0, "approved_audio_files": 0,
                 "missing_audio": 0, "missing_audio_text_ready": 0, "missing_audio_text_blocked": 0}
        for engine in TTS_ENGINES
    }
    generatedRefs = {engine: set() for engine in TTS_ENGINES}
    approvedRefs = {engine: set() for engine in TTS_ENGINES}
    generatedAudioFiles = {engine: set() for engine in TTS_ENGINES}
    approvedAudioFiles = {engine: set() for engine in TTS_ENGINES}
    pending = {engine: [] for engine in TTS_ENGINES}
    textOverrides = state.get("nameless_text_overrides", {})
    projectTexts = nameless_current_project_texts()
    responseTextByRef = ({
        int(item["strref"]): textOverrides.get(str(item["strref"]), projectTexts.get(
            int(item["strref"]), item.get("project_language_game_text", "")
        ))
        for item in catalogResponseItems
        if type(item.get("strref")) is int
    } if catalogResponseItems is not None else {
        ref: textOverrides.get(str(ref), row.get("polish", ""))
        for ref, row in nameless_rows().items()
    })
    audioFiles = nameless_audio_file_inventory()
    for rawRef, versions in state.get("nameless_responses", {}).items():
        if not str(rawRef).isdigit():
            continue
        ref = int(rawRef)
        if ref not in responseTextByRef:
            continue
        for version in versions:
            engine = version.get("engine")
            expectedText = responseTextByRef[ref]
            if engine not in models or expectedText is None or version.get("text") != expectedText:
                continue
            if (ref, version.get("id", "")) not in audioFiles:
                continue
            audioIdentity = (ref, str(version.get("id", "")))
            if version.get("approved"):
                generatedRefs[engine].add(ref)
                approvedRefs[engine].add(ref)
                generatedAudioFiles[engine].add(audioIdentity)
                approvedAudioFiles[engine].add(audioIdentity)
            else:
                pending[engine].append((ref, version))
    for engine, versions in pending.items():
        engineState = state if engine == state.get("tts_engine", "voxcpm2") else {**state, "tts_engine": engine}
        for ref, version in versions:
            row = {"strref": ref, "polish": version.get("text", "")}
            if nameless_version_is_current(row, version, engineState):
                generatedRefs[engine].add(ref)
                generatedAudioFiles[engine].add((ref, str(version.get("id", ""))))
    for engine in TTS_ENGINES:
        models[engine]["generated"] = len(generatedRefs[engine])
        models[engine]["approved"] = len(approvedRefs[engine])
        models[engine]["active_audio_files"] = len(generatedAudioFiles[engine])
        models[engine]["approved_audio_files"] = len(approvedAudioFiles[engine])
        missingRefs = set(responseTextByRef) - generatedRefs[engine]
        models[engine]["missing_audio"] = max(0, resolvedTotalCount - len(generatedRefs[engine]))
        models[engine]["missing_audio_text_ready"] = sum(
            nameless_text_is_speakable(responseTextByRef[ref])
            for ref in missingRefs
        )
        models[engine]["missing_audio_text_blocked"] = sum(
            not nameless_text_is_speakable(responseTextByRef[ref])
            for ref in missingRefs
        )
    result = {
        "total": resolvedTotalCount,
        "models": models,
        "active_engine": state.get("tts_engine", "voxcpm2"),
        "_generated_strrefs_by_engine": {engine: sorted(refs) for engine, refs in generatedRefs.items()},
        "_approved_strrefs_by_engine": {engine: sorted(refs) for engine, refs in approvedRefs.items()},
    }
    with NAMELESS_SUMMARY_CACHE_LOCK:
        if STATE is state_identity and int(time() // NAMELESS_AUDIO_INVENTORY_CACHE_SECONDS) == inventoryCacheBucket:
            NAMELESS_SUMMARY_CACHE = (state_identity, inventoryCacheBucket, result)
    return result


@app.get("/api/nameless/audio/{strref}/{version}")
def play_nameless_audio(strref: int, version: str, request: Request, format: str = "preferred"):
    if format not in {"preferred", "wav", "ogg"}:
        raise HTTPException(400, "Wybierz format WAV albo OGG.")
    record = next((v for v in state_snapshot().get("nameless_responses", {}).get(str(strref), []) if v["id"] == version), None)
    if not record:
        raise HTTPException(404, "Nie znaleziono wersji odpowiedzi.")
    wav_path = safe_nameless_record_path(strref, version)
    ogg_path = wav_path.with_suffix(".ogg")
    path = ogg_path if format == "ogg" else wav_path if format == "wav" else nameless_package_audio_path(wav_path)
    if not path.is_file():
        raise HTTPException(404, "Nie znaleziono pliku w wybranym formacie.")
    return audio_response(path, "audio/ogg" if path.suffix.lower() == ".ogg" else "audio/wav", request)


@app.delete("/api/nameless/audio")
def delete_nameless_audio(payload: dict = Body(...)) -> dict:
    targets = validated_nameless_delete_targets(payload.get("items"))
    if project_jobs_active():
        raise HTTPException(409, "Nie można usuwać nagrań podczas aktywnego zadania.")
    cleanup_warning = delete_nameless_records(targets)
    response = {"deleted": len(targets)}
    if cleanup_warning:
        response["cleanup_warning"] = "Pliki usunięto z biblioteki, ale pozostał katalog tymczasowy do sprzątnięcia."
    return response


def validated_nameless_delete_targets(items: Any) -> list[tuple[int, str]]:
    if not isinstance(items, list) or not 1 <= len(items) <= 250:
        raise HTTPException(400, "Wybierz od 1 do 250 nagrań.")
    targets = []
    for item in items:
        if (not isinstance(item, dict) or type(item.get("strref")) is not int or item["strref"] < 0
                or not isinstance(item.get("version"), str) or not re.fullmatch(r"[a-f0-9]{32}", item["version"])):
            raise HTTPException(400, "Lista zawiera nieprawidłowe nagranie.")
        target = (item["strref"], item["version"])
        if target not in targets:
            targets.append(target)
    return targets


def delete_nameless_records(targets: list[tuple[int, str]]) -> bool:
    root = (STATE_PATH.parent / "nameless-audio").resolve()
    staged: list[tuple[Path, Path]] = []
    cleanup_warning = False
    with JOB_LOCK:
        if any(job.get("state") in {"queued", "running", "cancelling"} for job in JOBS.values()):
            raise HTTPException(409, "Nie można usuwać nagrań podczas aktywnego zadania.")
        if audio_conversion_active():
            raise HTTPException(409, "Nie można usuwać nagrań podczas aktywnej konwersji audio.")
        with STATE_LOCK:
            records = STATE.get("nameless_responses", {})
            paths = []
            for strref, version in targets:
                record = next((v for v in records.get(str(strref), []) if v.get("id") == version), None)
                path = safe_nameless_record_path(strref, version)
                related_paths = (path, path.with_suffix(".ogg"))
                if not record or any(candidate.is_symlink() or not candidate.resolve().is_relative_to(root) for candidate in related_paths):
                    raise HTTPException(404, f"Nie znaleziono nagrania STRREF {strref}.")
                paths.extend((strref, version, candidate) for candidate in related_paths if candidate.is_file())
            staging_root = root / ".deleting"
            staging_root.mkdir(parents=True, exist_ok=True)
            if staging_root.is_symlink() or staging_root.resolve().parent != root:
                raise HTTPException(500, "Katalog tymczasowy usuwania nie jest bezpieczny.")
            staging = staging_root / uuid.uuid4().hex
            try:
                staging.mkdir(exist_ok=False)
                for index, (_, _, path) in enumerate(paths):
                    staged_path = staging / f"{index}{path.suffix.lower()}"
                    os.replace(path, staged_path)
                    staged.append((path, staged_path))
                update_state(lambda current: remove_nameless_versions(current, targets))
            except Exception as error:
                for original, staged_path in reversed(staged):
                    if staged_path.exists():
                        os.replace(staged_path, original)
                if isinstance(error, HTTPException):
                    raise
                if isinstance(error, OSError):
                    raise HTTPException(500, "Nie udało się bezpiecznie usunąć nagrań.") from error
                raise
            try:
                shutil.rmtree(staging)
                staging.parent.rmdir()
            except OSError as error:
                LOGGER.warning("Nie udało się posprzątać katalogu usuniętych nagrań %s: %s", staging, error)
                cleanup_warning = True
    _clearNamelessAudioFileInventoryCache()
    return cleanup_warning


def remove_nameless_versions(current: dict, targets: list[tuple[int, str]]) -> dict:
    removed = {(str(strref), version) for strref, version in targets}
    records = current.get("nameless_responses", {})
    updated = {ref: remaining for ref, versions in records.items()
               if (remaining := [v for v in versions if (ref, v.get("id")) not in removed])}
    return {**current, "nameless_responses": updated}


@app.put("/api/nameless/review/{strref}/{version}")
def review_nameless_audio(strref: int, version: str, payload: dict = Body(...)) -> dict:
    approved = payload.get("approved")
    audio_path = safe_nameless_record_path(strref, version)
    if not isinstance(approved, bool) or not audio_path.is_file():
        raise HTTPException(400, "Sprawdź wersję i status zatwierdzenia.")
    state = state_snapshot()
    rawRow = nameless_rows().get(strref)
    row = nameless_effective_row({**rawRow, "strref": strref}, state) if rawRow else None
    record = next((item for item in state.get("nameless_responses", {}).get(str(strref), []) if item.get("id") == version), None)
    if approved and (not row or not record or not nameless_response_is_eligible(row, state)
                     or not nameless_version_is_current(row, record, state)):
        raise HTTPException(409, "Ta wersja używa wcześniejszego podziału tekstu lub głosu. Wygeneruj ją ponownie przed zatwierdzeniem.")
    def update(current):
        records = current.get("nameless_responses", {})
        versions = records.get(str(strref), [])
        candidate = next((item for item in versions if item.get("id") == version), None)
        if not candidate:
            raise HTTPException(404, "Nie znaleziono wersji.")
        if approved and (not row or not nameless_response_is_eligible(row, current)
                         or not nameless_version_is_current(row, candidate, current)):
            raise HTTPException(409, "Głos lub podział odpowiedzi zmienił się. Wygeneruj ją ponownie przed zatwierdzeniem.")
        engine = candidate["engine"]
        return {**current, "nameless_responses": {**records, str(strref): [
            {**v, "approved": approved} if v["id"] == version else {**v, "approved": False} if approved and v["engine"] == engine else v for v in versions]}}
    update_state(update)
    return {"ok": True}


@app.put("/api/nameless/review")
def review_nameless_audio_bulk(payload: dict = Body(...)) -> dict:
    refs = payload.get("strrefs")
    requested_items = payload.get("items")
    approved = payload.get("approved")
    if approved is not True:
        raise HTTPException(400, "Wybierz odpowiedzi do zatwierdzenia.")
    if isinstance(requested_items, list):
        if (not requested_items or len(requested_items) > 50000
                or any(not isinstance(item, dict)
                       or type(item.get("strref")) is not int or item["strref"] < 0
                       or not isinstance(item.get("version"), str)
                       or not re.fullmatch(r"[a-f0-9]{32}", item["version"])
                       for item in requested_items)):
            raise HTTPException(400, "Wybierz poprawne wersje odpowiedzi do zatwierdzenia.")
        selected_targets = list(dict.fromkeys((item["strref"], item["version"]) for item in requested_items))
        targets_by_ref = {ref: (ref, version_id) for ref, version_id in selected_targets}
        targets = list(targets_by_ref.values())
        refs = list(dict.fromkeys(ref for ref, _ in targets))
    else:
        if (not isinstance(refs, list) or not refs or len(refs) > 50000
                or any(type(ref) is not int or ref < 0 for ref in refs)):
            raise HTTPException(400, "Wybierz odpowiedzi do zatwierdzenia.")
        refs = list(dict.fromkeys(refs))
        targets = []
    requested_count = len(targets) if requested_items else len(refs)
    current = state_snapshot()
    engine = current.get("tts_engine", "voxcpm2")
    rows = nameless_rows()
    records = current.get("nameless_responses", {})
    refs_with_current_engine_audio = {ref for ref in refs if ref in rows
                                      and any(version.get("engine") == engine for version in records.get(str(ref), []))}
    profile_signatures = nameless_profile_signatures(rows, current, refs_with_current_engine_audio)
    if not requested_items:
        targets = []
        for ref in refs:
            row = rows.get(ref)
            if not row or not nameless_response_is_eligible({**row, "strref": ref}, current):
                continue
            versions = [version for version in records.get(str(ref), []) if version.get("engine") == engine]
            target = next((version for version in reversed(versions)
                           if isinstance(version.get("id"), str)
                           and re.fullmatch(r"[a-f0-9]{32}", version["id"])
                           and nameless_version_is_current(row, version, current, profile_signatures)
                           and safe_nameless_record_path(ref, version["id"]).is_file()), None)
            if target:
                targets.append((ref, target["id"]))
    else:
        targets = [
            (ref, version_id) for ref, version_id in targets
            if (ref in rows and nameless_response_is_eligible({**rows[ref], "strref": ref}, current)
                and any(version.get("id") == version_id and version.get("engine") == engine
                        and nameless_version_is_current(rows[ref], version, current, profile_signatures)
                        and safe_nameless_record_path(ref, version_id).is_file()
                        for version in records.get(str(ref), [])))
        ]

    saved = current
    if targets:
        def update(current_state):
            response_records = current_state.get("nameless_responses", {})
            updated_records = dict(response_records)
            if current_state.get("tts_engine", "voxcpm2") != engine:
                return current_state
            signature_cache = nameless_profile_signatures(rows, current_state, {ref for ref, _ in targets})
            for ref, target_id in targets:
                key = str(ref)
                versions = response_records.get(key, [])
                row = rows.get(ref)
                target = next((version for version in versions if version.get("id") == target_id), None)
                if (not target or not row or not nameless_response_is_eligible({**row, "strref": ref}, current_state)
                        or not nameless_version_is_current(row, target, current_state, signature_cache)):
                    continue
                updated_records[key] = [
                    {**version, "approved": version.get("id") == target_id}
                    if version.get("engine") == engine else version
                    for version in versions
                ]
            return {**current_state, "nameless_responses": updated_records}
        saved = update_state(update)

    saved_records = saved.get("nameless_responses", {})
    updated = sum(
        any(version.get("id") == target_id and version.get("engine") == engine and version.get("approved")
            for version in saved_records.get(str(ref), []))
        for ref, target_id in targets
    )
    return {"updated": updated, "skipped": max(0, requested_count - updated), "engine": engine}


@app.post("/api/nameless/generate/{strref}")
def generate_nameless_audio(strref: int, payload: dict = Body(default={})) -> dict:
    return start_nameless_generation({"strrefs": [strref]})


def generate_nameless_version(strref: int, cancel_event: threading.Event | None = None, run_id: str | None = None) -> dict:
    row = nameless_rows().get(strref)
    state = state_snapshot()
    if not row or not nameless_response_is_eligible({**row, "strref": strref}, state):
        raise HTTPException(409, "Odpowiedź wymaga ręcznego rozstrzygnięcia kontekstu lub zmiennych.")
    if not nameless_text_is_speakable(row.get("polish")):
        raise HTTPException(409, "Dodaj polski tekst zawierający słowa lub cyfry przed generowaniem audio.")
    try:
        cancel_event = cancel_event or threading.Event()
        if cancel_event.is_set():
            raise GenerationCancelled()
        segments = nameless_synthesis_segments(row, state)
        speaker_ids = sorted({segment.get("speaker_id", NARRATOR_PROFILE_ID) for segment in segments})
        if not speaker_ids:
            raise RuntimeError("Tekst odpowiedzi nie zawiera fragmentu do wygenerowania.")
        for speaker_id in speaker_ids:
            if cancel_event.is_set():
                raise GenerationCancelled()
            state = ensure_voice_transcript(speaker_id, state)
        engine = state.get("tts_engine", "voxcpm2")
        if not GENERATION_LOCK.acquire(blocking=False):
            raise HTTPException(409, "Silnik audio jest zajęty.")
        try:
            model = load_selected_engine()
            with ExitStack() as references:
                @lru_cache(maxsize=None)
                def game_reference(key: str, archive: Path) -> Path:
                    return references.enter_context(synthesis_reference({"kind": "game_pl", "game_resref": key}, archive))

                def raise_if_cancelled() -> None:
                    if cancel_event.is_set():
                        raise GenerationCancelled()

                dependencies = DialogueSynthesisDependencies(
                    profile_reference=profile_reference,
                    game_reference=game_reference,
                    applicable_acting_direction=applicable_acting_direction,
                    normalized_voice_controls=normalized_voice_controls,
                    acting_instruction=acting_instruction,
                    drama3_reference=drama3_reference,
                    hifi_prompt_reference=hifi_prompt_reference,
                    speech_text_for_speaker=speech_text_for_speaker,
                    engine_generation_options=engine_generation_options,
                    tracked_generate=tracked_generate,
                    finish_generated_audio=finish_generated_audio,
                    raise_if_cancelled=raise_if_cancelled,
                    drama3_engines=DRAMA3_ENGINE_IDS,
                    narrator_profile_id=NARRATOR_PROFILE_ID,
                )
                rendered = render_dialogue_line(
                    {"id": f"nameless-{strref}", "strref": strref}, segments, model, engine,
                    state, run_id or f"nameless-{strref}", cancel_event, dependencies,
                )
        finally:
            GENERATION_LOCK.release()
        if cancel_event.is_set():
            raise GenerationCancelled()
        version = uuid.uuid4().hex
        path = safe_nameless_record_path(strref, version)
        path.parent.mkdir(parents=True, exist_ok=True)
        path = safe_nameless_record_path(strref, version)
        sf.write(path, rendered.audio, rendered.sample_rate, subtype="PCM_16")
        _clearNamelessAudioFileInventoryCache()
        record = {"id": version, "run_id": run_id, "engine": engine, "approved": False, "text": row["polish"],
                  "reference_signature": nameless_voice_signature(state),
                  "speech_plan_signature": nameless_speech_plan_signature(row, state),
                  "direction": nameless_direction(state, strref)}
        def append(current):
            records = current.get("nameless_responses", {})
            return {**current, "nameless_responses": {**records, str(strref): [*records.get(str(strref), []), record]}}
        update_state(append)
        record_runtime_stats("dialogue", {"files": 1, "audio_seconds": len(rendered.audio) / rendered.sample_rate}, engine)
        return {**record, "audio_url": f"/api/nameless/audio/{strref}/{version}"}
    except (RuntimeError, ValueError, OSError) as error:
        raise HTTPException(409, str(error)) from error


@app.post("/api/nameless/generate")
def start_nameless_generation(payload: dict = Body(...)) -> dict:
    refs = payload.get("strrefs")
    if not isinstance(refs, list) or not refs or len(refs) > 50000 or any(type(ref) is not int or ref < 0 for ref in refs):
        raise HTTPException(400, "Wybierz od 1 do 50 000 odpowiedzi.")
    refs = list(dict.fromkeys(refs))
    rows = nameless_rows()
    snapshot = state_snapshot()
    if any(ref not in rows or not nameless_response_is_eligible({**rows[ref], "strref": ref}, snapshot) for ref in refs):
        raise HTTPException(409, "Lista zawiera odpowiedzi wymagające kontroli.")
    blockedRefs = [ref for ref in refs if not nameless_text_is_speakable(rows[ref].get("polish"))]
    if blockedRefs:
        preview = ", ".join(str(ref) for ref in blockedRefs[:5])
        suffix = "…" if len(blockedRefs) > 5 else ""
        raise HTTPException(409, f"Uzupełnij polski tekst przed generowaniem audio (STRREF: {preview}{suffix}).")
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(409, "Inne zadanie jest w toku.")
        job_id = uuid.uuid4().hex
        event = threading.Event()
        JOBS[job_id] = {"id": job_id, "kind": "nameless", "state": "queued", "total": len(refs),
                        "completed": 0, "failed": 0, "current": None, "errors": [], "started_at": time(),
                        "total_tokens": None, "completed_tokens": 0}
        CANCEL_EVENTS[job_id] = event
        threading.Thread(target=run_nameless_generation, args=(job_id, refs, event), daemon=True).start()
    return {"job_id": job_id, "total": len(refs)}


def run_nameless_generation(job_id: str, refs: list[int], event: threading.Event) -> None:
    with JOB_LOCK:
        JOBS[job_id] = {**JOBS[job_id], "state": "running"}
    for ref in refs:
        if event.is_set():
            break
        with JOB_LOCK:
            JOBS[job_id] = {**JOBS[job_id], "current": {"strref": ref, "speaker": "Bezimienny"}}
        try:
            generate_nameless_version(ref, event, job_id)
        except GenerationCancelled:
            break
        except Exception as error:
            with JOB_LOCK:
                job = JOBS[job_id]
                message = str(error.detail) if isinstance(error, HTTPException) else str(error)
                JOBS[job_id] = {**job, "failed": job["failed"] + 1, "errors": [*job["errors"], {"message": f"STRREF {ref}: {message}"}]}
        finally:
            with JOB_LOCK:
                job = JOBS[job_id]
                JOBS[job_id] = {**job, "completed": job["completed"] + 1}
    with JOB_LOCK:
        job = JOBS[job_id]
        JOBS[job_id] = {**job, "state": "cancelled" if event.is_set() else "completed_with_errors" if job["failed"] else "completed", "current": None, "finished_at": time()}
        CANCEL_EVENTS.pop(job_id, None)


@app.get("/api/nameless/export")
def export_nameless(audio_source: str = "voxcpm2"):
    if audio_source not in TTS_ENGINES:
        raise HTTPException(400, "Nieznany silnik audio.")
    rows = nameless_rows()
    state = state_snapshot()
    selected = selected_nameless_audio(rows, state, audio_source)
    if not selected:
        raise HTTPException(409, "Brak zatwierdzonych, aktualnych odpowiedzi dla wybranego silnika.")
    output = io.BytesIO()
    with tempfile.TemporaryDirectory(prefix="nameless-export-") as temp, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        directory = Path(temp)
        tp2 = ["BACKUP ~PST_Nameless/backup~", "AUTHOR ~Polski dubbing fanowski~",
               "LANGUAGE ~Polski~ ~pl_PL~ ~PST_Nameless/tra/choices.tra~",
               "BEGIN ~Odpowiedzi Bezimiennego~", "COPY ~PST_Nameless/audio~ ~override~",
               "LOAD_TRA ~PST_Nameless/tra/choices.tra~"]
        write_nameless_assets(directory / "PST_Nameless", rows, selected)
        for path in (directory / "PST_Nameless").rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(directory).as_posix())
        tp2.extend(f"STRING_SET {ref} @{ref}" for ref, _ in sorted(selected))
        tp2.extend(nameless_preview.click_playback_patch_lines("PST_Nameless"))
        archive.writestr("setup-PST_Nameless.tp2", "\n".join(tp2) + "\n")
        if WEIDU_EXE.is_file():
            archive.write(WEIDU_EXE, "setup-PST_Nameless.exe")
    return Response(output.getvalue(), media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="PST_Nameless.zip"'})


def selected_nameless_audio(rows: dict, state: dict, audio_source: str, version_id: str | None = None) -> list:
    selected = []
    available_audio = nameless_audio_file_inventory(refresh=True)
    for ref, versions in state.get("nameless_responses", {}).items():
        if not str(ref).isdigit():
            continue
        numeric_ref = int(ref)
        rawRow = rows.get(numeric_ref)
        row = nameless_effective_row({**rawRow, "strref": numeric_ref}, state) if rawRow else None
        version = next((v for v in reversed(versions) if v.get("approved") and v.get("engine") == audio_source and (not version_id or v.get("run_id") == version_id)), None)
        if not version or not row or not nameless_response_is_eligible(row, state) or not nameless_version_is_current(row, version, state):
            continue
        audio_version_id = version.get("id")
        if not isinstance(audio_version_id, str) or (numeric_ref, audio_version_id) not in available_audio:
            continue
        selected.append((numeric_ref, nameless_record_path(numeric_ref, audio_version_id)))
    return selected


def write_nameless_assets(root: Path, rows: dict, selected: list, job_id: str | None = None) -> None:
    audio = root / "audio"
    tra_dir = root / "tra"
    audio.mkdir(parents=True, exist_ok=True)
    tra_dir.mkdir(parents=True, exist_ok=True)
    tra = []
    selected_rows = sorted(selected)
    total = len(selected_rows)
    tasks = []
    for ref, source in selected_rows:
        name = f"PN{ref:06X}"
        if len(name) != 8:
            raise HTTPException(409, "StrRef przekracza zakres nazwy zasobu.")
        tasks.append((ref, source, audio / (name + ".wav")))
        text = rows[ref]["polish"].replace("~", "~~")
        # Player REPLY strings are choices, not spoken NPC SAY lines. Keep their
        # audio out of the TLK playback path; UI.MENU plays the selected ResRef.
        tra.append(f"@{ref} = ~{text}~")
    for index, (ref, _, _) in enumerate(convert_package_audio_batch(tasks, job_id), start=1):
        if job_id is not None and (index % PACKAGE_BUILD_PROGRESS_INTERVAL == 0 or index == total):
            name = f"PN{ref:06X}"
            current = {"group": "Odpowiedzi Bezimiennego", "speaker": "Bezimienny", "strref": ref, "resref": name}
            record_package_job_event(
                job_id, f"Bezimienny: przetworzono {index} / {total} plików audio; STRREF {ref}.",
                stage="nameless", current=current,
                nameless_completed=index, nameless_total=total,
            )
    (tra_dir / "choices.tra").write_text("\n".join(tra) + "\n", encoding="utf-8")
    (root / "M_PNCLK.lua").write_text(
        nameless_preview.playback_lua([(ref, rows[ref]["polish"]) for ref, _ in selected]),
        encoding="utf-8",
    )


def write_nameless_component(roots: tuple, state: dict, response_component_index: int = 4) -> None:
    job_id = state.get("package_job_id")
    if job_id:
        record_package_job_event(
            job_id, "Odpowiedzi Bezimiennego: sprawdzam gotowe nagrania.",
            stage="nameless", current={"group": "Odpowiedzi Bezimiennego", "speaker": "Bezimienny"},
            nameless_completed=0, nameless_total=0,
        )
    if not state.get("nameless_responses"):
        if job_id:
            record_package_job_event(job_id, "Bezimienny: brak zatwierdzonych nagrań do dodania.", stage="nameless")
        return
    _, tra_root, _, tp2 = roots
    rows = nameless_rows()
    source = state.get("package_audio_source", "active")
    engine, version = split_model_source(source)
    if engine == "active":
        engine = state.get("tts_engine", "voxcpm2")
    selected = selected_nameless_audio(rows, state, engine, version)
    if not selected:
        if job_id:
            record_package_job_event(job_id, "Bezimienny: brak aktualnych nagrań dla wybranego modelu.", stage="nameless")
        return
    if job_id:
        record_package_job_event(
            job_id, f"Bezimienny: dodaję {len(selected)} plików audio.",
            stage="nameless", current={"group": "Odpowiedzi Bezimiennego", "speaker": "Bezimienny"},
            nameless_completed=0, nameless_total=len(selected),
        )
    _, _, work_dir, _ = roots
    npc_names = {path.stem.upper() for path in (work_dir / "PST_PL_Voices/audio").rglob("*") if path.is_file()}
    if any(f"PN{ref:06X}" in npc_names for ref, _ in selected):
        raise RuntimeError("Kolizja nazwy audio Bezimiennego z komponentem NPC.")
    write_nameless_assets(tra_root.parent.parent / "nameless", rows, selected, job_id=job_id)
    tp2.extend(["BEGIN ~Odpowiedzi Bezimiennego~", "COPY ~PST_PL_Voices/nameless/audio~ ~override~",
                "LOAD_TRA ~PST_PL_Voices/nameless/tra/choices.tra~",
                *(f"STRING_SET {ref} @{ref}" for ref, _ in sorted(selected)),
                *nameless_preview.click_playback_patch_lines("PST_PL_Voices/nameless"), ""])
    if state.get("package_nameless_preview"):
        tp2.extend([*nameless_preview.preview_component_lines("setup-PST_PL_Voices.tp2", response_component_index), ""])


def pronunciation_preview(line_id: str) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    state = state_snapshot()
    source_text = effective_polish_text(line, state)
    segments = line_synthesis_segments(line, source_text, state.get("tts_engine", "voxcpm2"))
    transformed = []
    applied_ids = []
    for segment in segments:
        speaker_id = segment.get("speaker_id", NARRATOR_PROFILE_ID)
        speech_text, rule_ids = apply_pronunciation_rules_with_ids(segment["text"], pronunciation_rules_for_speaker(state, speaker_id), speaker_id)
        transformed.append(speech_text)
        applied_ids.extend(rule_id for rule_id in rule_ids if rule_id not in applied_ids)
    tts_text = " ".join(filter(None, (clean_target_tts_text(segment) for segment in transformed)))
    return {"line_id": line_id, "source_text": source_text, "speech_text": tts_text, "applied_rules": applied_ids,
            "segments": [{"text": text, "speaker_id": segment.get("speaker_id", NARRATOR_PROFILE_ID)}
                         for text, segment in zip(transformed, segments)]}


@app.get("/api/dialogues/{line_id}/audio-candidates")
def get_audio_candidates(line_id: str) -> dict[str, Any]:
    if line_id not in LINE_BY_ID:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    if VOICE_CANDIDATE_DIR.is_symlink():
        return {"line_id": line_id, "candidates": []}
    directory = VOICE_CANDIDATE_DIR / line_id
    candidates = []
    if directory.is_dir():
        for record_path in directory.glob("*.json"):
            try:
                candidate_id = record_path.stem
                candidate = audio_candidate_record(line_id, candidate_id)
            except OSError:
                continue
            if candidate:
                candidates.append(candidate[0])
    candidates.sort(key=lambda item: item.get("created_at", ""))
    return {"line_id": line_id, "candidates": candidates}


@app.post("/api/dialogues/{line_id}/audio-candidates", status_code=201)
def create_audio_candidates(line_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    if state_snapshot().get("tts_engine") in DRAMA3_ENGINE_IDS:
        return create_drama3_candidates(line, payload)
    variants = payload.get("variants")
    if not isinstance(variants, list) or not 2 <= len(variants) <= 3:
        raise HTTPException(status_code=400, detail="Porównanie wymaga dwóch lub trzech wariantów.")
    if state_snapshot().get("tts_engine", "voxcpm2") != "voxcpm2":
        raise HTTPException(status_code=409, detail="Porównanie ustawień jest obecnie dostępne dla VoxCPM2.")
    normalized_variants = []
    for variant in variants:
        if not isinstance(variant, dict):
            raise HTTPException(status_code=400, detail="Nieprawidłowe ustawienia wariantu.")
        cfg = variant.get("cfg_value", 2.0)
        steps = variant.get("inference_timesteps")
        if isinstance(cfg, bool) or not isinstance(cfg, (int, float)) or not 1 <= cfg <= 3:
            raise HTTPException(status_code=400, detail="Siła CFG wariantu musi mieścić się w zakresie 1–3.")
        if steps is not None and (isinstance(steps, bool) or not isinstance(steps, int) or not 4 <= steps <= 50):
            raise HTTPException(status_code=400, detail="Liczba kroków wariantu musi mieścić się w zakresie 4–50.")
        normalized_variant = {"cfg_value": float(cfg)}
        if steps is not None:
            normalized_variant["inference_timesteps"] = steps
        normalized_variants.append(normalized_variant)
    candidate_directory = VOICE_CANDIDATE_DIR / line_id
    if candidate_directory.is_symlink():
        raise HTTPException(status_code=409, detail="Katalog porównawczych wariantów jest dowiązaniem symbolicznym.")
    line_count = sum(1 for item in candidate_directory.glob("*.json") if not item.is_symlink()) if candidate_directory.is_dir() else 0
    try:
        project_count, project_bytes = audio_candidate_usage()
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=500, detail="Nie udało się sprawdzić miejsca zajmowanego przez porównawcze warianty.") from error
    if line_count + len(normalized_variants) > MAX_AUDIO_CANDIDATES_PER_LINE:
        raise HTTPException(status_code=409, detail="Limit wariantów tej kwestii osiągnięto. Usuń starsze porównania audio.")
    if project_count + len(normalized_variants) > MAX_AUDIO_CANDIDATES or project_bytes >= MAX_AUDIO_CANDIDATE_BYTES:
        raise HTTPException(status_code=409, detail="Limit miejsca dla porównawczych wariantów osiągnięto. Usuń starsze porównania audio.")
    disk_root = VOICE_CANDIDATE_DIR.parent if VOICE_CANDIDATE_DIR.parent.exists() else VOICE_CANDIDATE_DIR.parent.parent
    if shutil.disk_usage(disk_root).free < 128 * 1024 * 1024 * len(normalized_variants):
        raise HTTPException(status_code=409, detail="Za mało wolnego miejsca na bezpieczne zapisanie porównawczych plików audio.")
    if not GENERATION_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Silnik audio jest zajęty. Spróbuj ponownie po zakończeniu bieżącej syntezy.")
    created = []
    try:
        model = load_selected_engine()
        if model.engine_id != "voxcpm2":
            raise HTTPException(status_code=409, detail="Przełącz silnik na VoxCPM2 przed porównaniem wariantów.")
        state = state_snapshot()
        segments = line_synthesis_segments(line, effective_polish_text(line, state), "voxcpm2")
        import numpy
        for variant in normalized_variants:
            audio_parts = []
            previous_speaker = None
            for segment in segments:
                speaker_id = segment.get("speaker_id", NARRATOR_PROFILE_ID)
                profile, reference_path, _ = profile_reference(speaker_id, state)
                if not profile or not reference_path:
                    raise HTTPException(status_code=400, detail=f"Brak próbki głosu dla {line.get('speaker_name', 'postaci')}.")
                prompt_path, prompt_transcript = hifi_prompt_reference(speaker_id, profile, state)
                direction = applicable_acting_direction(segment, state)
                controls = normalized_voice_controls({}, profile.get("controls"))
                instruction = " ".join(filter(None, (
                    acting_instruction(direction) if controls["mode"] == "controlled" else "",
                    segment.get("inline_instruction", "") if controls["mode"] == "controlled" else "",
                )))
                speech_text = speech_text_for_speaker(segment["text"], speaker_id, state)
                options = engine_generation_options("voxcpm2", model, speech_text, profile, reference_path, performance_instruction=instruction, prompt_path=prompt_path, prompt_transcript=prompt_transcript)
                options = {**options, **variant}
                with synthesis_reference(profile, reference_path) as normalized_reference:
                    options["reference_wav_path"] = str(normalized_reference)
                    if options.get("prompt_wav_path") == str(reference_path):
                        options["prompt_wav_path"] = str(normalized_reference)
                    audio = numpy.asarray(tracked_generate(model, "dialogue-candidate", options), dtype=numpy.float32).reshape(-1)
                if previous_speaker is not None and previous_speaker != speaker_id:
                    audio_parts.append(numpy.zeros(round(model.sample_rate * 0.18), dtype=numpy.float32))
                audio_parts.append(audio)
                previous_speaker = speaker_id
            combined = finish_generated_audio(numpy.concatenate(audio_parts), model.sample_rate)
            buffer = io.BytesIO()
            sf.write(buffer, combined, model.sample_rate, format="WAV", subtype="PCM_16")
            try:
                created.append(save_audio_candidate(line, buffer.getvalue(), {**variant, "engine_id": "voxcpm2"}, state))
            except ValueError as error:
                raise HTTPException(status_code=409, detail=str(error)) from error
        return {"line_id": line_id, "candidates": created, "active_audio_changed": False, "approved": line_id in state.get("approved_ids", [])}
    except HTTPException:
        discard_audio_candidates(created)
        raise
    except Exception as error:
        discard_audio_candidates(created)
        LOGGER.exception("Nie udało się utworzyć porównawczych wariantów audio dla STRREF %s.", line["strref"])
        raise HTTPException(status_code=500, detail=f"Nie udało się utworzyć wariantów audio: {error}") from error
    finally:
        GENERATION_LOCK.release()


def create_drama3_candidates(line: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    global DRAMA3_PILOT_ACTIVE
    seeds = payload.get("seeds", [123])
    if not isinstance(seeds, list) or not 1 <= len(seeds) <= 3 or any(
        isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2147483647 for seed in seeds
    ) or len(set(seeds)) != len(seeds):
        raise HTTPException(status_code=400, detail="Podaj od 1 do 3 różnych seedów z zakresu 0–2147483647.")
    if not GENERATION_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Silnik audio jest zajęty.")
    created = []
    try:
        with JOB_LOCK:
            DRAMA3_PILOT_CANCEL.clear()
            DRAMA3_PILOT_ACTIVE = True
        state = state_snapshot()
        model = load_selected_engine()
        if not isinstance(model, Drama3Adapter):
            raise HTTPException(status_code=409, detail="Zmień silnik na Drama 3.")
        for seed in seeds:
            if DRAMA3_PILOT_CANCEL.is_set():
                raise RuntimeError("Generowanie Drama 3 anulowano.")
            references = []
            started = perf_counter()
            audio = render_drama3_pilot(line, state, model, seed, DRAMA3_PILOT_CANCEL, references)
            buffer = io.BytesIO()
            sf.write(buffer, audio, model.sample_rate, format="WAV", subtype="PCM_16")
            variant = model.engine_id.rsplit("-", 1)[1]
            provenance = {"model_revision": DRAMA3_REVISION, "runtime_revision": DRAMA3_RUNTIME_REVISION,
                          "weights_sha256": DRAMA3_VARIANTS[variant]["sha256"],
                          "settings": normalize_drama3_settings(state.get("drama3_settings", {})),
                          "references": references, "elapsed_seconds": round(perf_counter() - started, 3)}
            created.append(save_audio_candidate(line, buffer.getvalue(), {"engine_id": model.engine_id, "seed": seed, "drama3_provenance": provenance}, state))
        return {"line_id": line["id"], "candidates": created, "active_audio_changed": False}
    except Exception as error:
        discard_audio_candidates(created)
        if isinstance(error, HTTPException):
            raise
        raise HTTPException(status_code=409, detail=f"Pilotaż Drama 3 nie powiódł się: {error}") from error
    finally:
        with JOB_LOCK:
            DRAMA3_PILOT_ACTIVE = False
            DRAMA3_PILOT_CANCEL.clear()
        GENERATION_LOCK.release()


@app.post("/api/drama3/pilot/cancel")
def cancel_drama3_pilot() -> dict[str, Any]:
    with JOB_LOCK:
        if not DRAMA3_PILOT_ACTIVE:
            raise HTTPException(status_code=409, detail="Brak aktywnego pilotażu Drama 3.")
        DRAMA3_PILOT_CANCEL.set()
    return {"status": "cancelling"}


def render_drama3_pilot(line: dict[str, Any], state: dict[str, Any], model: Drama3Adapter, seed: int,
                        cancel_event: threading.Event | None = None, references: list[dict[str, Any]] | None = None) -> Any:
    import numpy

    parts = []
    previous_speaker = None
    segments = line_synthesis_segments(line, effective_polish_text(line, state), model.engine_id)
    for segment in segments:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Generowanie Drama 3 anulowano.")
        speaker = segment.get("speaker_id", NARRATOR_PROFILE_ID)
        profile, reference, _ = profile_reference(speaker, state)
        if not profile or not reference:
            raise ValueError(f"Brak próbki dla {speaker}.")
        prompt, transcript = (drama3_reference(speaker, profile, state)
                              if model.engine_id in DRAMA3_ENGINE_IDS
                              else hifi_prompt_reference(speaker, profile, state))
        if references is not None:
            source = prompt or reference
            with source.open("rb") as stream:
                checksum = hashlib.file_digest(stream, "sha256").hexdigest()
            references.append({"speaker_id": speaker, "path": str(source.resolve()),
                               "sha256": checksum,
                               "transcript": transcript or profile.get("transcript", "")})
        with synthesis_reference(profile, reference) as normalized:
            speech_text = speech_text_for_speaker(segment["text"], speaker, state)
            direction = applicable_acting_direction(segment, state)
            if segment.get("inline_style") == "rozbawienie" or (direction and direction.get("delivery") == "laughing"):
                speech_text = "[laughs] " + speech_text
            options = engine_generation_options(
                model.engine_id, model, speech_text,
                {**profile, "drama3_settings": state.get("drama3_settings", {})}, normalized, prompt_path=prompt, prompt_transcript=transcript,
            )
            options = {**options, "options": {**options["options"], "seed": seed}}
            audio = numpy.asarray(tracked_generate(model, "dialogue-candidate", options, cancel_event=cancel_event), dtype=numpy.float32).reshape(-1)
        if audio.size < model.sample_rate * 0.1:
            raise ValueError("Drama 3 zwrócił zbyt krótkie audio.")
        if previous_speaker is not None and previous_speaker != speaker:
            parts.append(numpy.zeros(round(model.sample_rate * 0.18), dtype=numpy.float32))
        parts.append(audio)
        previous_speaker = speaker
    if not parts:
        raise ValueError("Brak tekstu do syntezy.")
    return finish_generated_audio(numpy.concatenate(parts), model.sample_rate)


@app.get("/api/dialogues/{line_id}/audio-candidates/{candidate_id}/audio")
def get_audio_candidate(line_id: str, candidate_id: str) -> FileResponse:
    candidate = audio_candidate_record(line_id, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Nie znaleziono kandydata audio.")
    return FileResponse(candidate[1], media_type="audio/wav", headers={"Cache-Control": "no-store"})


@app.post("/api/dialogues/{line_id}/audio-candidates/{candidate_id}/quality")
def check_candidate_quality(line_id: str, candidate_id: str) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    candidate = audio_candidate_record(line_id, candidate_id)
    if not line or not candidate:
        raise HTTPException(status_code=404, detail="Nie znaleziono kandydata.")
    runtime = _asr_runtime()
    if not runtime.status().get("ready"):
        raise HTTPException(status_code=409, detail="Zainstaluj lokalny model Whisper.")
    try:
        data = _read_bounded_quality_audio(candidate[1])
        recognized = runtime.transcribe(data)
        expected = _quality_expected_text(line, state_snapshot())
        return {"expected_text": expected, "recognized_text": recognized.get("text", ""),
                "comparison": compare_transcripts(expected, str(recognized.get("text", ""))),
                "waveform": analyze_audio(data), "informational_only": True}
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        raise HTTPException(status_code=422, detail=str(error)[:400]) from error


@app.delete("/api/dialogues/{line_id}/audio-candidates/{candidate_id}")
def delete_audio_candidate(line_id: str, candidate_id: str) -> dict[str, Any]:
    candidate = audio_candidate_record(line_id, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Nie znaleziono kandydata audio.")
    record_path = candidate[1].with_suffix(".json")
    try:
        candidate[1].unlink()
        record_path.unlink()
    except OSError as error:
        raise HTTPException(status_code=500, detail="Nie udało się usunąć plików porównawczego wariantu audio.") from error
    return {"deleted": candidate_id, "line_id": line_id}


@app.post("/api/dialogues/{line_id}/audio-candidates/{candidate_id}/promote")
def promote_audio_candidate(line_id: str, candidate_id: str) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    candidate = audio_candidate_record(line_id, candidate_id)
    if not line or not candidate:
        raise HTTPException(status_code=404, detail="Nie znaleziono kandydata audio.")
    if str(candidate[0].get("options", {}).get("engine_id", "")).startswith("drama3-"):
        state = state_snapshot()
        if line["strref"] in ORIGINAL_SOUNDS and line["strref"] not in state.get("replace_original_strrefs", []):
            raise HTTPException(status_code=409, detail="Najpierw jawnie zezwól na zastąpienie oryginalnego dubbingu.")
    if hashlib.sha256(candidate[1].read_bytes()).hexdigest() != candidate[0].get("sha256"):
        raise HTTPException(status_code=409, detail="Plik kandydata zmienił się lub jest uszkodzony. Utwórz nowy wariant.")
    if not GENERATION_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Silnik audio jest zajęty; nie można przełączyć aktywnego nagrania.")
    try:
        filename = audio_artifact_filename(line, {"format": "wav"}, variant=True)
        destination = audio_artifact_path(line, filename)
        if destination is None:
            raise HTTPException(status_code=500, detail="Nie udało się przygotować bezpiecznej ścieżki audio.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with STATE_LOCK:
            state = copy.deepcopy(STATE)
            signature = generation_signature(line, effective_polish_text(line, state), state)
            if candidate[0].get("generation_sha256") != signature:
                raise HTTPException(status_code=409, detail="Tekst lub ustawienia głosu zmieniły się od utworzenia wariantu. Wygeneruj nowe porównanie.")
            next_state = {**state, "approved_ids": [item for item in state.get("approved_ids", []) if item != line_id]}
            save_state(next_state)
            try:
                shutil.copyfile(candidate[1], destination)
                marker = update_audio_storage_marker(line, filename, {"format": "wav", "quality": "candidate", "sample_rate": "source"})
                marker["generation_sha256"] = signature
                engine = candidate[0].get("options", {}).get("engine_id")
                if engine in TTS_ENGINES:
                    revision = archive_model_audio(line, engine, destination, signature, effective_polish_text(line, state), candidate_id)
                    marker["model_audio"] = {"engine": engine, "revision": revision}
                else:
                    marker.pop("model_audio", None)
                write_audio_marker(line, marker)
            except Exception:
                destination.unlink(missing_ok=True)
                raise
        LINE_JOB_STATUS[line_id] = "generated"
        return {"line_id": line_id, "candidate_id": candidate_id, "active_audio_changed": True, "approved": False, "previous_audio_preserved": True}
    finally:
        GENERATION_LOCK.release()


@app.put("/api/voices/{speaker_id}/hifi-prompt")
def set_voice_hifi_prompt(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(404, "Nie znaleziono postaci.")
    sample_id = payload.get("sample_id")
    if not isinstance(sample_id, str):
        raise HTTPException(400, "Wybierz próbkę Hi‑Fi.")
    with JOB_LOCK:
        state = state_snapshot()
        try:
            validate_hifi_prompt_sample(speaker_id, sample_id, state)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        def assign(current: dict[str, Any]) -> dict[str, Any]:
            profile = current["voice_profiles"].get(speaker_id) or default_reference(speaker_id, current) or {"kind": "missing", "controls": project_default_voice_controls(speaker_id)}
            return {**current, "voice_profiles": {**current["voice_profiles"], speaker_id: {**profile, "hifi_prompt_sample_id": sample_id}}}
        update_state(assign)
    return voice_profile_view(speaker_id)


@app.put("/api/voices/{speaker_id}/settings")
def set_voice_settings(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    with JOB_LOCK:
        state = state_snapshot()
        profile = state["voice_profiles"].get(speaker_id) or default_reference(speaker_id) or {"kind": "missing", "transcript": "", "controls": project_default_voice_controls(speaker_id)}
        pronunciation_enabled = payload.get("pronunciation_enabled", profile.get("pronunciation_enabled", True))
        if not isinstance(pronunciation_enabled, bool):
            raise HTTPException(400, "Ustawienie słownika wymowy musi być wartością logiczną.")
        prompt_sample_id = payload.get("hifi_prompt_sample_id", profile.get("hifi_prompt_sample_id"))
        try:
            validate_hifi_prompt_sample(speaker_id, prompt_sample_id, state)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        controls = voice_controls_for_speaker(speaker_id, normalized_voice_controls(payload, profile.get("controls")))
        if payload.get("inference_steps_changed") is False:
            current_controls = normalized_voice_controls({}, profile.get("controls"))
            controls = {**controls, "inference_steps": current_controls["inference_steps"]}

        def update_controls(current: dict[str, Any]) -> dict[str, Any]:
            latest_profile = current["voice_profiles"].get(speaker_id) or profile
            return {
                **current,
                "voice_profiles": {
                    **current["voice_profiles"],
                    speaker_id: {**latest_profile, "controls": controls, "hifi_prompt_sample_id": prompt_sample_id, "pronunciation_enabled": pronunciation_enabled},
                },
            }

        update_state(update_controls)
    return voice_profile_view(speaker_id)


@app.post("/api/voices/{speaker_id}/samples")
def generate_voice_sample(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    text = str(payload.get("text", "")).strip()
    revoiced_strref = payload.get("revoiced_strref")
    catalog_strref = payload.get("catalog_strref")
    catalog_item = None
    if revoiced_strref is not None and catalog_strref is not None:
        raise HTTPException(status_code=400, detail="Wybierz jeden typ wpisu katalogu.")
    if revoiced_strref is not None:
        if isinstance(revoiced_strref, bool) or not isinstance(revoiced_strref, int):
            raise HTTPException(status_code=400, detail="Nieprawidłowy STRREF wpisu EN2.")
        catalogItem = _sigilCatalogItemForStrref(revoiced_strref)
        if catalogItem and _sigilCatalogIsNameOnly(catalogItem):
            raise HTTPException(status_code=409, detail="Nazwa przedmiotu, zaklęcia lub postaci nie jest kwestią do czytania.")
        if (
            revoiced_strref not in revoiced_source_strrefs(get_revoiced_coverage_report())
            and _sigilCatalogEn2ReadAloudItem(revoiced_strref) is None
        ):
            raise HTTPException(status_code=404, detail="Nie znaleziono wpisu PST Revoiced EE.")
    if catalog_strref is not None:
        if isinstance(catalog_strref, bool) or not isinstance(catalog_strref, int):
            raise HTTPException(status_code=400, detail="Nieprawidłowy STRREF wpisu katalogu.")
        catalog_item = _sigilCatalogGenerationItem(catalog_strref)
    if not text or len(text) > MAX_SAMPLE_TEXT:
        raise HTTPException(status_code=400, detail=f"Wpisz tekst próbki o długości do {MAX_SAMPLE_TEXT} znaków.")
    performanceInstruction = ""
    direction = None
    if catalog_strref is not None:
        direction = sigil_catalog_acting_direction(state_snapshot(), catalog_strref, speaker_id, text, catalog_item)
        performanceInstruction = acting_instruction(direction)
    preview = payload.get("preview") is True
    if preview and len(text) > MAX_PREVIEW_TEXT:
        raise HTTPException(status_code=400, detail=f"Szybki podgląd obsługuje maksymalnie {MAX_PREVIEW_TEXT} znaków.")
    profile, reference_path, _ = profile_reference(speaker_id)
    if not profile or not reference_path:
        raise HTTPException(status_code=400, detail="Wgraj czystą próbkę głosu WAV, OGG lub FLAC przed wygenerowaniem podglądu.")
    try:
        state = ensure_voice_transcript(speaker_id, state_snapshot())
        profile, reference_path, _ = profile_reference(speaker_id, state)
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    with JOB_LOCK:
        state = state_snapshot()
        latest_profile = state["voice_profiles"].get(speaker_id) or default_reference(speaker_id) or profile
        controls = voice_controls_for_speaker(speaker_id, normalized_voice_controls(payload, latest_profile.get("controls")))
        if payload.get("inference_steps_changed") is False:
            latest_controls = normalized_voice_controls({}, latest_profile.get("controls"))
            controls = {**controls, "inference_steps": latest_controls["inference_steps"]}

        def persist_controls(current: dict[str, Any]) -> dict[str, Any]:
            latest = current["voice_profiles"].get(speaker_id) or latest_profile
            return {
                **current,
                "voice_profiles": {
                    **current["voice_profiles"],
                    speaker_id: {**latest, "controls": controls},
                },
            }

        update_state(persist_controls)
    started_at = perf_counter()
    generation_lock_acquired = False
    try:
        with MODEL_TRANSITION_LOCK:
            with MODEL_STATE_LOCK:
                if MODEL_STATUS["status"] == "unloading":
                    raise HTTPException(status_code=409, detail="Model jest wyłączany. Spróbuj ponownie za chwilę.")
            generation_lock_acquired = GENERATION_LOCK.acquire(blocking=False)
            if not generation_lock_acquired:
                raise HTTPException(status_code=409, detail="Silnik audio jest zajęty. Spróbuj ponownie po zakończeniu bieżącej operacji.")
        try:
            model = load_selected_engine()
            current_profile = {**profile, "controls": controls, "drama3_settings": state_snapshot().get("drama3_settings", {})}
            with synthesis_reference(current_profile, reference_path) as wav_path:
                prompt_path, prompt_transcript = (drama3_reference(speaker_id, current_profile, state_snapshot())
                                                  if model.engine_id in DRAMA3_ENGINE_IDS
                                                  else hifi_prompt_reference(speaker_id, current_profile, state_snapshot()))
                speech_text = speech_text_for_speaker(text, speaker_id, state_snapshot())
                options = engine_generation_options(model.engine_id, model, speech_text, current_profile, wav_path, preview=preview, performance_instruction=performanceInstruction, prompt_path=prompt_path, prompt_transcript=prompt_transcript)
                audio = finish_generated_audio(tracked_generate(model, "sample", options), model.sample_rate)
        except HTTPException:
            raise
        except Exception as error:
            engine_id = getattr(locals().get("model"), "engine_id", state_snapshot().get("tts_engine", "voxcpm2"))
            raise HTTPException(status_code=500, detail=f"Nie udało się wygenerować próbki {TTS_ENGINES.get(engine_id, 'TTS')}: {error}") from error

        sample_id = uuid.uuid4().hex
        destination = VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav"
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.stem + ".tmp.wav")
        sf.write(temporary, audio, model.sample_rate, subtype="PCM_16", format="WAV")
        temporary.replace(destination)
        record_runtime_stats("sample", {"files": 1}, model.engine_id)
        sample = {"id": sample_id, "text": text, "language": "pl", "engine_id": model.engine_id, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"), "controls": controls, "preview": preview, "generation_seconds": round(perf_counter() - started_at, 1), **({"purpose": "revoiced-polish", "revoiced_strref": revoiced_strref} if revoiced_strref is not None else {}), **({"purpose": "sigil-catalog-polish", "sigil_catalog_strref": catalog_strref, "sigil_catalog_content_id": _sigilCatalogStateKey(catalog_item), "text_sha256": text_hash(text), **({"acting_direction": direction} if direction else {})} if catalog_strref is not None and catalog_item is not None else {})}
        def append_sample(state: dict[str, Any]) -> dict[str, Any]:
            return {
                **state,
                "voice_samples": {**state["voice_samples"], speaker_id: [*state["voice_samples"].get(speaker_id, []), sample]},
            }

        update_state(append_sample)
        return {**sample, "audio_url": f"/api/voices/{speaker_id}/samples/{sample_id}/audio"}
    finally:
        if generation_lock_acquired:
            GENERATION_LOCK.release()
        record_runtime_stats("sample", {"task_seconds": perf_counter() - started_at}, locals().get("model").engine_id if locals().get("model") else None)


@app.post("/api/voices/{speaker_id}/samples/design")
def design_voice_sample(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    description, text = validate_voice_design_request(speaker_id, payload)
    state = state_snapshot()
    profile = state["voice_profiles"].get(speaker_id) or default_reference(speaker_id, state) or {}
    controls = voice_controls_for_speaker(speaker_id, profile.get("controls", project_default_voice_controls(speaker_id, state)))
    started_at = perf_counter()
    destination: Path | None = None
    progress_id = begin_voice_design_progress()
    if not progress_id:
        raise HTTPException(status_code=409, detail="Projektowanie próbki głosu już trwa.")
    set_voice_design_progress(progress_id, "waiting", "Czekam na dostępność silnika audio…")
    try:
        use_omnivoice = state.get("tts_engine") == "omnivoice"
        temporary_engine = temporary_omnivoice_for_voice_design if use_omnivoice else temporary_voxcpm2_for_voice_design
        with temporary_engine(progress_id) as model:
            options = omnivoice_voice_design_options(description, text, controls) if use_omnivoice else voice_design_options(description, text, controls)
            audio = finish_generated_audio(tracked_generate(model, "sample", options), model.sample_rate)
            sample_id = uuid.uuid4().hex
            destination = VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav"
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(destination.stem + ".tmp.wav")
            try:
                sf.write(temporary, audio, model.sample_rate, subtype="PCM_16", format="WAV")
                temporary.replace(destination)
            except Exception:
                temporary.unlink(missing_ok=True)
                raise
            elapsed = perf_counter() - started_at
        sample = voice_design_sample_record(sample_id, description, text, controls, elapsed, "omnivoice" if use_omnivoice else "voxcpm2")
        update_state(lambda current: {
            **current,
            "voice_samples": {**current["voice_samples"], speaker_id: [*current["voice_samples"].get(speaker_id, []), sample]},
        })
        record_runtime_stats("sample", {"files": 1}, model.engine_id)
        set_voice_design_progress(progress_id, "complete", "Próbka utworzona; poprzedni stan silnika przywrócony.", active=False)
        return {**sample, "audio_url": f"/api/voices/{speaker_id}/samples/{sample_id}/audio"}
    except HTTPException:
        if destination:
            destination.unlink(missing_ok=True)
        set_voice_design_progress(progress_id, "error", "Nie udało się rozpocząć projektowania próbki.", active=False)
        raise
    except Exception as error:
        if destination:
            destination.unlink(missing_ok=True)
        LOGGER.exception("Nie udało się zaprojektować próbki głosu dla %s.", speaker_id)
        set_voice_design_progress(progress_id, "error", str(error), active=False)
        raise HTTPException(status_code=500, detail=f"Nie udało się zaprojektować próbki głosu VoxCPM2: {error}") from error
    finally:
        record_runtime_stats("sample", {"task_seconds": perf_counter() - started_at}, locals().get("model").engine_id if locals().get("model") else None)


def validate_voice_design_request(speaker_id: str, payload: dict[str, Any]) -> tuple[str, str]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    description, text = payload.get("description"), payload.get("text")
    if not isinstance(description, str) or not description.strip() or len(description.strip()) > MAX_VOICE_DESCRIPTION:
        raise HTTPException(status_code=400, detail=f"Wpisz angielski opis głosu o długości do {MAX_VOICE_DESCRIPTION} znaków.")
    if not isinstance(text, str) or not text.strip() or len(text.strip()) > MAX_SAMPLE_TEXT:
        raise HTTPException(status_code=400, detail=f"Wpisz polski tekst próbki o długości do {MAX_SAMPLE_TEXT} znaków.")
    return description.strip(), text.strip()


def voice_design_options(description: str, text: str, controls: dict[str, Any]) -> dict[str, Any]:
    return {
        "text": f"({description}){text}",
        "inference_timesteps": controls["inference_steps"],
        "cfg_value": controls["cfg_value"],
        "normalize": controls["normalize"],
        "retry_badcase": controls["retry_badcase"],
        "retry_badcase_max_times": controls["retry_badcase_max_times"],
        "retry_badcase_ratio_threshold": controls["retry_badcase_ratio_threshold"],
    }


def omnivoice_voice_design_options(description: str, text: str, controls: dict[str, Any]) -> dict[str, Any]:
    normalized_text = clean_omnivoice_text(text)
    if not normalized_text:
        raise HTTPException(status_code=400, detail="Wpisz tekst próbki do wypowiedzenia po polsku.")
    return {"text": normalized_text, "language": "pl", "instruction": description, "num_step": controls["inference_steps"], "speed": 1.0}


def voice_design_sample_record(sample_id: str, description: str, text: str, controls: dict[str, Any], elapsed: float, engine_id: str = "voxcpm2") -> dict[str, Any]:
    omnivoice = engine_id == "omnivoice"
    return {
        "id": sample_id, "text": text, "spoken_text": text, "description": description,
        "transcript": "", "transcript_verified": False, "language": "pl",
        "origin": "voice-design", "model_id": OMNIVOICE_REPOSITORY if omnivoice else "openbmb/VoxCPM2", "model_version": OMNIVOICE_REVISION if omnivoice else "2.0.3", "engine_id": engine_id,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "controls": controls, "preview": False, "generation_seconds": round(elapsed, 1),
    }


def begin_voice_design_progress() -> str | None:
    global VOICE_DESIGN_PROGRESS
    with VOICE_DESIGN_PROGRESS_LOCK:
        if VOICE_DESIGN_PROGRESS["active"]:
            return None
        progress_id = uuid.uuid4().hex
        VOICE_DESIGN_PROGRESS = {**VOICE_DESIGN_PROGRESS, "id": progress_id, "active": True, "stage": "waiting", "message": "", "updated_at": time()}
        return progress_id


def set_voice_design_progress(progress_id: str, stage: str, message: str, active: bool = True) -> None:
    global VOICE_DESIGN_PROGRESS
    with VOICE_DESIGN_PROGRESS_LOCK:
        if VOICE_DESIGN_PROGRESS.get("id") == progress_id:
            VOICE_DESIGN_PROGRESS = {**VOICE_DESIGN_PROGRESS, "active": active, "stage": stage, "message": message, "updated_at": time()}


def restore_voice_design_engine(previous_status: dict[str, Any], previous_engine: str, previous_loaded: bool, previous_model: Any) -> None:
    if previous_loaded:
        if TTS_MODEL is previous_model:
            return
        if TTS_MODEL is not None:
            set_model_status("unloading", engine_id="voxcpm2")
            release_tts_model()
        engine_id = previous_status.get("engine_id", previous_engine)
        set_model_status("loading", engine_id=engine_id, last_error=None)
        ({"reverb": load_reverb, "omnivoice": load_omnivoice}.get(engine_id, load_voxcpm))()
        return
    if TTS_MODEL is not None:
        set_model_status("unloading", engine_id="voxcpm2")
        release_tts_model()
    status = previous_status.get("status", "unloaded")
    status = status if status in {"unloaded", "error"} else "unloaded"
    set_model_status(status, engine_id=previous_status.get("engine_id", previous_engine), loaded_at=None, device=None, last_error=previous_status.get("last_error") if status == "error" else None)


def load_voxcpm_for_voice_design(progress_id: str, previous_status: dict[str, Any], previous_engine: str, previous_loaded: bool, previous_model: Any) -> Any:
    if previous_loaded and previous_status.get("engine_id") == "voxcpm2":
        return previous_model
    if TTS_MODEL is not None:
        set_voice_design_progress(progress_id, "unloading", "Zwalniam dotychczasowy silnik audio…")
        set_model_status("unloading", engine_id=previous_status.get("engine_id", previous_engine))
        release_tts_model()
    set_voice_design_progress(progress_id, "loading", "Wczytuję VoxCPM2 tymczasowo…")
    set_model_status("loading", engine_id="voxcpm2", last_error=None)
    return load_voxcpm()


@contextmanager
def temporary_voxcpm2_for_voice_design(progress_id: str) -> Iterator[Any]:
    job_locked = transition_locked = generation_locked = False
    previous_engine = state_snapshot().get("tts_engine", "voxcpm2")
    previous_status: dict[str, Any] = {}
    previous_model = None
    previous_loaded = False
    try:
        JOB_LOCK.acquire()
        job_locked = True
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie aktywnego generowania dialogów.")
        MODEL_TRANSITION_LOCK.acquire()
        transition_locked = True
        if not GENERATION_LOCK.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="Silnik audio jest zajęty. Spróbuj ponownie po zakończeniu bieżącej operacji.")
        generation_locked = True
        with MODEL_STATE_LOCK:
            previous_status = {**MODEL_STATUS}
        if previous_status.get("status") in {"loading", "unloading"}:
            raise HTTPException(status_code=409, detail="Poczekaj, aż bieżąca zmiana stanu modelu się zakończy.")
        previous_model = TTS_MODEL
        previous_loaded = previous_status.get("status") == "loaded" and previous_model is not None
        JOB_LOCK.release()
        job_locked = False
        model = load_voxcpm_for_voice_design(progress_id, previous_status, previous_engine, previous_loaded, previous_model)
        set_voice_design_progress(progress_id, "generating", "Projektuję próbkę głosu z opisu…")
        yield model
    finally:
        try:
            if generation_locked and transition_locked and previous_status:
                set_voice_design_progress(progress_id, "restoring", "Przywracam poprzedni stan silnika…")
                restore_voice_design_engine(previous_status, previous_engine, previous_loaded, previous_model)
        except Exception as error:
            LOGGER.exception("Nie udało się przywrócić poprzedniego stanu silnika po projektowaniu głosu.")
            set_model_status("error", engine_id=previous_status.get("engine_id", previous_engine), loaded_at=None, device=None, last_error=str(error))
            raise RuntimeError("Nie udało się przywrócić poprzedniego stanu silnika po projektowaniu głosu.") from error
        finally:
            if generation_locked:
                GENERATION_LOCK.release()
            if transition_locked:
                MODEL_TRANSITION_LOCK.release()
            if job_locked:
                JOB_LOCK.release()


@contextmanager
def temporary_omnivoice_for_voice_design(progress_id: str) -> Iterator[Any]:
    job_locked = transition_locked = generation_locked = False
    previous_engine = state_snapshot().get("tts_engine", "voxcpm2")
    previous_status: dict[str, Any] = {}
    previous_model = None
    previous_loaded = False
    try:
        JOB_LOCK.acquire()
        job_locked = True
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie aktywnego generowania dialogów.")
        MODEL_TRANSITION_LOCK.acquire()
        transition_locked = True
        if not GENERATION_LOCK.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="Silnik audio jest zajęty. Spróbuj ponownie po zakończeniu bieżącej operacji.")
        generation_locked = True
        with MODEL_STATE_LOCK:
            previous_status = {**MODEL_STATUS}
        if previous_status.get("status") in {"loading", "unloading"}:
            raise HTTPException(status_code=409, detail="Poczekaj, aż bieżąca zmiana stanu modelu się zakończy.")
        previous_model = TTS_MODEL
        previous_loaded = previous_status.get("status") == "loaded" and previous_model is not None
        JOB_LOCK.release()
        job_locked = False
        if previous_loaded and previous_status.get("engine_id") == "omnivoice":
            model = previous_model
        else:
            if TTS_MODEL is not None:
                set_model_status("unloading", engine_id=previous_status.get("engine_id", previous_engine))
                release_tts_model()
            set_voice_design_progress(progress_id, "loading", "Wczytuję OmniVoice tymczasowo…")
            set_model_status("loading", engine_id="omnivoice", last_error=None)
            model = load_omnivoice()
        set_voice_design_progress(progress_id, "generating", "Projektuję próbkę głosu przez OmniVoice…")
        yield model
    finally:
        try:
            if generation_locked and transition_locked and previous_status:
                set_voice_design_progress(progress_id, "restoring", "Przywracam poprzedni stan silnika…")
                restore_voice_design_engine(previous_status, previous_engine, previous_loaded, previous_model)
        except Exception as error:
            LOGGER.exception("Nie udało się przywrócić poprzedniego silnika po projektowaniu przez OmniVoice.")
            set_model_status("error", engine_id=previous_status.get("engine_id", previous_engine), loaded_at=None, device=None, last_error=str(error))
            raise RuntimeError("Nie udało się przywrócić poprzedniego stanu silnika po projektowaniu głosu.") from error
        finally:
            if generation_locked:
                GENERATION_LOCK.release()
            if transition_locked:
                MODEL_TRANSITION_LOCK.release()
            if job_locked:
                JOB_LOCK.release()


@app.get("/api/voice-design/status")
def voice_design_status() -> dict[str, Any]:
    with VOICE_DESIGN_PROGRESS_LOCK:
        return {**VOICE_DESIGN_PROGRESS}


@app.put("/api/voices/{speaker_id}/samples/{sample_id}/transcript")
def confirm_voice_sample_transcript(speaker_id: str, sample_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    transcript = payload.get("transcript")
    language = reference_language(payload, "en")
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    if not isinstance(transcript, str) or not transcript.strip() or len(transcript.strip()) > 4000:
        raise HTTPException(status_code=400, detail="Wpisz dokładną transkrypcję próbki (maksymalnie 4000 znaków).")

    def update_transcript(current: dict[str, Any]) -> dict[str, Any]:
        samples = current["voice_samples"].get(speaker_id, [])
        if not any(sample["id"] == sample_id for sample in samples):
            raise HTTPException(status_code=404, detail="Nie znaleziono próbki głosu.")
        updated_samples = []
        for sample in samples:
            if sample["id"] != sample_id:
                updated_samples.append(sample)
            elif sample.get("origin") == "voice-design":
                updated_samples.append({**sample, "transcript": transcript.strip(), "transcript_verified": True})
            elif sample.get("source_kind") == "models/voices" or sample.get("origin") == "external":
                updated_samples.append({**sample, "text": transcript.strip(), "transcript": transcript.strip(), "language": language, "transcript_verified": True})
            else:
                updated_samples.append(sample)
        target = next(sample for sample in updated_samples if sample["id"] == sample_id)
        if target.get("origin") != "voice-design" and target.get("source_kind") != "models/voices" and target.get("origin") != "external":
            raise HTTPException(status_code=400, detail="Nie można zmienić transkrypcji tej próbki.")
        profiles = {
            profile_speaker_id: {**profile, "transcript": transcript.strip(), **({"reference_language": language} if target.get("source_kind") == "models/voices" else {})}
            if profile.get("source_sample_id") == sample_id
            and (
                profile.get("source_sample_speaker_id") == speaker_id
                or (profile.get("source_sample_speaker_id") is None and profile_speaker_id == speaker_id)
            )
            else {**profile, "hifi_prompt_sample_id": None} if profile_speaker_id == speaker_id and profile.get("hifi_prompt_sample_id") == sample_id else profile
            for profile_speaker_id, profile in current["voice_profiles"].items()
        }
        return {
            **current,
            "voice_profiles": profiles,
            "voice_samples": {**current["voice_samples"], speaker_id: updated_samples},
        }

    update_state(update_transcript)
    return {"speaker_id": speaker_id, "sample_id": sample_id, "transcript": transcript.strip(), "language": language, "transcript_verified": True}


SAMPLE_TRANSCRIPTION_LOCK = threading.Lock()


@app.post("/api/voices/{speaker_id}/samples/{sample_id}/transcript/suggest")
def suggest_voice_sample_transcript(speaker_id: str, sample_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    sample = next((item for item in state_snapshot()["voice_samples"].get(speaker_id, []) if item["id"] == sample_id), None)
    if not sample:
        raise HTTPException(status_code=404, detail="Nie znaleziono próbki głosu.")
    language = reference_language({"reference_language": payload.get("language", sample.get("language", "en"))})
    root = VOICE_SAMPLE_DIR.resolve()
    folder = root / speaker_id
    path = folder / f"{sample_id}.wav"
    if folder.is_symlink() or path.is_symlink() or folder.resolve().parent != root or path.resolve().parent != folder.resolve() or not path.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono pliku próbki.")
    runtime = _asr_runtime()
    if not runtime.status().get("ready"):
        raise HTTPException(status_code=409, detail="Zainstaluj lokalny model Whisper w zakładce Modele lokalne.")
    if not SAMPLE_TRANSCRIPTION_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Trwa już transkrypcja próbki. Spróbuj po jej zakończeniu.")
    try:
        audio = sample_transcription_audio(path)
        result = runtime.transcribe(audio, language=language)
    except OverflowError as error:
        raise HTTPException(status_code=413, detail="Próbka przekracza limit rozmiaru lub długości transkrypcji.") from error
    except (OSError, ValueError, RuntimeError) as error:
        LOGGER.exception("Nie udało się rozpoznać próbki %s.", sample_id)
        raise HTTPException(status_code=422, detail="Nie udało się rozpoznać próbki lokalnym Whisper.") from error
    finally:
        SAMPLE_TRANSCRIPTION_LOCK.release()
    text = str(result.get("text", "")).strip()
    if not text or len(text) > 4000:
        raise HTTPException(status_code=422, detail="Whisper nie zwrócił transkrypcji w obsługiwanym rozmiarze.")
    return {"text": text, "language": language, "confirmed": False, "source": "local-whisper"}


def sample_transcription_audio(path: Path) -> bytes:
    """Prepare bounded mono audio for Whisper, including longer library imports."""
    if path.stat().st_size > MAX_UPLOAD_BYTES:
        raise OverflowError("Próbka przekracza 50 MB.")
    with sf.SoundFile(path) as source:
        if not 8000 <= source.samplerate <= 96000 or not 1 <= source.channels <= 2 or source.frames <= 0:
            raise ValueError("Nieprawidłowy format próbki.")
        if source.frames / source.samplerate > 480:
            raise OverflowError("Próbka przekracza 8 minut.")
        import numpy as np
        audio = source.read(dtype="float32", always_2d=True).mean(axis=1)
        rate = source.samplerate
    if not np.isfinite(audio).all():
        raise ValueError("Próbka zawiera nieprawidłowe wartości audio.")
    if rate != 16000:
        from scipy.signal import resample_poly
        divisor = math.gcd(rate, 16000)
        audio = resample_poly(audio, 16000 // divisor, rate // divisor)
    output = io.BytesIO()
    sf.write(output, audio, 16000, format="WAV", subtype="PCM_16")
    return output.getvalue()


@app.post("/api/voices/{speaker_id}/transcript/suggest")
def suggest_voice_reference_transcript(speaker_id: str) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    profile, reference_path, _ = profile_reference(speaker_id)
    if not profile or not reference_path or not reference_path.is_file():
        raise HTTPException(status_code=404, detail="Najpierw wybierz plik referencyjny dla tej postaci.")
    if profile.get("reference_language", "pl") != "pl":
        raise HTTPException(status_code=409, detail="Wybierz polski język próbki lub wpisz transkrypcję ręcznie.")
    runtime = _asr_runtime()
    if not runtime.status().get("ready"):
        raise HTTPException(status_code=409, detail="Zainstaluj lokalny model Whisper w zakładce Modele lokalne.")
    if not SAMPLE_TRANSCRIPTION_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Trwa już transkrypcja próbki. Spróbuj po jej zakończeniu.")
    try:
        with synthesis_reference(profile, reference_path) as audio_path:
            reference_audio = sample_transcription_audio(audio_path)
        suggestion = runtime.transcribe(reference_audio, language="pl")
    except OverflowError as error:
        raise HTTPException(status_code=413, detail="Próbka przekracza 50 MB lub 8 minut. Wytnij krótszy fragment.") from error
    except Exception as error:
        LOGGER.exception("Whisper nie rozpoznał próbki referencyjnej postaci %s.", speaker_id)
        raise HTTPException(status_code=500, detail=f"Nie udało się rozpoznać próbki lokalnym Whisper: {error}") from error
    finally:
        SAMPLE_TRANSCRIPTION_LOCK.release()
    text = str(suggestion.get("text", "")).strip()
    if not text or len(text) > 4000:
        raise HTTPException(status_code=422, detail="Whisper nie rozpoznał słów w próbce. Wpisz transkrypcję ręcznie.")
    return {"speaker_id": speaker_id, "text": text, "language": "pl", "confirmed": False, "source": "local-whisper"}


def ensure_voice_transcript(speaker_id: str, state: dict[str, Any]) -> dict[str, Any]:
    profile, path, transcript = profile_reference(speaker_id, state)
    if not profile or not path:
        raise RuntimeError(f"Brak próbki głosu: {speaker_id}.")
    if str(transcript or "").strip():
        return state
    language = profile.get("reference_language", "pl")
    runtime = _asr_runtime()
    if not runtime.status().get("ready"):
        raise RuntimeError("Brak lokalnego Whispera. Zainstaluj model ASR lub wpisz transkrypcję próbki: " + speaker_id)
    # Whisper uses the same GPU. Release TTS before loading ASR; the ASR runtime
    # acquires GENERATION_LOCK itself during transcription.
    if not GENERATION_LOCK.acquire(blocking=False):
        raise RuntimeError("Silnik audio jest zajęty. Poczekaj na zakończenie operacji.")
    try:
        if TTS_MODEL is not None:
            set_model_status("unloading", engine_id=TTS_MODEL.engine_id)
            release_tts_model()
            set_model_status("unloaded", engine_id=state.get("tts_engine", "voxcpm2"), loaded_at=None, device=None)
    finally:
        GENERATION_LOCK.release()
    with synthesis_reference(profile, path) as audio_path:
        try:
            audio = audio_path.read_bytes() if audio_path.stat().st_size <= hybrid_dubbing.MAX_SOURCE_AUDIO_BYTES else sample_transcription_audio(audio_path)
        except OverflowError as error:
            raise RuntimeError("Próbka przekracza 50 MB lub 8 minut: " + speaker_id) from error
        result = runtime.transcribe(audio, language=language)
    text = str(result.get("text", "")).strip()
    if not text or len(text) > 4000:
        raise RuntimeError("Whisper nie zwrócił poprawnej transkrypcji próbki: " + speaker_id)

    def persist(current: dict[str, Any]) -> dict[str, Any]:
        latest, latest_path, latest_text = profile_reference(speaker_id, current)
        if not latest or latest_path != path or (latest_text or "").strip() or latest.get("kind") != profile.get("kind") or latest.get("game_resref") != profile.get("game_resref"):
            raise RuntimeError("Próbka zmieniła się podczas transkrypcji: " + speaker_id)
        return {**current, "voice_profiles": {**current["voice_profiles"], speaker_id: {**latest, "transcript": text}}}

    return update_state(persist)


_audio_review_service = AudioReviewService(
    AudioReviewDependencies(
        line_by_id=lambda: LINE_BY_ID,
        lines=lambda: LINES,
        lines_by_character=lambda: LINES_BY_CHARACTER,
        state_snapshot=lambda: state_snapshot(),
        update_state=lambda transform: update_state(transform),
        job_lock=lambda: JOB_LOCK,
        line_job_status=lambda: LINE_JOB_STATUS,
        has_saved_audio=lambda line, state: has_saved_generated_audio(line, state),
        legacy_model_audio=lambda line, engine, state: legacy_model_audio(line, engine, state),
        review_model_audio=lambda line, approved, state: review_model_audio(line, approved, state),
        jobs_lock=lambda: REVIEW_BULK_JOBS_LOCK,
        jobs=lambda: REVIEW_BULK_JOBS,
        executor=lambda: REVIEW_BULK_EXECUTOR,
        history_limit=REVIEW_BULK_JOB_HISTORY_LIMIT,
        logger=LOGGER,
    )
)
review_bulk_candidate_lines = _audio_review_service.candidate_lines
perform_bulk_audio_review = _audio_review_service.perform_bulk_review
start_review_bulk_job = _audio_review_service.start_bulk_job
run_review_bulk_job = _audio_review_service.run_bulk_job
update_review_bulk_job = _audio_review_service.update_job
_review_bulk_job_snapshot = _audio_review_service.job_snapshot

@app.post("/api/generation")
def start_generation(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    with LOCAL_MODEL_OPERATION_LOCK:
        if LOCAL_MODEL_INSTALL_MANAGER.snapshot().get("status") in ACTIVE_INSTALL_STATES:
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji modelu przed generowaniem.")
        return _start_generation(payload)


def _start_generation(payload: dict[str, Any]) -> dict[str, Any]:
    with JOB_LOCK:
        with MODEL_STATE_LOCK:
            if MODEL_STATUS["status"] == "unloading":
                raise HTTPException(status_code=409, detail="Model jest wyłączany. Spróbuj ponownie za chwilę.")
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Generowanie, konwersja lub kompilacja już trwa.")
        requested_ids = payload.get("ids")
        state = state_snapshot()
        if requested_ids is None or requested_ids == []:
            requested_ids = state["selected_ids"]
        if not isinstance(requested_ids, list) or not requested_ids:
            raise HTTPException(status_code=400, detail="Zaznacz przynajmniej jedną kwestię do wygenerowania.")
        if any(line_id not in LINE_BY_ID for line_id in requested_ids):
            raise HTTPException(status_code=400, detail="Lista zawiera nieznany identyfikator dialogu.")
        excluded = excluded_strrefs(state)
        eligible = [
            {**LINE_BY_ID[line_id], "polish_text": effective_polish_text(LINE_BY_ID[line_id], state)}
            for line_id in dict.fromkeys(requested_ids)
            if LINE_BY_ID[line_id]["strref"] not in excluded
            and has_polish_text(effective_polish_text(LINE_BY_ID[line_id], state))
            and not is_silent_strref(LINE_BY_ID[line_id], state)
        ]
        if not eligible:
            if any(LINE_BY_ID[line_id]["strref"] in ORIGINAL_SOUNDS and LINE_BY_ID[line_id]["strref"] not in {int(value) for value in state.get("replace_original_strrefs", [])} for line_id in requested_ids):
                raise HTTPException(status_code=400, detail="Wybrane kwestie mają oryginalny polski dubbing. Odsłuchaj go albo jawnie zezwól na zastąpienie AI.")
            raise HTTPException(status_code=400, detail="Wybrane kwestie nie mają polskiego tekstu.")

        required_speakers = {
            segment.get("speaker_id", NARRATOR_PROFILE_ID)
            for line in eligible
            for segment in line_voice_segments(line, line["polish_text"])
        }
        unavailable = [speaker_id for speaker_id in sorted(required_speakers) if not profile_reference(speaker_id, state)[1]]
        if unavailable:
            names = ["narratora" if speaker_id == NARRATOR_PROFILE_ID else CHARACTER_BY_ID[speaker_id]["speaker_name"] for speaker_id in unavailable]
            raise HTTPException(status_code=400, detail="Brakuje próbek głosu dla: " + ", ".join(names) + ". Ustaw profil w zakładce Ustawienia głosów.")
        job_id = uuid.uuid4().hex
        JOBS[job_id] = {"id": job_id, "state": "queued", "total": len(eligible), "completed": 0, "failed": 0, "current": None, "errors": [], "started_at": time(), "total_tokens": None, "completed_tokens": 0}
        cancel_event = threading.Event()
        CANCEL_EVENTS[job_id] = cancel_event
        for line in eligible:
            LINE_JOB_STATUS[line["id"]] = "queued"
        threading.Thread(target=run_generation, args=(job_id, eligible, state, cancel_event), daemon=True).start()
    return {"job_id": job_id, "total": len(eligible)}


@app.get("/api/generation/active")
def active_generation_status() -> dict[str, Any]:
    with JOB_LOCK:
        active_job = next(
            (job for job in JOBS.values() if job["state"] in ACTIVE_GENERATION_STATES),
            None,
        )
        job_snapshot = copy.deepcopy(active_job) if active_job else None
    if not job_snapshot:
        return {"job": None}
    progress = generation_progress(job_snapshot)
    log_live_generation_rate(progress)
    return {"job": progress}


@app.get("/api/generation/{job_id}")
def generation_status(job_id: str) -> dict[str, Any]:
    with JOB_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania.")
        progress = generation_progress(copy.deepcopy(job))
    log_live_generation_rate(progress)
    return progress


@app.post("/api/generation/{job_id}/cancel")
def cancel_generation(job_id: str) -> dict[str, Any]:
    with JOB_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania generowania.")
        current_state = job["state"]
        if current_state in TERMINAL_GENERATION_STATES:
            return {"accepted": False, "state": current_state}
        cancel_event = CANCEL_EVENTS.get(job_id)
        if cancel_event is None:
            raise HTTPException(status_code=409, detail="Nie można teraz przerwać tego zadania.")
        cancel_event.set()
        JOBS[job_id] = {**job, "state": "cancelling", "cancel_requested_at": time()}
        _persist_sigil_generation_job_locked(job_id)
    LOGGER.info("Generowanie %s: przyjęto żądanie przerwania.", job_id)
    return {"accepted": True, "state": "cancelling"}


@app.get("/api/server/logs")
def server_logs(request: Request, limit: int = Query(default=50, ge=1, le=100)) -> JSONResponse:
    try:
        host = urlsplit(f"http://{request.headers.get('host', '')}").hostname
    except ValueError:
        host = None
    client_host = request.client.host if request.client else ""
    try:
        is_loopback_client = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        is_loopback_client = False
    if host not in LOCAL_HOSTNAMES or not is_loopback_client:
        raise HTTPException(status_code=403, detail="Podgląd logów jest dostępny tylko lokalnie.")
    return JSONResponse(
        content={"entries": SERVER_LOG_BUFFER.snapshot(limit)},
        headers={"Cache-Control": "no-store"},
    )


def set_model_status(status: str, **values: Any) -> None:
    global MODEL_STATUS
    now = time()
    with MODEL_STATE_LOCK:
        progress = {}
        if status == "loading" and MODEL_STATUS.get("status") != "loading":
            progress = {
                "load_progress": 0, "load_stage": "Przygotowanie modelu",
                "load_started_at": now, "load_progress_updated_at": now,
                "load_process_state": "starting", "load_process_state_since_at": now,
            }
        elif status == "loading":
            progress = {"load_progress_updated_at": now}
            next_process_state = values.get("load_process_state", MODEL_STATUS.get("load_process_state"))
            if next_process_state != MODEL_STATUS.get("load_process_state"):
                progress["load_process_state_since_at"] = now
        elif status == "loaded":
            progress = {
                "load_progress": 100, "load_stage": "Model gotowy",
                "load_started_at": None, "load_progress_updated_at": None,
                "load_process_state": None, "load_process_state_since_at": None,
            }
        elif status in {"error", "unloaded", "unloading"}:
            progress = {
                "load_progress": None, "load_stage": None,
                "load_started_at": None, "load_progress_updated_at": None,
                "load_process_state": None, "load_process_state_since_at": None,
            }
        MODEL_STATUS = {**MODEL_STATUS, **progress, **values, "status": status}


def model_loading_stage(percent: int, stage: str, process_state: str | None = None) -> None:
    state = process_state or (
        "responsive" if percent >= 100 else
        "waiting_api" if "comfyui" in stage.casefold() and "api" in stage.casefold() else
        "checking" if "sprawdz" in stage.casefold() or "weryfik" in stage.casefold() else
        "working"
    )
    set_model_status("loading", load_progress=percent, load_stage=stage,
                     load_process_state=state)


def record_runtime_stats(category: str, updates: dict[str, int | float], engine_id: str | None = None) -> None:
    global RUNTIME_STATS, SESSION_STATS, ENGINE_STATS, ENGINE_SESSION_STATS
    prefix = category + "_"
    with RUNTIME_STATS_LOCK:
        deltas = {prefix + key: value for key, value in updates.items()}
        RUNTIME_STATS = {
            **RUNTIME_STATS,
            **{key: RUNTIME_STATS.get(key, 0) + value for key, value in deltas.items()},
        }
        SESSION_STATS = {
            **SESSION_STATS,
            **{key: SESSION_STATS.get(key, 0) + value for key, value in deltas.items()},
        }
        if engine_id in TTS_ENGINES:
            previous = ENGINE_STATS.get(engine_id, {})
            session = ENGINE_SESSION_STATS.get(engine_id, {})
            ENGINE_STATS = {**ENGINE_STATS, engine_id: {**previous, **{key: previous.get(key, 0) + value for key, value in deltas.items()}}}
            ENGINE_SESSION_STATS = {**ENGINE_SESSION_STATS, engine_id: {**session, **{key: session.get(key, 0) + value for key, value in deltas.items()}}}
            try:
                ENGINE_STATS_PATH.parent.mkdir(parents=True, exist_ok=True)
                engine_tmp = ENGINE_STATS_PATH.with_suffix(".tmp")
                engine_tmp.write_text(json.dumps(ENGINE_STATS, ensure_ascii=False, indent=2), encoding="utf-8")
                engine_tmp.replace(ENGINE_STATS_PATH)
            except OSError as error:
                LOGGER.error("Nie można zapisać statystyk silnika: %s", error)
        temporary_path = RUNTIME_STATS_PATH.with_suffix(".tmp")
        try:
            RUNTIME_STATS_PATH.parent.mkdir(parents=True, exist_ok=True)
            temporary_path.write_text(json.dumps(RUNTIME_STATS, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary_path.replace(RUNTIME_STATS_PATH)
        except OSError as error:
            LOGGER.error("Nie udało się zapisać statystyk generowania: %s", error)
        if "seconds" in updates:
            set_model_status(MODEL_STATUS["status"], last_inference_seconds=round(float(updates["seconds"]), 2), last_inference_category=category)


def tracked_generate(
    model: Any,
    category: str,
    options: dict[str, Any],
    job_id: str | None = None,
    cancel_event: threading.Event | None = None,
) -> Any:
    started_at = perf_counter()
    try:
        if category == "dialogue" and job_id:
            capture = GenerationProgressCapture(job_id, sys.stderr)
            with redirect_stderr(capture):
                audio = model.generate(cancel_event=cancel_event, **options) if isinstance(model, (OmniVoiceAdapter, Drama3Adapter, Drama3W4A8Adapter)) else model.generate(**options)
        else:
            audio = model.generate(cancel_event=cancel_event, **options) if cancel_event is not None and isinstance(model, (OmniVoiceAdapter, Drama3Adapter, Drama3W4A8Adapter)) else model.generate(**options)
    except Exception as error:
        record_runtime_stats(category, {"seconds": perf_counter() - started_at, "calls": 1, "failures": 1}, getattr(model, "engine_id", None))
        if isinstance(model, OmniVoiceAdapter) and not model.loaded:
            release_tts_model()
            cancelled = cancel_event is not None and cancel_event.is_set()
            set_model_status(
                "unloaded" if cancelled else "error",
                engine_id="omnivoice",
                loaded_at=None,
                device=None,
                last_error=None if cancelled else str(error),
            )
        raise
    audio_seconds = len(audio) / float(model.sample_rate)
    record_runtime_stats(category, {"seconds": perf_counter() - started_at, "audio_seconds": audio_seconds, "calls": 1}, getattr(model, "engine_id", None))
    return audio


def finish_generated_audio(audio: Any, sample_rate: int) -> Any:
    import numpy

    samples = numpy.asarray(audio, dtype=numpy.float32).reshape(-1)
    minimum_samples = max(1, round(sample_rate * 0.1))
    if samples.size < minimum_samples:
        raise RuntimeError("Silnik zwrócił pusty lub zbyt krótki plik audio (poniżej 0,1 s).")
    fade_samples = min(max(1, round(sample_rate * 0.02)), samples.size)
    fade = numpy.linspace(1.0, 0.0, fade_samples, endpoint=True, dtype=numpy.float32)
    tail_silence = numpy.zeros(round(sample_rate * 0.22), dtype=numpy.float32)
    return numpy.concatenate((samples[:-fade_samples], samples[-fade_samples:] * fade, tail_silence))


def summarize_engine_stats(values: dict[str, Any]) -> dict[str, Any]:
    inference = values.get("dialogue_seconds", 0) + values.get("sample_seconds", 0)
    audio = values.get("dialogue_audio_seconds", 0) + values.get("sample_audio_seconds", 0)
    return {
        "measured": bool(values),
        "dialogue_files": values.get("dialogue_files", 0), "sample_files": values.get("sample_files", 0),
        "failures": values.get("dialogue_failures", 0) + values.get("sample_failures", 0),
        "inference_seconds": inference, "audio_seconds": audio,
        "task_seconds": values.get("dialogue_task_seconds", 0) + values.get("sample_task_seconds", 0),
        "real_time_factor": inference / audio if audio else None,
        "scope": "od rozpoczęcia pomiaru dla silnika",
    }


def runtime_snapshot() -> dict[str, Any]:
    global GPU_STATS_CACHE, GPU_STATS_CACHE_AT
    now = time()
    with MODEL_STATE_LOCK:
        model = {**MODEL_STATUS}
    loading = model.get("status") == "loading"
    updated_at = model.get("load_progress_updated_at")
    started_at = model.get("load_started_at")
    process_state_since = model.get("load_process_state_since_at")
    heartbeat_age = max(0, int(now - updated_at)) if loading and updated_at is not None else None
    process_state_age = max(0, int(now - process_state_since)) if loading and process_state_since is not None else None
    model["load_progress_age_seconds"] = heartbeat_age
    model["load_elapsed_seconds"] = max(0, int(now - started_at)) if loading and started_at is not None else None
    model["load_process_state_age_seconds"] = process_state_age
    monitored_engine = model.get("engine_id") in MODEL_LOAD_MONITORED_ENGINES
    model["load_stalled"] = bool(
        loading and monitored_engine and heartbeat_age is not None
        and heartbeat_age >= MODEL_LOAD_STALL_THRESHOLD_SECONDS
    )
    model["load_waiting_api_too_long"] = bool(
        loading and monitored_engine and model.get("load_process_state") == "waiting_api"
        and process_state_age is not None and process_state_age >= MODEL_LOAD_API_WAIT_WARNING_SECONDS
    )
    model.pop("load_started_at", None)
    model.pop("load_progress_updated_at", None)
    model.pop("load_process_state_since_at", None)
    selected_engine = state_snapshot().get("tts_engine", "voxcpm2")
    gpu = runtime_gpu_snapshot(model.get("status") == "loaded" and selected_engine in {"voxcpm2", "reverb"})
    if model.get("status") == "loaded" and selected_engine not in {"voxcpm2", "reverb"}:
        gpu = external_gpu_snapshot()
    with RUNTIME_STATS_LOCK:
        totals = {**RUNTIME_STATS}
        session = {**SESSION_STATS}
        engine_totals = dict(ENGINE_STATS.get(selected_engine, {}))
        engine_session = dict(ENGINE_SESSION_STATS.get(selected_engine, {}))
    inference_seconds = totals["dialogue_seconds"] + totals["sample_seconds"]
    audio_seconds = totals["dialogue_audio_seconds"] + totals["sample_audio_seconds"]
    task_seconds = totals["dialogue_task_seconds"] + totals["sample_task_seconds"]
    session_inference_seconds = session["dialogue_seconds"] + session["sample_seconds"]
    session_audio_seconds = session["dialogue_audio_seconds"] + session["sample_audio_seconds"]
    session_task_seconds = session["dialogue_task_seconds"] + session["sample_task_seconds"]
    try:
        version = VERSION_PATH.read_text(encoding="utf-8").strip()
    except OSError as error:
        LOGGER.error("Nie można odczytać wersji aplikacji %s: %s", VERSION_PATH, error)
        version = "nieznana"
    return {
        "version": version,
        "capabilities": {"generation_recovery": True},
        "selected_engine": selected_engine,
        "server_uptime_seconds": max(0, now - APP_STARTED_AT),
        "model": {**model, "uptime_seconds": max(0, now - model["loaded_at"]) if model.get("status") == "loaded" and model.get("loaded_at") else 0},
        "gpu": gpu,
        "engine_synthesis": summarize_engine_stats(engine_totals),
        "engine_session_synthesis": summarize_engine_stats(engine_session),
        "synthesis": {
            "dialogue_files": totals["dialogue_files"], "sample_files": totals["sample_files"],
            "dialogue_calls": totals["dialogue_calls"], "sample_calls": totals["sample_calls"],
            "failures": totals["dialogue_failures"] + totals["sample_failures"],
            "inference_seconds": inference_seconds, "task_seconds": task_seconds, "audio_seconds": audio_seconds,
            "real_time_factor": inference_seconds / audio_seconds if audio_seconds else None,
            "scope": "od uruchomienia statystyk",
        },
        "session_synthesis": {
            "dialogue_files": session["dialogue_files"], "sample_files": session["sample_files"],
            "calls": session["dialogue_calls"] + session["sample_calls"],
            "failures": session["dialogue_failures"] + session["sample_failures"],
            "inference_seconds": session_inference_seconds, "task_seconds": session_task_seconds, "audio_seconds": session_audio_seconds,
            "real_time_factor": session_inference_seconds / session_audio_seconds if session_audio_seconds else None,
        },
    }


def external_gpu_snapshot() -> dict[str, Any]:
    unavailable = {"available": False, "name": None, "total_bytes": None, "free_bytes": None,
                   "allocated_bytes": None, "reserved_bytes": None, "error": "Brak odczytu nvidia-smi."}
    global EXTERNAL_GPU_STATS, EXTERNAL_GPU_STATS_AT
    with GPU_STATS_LOCK:
        now = perf_counter()
        if now - EXTERNAL_GPU_STATS_AT < GPU_STATS_CACHE_TTL:
            return dict(EXTERNAL_GPU_STATS)
        try:
            result = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                                    capture_output=True, text=True, timeout=3, check=True,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            name, total, free = result.stdout.splitlines()[0].rsplit(",", 2)
            total_bytes, free_bytes = int(total.strip()) * 1048576, int(free.strip()) * 1048576
            data = {**unavailable, "available": True, "name": name.strip(), "total_bytes": total_bytes,
                    "free_bytes": free_bytes, "allocated_bytes": total_bytes - free_bytes, "error": None,
                    "scope": "cała karta GPU"}
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            data = unavailable
        set_external_gpu_stats(data, now)
        return data


def set_external_gpu_stats(data: dict[str, Any], now: float) -> None:
    global EXTERNAL_GPU_STATS, EXTERNAL_GPU_STATS_AT
    EXTERNAL_GPU_STATS, EXTERNAL_GPU_STATS_AT = data, now


def runtime_gpu_snapshot(model_loaded: bool) -> dict[str, Any]:
    global GPU_STATS_CACHE, GPU_STATS_CACHE_AT
    unavailable = {"available": None, "name": None, "total_bytes": None, "free_bytes": None, "allocated_bytes": None, "reserved_bytes": None, "error": "Dane CUDA są odczytywane, gdy silnik TTS jest załadowany."}
    if not model_loaded:
        return unavailable
    now = perf_counter()
    with GPU_STATS_LOCK:
        if now - GPU_STATS_CACHE_AT < GPU_STATS_CACHE_TTL:
            return {**GPU_STATS_CACHE}
        try:
            torch = TORCH_MODULE
            if torch is None:
                return unavailable
            cuda_available = torch.cuda.is_available()
            gpu = {**unavailable, "available": cuda_available, "error": None}
            if cuda_available:
                device_index = torch.cuda.current_device()
                properties = torch.cuda.get_device_properties(device_index)
                free_bytes, total_bytes = torch.cuda.mem_get_info(device_index)
                gpu = {
                    **gpu,
                    "name": properties.name,
                    "total_bytes": total_bytes,
                    "free_bytes": free_bytes,
                    "allocated_bytes": torch.cuda.memory_allocated(device_index),
                    "reserved_bytes": torch.cuda.memory_reserved(device_index),
                }
        except Exception as error:
            gpu = {**unavailable, "available": False, "error": str(error)}
        GPU_STATS_CACHE = gpu
        GPU_STATS_CACHE_AT = now
        return {**gpu}


@app.get("/api/runtime")
def get_runtime_status() -> dict[str, Any]:
    return runtime_snapshot()


def _aggregate_install_phase_progress(
    phases: list[dict[str, Any]],
    phase: dict[str, Any],
    phase_index: int,
    phase_weights: tuple[float, ...],
    event: dict[str, Any],
) -> dict[str, Any]:
    downloaded = sum(item["downloaded"] for item in phases) + phase["downloaded"]
    total = None
    if phase.get("total") and all(item.get("total") for item in phases):
        total = sum(item["total"] for item in phases) + phase["total"]
    percent = event.get("percent")
    overall_percent = None
    if percent is not None:
        completed_weight = sum(phase_weights[index] * 100 for index in range(len(phases)))
        overall_percent = round(completed_weight + phase_weights[phase_index] * float(percent))
    return {
        **event,
        "downloaded_bytes": downloaded,
        "total_bytes": total,
        "percent": min(99, overall_percent) if overall_percent is not None else None,
        "total_files": sum(item["files"] for item in phases) + phase["files"],
    }


def drama3_status(model_id: str) -> dict[str, Any]:
    return inspect_drama3_status(MODEL_ROOT, ROOT, model_id.rsplit("-", 1)[1])


def install_drama3_model(model_id: str, progress: Callable[[dict[str, Any]], None], cancelled: threading.Event) -> None:
    variant = model_id.rsplit("-", 1)[1]
    with interprocess_file_lock(MODEL_ROOT / "tts" / f"drama3-{variant}.lock"):
        path = drama3_model_path(MODEL_ROOT, variant)
        if path.is_file():
            mark_drama3_verified(path, variant)
        else:
            install_drama3_weights(MODEL_ROOT, variant, progress, cancelled)


@app.post("/api/local-models/{model_id}/validate")
def validate_drama3_model(model_id: str) -> dict[str, Any]:
    if model_id == W4A8_ENGINE_ID:
        return inspect_w4a8(ROOT, loaded=MODEL_STATUS.get("engine_id") == W4A8_ENGINE_ID and MODEL_STATUS.get("status") == "loaded")
    if model_id not in DRAMA3_ENGINES:
        raise HTTPException(status_code=404, detail="Nieznany wariant Drama 3.")
    if not GENERATION_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Silnik audio jest zajęty.")
    try:
        variant = model_id.rsplit("-", 1)[1]
        with interprocess_file_lock(MODEL_ROOT / "tts" / f"drama3-{variant}.lock"):
            verify_manually_installed_drama3(MODEL_ROOT, variant)
        return drama3_status(model_id)
    except (OSError, ValueError, RuntimeError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    finally:
        GENERATION_LOCK.release()


@app.post("/api/local-models/drama3-w4a8/move")
def move_drama3_w4a8_model(payload: dict[str, Any] = Body(...)) -> JSONResponse:
    destination_value = payload.get("destination_root")
    if not isinstance(destination_value, str) or not destination_value.strip():
        raise HTTPException(status_code=400, detail="Podaj ścieżkę istniejącego folderu docelowego.")
    with LOCAL_MODEL_OPERATION_LOCK:
        if not GENERATION_LOCK.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="Silnik audio jest zajęty. Poczekaj na zakończenie zadania.")
        try:
            with JOB_LOCK:
                if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
                    raise HTTPException(status_code=409, detail="Nie można przenosić modelu podczas generowania.")
            installation = LOCAL_MODEL_INSTALL_MANAGER.snapshot()
            if installation.get("status") in ACTIVE_INSTALL_STATES:
                raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji modelu.")
            if MODEL_STATUS.get("engine_id") == W4A8_ENGINE_ID and MODEL_STATUS.get("status") in {"loaded", "loading", "unloading"}:
                raise HTTPException(status_code=409, detail="Najpierw wyładuj Drama 3 W4A8.")
            job_id = uuid.uuid4().hex
            job = {
                "id": job_id, "state": "queued", "stage": "queued", "progress": 0,
                "stage_progress": 0, "processed_bytes": 0, "total_bytes": 0,
                "current_file": "", "message": "Oczekuje na rozpoczęcie przenoszenia.",
                "error": None, "result": None,
            }
            with W4A8_MOVE_JOBS_LOCK:
                W4A8_MOVE_JOBS[job_id] = job
            try:
                W4A8_MOVE_EXECUTOR.submit(_run_w4a8_move_job, job_id, Path(destination_value))
            except Exception:
                with W4A8_MOVE_JOBS_LOCK:
                    W4A8_MOVE_JOBS.pop(job_id, None)
                raise
            return JSONResponse(status_code=202, content={"job": job})
        except Exception:
            GENERATION_LOCK.release()
            raise


@app.get("/api/local-models/drama3-w4a8/move/{job_id}")
def get_drama3_w4a8_move_job(job_id: str) -> dict[str, Any]:
    with W4A8_MOVE_JOBS_LOCK:
        job = W4A8_MOVE_JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania przenoszenia modelu.")
        return copy.deepcopy(job)


def _set_w4a8_move_job(job_id: str, **updates: Any) -> None:
    with W4A8_MOVE_JOBS_LOCK:
        current = W4A8_MOVE_JOBS.get(job_id)
        if current is None:
            return
        W4A8_MOVE_JOBS[job_id] = {**current, **updates}
        terminal_ids = [
            key for key, job in W4A8_MOVE_JOBS.items()
            if job.get("state") in {"completed", "failed"}
        ]
        for expired_id in terminal_ids[:-W4A8_MOVE_JOB_HISTORY_LIMIT]:
            W4A8_MOVE_JOBS.pop(expired_id, None)


def _w4a8_move_progress(job_id: str, stage: str, processed_bytes: int, total_bytes: int, current_file: str) -> None:
    stage_progress = min(100, round(processed_bytes * 100 / total_bytes)) if total_bytes else 0
    overall_progress = {
        "verifying": round(stage_progress * 0.25),
        "copying": 25 + round(stage_progress * 0.70),
        "configuring": 96,
        "completed": 100,
    }.get(stage, 0)
    stage_messages = {
        "verifying": "Weryfikuję pliki źródłowe",
        "copying": "Kopiuję i sprawdzam wagi oraz kodek",
        "configuring": "Zapisuję nową lokalizację i porządkuję pliki źródłowe",
        "completed": "Przenoszenie zakończone",
    }
    _set_w4a8_move_job(
        # The runtime reports "completed" before returning its final paths.
        # Keep the job non-terminal until the worker stores that result.
        job_id, state="configuring" if stage == "completed" else stage, stage=stage, progress=overall_progress,
        stage_progress=stage_progress, processed_bytes=processed_bytes,
        total_bytes=total_bytes, current_file=current_file,
        message=stage_messages.get(stage, "Przenoszę model i kodek."),
    )


def _run_w4a8_move_job(job_id: str, destination: Path) -> None:
    _set_w4a8_move_job(job_id, state="verifying", stage="verifying", message="Przygotowuję pliki do przeniesienia.")
    result: dict[str, Any] | None = None
    error_message: str | None = None
    try:
        moved = move_w4a8_models(
            ROOT, destination,
            progress=lambda stage, completed, total, current_file: _w4a8_move_progress(
                job_id, stage, completed, total, current_file
            ),
        )
        result = {**moved, **inspect_w4a8(ROOT)}
    except Exception as error:
        LOGGER.exception("Przenoszenie Drama 3 W4A8 nie powiodło się: %s", job_id)
        error_message = str(error)
    finally:
        GENERATION_LOCK.release()
    if error_message is not None:
        _set_w4a8_move_job(job_id, state="failed", stage="failed", message="Przenoszenie nie powiodło się.",
                           error=error_message, current_file="")
        return
    _set_w4a8_move_job(job_id, state="completed", stage="completed", progress=100,
                       stage_progress=100, message="Model i kodek przeniesiono.",
                       current_file="", result=result, error=None)


def delete_drama3_model(model_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    variant = model_id.rsplit("-", 1)[1]
    path = drama3_model_path(MODEL_ROOT, variant).absolute()
    if payload.get("confirm_path") != str(path) or payload.get("confirm_repository") != DRAMA3_REPOSITORY:
        raise HTTPException(status_code=400, detail="Potwierdź dokładną ścieżkę i repozytorium.")
    if LOCAL_MODEL_INSTALL_MANAGER.snapshot().get("status") in ACTIVE_INSTALL_STATES:
        raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji.")
    if not GENERATION_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Silnik audio jest zajęty.")
    try:
        if MODEL_STATUS.get("engine_id") == model_id and MODEL_STATUS.get("status") in {"loaded", "loading", "unloading"}:
            raise HTTPException(status_code=409, detail="Najpierw wyładuj model.")
        if path.resolve() != path or any(item.is_symlink() for item in (path, path.with_suffix(".verified.json"), path.with_suffix(".part"))):
            raise HTTPException(status_code=400, detail="Niebezpieczna ścieżka modelu.")
        removed = 0
        with interprocess_file_lock(MODEL_ROOT / "tts" / f"drama3-{variant}.lock"):
            for item in (path, path.with_suffix(".verified.json"), path.with_suffix(".part")):
                if item.is_file():
                    removed += item.stat().st_size
                    item.unlink()
        return {"status": "removed", "repository": DRAMA3_REPOSITORY, "path": str(path), "removed_bytes": removed}
    finally:
        GENERATION_LOCK.release()


def _run_local_model_installation(model_id: str, progress: Callable[[dict[str, Any]], None], cancelled: threading.Event) -> None:
    if model_id in DRAMA3_ENGINES:
        install_drama3_model(model_id, progress, cancelled)
        return
    if model_id in {"voxcpm2", "reverb"}:
        repositories = {"voxcpm2": ("openbmb/VoxCPM2", VOXCPM2_REVISION), "reverb": ("software-mansion/Reverb-TTS", REVERB_REVISION)}
        cache_root = huggingface_cache_directory(MODEL_ROOT)
        phases: list[dict[str, Any]] = []
        phase_weights = (1.0,) if model_id == "voxcpm2" else (0.45, 0.55)

        def download_phase(repository: str, revision: str, **options: Any) -> None:
            phase = {"downloaded": 0, "total": None, "files": 0}

            def update(event: dict[str, Any]) -> None:
                phase["downloaded"] = int(event.get("downloaded_bytes") or phase["downloaded"])
                phase["total"] = event.get("total_bytes") or phase["total"]
                phase["files"] = int(event.get("total_files") or phase["files"])
                progress(_aggregate_install_phase_progress(phases, phase, len(phases), phase_weights, event))

            download_hub_repository(repository, cache_root, update, cancelled, revision=revision, **options)
            if phase["total"] is None:
                phase["total"] = phase["downloaded"]
            phases.append(phase)

        repository, revision = repositories[model_id]
        if model_id == "voxcpm2":
            required_files = ("audiovae.pth", "config.json", "model.safetensors", "special_tokens_map.json", "tokenization_voxcpm2.py", "tokenizer.json", "tokenizer_config.json")
            download_phase(repository, revision, allowed_files=required_files, required_files=required_files)
        else:
            download_phase(repository, revision, allowed_patterns=("model/safetensors/fp16/*", "model/tokenizer*", "model/chat_template.jinja", "voices/*.json"), required_files=("model/safetensors/fp16/config.json", "model/safetensors/fp16/model.safetensors", "model/tokenizer.json"))
            download_phase(REVERB_CODEC_REPOSITORY, REVERB_CODEC_REVISION, allowed_files=("config.json", "model.safetensors", "preprocessor_config.json"), required_files=("config.json", "model.safetensors", "preprocessor_config.json"))
        if cancelled.is_set():
            raise RuntimeError("Pobieranie modelu anulowano.")
        installed = inspect_hub_model(cache_root, repository, expected_revision=revision)
        codec = inspect_hub_model(cache_root, REVERB_CODEC_REPOSITORY, expected_revision=REVERB_CODEC_REVISION) if model_id == "reverb" else {"ready": True}
        if not installed["ready"] or not codec["ready"]:
            raise RuntimeError("Pobrane pliki nie zawierają kompletnej konfiguracji i wag modelu.")
        total_size = installed["size_bytes"] + codec.get("size_bytes", 0)
        progress({"stage": "complete", "downloaded_bytes": total_size, "total_bytes": total_size, "percent": 100, "current_file": "Model gotowy", "message": "Model pobrany i sprawdzony."})
        return

    if model_id == "whisper":
        _run_whisper_model_installation(progress, cancelled)
        return

    _run_omnivoice_model_installation(progress, cancelled)


def _run_whisper_model_installation(progress: Callable[[dict[str, Any]], None], cancelled: threading.Event) -> None:
    runtime = _asr_runtime()
    started = runtime.start_download()
    if not started["accepted"] and started.get("state") != "downloading":
        if started.get("state") == "downloaded":
            progress({"stage": "complete", "percent": 100, "message": "Whisper jest już zainstalowany."})
            return
        raise RuntimeError(runtime.status().get("error") or "Nie można rozpocząć pobierania Whisper.")
    while True:
        status = runtime.status()
        state = status.get("state")
        if cancelled.is_set() and state == "downloading":
            runtime.cancel_download()
        download = status.get("progress") or {}
        progress({
            "stage": "cancelling" if state == "cancelling" else "downloading" if state == "downloading" else "verifying",
            "downloaded_bytes": int(download.get("downloaded_bytes") or 0),
            "total_bytes": download.get("total_bytes"),
            "percent": download.get("percent"),
            "current_file": download.get("current_file") or "",
            "message": "Pobieram pliki Whisper…" if state == "downloading" else "Sprawdzam pliki Whisper…",
        })
        if state not in {"downloading", "cancelling"}:
            break
        sleep(0.15)
    if state == "downloaded":
        progress({"stage": "complete", "percent": 100, "message": "Whisper jest zainstalowany i gotowy do wczytania."})
        return
    raise RuntimeError("Pobieranie Whisper anulowano." if state == "cancelled" else status.get("error") or "Nie udało się pobrać Whisper.")


def _run_omnivoice_model_installation(progress: Callable[[dict[str, Any]], None], cancelled: threading.Event) -> None:
    _start_omnivoice_installation()
    while True:
        if cancelled.is_set():
            _request_omnivoice_install_cancel()
        with OMNIVOICE_INSTALL_LOCK:
            installation = copy.deepcopy(OMNIVOICE_INSTALL_STATE)
        status = installation.get("status")
        progress({
            "stage": status if status in {"installing_runtime", "downloading", "cancelling"} else "preparing",
            "downloaded_bytes": installation.get("downloaded_bytes"),
            "total_bytes": installation.get("total_bytes"),
            "percent": installation.get("progress") if status == "downloading" else None,
            "current_file": installation.get("current_file") or "",
            "message": installation.get("message") or "Instaluję OmniVoice…",
        })
        if status == "complete":
            progress({"stage": "complete", "percent": 100, "message": installation.get("message") or "OmniVoice jest gotowy."})
            return
        if status in {"error", "cancelled"}:
            raise RuntimeError(installation.get("error") or installation.get("message") or "Instalacja OmniVoice nie powiodła się.")
        sleep(0.15)


LOCAL_MODEL_INSTALL_MANAGER = LocalModelInstallManager(_run_local_model_installation)


@app.get("/api/local-models")
def get_local_model_catalog() -> dict[str, Any]:
    cache_root = huggingface_cache_directory(MODEL_ROOT)
    cached_models = {
        repository: inspect_hub_model(cache_root, repository, expected_revision=revision)
        for repository, revision in (("openbmb/VoxCPM2", VOXCPM2_REVISION), ("software-mansion/Reverb-TTS", REVERB_REVISION))
    }
    cached_models[REVERB_CODEC_REPOSITORY] = inspect_hub_model(cache_root, REVERB_CODEC_REPOSITORY, expected_revision=REVERB_CODEC_REVISION)
    installation = LOCAL_MODEL_INSTALL_MANAGER.snapshot()
    models = build_model_catalog(
            runtime=runtime_snapshot(),
            omnivoice=omnivoice_model_snapshot(),
            whisper=_asr_runtime().status(),
            cached_models=cached_models,
            drama3={key: drama3_status(key) for key in DRAMA3_ENGINES},
            w4a8=inspect_w4a8(ROOT, loaded=MODEL_STATUS.get("engine_id") == W4A8_ENGINE_ID and MODEL_STATUS.get("status") == "loaded"),
        )
    models = [
        {**model, "installation": installation if installation.get("model_id") == model["id"] else None}
        for model in models
    ]
    return {
        "models": models,
        "installation": installation,
        "cache_root": str(cache_root.resolve()),
        "models_root": str(MODEL_ROOT.resolve()),
    }


@app.get("/api/local-models/install")
def get_local_model_installation() -> dict[str, Any]:
    return LOCAL_MODEL_INSTALL_MANAGER.snapshot()


@app.post("/api/local-models/{model_id}/install")
def install_local_model(model_id: str) -> dict[str, Any]:
    if model_id not in {"voxcpm2", "reverb", "omnivoice", "whisper", *DRAMA3_ENGINES}:
        raise HTTPException(status_code=404, detail="Nieznany model lokalny.")
    with LOCAL_MODEL_OPERATION_LOCK:
        with JOB_LOCK:
            if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
                raise HTTPException(status_code=409, detail="Poczekaj na zakończenie generowania przed instalacją modelu.")
        with MODEL_STATE_LOCK:
            if MODEL_STATUS.get("status") in {"loading", "unloading"}:
                raise HTTPException(status_code=409, detail="Poczekaj na zakończenie zmiany stanu silnika przed instalacją modelu.")
        result = LOCAL_MODEL_INSTALL_MANAGER.start(model_id)
        if not result["accepted"] and result["job"].get("model_id") != model_id:
            raise HTTPException(status_code=409, detail="Trwa instalacja innego modelu. Poczekaj na jej zakończenie.")
        return result


@app.post("/api/local-models/{model_id}/install/cancel")
def cancel_local_model_installation(model_id: str) -> dict[str, Any]:
    if model_id not in {"voxcpm2", "reverb", "omnivoice", "whisper", *DRAMA3_ENGINES}:
        raise HTTPException(status_code=404, detail="Nieznany model lokalny.")
    result = LOCAL_MODEL_INSTALL_MANAGER.cancel(model_id)
    if not result["accepted"]:
        raise HTTPException(status_code=409, detail="Nie ma aktywnej instalacji tego modelu do anulowania.")
    return result


@app.delete("/api/local-models/{model_id}")
def delete_local_model(model_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    with LOCAL_MODEL_OPERATION_LOCK:
        return _delete_local_model(model_id, payload)


def _delete_local_model(model_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    if model_id in DRAMA3_ENGINES:
        return delete_drama3_model(model_id, payload)
    model_specs = {
        "voxcpm2": ("openbmb/VoxCPM2", None),
        "reverb": ("software-mansion/Reverb-TTS", None),
        "whisper": ("openai/whisper-large-v3-turbo", MODEL_ROOT / "asr" / "whisper-large-v3-turbo"),
    }
    if model_id not in model_specs:
        raise HTTPException(status_code=400, detail="Tego modelu nie można usuwać z tego panelu.")
    installation = LOCAL_MODEL_INSTALL_MANAGER.snapshot()
    if installation.get("status") in ACTIVE_INSTALL_STATES:
        raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji modelu przed usuwaniem plików.")
    repository, managed_path = model_specs[model_id]
    cache_root = huggingface_cache_directory(MODEL_ROOT)
    expected_path = str(managed_path.resolve()) if managed_path else str((cache_root / ("models--" + repository.replace("/", "--"))).resolve())
    if payload.get("confirm_path") != expected_path or payload.get("confirm_repository") != repository:
        raise HTTPException(status_code=400, detail=f"Potwierdź usunięcie modelu {repository} z lokalizacji: {expected_path}")
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Nie można usuwać modelu podczas generowania.")
        if model_id == "whisper":
            runtime = _asr_runtime()
            install_lock = MODEL_ROOT / "asr" / "whisper-large-v3-turbo.install.lock"
            with interprocess_file_lock(install_lock):
                status = runtime.status()
                if status.get("state") in {"downloading", "cancelling", "loading", "transcribing", "unloading"}:
                    raise HTTPException(status_code=409, detail="Poczekaj na zakończenie pracy modelu Whisper.")
                if Path(status.get("path", "")).expanduser().resolve() != Path(expected_path):
                    raise HTTPException(status_code=409, detail="Whisper jest skonfigurowany poza katalogiem zarządzanym. Usuwanie zablokowano.")
                if status.get("loaded"):
                    runtime.unload()
                    runtime.wait_for_idle(60)
                    status = runtime.status()
                    if status.get("loaded") or status.get("state") == "unloading":
                        raise HTTPException(status_code=409, detail="Whisper nadal zwalnia pamięć. Ponów po zakończeniu.")
                try:
                    removed = runtime.delete_managed_model(MODEL_ROOT / "asr" / "whisper-large-v3-turbo")
                except (RuntimeError, ValueError) as error:
                    raise HTTPException(status_code=400, detail=str(error)) from error
                return {"status": "removed", "repository": repository, "removed_bytes": removed, "path": expected_path}
        with MODEL_TRANSITION_LOCK:
            if not GENERATION_LOCK.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Silnik audio jest zajęty.")
            try:
                with MODEL_STATE_LOCK:
                    if MODEL_STATUS.get("engine_id") == model_id and MODEL_STATUS.get("status") in {"loaded", "loading", "unloading"}:
                        raise HTTPException(status_code=409, detail="Najpierw wyładuj ten silnik audio.")
                try:
                    repositories = [repository, REVERB_CODEC_REPOSITORY] if model_id == "reverb" else [repository]
                    removed = {"removed_bytes": 0, "removed_revisions": []}
                    for target_repository in repositories:
                        with interprocess_file_lock(model_repository_lock_path(cache_root, target_repository)):
                            result = remove_hub_model_revisions(cache_root, target_repository)
                        removed["removed_bytes"] += result["removed_bytes"]
                        removed["removed_revisions"].extend(result["removed_revisions"])
                    if model_id == "voxcpm2":
                        with VOXCPM2_ADAPTER_LOCK:
                            adapter_root = MODEL_ROOT / "tts" / "voxcpm2-adapters"
                            removed["removed_adapter_bytes"] = remove_voxcpm2_lora_adapter_store(adapter_root, MODEL_ROOT / "tts")
                    return {"status": "removed", "path": expected_path, "repository": repository, **removed}
                except ImportError as error:
                    raise HTTPException(status_code=503, detail="Brakuje huggingface_hub; nie można bezpiecznie usunąć rewizji z cache.") from error
                except (OSError, ValueError, RuntimeError) as error:
                    raise HTTPException(status_code=500, detail=f"Nie udało się bezpiecznie usunąć rewizji modelu: {error}") from error
            finally:
                GENERATION_LOCK.release()
def voxcpm2_adapter_selection() -> str | None:
    root = validate_voxcpm2_adapter_store(VOXCPM2_ADAPTERS_DIR, MODEL_ROOT / "tts")
    selection_path = root / "selection.json"
    if _is_filesystem_redirect(selection_path):
        raise RuntimeError("Plik wyboru adaptera VoxCPM2 jest dowiązaniem lub punktem przekierowania.")
    try:
        with selection_path.open("rb") as stream:
            raw_value = stream.read(4097)
        if len(raw_value) > 4096:
            raise RuntimeError("Plik wyboru adaptera VoxCPM2 przekracza limit 4 KB.")
        value = json.loads(raw_value.decode("utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Nie można odczytać wyboru adaptera VoxCPM2: {error}") from error
    adapter_id = value.get("adapter_id") if isinstance(value, dict) else None
    if adapter_id is not None and (not isinstance(adapter_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", adapter_id)):
        raise RuntimeError("Plik wyboru zawiera nieprawidłowy identyfikator adaptera VoxCPM2.")
    return adapter_id


def write_voxcpm2_adapter_selection(adapter_id: str | None) -> None:
    root = validate_voxcpm2_adapter_store(VOXCPM2_ADAPTERS_DIR, MODEL_ROOT / "tts")
    destination = root / "selection.json"
    if _is_filesystem_redirect(destination):
        raise ValueError("Plik wyboru adaptera jest dowiązaniem lub punktem przekierowania.")
    temporary = root / f"selection-{uuid.uuid4().hex}.tmp"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump({"adapter_id": adapter_id}, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        replace_file_with_retry(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def list_voxcpm2_adapters() -> dict[str, Any]:
    root = validate_voxcpm2_adapter_store(VOXCPM2_ADAPTERS_DIR, MODEL_ROOT / "tts")
    selected_id = voxcpm2_adapter_selection()
    adapters = []
    if root.is_dir():
        for path in sorted(root.iterdir(), key=lambda item: item.name.casefold()):
            if path.name == VOXCPM2_ADAPTER_SELECTION_PATH.name or not path.is_dir():
                continue
            item = inspect_voxcpm2_lora_adapter(path, root)
            adapters.append({"id": path.name, **item, "active": path.name == selected_id})
    return {"adapters": adapters, "active_id": selected_id, "path": str(root.resolve())}


@app.get("/api/voxcpm2/adapters")
def get_voxcpm2_adapters() -> dict[str, Any]:
    try:
        with VOXCPM2_ADAPTER_LOCK:
            return list_voxcpm2_adapters()
    except (OSError, RuntimeError, ValueError) as error:
        raise HTTPException(status_code=500, detail=f"Nie udało się odczytać adapterów VoxCPM2: {error}") from error


@app.post("/api/voxcpm2/adapters/import")
async def import_voxcpm2_adapter(name: str = Form(...), file: UploadFile = File(...)) -> dict[str, Any]:
    content = await file.read(VOXCPM2_LORA_MAX_BYTES + 1)
    if len(content) > VOXCPM2_LORA_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Archiwum LoRA przekracza limit 512 MB.")
    if not GENERATION_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Silnik audio jest zajęty.")
    try:
        try:
            _validated_hub_snapshot(MODEL_ROOT, "openbmb/VoxCPM2", VOXCPM2_REVISION)
        except (OSError, RuntimeError, ValueError) as error:
            raise HTTPException(status_code=409, detail="Najpierw zainstaluj kompletne wagi VoxCPM2.") from error
        try:
            adapter_root = validate_voxcpm2_adapter_store(VOXCPM2_ADAPTERS_DIR, MODEL_ROOT / "tts")
        except (OSError, ValueError) as error:
            raise HTTPException(status_code=400, detail=f"Nieprawidłowy katalog adapterów: {error}") from error
        if shutil.disk_usage(adapter_root.parent).free < len(content) * 2:
            raise HTTPException(status_code=507, detail="Brakuje wolnego miejsca na adapter LoRA.")
        with VOXCPM2_ADAPTER_LOCK:
            try:
                adapter = import_voxcpm2_lora_archive(content, name, adapter_root)
            except FileExistsError as error:
                raise HTTPException(status_code=409, detail=str(error)) from error
            except (OSError, ValueError) as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        return {"adapter": {"id": name, **adapter}, **list_voxcpm2_adapters()}
    finally:
        GENERATION_LOCK.release()


@app.put("/api/voxcpm2/adapters/active")
def set_active_voxcpm2_adapter(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    adapter_id = payload.get("adapter_id")
    if adapter_id is not None and (not isinstance(adapter_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", adapter_id)):
        raise HTTPException(status_code=400, detail="Nieprawidłowy identyfikator adaptera.")
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Nie można zmienić adaptera podczas generowania.")
        with MODEL_TRANSITION_LOCK:
            if not GENERATION_LOCK.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Silnik audio jest zajęty.")
            try:
                if MODEL_STATUS.get("engine_id") == "voxcpm2" and MODEL_STATUS.get("status") in {"loaded", "loading", "unloading"}:
                    raise HTTPException(status_code=409, detail="Wyładuj VoxCPM2 przed zmianą adaptera. Wybór zadziała przy następnym wczytaniu.")
                if adapter_id is not None:
                    adapter = inspect_voxcpm2_lora_adapter(VOXCPM2_ADAPTERS_DIR / adapter_id, VOXCPM2_ADAPTERS_DIR)
                    if adapter.get("state") != "ready":
                        raise HTTPException(status_code=400, detail=str(adapter.get("error") or "Adapter nie jest gotowy."))
                with VOXCPM2_ADAPTER_LOCK:
                    try:
                        write_voxcpm2_adapter_selection(adapter_id)
                    except (OSError, ValueError) as error:
                        raise HTTPException(status_code=400, detail=f"Nie udało się zapisać wyboru adaptera: {error}") from error
                return list_voxcpm2_adapters()
            finally:
                GENERATION_LOCK.release()


@app.delete("/api/voxcpm2/adapters/{adapter_id}")
def delete_voxcpm2_adapter(adapter_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if payload.get("confirm_id") != adapter_id:
        raise HTTPException(status_code=400, detail="Potwierdź usunięcie, podając identyfikator adaptera.")
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Nie można usuwać adaptera podczas generowania.")
        with MODEL_TRANSITION_LOCK:
            if not GENERATION_LOCK.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Silnik audio jest zajęty.")
            try:
                with MODEL_STATE_LOCK:
                    if MODEL_STATUS.get("engine_id") == "voxcpm2" and MODEL_STATUS.get("status") in {"loaded", "loading", "unloading"}:
                        raise HTTPException(status_code=409, detail="Wyładuj VoxCPM2 przed usunięciem adaptera.")
                with VOXCPM2_ADAPTER_LOCK:
                    if voxcpm2_adapter_selection() == adapter_id:
                        raise HTTPException(status_code=409, detail="Najpierw wybierz model bazowy albo inny adapter.")
                    try:
                        removed = remove_voxcpm2_lora_adapter(VOXCPM2_ADAPTERS_DIR / adapter_id, VOXCPM2_ADAPTERS_DIR)
                    except ValueError as error:
                        raise HTTPException(status_code=400, detail=str(error)) from error
                return {"status": "removed", "removed_bytes": removed, **list_voxcpm2_adapters()}
            finally:
                GENERATION_LOCK.release()


def omnivoice_adapter_selection() -> str | None:
    try:
        value = json.loads(OMNIVOICE_ADAPTER_SELECTION_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError):
        LOGGER.exception("Nie udało się odczytać wyboru adaptera OmniVoice.")
        return None
    adapter_id = value.get("adapter_id") if isinstance(value, dict) else None
    return adapter_id if isinstance(adapter_id, str) else None


def write_omnivoice_adapter_selection(adapter_id: str | None) -> None:
    root = validate_lora_adapter_store(OMNIVOICE_ADAPTERS_DIR, MODEL_ROOT / "tts")
    destination = root / "selection.json"
    if _is_filesystem_redirect(destination):
        raise ValueError("Plik wyboru adaptera jest dowiązaniem lub punktem przekierowania.")
    temporary = root / f"selection-{uuid.uuid4().hex}.tmp"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump({"adapter_id": adapter_id}, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        replace_file_with_retry(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _is_filesystem_redirect(path: Path) -> bool:
    if path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)()):
        return True
    try:
        return bool(path.lstat().st_file_attributes & 0x400)
    except FileNotFoundError:
        return False
    except AttributeError:
        return False
    except OSError:
        return True


def list_omnivoice_adapters() -> dict[str, Any]:
    selected_id = omnivoice_adapter_selection()
    adapters = []
    if OMNIVOICE_ADAPTERS_DIR.is_dir():
        for path in sorted(OMNIVOICE_ADAPTERS_DIR.iterdir(), key=lambda item: item.name.casefold()):
            if path.name == OMNIVOICE_ADAPTER_SELECTION_PATH.name or not path.is_dir():
                continue
            item = inspect_lora_adapter(path, OMNIVOICE_ADAPTERS_DIR)
            adapters.append({"id": path.name, **item, "active": path.name == selected_id})
    return {"adapters": adapters, "active_id": selected_id, "path": str(OMNIVOICE_ADAPTERS_DIR.resolve())}


@app.get("/api/omnivoice/adapters")
def get_omnivoice_adapters() -> dict[str, Any]:
    return list_omnivoice_adapters()


@app.post("/api/omnivoice/adapters/import")
async def import_omnivoice_adapter(name: str = Form(...), file: UploadFile = File(...)) -> dict[str, Any]:
    content = await file.read(LORA_ARCHIVE_MAX_BYTES + 1)
    if len(content) > LORA_ARCHIVE_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Archiwum adaptera przekracza limit 128 MB.")
    if not OMNIVOICE_STORAGE_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Pliki OmniVoice są właśnie używane.")
    try:
        if inspect_model(OMNIVOICE_MODEL_DIR).state != "ready":
            raise HTTPException(status_code=409, detail="Najpierw zainstaluj kompletne wagi OmniVoice.")
        OMNIVOICE_ADAPTERS_DIR.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(OMNIVOICE_ADAPTERS_DIR.parent).free < len(content) * 2:
            raise HTTPException(status_code=507, detail="Brakuje wolnego miejsca na adapter LoRA.")
        with OMNIVOICE_ADAPTER_LOCK:
            try:
                adapter = import_lora_adapter_archive(content, name, OMNIVOICE_ADAPTERS_DIR, OMNIVOICE_MODEL_DIR)
            except (ValueError, FileExistsError) as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
        return {"adapter": {"id": name, **adapter}, **list_omnivoice_adapters()}
    finally:
        OMNIVOICE_STORAGE_LOCK.release()


@app.put("/api/omnivoice/adapters/active")
def set_active_omnivoice_adapter(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    adapter_id = payload.get("adapter_id")
    if adapter_id is not None and (not isinstance(adapter_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", adapter_id)):
        raise HTTPException(status_code=400, detail="Nieprawidłowy identyfikator adaptera.")
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Nie można zmienić adaptera podczas generowania.")
        with MODEL_TRANSITION_LOCK:
            if not GENERATION_LOCK.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Silnik audio jest zajęty.")
            try:
                if MODEL_STATUS.get("engine_id") == "omnivoice" and MODEL_STATUS.get("status") in {"loaded", "loading", "unloading"}:
                    raise HTTPException(status_code=409, detail="Wyładuj OmniVoice przed zmianą adaptera. Wybór zostanie użyty przy następnym wczytaniu.")
                if adapter_id is not None:
                    adapter_path = OMNIVOICE_ADAPTERS_DIR / adapter_id
                    adapter = inspect_lora_adapter(adapter_path, OMNIVOICE_ADAPTERS_DIR)
                    if adapter.get("state") != "ready":
                        raise HTTPException(status_code=400, detail=str(adapter.get("error") or "Adapter nie jest gotowy."))
                with OMNIVOICE_ADAPTER_LOCK:
                    try:
                        write_omnivoice_adapter_selection(adapter_id)
                    except (OSError, ValueError) as error:
                        raise HTTPException(status_code=400, detail=f"Nie udało się bezpiecznie zapisać wyboru adaptera: {error}") from error
                return list_omnivoice_adapters()
            finally:
                GENERATION_LOCK.release()


@app.delete("/api/omnivoice/adapters/{adapter_id}")
def delete_omnivoice_adapter(adapter_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if payload.get("confirm_id") != adapter_id:
        raise HTTPException(status_code=400, detail="Potwierdź usunięcie, podając identyfikator adaptera.")
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Nie można usuwać adaptera podczas generowania.")
        with MODEL_TRANSITION_LOCK:
            if not GENERATION_LOCK.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Silnik audio jest zajęty.")
            try:
                with MODEL_STATE_LOCK:
                    if MODEL_STATUS.get("engine_id") == "omnivoice" and MODEL_STATUS.get("status") in {"loaded", "loading", "unloading"}:
                        raise HTTPException(status_code=409, detail="Wyładuj OmniVoice przed usunięciem adaptera.")
                with OMNIVOICE_ADAPTER_LOCK:
                    if omnivoice_adapter_selection() == adapter_id:
                        raise HTTPException(status_code=409, detail="Najpierw wybierz model bazowy albo inny adapter.")
                    try:
                        removed = remove_lora_adapter(OMNIVOICE_ADAPTERS_DIR / adapter_id, OMNIVOICE_ADAPTERS_DIR)
                    except ValueError as error:
                        raise HTTPException(status_code=400, detail=str(error)) from error
                return {"status": "removed", "removed_bytes": removed, **list_omnivoice_adapters()}
            finally:
                GENERATION_LOCK.release()
def omnivoice_python_path() -> Path:
    executable = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    return OMNIVOICE_VENV_DIR / executable


def omnivoice_runtime_ready() -> bool:
    python_path = omnivoice_python_path()
    try:
        validate_runtime_target(OMNIVOICE_VENV_DIR, ROOT / ".tools" / "venvs", python_path)
    except ValueError:
        return False
    if not python_path.is_file() or not OMNIVOICE_RUNTIME_MARKER.is_file():
        return False
    try:
        marker = json.loads(OMNIVOICE_RUNTIME_MARKER.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    return marker.get("package") == "omnivoice" and marker.get("version") == "0.2.1"


def omnivoice_model_snapshot() -> dict[str, Any]:
    inspection = inspect_model(OMNIVOICE_MODEL_DIR)
    staging_inspection = inspect_model(OMNIVOICE_STAGING_DIR)
    with OMNIVOICE_INSTALL_LOCK:
        installation = copy.deepcopy(OMNIVOICE_INSTALL_STATE)
    disk_path = OMNIVOICE_MODEL_DIR
    while not disk_path.exists() and disk_path != disk_path.parent:
        disk_path = disk_path.parent
    disk = shutil.disk_usage(disk_path)
    return {
        **inspection.__dict__,
        "staging_size_bytes": staging_inspection.size_bytes,
        "staging_state": staging_inspection.state,
        "repository": OMNIVOICE_REPOSITORY,
        "runtime_path": str(OMNIVOICE_VENV_DIR.resolve()),
        "runtime_ready": omnivoice_runtime_ready(),
        "free_bytes": disk.free,
        "loaded": MODEL_STATUS.get("engine_id") == "omnivoice" and MODEL_STATUS.get("status") == "loaded",
        "installation": installation,
        "license": "Wagi CC-BY-NC; przeznaczone do lokalnego użycia niekomercyjnego.",
    }


@app.get("/api/omnivoice/model")
def get_omnivoice_model() -> dict[str, Any]:
    return omnivoice_model_snapshot()


@app.post("/api/omnivoice/model/validate")
def validate_omnivoice_model() -> dict[str, Any]:
    return omnivoice_model_snapshot()


@app.post("/api/omnivoice/model/open-folder")
def open_omnivoice_model_folder() -> dict[str, str]:
    try:
        validate_removal_target(OMNIVOICE_MODEL_DIR, MODEL_ROOT / "tts")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    OMNIVOICE_MODEL_DIR.mkdir(parents=True, exist_ok=True)
    command = ["explorer", str(OMNIVOICE_MODEL_DIR)] if os.name == "nt" else ["xdg-open", str(OMNIVOICE_MODEL_DIR)]
    try:
        subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as error:
        raise HTTPException(status_code=500, detail=f"Nie udało się otworzyć folderu modelu: {error}") from error
    return {"path": str(OMNIVOICE_MODEL_DIR.resolve())}


@app.post("/api/omnivoice/model/install")
def install_omnivoice_model() -> dict[str, Any]:
    with LOCAL_MODEL_OPERATION_LOCK:
        result = install_local_model("omnivoice")
        return {"status": result["job"]["status"], "job": result["job"]}


def _start_omnivoice_installation() -> None:
    global OMNIVOICE_INSTALL_STATE
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise RuntimeError("Nie można instalować OmniVoice podczas generowania.")
        with MODEL_STATE_LOCK:
            if MODEL_STATUS["status"] in {"loaded", "loading", "unloading"}:
                raise RuntimeError("Wyładuj bieżący silnik przed instalacją OmniVoice.")
        with OMNIVOICE_INSTALL_LOCK:
            if OMNIVOICE_INSTALL_STATE["status"] in {"preparing", "installing_runtime", "downloading", "cancelling"}:
                raise RuntimeError("Instalacja OmniVoice już trwa.")
            if not OMNIVOICE_STORAGE_LOCK.acquire(blocking=False):
                raise RuntimeError("Inna operacja właśnie używa plików OmniVoice.")
            OMNIVOICE_INSTALL_CANCEL.clear()
            OMNIVOICE_INSTALL_STATE = {**OMNIVOICE_INSTALL_STATE, "status": "preparing", "progress": 0, "downloaded_bytes": 0, "total_bytes": None, "current_file": "", "message": "Przygotowuję osobne środowisko OmniVoice…", "error": None}
        try:
            threading.Thread(target=omnivoice_install_worker, daemon=True, name="omnivoice-installer").start()
        except RuntimeError as error:
            OMNIVOICE_STORAGE_LOCK.release()
            raise RuntimeError("Nie udało się uruchomić instalatora OmniVoice.") from error


def _request_omnivoice_install_cancel() -> None:
    global OMNIVOICE_INSTALL_STATE
    with OMNIVOICE_INSTALL_LOCK:
        if OMNIVOICE_INSTALL_STATE.get("status") not in {"preparing", "installing_runtime", "downloading", "cancelling"}:
            return
        OMNIVOICE_INSTALL_CANCEL.set()
        process = OMNIVOICE_INSTALL_PROCESS
        OMNIVOICE_INSTALL_STATE = {**OMNIVOICE_INSTALL_STATE, "status": "cancelling", "message": "Przerywam instalację; zachowuję pobrane pliki…"}
    if process and process.poll() is None:
        process.terminate()


def run_omnivoice_install_command(command: list[str], environment: dict[str, str] | None = None, progress_base: int = 0) -> None:
    global OMNIVOICE_INSTALL_PROCESS, OMNIVOICE_INSTALL_STATE
    if OMNIVOICE_INSTALL_CANCEL.is_set():
        raise RuntimeError("Instalację OmniVoice anulowano. Pobrane pliki zachowano.")
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=environment)
    with OMNIVOICE_INSTALL_LOCK:
        OMNIVOICE_INSTALL_PROCESS = process
    last_output = ""
    try:
        if process.stdout is None:
            raise RuntimeError("Nie udało się otworzyć strumienia postępu instalacji OmniVoice.")
        for line in process.stdout:
            if OMNIVOICE_INSTALL_CANCEL.is_set():
                process.terminate()
                process.wait(timeout=10)
                raise RuntimeError("Instalację OmniVoice anulowano. Pobrane pliki zachowano.")
            last_output = line.strip() or last_output
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                if last_output:
                    with OMNIVOICE_INSTALL_LOCK:
                        if OMNIVOICE_INSTALL_STATE.get("status") == "installing_runtime":
                            OMNIVOICE_INSTALL_STATE = {**OMNIVOICE_INSTALL_STATE, "message": last_output[:240]}
                continue
            if event.get("stage") in {"metadata", "downloading", "verifying"}:
                percent = event.get("percent")
                with OMNIVOICE_INSTALL_LOCK:
                    state = "downloading" if event.get("stage") in {"metadata", "downloading", "verifying"} else "installing_runtime"
                    mapped_percent = progress_base + round(int(percent) * (100 - progress_base) / 100) if percent is not None else None
                    OMNIVOICE_INSTALL_STATE = {
                        **OMNIVOICE_INSTALL_STATE,
                        "status": state,
                        "progress": mapped_percent,
                        "downloaded_bytes": event.get("downloaded_bytes"),
                        "total_bytes": event.get("total_bytes"),
                        "current_file": event.get("current_file", ""),
                        "message": event.get("message") or f"Pobieram {event.get('current_file', 'pliki modelu')}…",
                    }
            elif event.get("stage") == "error":
                last_output = str(event.get("error") or last_output)
        return_code = process.wait()
        if OMNIVOICE_INSTALL_CANCEL.is_set():
            raise RuntimeError("Instalację OmniVoice anulowano. Pobrane pliki zachowano.")
        if return_code:
            raise RuntimeError(last_output or f"Proces instalacji zakończył się kodem {return_code}.")
    finally:
        with OMNIVOICE_INSTALL_LOCK:
            if OMNIVOICE_INSTALL_PROCESS is process:
                OMNIVOICE_INSTALL_PROCESS = None


def omnivoice_install_worker() -> None:
    global OMNIVOICE_INSTALL_STATE
    try:
        validate_removal_target(OMNIVOICE_MODEL_DIR, MODEL_ROOT / "tts")
        validate_staging_target(OMNIVOICE_STAGING_DIR, MODEL_ROOT / "tts")
        python_path = omnivoice_python_path()
        validate_runtime_target(OMNIVOICE_VENV_DIR, ROOT / ".tools" / "venvs", python_path)
        if not python_path.is_file():
            OMNIVOICE_VENV_DIR.parent.mkdir(parents=True, exist_ok=True)
            run_omnivoice_install_command([sys.executable, "-m", "venv", str(OMNIVOICE_VENV_DIR)])
        validate_runtime_target(OMNIVOICE_VENV_DIR, ROOT / ".tools" / "venvs", python_path)
        if not python_path.is_file():
            raise RuntimeError("Instalator nie utworzył oczekiwanego interpretera OmniVoice.")
        with OMNIVOICE_INSTALL_LOCK:
            OMNIVOICE_INSTALL_STATE = {**OMNIVOICE_INSTALL_STATE, "status": "installing_runtime", "progress": None, "message": "Instaluję zależności w odizolowanym środowisku…"}
        OMNIVOICE_RUNTIME_MARKER.unlink(missing_ok=True)
        run_omnivoice_install_command([str(python_path), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(OMNIVOICE_REQUIREMENTS)])
        OMNIVOICE_VENV_DIR.mkdir(parents=True, exist_ok=True)
        marker_temporary = OMNIVOICE_RUNTIME_MARKER.with_suffix(".tmp")
        marker_temporary.write_text(json.dumps({"package": "omnivoice", "version": "0.2.1", "repository": OMNIVOICE_REPOSITORY}), encoding="utf-8")
        marker_temporary.replace(OMNIVOICE_RUNTIME_MARKER)
        final_inspection = inspect_model(OMNIVOICE_MODEL_DIR)
        if final_inspection.state == "incomplete":
            raise RuntimeError("Istnieją ręczne lub niekompletne pliki modelu. Zachowuję je; usuń je po potwierdzeniu albo uzupełnij ręcznie przed ponowieniem pobierania.")
        if final_inspection.state == "unsafe":
            raise RuntimeError(final_inspection.error or "Niebezpieczny katalog modelu.")
        if final_inspection.state != "ready":
            with OMNIVOICE_INSTALL_LOCK:
                OMNIVOICE_INSTALL_STATE = {**OMNIVOICE_INSTALL_STATE, "status": "downloading", "progress": None, "downloaded_bytes": 0, "total_bytes": None, "current_file": "", "message": f"Pobieram {OMNIVOICE_REPOSITORY} · {OMNIVOICE_REVISION[:12]}…"}
            validate_staging_target(OMNIVOICE_STAGING_DIR, MODEL_ROOT / "tts")
            OMNIVOICE_STAGING_DIR.mkdir(parents=True, exist_ok=True)
            environment = {**os.environ, "HF_HUB_OFFLINE": "0", "TRANSFORMERS_OFFLINE": "0", "HF_HOME": str(HF_HOME_PATH), "PST_OMNIVOICE_MODEL_DIR": str(OMNIVOICE_STAGING_DIR)}
            run_omnivoice_install_command([str(python_path), "-m", "app.omnivoice_download_worker"], environment, 15)
        inspection = inspect_model(OMNIVOICE_MODEL_DIR if final_inspection.state == "ready" else OMNIVOICE_STAGING_DIR)
        if inspection.state != "ready":
            issue = inspection.error or ", ".join(inspection.missing) or "sprawdź strukturę pobranych plików"
            raise RuntimeError("Pobrane pliki OmniVoice są niekompletne lub niebezpieczne: " + issue)
        if final_inspection.state != "ready":
            validate_staging_target(OMNIVOICE_STAGING_DIR, MODEL_ROOT / "tts")
            validate_removal_target(OMNIVOICE_MODEL_DIR, MODEL_ROOT / "tts")
            if OMNIVOICE_MODEL_DIR.exists():
                if final_inspection.state != "missing" or not OMNIVOICE_MODEL_DIR.is_dir() or any(OMNIVOICE_MODEL_DIR.iterdir()):
                    raise RuntimeError("Katalog wag pojawił się w czasie pobierania. Nie nadpisano istniejących plików.")
                OMNIVOICE_MODEL_DIR.rmdir()
            OMNIVOICE_MODEL_DIR.parent.mkdir(parents=True, exist_ok=True)
            os.replace(OMNIVOICE_STAGING_DIR, OMNIVOICE_MODEL_DIR)
        with OMNIVOICE_INSTALL_LOCK:
            OMNIVOICE_INSTALL_STATE = {**OMNIVOICE_INSTALL_STATE, "status": "complete", "progress": 100, "message": "OmniVoice jest zainstalowany i gotowy do sprawdzenia.", "error": None}
    except Exception as error:
        LOGGER.exception("Instalacja OmniVoice nie powiodła się.")
        with OMNIVOICE_INSTALL_LOCK:
            status = "cancelled" if OMNIVOICE_INSTALL_CANCEL.is_set() else "error"
            OMNIVOICE_INSTALL_STATE = {**OMNIVOICE_INSTALL_STATE, "status": status, "message": "Instalacja nie została ukończona; pobrane pliki zachowano.", "error": str(error)}
    finally:
        OMNIVOICE_STORAGE_LOCK.release()


@app.post("/api/omnivoice/model/cancel")
def cancel_omnivoice_installation() -> dict[str, Any]:
    result = LOCAL_MODEL_INSTALL_MANAGER.cancel("omnivoice")
    if not result["accepted"]:
        raise HTTPException(status_code=409, detail="Nie ma aktywnej instalacji OmniVoice do anulowania.")
    return {"status": result["job"]["status"], "job": result["job"]}


@app.delete("/api/omnivoice/model")
def delete_omnivoice_model(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    with LOCAL_MODEL_OPERATION_LOCK:
        return _delete_omnivoice_model(payload)


def _delete_omnivoice_model(payload: dict[str, Any]) -> dict[str, Any]:
    confirmation = payload.get("confirm_path")
    if LOCAL_MODEL_INSTALL_MANAGER.snapshot().get("status") in ACTIVE_INSTALL_STATES:
        raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji OmniVoice przed usuwaniem wag.")
    expected_path = str(OMNIVOICE_MODEL_DIR.resolve())
    if confirmation != expected_path:
        raise HTTPException(status_code=400, detail=f"Potwierdź usunięcie, podając dokładną ścieżkę: {expected_path}")
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Nie można usuwać modelu podczas generowania.")
        with MODEL_TRANSITION_LOCK:
            if not GENERATION_LOCK.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Poczekaj na zakończenie użycia silnika audio.")
            try:
                with MODEL_STATE_LOCK:
                    if MODEL_STATUS.get("status") in {"loading", "unloading"}:
                        raise HTTPException(status_code=409, detail="Poczekaj, aż ładowanie lub zwalnianie silnika się zakończy.")
                    if MODEL_STATUS.get("status") == "loaded" and MODEL_STATUS.get("engine_id") != "omnivoice":
                        raise HTTPException(status_code=409, detail="Najpierw wyładuj aktywny silnik audio.")
                    set_model_status("unloading", engine_id="omnivoice")
                with OMNIVOICE_INSTALL_LOCK:
                    if OMNIVOICE_INSTALL_STATE["status"] in {"preparing", "installing_runtime", "downloading", "cancelling"}:
                        raise HTTPException(status_code=409, detail="Nie można usuwać modelu podczas instalacji lub pobierania.")
                with OMNIVOICE_STORAGE_LOCK:
                    if MODEL_STATUS.get("loaded") or isinstance(TTS_MODEL, OmniVoiceAdapter):
                        release_tts_model()
                    try:
                        validate_removal_target(OMNIVOICE_MODEL_DIR, MODEL_ROOT / "tts")
                        validate_lora_adapter_store_removal(OMNIVOICE_ADAPTERS_DIR, MODEL_ROOT / "tts")
                        removed = remove_model_files(OMNIVOICE_MODEL_DIR, MODEL_ROOT / "tts")
                        removed += remove_lora_adapter_store(OMNIVOICE_ADAPTERS_DIR, MODEL_ROOT / "tts")
                    except ValueError as error:
                        raise HTTPException(status_code=400, detail=str(error)) from error
                with OMNIVOICE_INSTALL_LOCK:
                    OMNIVOICE_INSTALL_STATE = {**OMNIVOICE_INSTALL_STATE, "status": "idle", "progress": 0, "message": "Model usunięty. Środowisko Pythona pozostaje zainstalowane.", "error": None}
                set_model_status("unloaded", engine_id="omnivoice", loaded_at=None, device=None, last_error=None)
                return {"status": "removed", "removed_bytes": removed, "path": expected_path}
            except Exception:
                if MODEL_STATUS.get("status") == "unloading":
                    set_model_status("unloaded", engine_id="omnivoice", loaded_at=None, device=None)
                raise
            finally:
                GENERATION_LOCK.release()


def release_tts_model() -> None:
    global TTS_MODEL, OMNIVOICE_WORKER
    with MODEL_LOCK:
        old_model = TTS_MODEL
        TTS_MODEL = None
        if isinstance(old_model, OmniVoiceAdapter):
            old_model.unload()
            OMNIVOICE_WORKER = None
        elif isinstance(old_model, Drama3Adapter):
            old_model.unload()
        elif isinstance(old_model, Drama3W4A8Adapter):
            old_model.unload()
        del old_model
        gc.collect()
        if TORCH_MODULE is not None and TORCH_MODULE.cuda.is_available():
            TORCH_MODULE.cuda.empty_cache()


@app.put("/api/model/engine")
def select_model_engine(payload: dict[str, Any] = Body(...)) -> dict[str, str]:
    with LOCAL_MODEL_OPERATION_LOCK:
        if LOCAL_MODEL_INSTALL_MANAGER.snapshot().get("status") in ACTIVE_INSTALL_STATES:
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji modelu przed zmianą silnika.")
        return _select_model_engine(payload)


def _select_model_engine(payload: dict[str, Any]) -> dict[str, str]:
    engine_id = payload.get("engine_id")
    if engine_id not in TTS_ENGINES:
        raise HTTPException(status_code=400, detail="Nieznany silnik syntezy.")
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Nie można zmienić silnika podczas generowania dialogów.")
        with REVIEW_BULK_JOBS_LOCK:
            if any(item["status"] in {"queued", "running"} for item in REVIEW_BULK_JOBS.values()):
                raise HTTPException(status_code=409, detail="Nie można zmienić silnika podczas zbiorczego zatwierdzania nagrań.")
        with MODEL_TRANSITION_LOCK:
            if not GENERATION_LOCK.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Silnik audio jest zajęty. Spróbuj ponownie po zakończeniu bieżącej operacji.")
            try:
                with MODEL_STATE_LOCK:
                    status = MODEL_STATUS["status"]
                    if status in {"loading", "unloading"}:
                        raise HTTPException(status_code=409, detail="Poczekaj, aż bieżąca zmiana stanu modelu się zakończy.")
                current_engine = state_snapshot().get("tts_engine", "voxcpm2")
                if current_engine == engine_id:
                    return {"engine_id": engine_id, "engine_name": TTS_ENGINES[engine_id]}
                was_loaded = status == "loaded"
                if was_loaded:
                    set_model_status("unloading")
                if was_loaded:
                    try:
                        release_tts_model()
                    except Exception as error:
                        LOGGER.exception("Nie udało się zwolnić modelu przed zmianą silnika TTS.")
                        set_model_status("error", engine_id=current_engine, loaded_at=None, device=None, last_error=str(error))
                        raise HTTPException(status_code=500, detail="Nie udało się zwolnić bieżącego modelu. Sprawdź log serwera.") from error
                current = state_snapshot()
                legacy = current.get("legacy_approved_ids")
                if legacy is None:
                    legacy = [line_id for line_id in current["approved_ids"]
                              if line_id in LINE_BY_ID and not read_audio_marker(LINE_BY_ID[line_id]).get("model_audio")]
                legacy_engine = current.get("legacy_audio_engine", current_engine)
                next_state = {**current, "legacy_approved_ids": legacy, "legacy_audio_engine": legacy_engine, "tts_engine": engine_id}
                approvals = approvals_for_engine(engine_id, {**next_state, "approved_ids": legacy})
                update_state(lambda state: {**state, "tts_engine": engine_id, "legacy_audio_engine": legacy_engine, "legacy_approved_ids": legacy, "approved_ids": approvals})
                set_model_status("unloaded", engine_id=engine_id, loaded_at=None, device=None, last_error=None)
                return {"engine_id": engine_id, "engine_name": TTS_ENGINES[engine_id]}
            finally:
                GENERATION_LOCK.release()


@app.post("/api/model/load")
def start_model_load() -> dict[str, Any]:
    with LOCAL_MODEL_OPERATION_LOCK:
        if LOCAL_MODEL_INSTALL_MANAGER.snapshot().get("status") in ACTIVE_INSTALL_STATES:
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji modelu przed wczytaniem silnika.")
        with MODEL_STATE_LOCK:
            if MODEL_STATUS["status"] == "loaded":
                return {"status": "loaded"}
            if MODEL_STATUS["status"] == "loading":
                return {"status": "loading"}
            if MODEL_STATUS["status"] == "unloading":
                raise HTTPException(status_code=409, detail="Model jest właśnie zwalniany z pamięci.")
            set_model_status("loading", last_error=None)
        threading.Thread(target=load_model_worker, daemon=True, name="tts-model-loader").start()
        return {"status": "loading"}


def load_model_worker() -> None:
    try:
        with GENERATION_LOCK:
            load_selected_engine()
    except Exception as error:
        LOGGER.exception("Nie udało się załadować wybranego silnika TTS.")
        set_model_status("error", last_error=str(error), loaded_at=None, device=None)


@app.delete("/api/model")
def unload_model() -> dict[str, Any]:
    global TTS_MODEL
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Nie można wyłączyć modelu podczas generowania dialogów.")
        with MODEL_TRANSITION_LOCK:
            if not GENERATION_LOCK.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="Trwa generowanie audio. Poczekaj na jego zakończenie.")
            with MODEL_STATE_LOCK:
                if MODEL_STATUS["status"] in {"loading", "unloading"}:
                    GENERATION_LOCK.release()
                    raise HTTPException(status_code=409, detail="Model jest w trakcie zmiany stanu.")
                if TTS_MODEL is None:
                    set_model_status("unloaded", loaded_at=None, device=None)
                    GENERATION_LOCK.release()
                    return {"status": "unloaded"}
                set_model_status("unloading")
    try:
        release_tts_model()
        set_model_status("unloaded", engine_id=state_snapshot().get("tts_engine", "voxcpm2"), loaded_at=None, device=None, last_error=None)
        return {"status": "unloaded"}
    except Exception as error:
        LOGGER.exception("Błąd podczas zwalniania silnika TTS.")
        set_model_status("error", last_error=str(error), loaded_at=None, device=None)
        raise HTTPException(status_code=500, detail="Model zwolniono z pamięci, ale nie udało się wyczyścić pamięci CUDA.") from error
    finally:
        GENERATION_LOCK.release()


def load_voxcpm():
    global TTS_MODEL, TORCH_MODULE
    with MODEL_LOCK:
        if TTS_MODEL is not None:
            return TTS_MODEL
        os.environ.setdefault("HF_HOME", str(HF_HOME_PATH))
        set_model_status("loading", last_error=None)
        try:
            model_loading_stage(10, "Import bibliotek i kontrola CUDA")
            import torch as torch_module
            from voxcpm import VoxCPM

            TORCH_MODULE = torch_module
            if not torch_module.cuda.is_available():
                raise RuntimeError("VoxCPM2 wymaga dostępnego CUDA; nie uruchamiam generowania na CPU.")
            cache_root = validate_hub_cache_root(huggingface_cache_directory(MODEL_ROOT))
            repository = "openbmb/VoxCPM2"
            model_loading_stage(25, "Sprawdzanie lokalnych wag")
            with interprocess_file_lock(model_repository_lock_path(cache_root, repository)):
                pinned_snapshot = _validated_hub_snapshot(cache_root, repository, VOXCPM2_REVISION)
                with VOXCPM2_ADAPTER_LOCK:
                    adapter_id = voxcpm2_adapter_selection()
                    adapter_path = None
                    if adapter_id is not None:
                        adapter_report = inspect_voxcpm2_lora_adapter(VOXCPM2_ADAPTERS_DIR / adapter_id, VOXCPM2_ADAPTERS_DIR)
                        if adapter_report.get("state") != "ready":
                            raise RuntimeError(f"Wybrany adapter VoxCPM2 nie jest gotowy: {adapter_report.get('error') or adapter_report.get('state')}.")
                        adapter_path = Path(str(adapter_report["path"]))
                    model_loading_stage(45, "Wczytywanie wag i inicjalizacja GPU")
                    loaded_model = VoxCPM.from_pretrained(
                        str(pinned_snapshot),
                        load_denoiser=False,
                        optimize=True,
                        device="cuda",
                        local_files_only=True,
                        lora_weights_path=str(adapter_path) if adapter_path is not None else None,
                    )
        except Exception as error:
            set_model_status("error", last_error=str(error), loaded_at=None, device=None)
            raise
        TTS_MODEL = VoxCPM2Adapter(loaded_model)
        set_model_status("loaded", engine_id="voxcpm2", loaded_at=time(), device=f"cuda:{torch_module.cuda.current_device()}", last_error=None)
        return TTS_MODEL


def load_reverb():
    global TTS_MODEL, TORCH_MODULE
    with MODEL_LOCK:
        if TTS_MODEL is not None:
            return TTS_MODEL
        os.environ.setdefault("HF_HOME", str(HF_HOME_PATH))
        set_model_status("loading", engine_id="reverb", last_error=None)
        try:
            model_loading_stage(10, "Import bibliotek i kontrola CUDA")
            import torch as torch_module
            from reverb_tts import TTS

            TORCH_MODULE = torch_module
            if not torch_module.cuda.is_available():
                raise RuntimeError("Reverb-TTS wymaga dostępnego CUDA; nie uruchamiam generowania na CPU.")
            cache_root = validate_hub_cache_root(huggingface_cache_directory(MODEL_ROOT))
            model_loading_stage(25, "Sprawdzanie lokalnych wag")
            repositories = ("software-mansion/Reverb-TTS", REVERB_CODEC_REPOSITORY)
            with ExitStack() as locks:
                for repository in sorted(repositories):
                    locks.enter_context(interprocess_file_lock(model_repository_lock_path(cache_root, repository)))
                reverb_snapshot = _validated_hub_snapshot(cache_root, repositories[0], REVERB_REVISION)
                codec_snapshot = _validated_hub_snapshot(cache_root, REVERB_CODEC_REPOSITORY, REVERB_CODEC_REVISION)
                model_loading_stage(45, "Wczytywanie wag i inicjalizacja GPU")
                loaded_model = TTS.from_pretrained(
                    str(reverb_snapshot),
                    variant="fp16",
                    revision=REVERB_REVISION,
                    codec=str(codec_snapshot),
                    device="cuda",
                    dtype=torch_module.float16,
                )
        except Exception as error:
            set_model_status("error", engine_id="reverb", last_error=str(error), loaded_at=None, device=None)
            raise
        TTS_MODEL = ReverbTTSAdapter(loaded_model)
        set_model_status("loaded", engine_id="reverb", loaded_at=time(), device=f"cuda:{torch_module.cuda.current_device()}", last_error=None)
        return TTS_MODEL


def _validated_hub_snapshot(cache_root: Path, repository: str, revision: str) -> Path:
    report = inspect_hub_model(cache_root, repository, expected_revision=revision)
    if not report.get("ready"):
        state = report.get("state", "missing")
        raise RuntimeError(f"Snapshot {repository}@{revision} nie przeszedł kontroli bezpieczeństwa i kompletności (stan: {state}).")
    commit = resolve_hub_revision(cache_root, repository, revision)
    if not commit:
        if len(revision) == 40 and all(character in "0123456789abcdef" for character in revision.lower()):
            commit = revision.lower()
        else:
            raise RuntimeError(f"Nie znaleziono lokalnej, przypiętej rewizji {repository}@{revision}.")
    return Path(report["path"]) / "snapshots" / commit


def load_selected_engine():
    engine_id = state_snapshot().get("tts_engine", "voxcpm2")
    # Callers hold GENERATION_LOCK. Reference transcription finishes before this point.
    for runtime in tuple(ASR_MODEL_RUNTIMES.values()):
        runtime.release_for_generation()
    if TTS_MODEL is not None and TTS_MODEL.engine_id != engine_id:
        set_model_status("unloading", engine_id=TTS_MODEL.engine_id)
        release_tts_model()
    if engine_id in DRAMA3_ENGINES:
        return load_drama3(engine_id)
    if engine_id == W4A8_ENGINE_ID:
        return load_drama3_w4a8()
    if engine_id == "reverb":
        return load_reverb()
    if engine_id == "omnivoice":
        return load_omnivoice()
    return load_voxcpm()


def load_drama3_w4a8() -> Drama3W4A8Adapter:
    global TTS_MODEL
    with MODEL_LOCK:
        if isinstance(TTS_MODEL, Drama3W4A8Adapter):
            set_model_status("loading", engine_id=W4A8_ENGINE_ID, last_error=None)
            TTS_MODEL.start(progress=model_loading_stage)
            TTS_MODEL.schedule_idle_unload()
            set_model_status("loaded", engine_id=W4A8_ENGINE_ID, loaded_at=MODEL_STATUS.get("loaded_at") or time(),
                             device="PyTorch CUDA · ComfyUI" + (" · model rezydentny" if TTS_MODEL.model_warmed else " · wagi przy pierwszym zadaniu"), last_error=None)
            return TTS_MODEL
        set_model_status("loading", engine_id=W4A8_ENGINE_ID, last_error=None)
        adapter = Drama3W4A8Adapter(
            ROOT,
            on_idle_unload=_w4a8_idle_unloaded,
            resource_settings=state_snapshot().get("w4a8_resource_settings", {}),
        )
        try:
            adapter.start(progress=model_loading_stage)
        except Exception as error:
            adapter.unload()
            set_model_status("error", engine_id=W4A8_ENGINE_ID, last_error=str(error), loaded_at=None, device=None)
            raise
        TTS_MODEL = adapter
        set_model_status("loaded", engine_id=W4A8_ENGINE_ID, loaded_at=time(),
                         device="PyTorch CUDA · ComfyUI · wagi przy pierwszym zadaniu", last_error=None)
        adapter.schedule_idle_unload()
        return adapter


def _w4a8_idle_unloaded(adapter: Drama3W4A8Adapter) -> None:
    with MODEL_LOCK:
        if TTS_MODEL is adapter and not adapter.is_running():
            set_model_status("unloaded", engine_id=W4A8_ENGINE_ID, loaded_at=None,
                             device=None, last_error=None)


def _drama3_idle_unloaded(adapter: Drama3Adapter) -> None:
    with MODEL_LOCK:
        if TTS_MODEL is adapter and not adapter.is_running():
            set_model_status("unloaded", engine_id=adapter.engine_id, loaded_at=None,
                             device=None, last_error=None)


def load_drama3(engine_id: str) -> Drama3Adapter:
    global TTS_MODEL
    with MODEL_LOCK:
        if isinstance(TTS_MODEL, Drama3Adapter) and TTS_MODEL.engine_id == engine_id:
            TTS_MODEL.start(
                drama3_session_settings(engine_id, state_snapshot().get("drama3_settings", {})),
                progress=lambda percent, message: model_loading_stage(percent, message),
            )
            set_model_status("loaded", engine_id=engine_id, loaded_at=MODEL_STATUS.get("loaded_at") or time(),
                             device="audio.cpp · model rezydentny", last_error=None)
            TTS_MODEL.schedule_idle_unload()
            return TTS_MODEL
        variant = engine_id.rsplit("-", 1)[1]
        model_loading_stage(20, "Sprawdzanie programu audio.cpp")
        path = drama3_model_path(MODEL_ROOT, variant)
        if not drama3_server_executable(ROOT).is_file():
            raise RuntimeError("Brak audiocpp_server.exe Drama 3. Zbuduj runtime według docs/plan-drama3-gguf.md.")
        model_loading_stage(40, "Sprawdzanie sumy kontrolnej wag")
        if inspect_drama3_status(MODEL_ROOT, ROOT, variant)["state"] != "ready":
            raise RuntimeError("Wagi Drama 3 są niekompletne lub mają nieprawidłową sumę SHA-256.")
        model_loading_stage(85, "Przygotowanie silnika Drama 3")
        adapter = Drama3Adapter(ROOT, path, engine_id, on_idle_unload=_drama3_idle_unloaded)
        try:
            adapter.start(
                drama3_session_settings(engine_id, state_snapshot().get("drama3_settings", {})),
                progress=lambda percent, message: model_loading_stage(percent, message),
            )
        except Exception:
            adapter.unload()
            raise
        TTS_MODEL = adapter
        set_model_status("loaded", engine_id=engine_id, loaded_at=time(), device="audio.cpp · model rezydentny", last_error=None)
        TTS_MODEL.schedule_idle_unload()
        return TTS_MODEL


def load_omnivoice():
    global TTS_MODEL, OMNIVOICE_WORKER
    with MODEL_LOCK:
        if isinstance(TTS_MODEL, OmniVoiceAdapter):
            return TTS_MODEL
        with OMNIVOICE_INSTALL_LOCK:
            if OMNIVOICE_INSTALL_STATE["status"] in {"preparing", "installing_runtime", "downloading", "cancelling"}:
                raise RuntimeError("OmniVoice jest właśnie instalowany. Poczekaj na zakończenie instalacji.")
        if not OMNIVOICE_STORAGE_LOCK.acquire(blocking=False):
            raise RuntimeError("Pliki OmniVoice są właśnie zmieniane. Spróbuj ponownie po zakończeniu operacji.")
        try:
            return _load_omnivoice_locked()
        finally:
            OMNIVOICE_STORAGE_LOCK.release()


def _load_omnivoice_locked():
    global TTS_MODEL, OMNIVOICE_WORKER
    with MODEL_LOCK:
        if isinstance(TTS_MODEL, OmniVoiceAdapter):
            return TTS_MODEL
        inspection = inspect_model(OMNIVOICE_MODEL_DIR)
        if inspection.state != "ready":
            missing = ", ".join(inspection.missing) or "sprawdź instalację modelu"
            raise RuntimeError(f"OmniVoice nie jest gotowy. Brakuje: {missing}.")
        adapter_id = omnivoice_adapter_selection()
        adapter_path = OMNIVOICE_ADAPTERS_DIR / adapter_id if adapter_id else None
        if adapter_path is not None and inspect_lora_adapter(adapter_path, OMNIVOICE_ADAPTERS_DIR).get("state") != "ready":
            raise RuntimeError("Wybrany adapter OmniVoice jest niekompletny. Wybierz inny adapter albo model bazowy.")
        worker = OmniVoiceWorker(ROOT, OMNIVOICE_MODEL_DIR, omnivoice_python_path(), adapter_path=adapter_path, adapter_root=OMNIVOICE_ADAPTERS_DIR)
        set_model_status("loading", engine_id="omnivoice", last_error=None)
        try:
            model_loading_stage(40, "Uruchamianie procesu OmniVoice")
            result = worker.load()
        except Exception as error:
            worker.close()
            set_model_status("error", engine_id="omnivoice", last_error=str(error), loaded_at=None, device=None)
            raise
        OMNIVOICE_WORKER = worker
        TTS_MODEL = OmniVoiceAdapter(worker)
        set_model_status("loaded", engine_id="omnivoice", loaded_at=time(), device=result.get("device", "cuda:0"), last_error=None)
        return TTS_MODEL


def _w4a8_generation_requests(lines: list[dict[str, Any]], segments_by_line: dict[str, list[dict[str, Any]]],
                             state: dict[str, Any], model: Drama3W4A8Adapter,
                             game_reference: Callable[[str, Path], Path],
                             reference_cache_dir: Path) -> list[dict[str, Any]]:
    requests = []
    tuned_references: dict[str, Path] = {}
    for line in lines:
        request_segments = []
        for segment in segments_by_line[line["id"]]:
            speaker_id = segment.get("speaker_id", NARRATOR_PROFILE_ID)
            profile, reference_path, _ = profile_reference(speaker_id, state)
            if not profile or not reference_path:
                raise RuntimeError(f"Brak próbki głosu dla {speaker_id}.")
            if profile.get("kind") == "game_pl":
                reference_path = game_reference(profile["game_resref"], reference_path)
            prompt_path, prompt_transcript = drama3_reference(speaker_id, profile, state)
            transcript = prompt_transcript if prompt_path else str(profile.get("transcript", ""))
            if not transcript.strip():
                raise RuntimeError(f"Brak potwierdzonej transkrypcji próbki dla {speaker_id}.")
            speech_text = speech_text_for_speaker(segment["text"], speaker_id, state)
            direction = applicable_acting_direction(segment, state)
            if segment.get("inline_style") == "rozbawienie" or (direction and direction.get("delivery") == "laughing"):
                speech_text = "[laughs] " + speech_text
            options = engine_generation_options(
                W4A8_ENGINE_ID, model, speech_text,
                {**profile, "drama3_settings": state.get("drama3_settings", {})}, reference_path,
                prompt_path=prompt_path, prompt_transcript=prompt_transcript,
            )
            tuning = effective_reference_tuning(
                options.get("options", {}).get("reference_tuning", {}),
                options.get("options", {}).get("reference_gender", {}),
            )
            voice_reference = Path(options["voice_ref"])
            if any(tuning.values()):
                cache_key = hashlib.sha256(
                    (str(voice_reference.resolve()) + json.dumps(tuning, sort_keys=True)).encode("utf-8")
                ).hexdigest()
                tuned_reference = tuned_references.get(cache_key)
                if tuned_reference is None:
                    samples, sample_rate = read_tuned_reference(voice_reference, tuning)
                    tuned_reference = reference_cache_dir / f"{cache_key}.wav"
                    sf.write(tuned_reference, samples, sample_rate, format="WAV", subtype="PCM_16")
                    tuned_references[cache_key] = tuned_reference
                voice_reference = tuned_reference
            request_segments.append({
                "speaker_id": speaker_id, "text": options["text"],
                "reference_audio": str(voice_reference), "reference_text": options["reference_text"],
            })
        seed = int(hashlib.sha256(line["id"].encode("utf-8")).hexdigest()[:12], 16)
        requests.append({"line_id": line["id"], "segments": request_segments, "seed": seed,
                         "temperature": 1.0, "top_p": 0.9})
    return requests


def persistGeneratedAudioFiles(line: dict[str, Any], combined: numpy.ndarray, sampleRate: int,
                               generationState: dict[str, Any], engineId: str, jobId: str,
                               cancelEvent: threading.Event) -> None:
    outputProfile = normalize_audio_output_profile(
        generationState.get("audio_output_profile", DEFAULT_AUDIO_OUTPUT_PROFILE),
    )
    filename = audio_artifact_filename(line, outputProfile, variant=True)
    destination = audio_artifact_path(line, filename)
    if destination is None:
        raise RuntimeError("Nie udało się przygotować bezpiecznej ścieżki wyjściowego nagrania.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.stem + ".tmp-" + uuid.uuid4().hex[:8] + destination.suffix)
    marker = audio_text_marker_path(line)
    markerTemporary = marker.with_name(marker.stem + ".tmp-" + uuid.uuid4().hex[:8] + ".json")
    try:
        write_audio_file(combined, sampleRate, temporary, outputProfile)
        markerData = {
            **update_audio_storage_marker(line, filename, outputProfile),
            "generation_sha256": generation_signature(line, line["polish_text"], generationState),
        }
        markerTemporary.write_text(json.dumps(markerData, ensure_ascii=False), encoding="utf-8")
        with JOB_LOCK:
            if cancelEvent.is_set():
                raise GenerationCancelled()
            revision = archive_model_audio(
                line, engineId, temporary, markerData["generation_sha256"], line["polish_text"], jobId,
            )
            temporary.replace(destination)
            markerData = {**markerData, "model_audio": {"engine": engineId, "revision": revision}}
            markerTemporary.write_text(json.dumps(markerData, ensure_ascii=False), encoding="utf-8")
            markerTemporary.replace(marker)
    finally:
        temporary.unlink(missing_ok=True)
        markerTemporary.unlink(missing_ok=True)


def run_generation(
    job_id: str,
    lines: list[dict[str, Any]],
    generation_state: dict[str, Any],
    cancel_event: threading.Event,
) -> None:
    job_started_at = perf_counter()
    engine_id = generation_state.get("tts_engine", "voxcpm2")
    LOGGER.info("Generowanie %s: rozpoczęto, silnik %s, kwestii %s.", job_id, engine_id, len(lines))
    with JOB_LOCK:
        if not cancel_event.is_set():
            JOBS[job_id] = {**JOBS[job_id], "state": "running"}
    try:
        if cancel_event.is_set():
            raise GenerationCancelled()
        segments_by_line = {}
        speakers = set()
        for line in lines:
            if cancel_event.is_set():
                raise GenerationCancelled()
            segments = line_synthesis_segments(line, line["polish_text"], engine_id)
            segments_by_line[line["id"]] = segments
            speakers.update(segment.get("speaker_id", NARRATOR_PROFILE_ID) for segment in segments)
        for speaker in sorted(speakers):
            if cancel_event.is_set():
                raise GenerationCancelled()
            with JOB_LOCK:
                JOBS[job_id] = {**JOBS[job_id], "preparing_reference": speaker}
            updated = ensure_voice_transcript(speaker, generation_state)
            if speaker in updated["voice_profiles"]:
                generation_state = {**generation_state, "voice_profiles": {
                    **generation_state["voice_profiles"], speaker: updated["voice_profiles"][speaker],
                }}
        with JOB_LOCK:
            JOBS[job_id] = {**JOBS[job_id], "preparing_reference": None}
        with GENERATION_LOCK, ExitStack() as references:
            @lru_cache(maxsize=None)
            def game_reference(key: str, archive: Path) -> Path:
                source = {"kind": "game_pl", "game_resref": key}
                return references.enter_context(synthesis_reference(source, archive))

            def raise_if_cancelled() -> None:
                if cancel_event.is_set():
                    raise GenerationCancelled()

            synthesis_dependencies = DialogueSynthesisDependencies(
                profile_reference=profile_reference,
                game_reference=game_reference,
                applicable_acting_direction=applicable_acting_direction,
                normalized_voice_controls=normalized_voice_controls,
                acting_instruction=acting_instruction,
                drama3_reference=drama3_reference,
                hifi_prompt_reference=hifi_prompt_reference,
                speech_text_for_speaker=speech_text_for_speaker,
                engine_generation_options=engine_generation_options,
                tracked_generate=tracked_generate,
                finish_generated_audio=finish_generated_audio,
                raise_if_cancelled=raise_if_cancelled,
                drama3_engines=DRAMA3_ENGINE_IDS,
                narrator_profile_id=NARRATOR_PROFILE_ID,
            )

            LOGGER.info("Generowanie %s: ładowanie silnika %s.", job_id, engine_id)
            model = load_selected_engine()
            if cancel_event.is_set():
                raise GenerationCancelled()
            if model.engine_id != engine_id:
                raise RuntimeError("Silnik został zmieniony po dodaniu zadania do kolejki.")
            LOGGER.info("Generowanie %s: silnik %s jest gotowy.", job_id, engine_id)
            tokens_by_line = {}
            for line in lines:
                if cancel_event.is_set():
                    raise GenerationCancelled()
                tokens_by_line[line["id"]] = sum(
                    model.count_tokens(segment_token_text(engine_id, model, {
                        **segment,
                        "text": speech_text_for_speaker(segment["text"], segment.get("speaker_id", NARRATOR_PROFILE_ID), generation_state),
                    }, generation_state))
                    for segment in segments_by_line[line["id"]]
                )
            with JOB_LOCK:
                JOBS[job_id] = {**JOBS[job_id], "total_tokens": sum(tokens_by_line.values())}

            def persistGeneratedLine(index: int, line: dict[str, Any], combined: numpy.ndarray,
                                     sampleRate: int, lineStartedAt: float) -> None:
                if cancel_event.is_set():
                    raise GenerationCancelled()
                persistGeneratedAudioFiles(
                    line, combined, sampleRate, generation_state, engine_id, job_id, cancel_event,
                )
                with JOB_LOCK:
                    invalidate_project_audio_status_cache({line["id"]})
                    update_state(lambda current: {
                        **current, "approved_ids": [item for item in current["approved_ids"] if item != line["id"]],
                    })
                    LINE_JOB_STATUS[line["id"]] = "generated"
                    updated_job = {
                        **JOBS[job_id],
                        "completed": max(JOBS[job_id]["completed"], index),
                        "completed_tokens": JOBS[job_id]["completed_tokens"] + tokens_by_line[line["id"]],
                    }
                    JOBS[job_id] = updated_job
                elapsed = perf_counter() - lineStartedAt
                record_runtime_stats("dialogue", {
                    "files": 1, "seconds": elapsed,
                    "audio_seconds": len(combined) / sampleRate, "calls": 1,
                }, engine_id)
                job_elapsed = max(perf_counter() - job_started_at, 0.001)
                LOGGER.info(
                    "Generowanie %s: [%s/%s] STRREF %s · %s — gotowe, audio %.1f s, czas %.1f s, średnio %.3f kwestii/s.",
                    job_id, index, len(lines), line.get("strref", line["id"]),
                    line.get("speaker_name", "Nieznana postać"), len(combined) / sampleRate,
                    elapsed, index / job_elapsed,
                )

            def recordLineError(index: int, line: dict[str, Any], error: Exception,
                                lineStartedAt: float) -> None:
                if cancel_event.is_set():
                    raise GenerationCancelled()
                with JOB_LOCK:
                    LINE_JOB_STATUS[line["id"]] = "error"
                    errors = [*JOBS[job_id]["errors"], {"line_id": line["id"], "message": str(error)}]
                    JOBS[job_id] = {
                        **JOBS[job_id],
                        "failed": JOBS[job_id]["failed"] + 1,
                        "completed": max(JOBS[job_id]["completed"], index),
                        "errors": errors[-50:],
                    }
                elapsed = perf_counter() - lineStartedAt
                record_runtime_stats("dialogue", {"seconds": elapsed, "calls": 1, "failures": 1}, engine_id)
                LOGGER.exception(
                    "Generowanie %s: [%s/%s] STRREF %s · %s — błąd: %s.",
                    job_id, index, len(lines), line.get("strref", line["id"]),
                    line.get("speaker_name", "Nieznana postać"), error,
                    exc_info=(type(error), error, error.__traceback__),
                )

            w4a8_audio = None
            if engine_id == W4A8_ENGINE_ID:
                linesById = {line["id"]: line for line in lines}
                indexesById = {line["id"]: index for index, line in enumerate(lines, start=1)}
                lineStartedAt: dict[str, float] = {}
                lineBatchStartedAt: dict[int, float] = {}
                lineBatchKeyById: dict[str, int] = {}
                lineBatchSizeById: dict[str, int] = {}
                lineBatchElapsed: dict[int, float] = {}

                def startW4a8Line(line_id: str, completed: int, total: int,
                                  batch_size: int = 1, batch_start: int | None = None) -> None:
                    if cancel_event.is_set():
                        raise GenerationCancelled()
                    batch_key = completed if batch_start is None else batch_start
                    if completed == batch_key:
                        lineBatchStartedAt[batch_key] = perf_counter()
                        lineBatchElapsed.pop(batch_key, None)
                    lineBatchKeyById[line_id] = batch_key
                    lineBatchSizeById[line_id] = max(1, batch_size)
                    with JOB_LOCK:
                        lineStartedAt[line_id] = perf_counter()
                        LINE_JOB_STATUS[line_id] = "generating"
                        current_job = JOBS[job_id]
                        JOBS[job_id] = {
                            **current_job,
                            **({"current": line_id} if completed == batch_key else {}),
                            "runtime_total": total,
                        }

                def w4a8LineElapsed(line_id: str) -> float:
                    batch_size = lineBatchSizeById.get(line_id, 1)
                    batch_key = lineBatchKeyById.get(line_id)
                    if batch_size > 1 and batch_key is not None:
                        elapsed = lineBatchElapsed.get(batch_key)
                        if elapsed is None:
                            elapsed = max(perf_counter() - lineBatchStartedAt.get(batch_key, perf_counter()), 0.001)
                            lineBatchElapsed[batch_key] = elapsed
                        return elapsed / batch_size
                    return max(perf_counter() - lineStartedAt.get(line_id, perf_counter()), 0.001)

                def saveW4a8Line(line_id: str, samples: numpy.ndarray) -> None:
                    line = linesById[line_id]
                    startedAt = perf_counter() - w4a8LineElapsed(line_id)
                    try:
                        combined = finish_generated_audio(samples, model.sample_rate)
                        persistGeneratedLine(indexesById[line_id], line, combined, model.sample_rate, startedAt)
                    except GenerationCancelled:
                        raise
                    except Exception as error:
                        recordLineError(indexesById[line_id], line, error, startedAt)

                def failW4a8Line(line_id: str, error: Exception) -> None:
                    line = linesById[line_id]
                    recordLineError(indexesById[line_id], line, error, perf_counter() - w4a8LineElapsed(line_id))

                def updateW4a8Progress(completed: int, total: int) -> None:
                    if cancel_event.is_set():
                        raise GenerationCancelled()
                    with JOB_LOCK:
                        JOBS[job_id] = {**JOBS[job_id],
                                       "runtime_completed": completed, "runtime_total": total}

                with tempfile.TemporaryDirectory(prefix="w4a8-reference-tuning-") as reference_directory:
                    batch_requests = _w4a8_generation_requests(
                        lines, segments_by_line, generation_state, model, game_reference, Path(reference_directory),
                    )
                    w4a8_audio = model.generate_batch(batch_requests, cancel_event=cancel_event,
                                                      progress_callback=updateW4a8Progress,
                                                      lineStartedCallback=startW4a8Line,
                                                      resultCallback=saveW4a8Line,
                                                      errorCallback=failW4a8Line)
                set_model_status("loaded", engine_id=W4A8_ENGINE_ID, device="PyTorch CUDA · ComfyUI · model rezydentny", last_error=None)

            for index, line in enumerate(lines, start=1):
                if w4a8_audio is not None:
                    continue
                if cancel_event.is_set():
                    break
                line_started_at = perf_counter()
                strref = line.get("strref", line.get("id", "?"))
                speaker_name = line.get("speaker_name", "Nieznana postać")
                with JOB_LOCK:
                    if cancel_event.is_set():
                        break
                    JOBS[job_id] = {**JOBS[job_id], "current": line["id"]}
                    LINE_JOB_STATUS[line["id"]] = "generating"
                LOGGER.info("Generowanie %s: [%s/%s] STRREF %s · %s — rozpoczęto.", job_id, index, len(lines), strref, speaker_name)
                try:
                    rendered_line = render_dialogue_line(
                        line, segments_by_line[line["id"]], model, engine_id, generation_state,
                        job_id, cancel_event, synthesis_dependencies,
                    )
                    persistGeneratedLine(index, line, rendered_line.audio,
                                         rendered_line.sample_rate, line_started_at)
                except GenerationCancelled:
                    with JOB_LOCK:
                        LINE_JOB_STATUS[line["id"]] = "cancelled"
                        JOBS[job_id] = {**JOBS[job_id], "current": None}
                    LOGGER.info("Generowanie %s: przerwano STRREF %s; niedokończone audio odrzucono.", job_id, strref)
                    break
                except Exception as error:
                    if cancel_event.is_set():
                        with JOB_LOCK:
                            LINE_JOB_STATUS[line["id"]] = "cancelled"
                            JOBS[job_id] = {**JOBS[job_id], "current": None}
                        LOGGER.info("Generowanie %s: przerwano STRREF %s; wynik kwestii odrzucono.", job_id, strref)
                        break
                    recordLineError(index, line, error, line_started_at)
        with JOB_LOCK:
            state = (
                "cancelled" if cancel_event.is_set()
                else "completed_with_errors" if JOBS[job_id]["failed"]
                else "completed"
            )
            if state == "cancelled":
                for line in lines:
                    if LINE_JOB_STATUS.get(line["id"]) in {"queued", "generating"}:
                        LINE_JOB_STATUS[line["id"]] = "cancelled"
            finished_at = time()
            JOBS[job_id] = {**JOBS[job_id], "state": state, "current": None, "finished_at": finished_at}
            task_seconds = max(0, finished_at - JOBS[job_id]["started_at"])
            completed = JOBS[job_id]["completed"]
            failed = JOBS[job_id]["failed"]
        LOGGER.info("Generowanie %s: %s, zakończono %s/%s kwestii, błędy %s, czas %.1f s.", job_id, state, completed, len(lines), failed, perf_counter() - job_started_at)
        record_runtime_stats("dialogue", {"task_seconds": task_seconds}, engine_id)
    except GenerationCancelled:
        with JOB_LOCK:
            for line in lines:
                if LINE_JOB_STATUS.get(line["id"]) in {"queued", "generating"}:
                    LINE_JOB_STATUS[line["id"]] = "cancelled"
            finished_at = time()
            JOBS[job_id] = {**JOBS[job_id], "state": "cancelled", "current": None, "finished_at": finished_at}
            task_seconds = max(0, finished_at - JOBS[job_id]["started_at"])
        LOGGER.info("Generowanie %s: anulowano przed zapisem nieukończonego audio.", job_id)
        record_runtime_stats("dialogue", {"task_seconds": task_seconds}, engine_id)
    except Exception as error:
        with JOB_LOCK:
            finished_at = time()
            cancelled = cancel_event.is_set()
            previous_job = JOBS[job_id]
            pending_lines = []
            for line in lines:
                if LINE_JOB_STATUS.get(line["id"]) in {"queued", "generating"}:
                    LINE_JOB_STATUS[line["id"]] = "cancelled" if cancelled else "error"
                    pending_lines.append(line)
            previous_errors = previous_job["errors"]
            errors = previous_errors if cancelled else [
                *previous_errors,
                {"message": str(error), "line_ids": [line["id"] for line in pending_lines]},
            ]
            completed = previous_job["completed"]
            failed = previous_job["failed"]
            if not cancelled:
                completed = max(completed, previous_job["completed"] + len(pending_lines))
                failed += len(pending_lines)
            JOBS[job_id] = {
                **previous_job,
                "state": "cancelled" if cancelled else "failed",
                "current": None,
                "finished_at": finished_at,
                "completed": completed,
                "failed": failed,
                "errors": errors[-50:],
            }
            task_seconds = max(0, finished_at - JOBS[job_id]["started_at"])
        if cancelled:
            LOGGER.info("Generowanie %s: anulowano podczas przygotowania silnika.", job_id)
        else:
            LOGGER.exception("Generowanie %s: zadanie zakończyło się błędem: %s", job_id, error)
        record_runtime_stats("dialogue", {"task_seconds": task_seconds}, engine_id)
    finally:
        with JOB_LOCK:
            CANCEL_EVENTS.pop(job_id, None)


def audio_response(path: Path, media_type: str, request: Request) -> StreamingResponse:
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono nagrania.")
    size = path.stat().st_size
    range_header = request.headers.get("range")
    start, end, status = 0, size - 1, 200
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}
    if range_header:
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
        if not match:
            raise HTTPException(status_code=416, detail="Nieprawidłowy zakres audio.")
        if not match.group(1):
            start = max(0, size - int(match.group(2) or 0))
        else:
            start = int(match.group(1))
            if match.group(2):
                end = min(size - 1, int(match.group(2)))
        if start > end or start >= size:
            raise HTTPException(status_code=416, detail="Zakres poza plikiem audio.")
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    length = end - start + 1
    headers["Content-Length"] = str(length)

    def chunks() -> Iterator[bytes]:
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining:
                chunk = handle.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(chunks(), status_code=status, media_type=media_type, headers=headers)


@app.post("/api/audio/{line_id}/quality-check")
def check_generated_audio_quality(line_id: str) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    if LINE_JOB_STATUS.get(line_id) in {"queued", "generating"}:
        raise HTTPException(status_code=409, detail="Poczekaj na zakończenie generowania tej kwestii.")
    if not AUDIO_QUALITY_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Trwa już inna kontrola jakości audio. Spróbuj ponownie za chwilę.")
    try:
        return _check_audio_quality_for_line(line_id, line)
    finally:
        AUDIO_QUALITY_LOCK.release()


@app.post("/api/sigil/catalog/{strref}/polish-audio/{sample_id}/quality-check")
def check_sigil_catalog_audio_quality(strref: int, sample_id: str) -> dict[str, Any]:
    if strref < 0 or strref > 0xFFFFFF or not re.fullmatch(r"[a-f0-9]{32}", sample_id):
        raise HTTPException(status_code=400, detail="Nieprawidłowy wpis lub identyfikator próbki.")
    item = _sigilCatalogGenerationItem(strref)
    current_state = state_snapshot()
    expected_text = _sigilCatalogStateValue(
        current_state, "sigil_text_overrides", item, str(item.get("project_language_game_text") or ""),
    )
    sample_match = next((
        (speaker_id, sample)
        for speaker_id, samples in current_state.get("voice_samples", {}).items()
        for sample in samples
        if sample.get("id") == sample_id
        and sample.get("purpose") == "sigil-catalog-polish"
        and sample.get("sigil_catalog_strref") == strref
        and _sigilCatalogSampleMatchesCurrentContent(sample, item, str(expected_text))
    ), None)
    if sample_match is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono próbki audio katalogu.")
    speaker_id, sample = sample_match
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono profilu głosu próbki.")
    if sample.get("text_sha256") != text_hash(str(expected_text)):
        raise HTTPException(status_code=409, detail="Audio pochodzi z innego tekstu. Wygeneruj aktualną próbkę przed kontrolą.")
    speaker_directory = VOICE_SAMPLE_DIR / speaker_id
    is_junction = getattr(speaker_directory, "is_junction", lambda: False)()
    sample_root = speaker_directory.resolve()
    voice_sample_root = VOICE_SAMPLE_DIR.resolve()
    audio_path = speaker_directory / f"{sample_id}.wav"
    if (
        speaker_directory.is_symlink() or is_junction or sample_root.parent != voice_sample_root
        or audio_path.is_symlink() or audio_path.resolve().parent != sample_root or not audio_path.is_file()
    ):
        raise HTTPException(status_code=404, detail="Nie można odczytać zapisanego audio.")
    if not AUDIO_QUALITY_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Trwa już inna kontrola jakości audio. Spróbuj ponownie za chwilę.")
    try:
        try:
            audio_bytes = _read_bounded_quality_audio(audio_path)
        except OverflowError as error:
            raise HTTPException(status_code=413, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except OSError as error:
            raise HTTPException(status_code=404, detail="Nie można odczytać zapisanego audio.") from error
        if not str(expected_text).strip():
            raise HTTPException(status_code=409, detail="Ta próbka nie ma tekstu do porównania.")
        runtime = _asr_runtime()
        if not runtime.status().get("ready"):
            raise HTTPException(status_code=409, detail="Brakuje lokalnego modelu Whisper. Zainstaluj go w zakładce Dubbing hybrydowy.")
        try:
            recognized = runtime.transcribe(audio_bytes)
            waveform = analyze_audio(audio_bytes)
        except (ValueError, RuntimeError) as error:
            LOGGER.warning("Kontrola jakości audio katalogu dla STRREF %s nie powiodła się: %s", strref, error)
            raise HTTPException(status_code=422, detail=str(error)[:400]) from error
        latest_state = state_snapshot()
        latest_text = _sigilCatalogStateValue(
            latest_state, "sigil_text_overrides", item, str(item.get("project_language_game_text") or ""),
        )
        latest_sample = next((
            candidate
            for candidate in latest_state.get("voice_samples", {}).get(speaker_id, [])
            if candidate.get("id") == sample_id
            and candidate.get("purpose") == "sigil-catalog-polish"
            and candidate.get("sigil_catalog_strref") == strref
            and _sigilCatalogSampleMatchesCurrentContent(candidate, item, str(latest_text))
        ), None)
        try:
            latest_audio_hash = hashlib.sha256(_read_bounded_quality_audio(audio_path)).hexdigest()
        except (OverflowError, ValueError, OSError) as error:
            raise HTTPException(status_code=409, detail="Tekst lub audio zmieniło się podczas kontroli. Uruchom ją ponownie.") from error
        audio_hash = hashlib.sha256(audio_bytes).hexdigest()
        if latest_audio_hash != audio_hash or latest_text != expected_text or not latest_sample or latest_sample.get("text_sha256") != text_hash(str(latest_text)):
            raise HTTPException(status_code=409, detail="Tekst lub audio zmieniło się podczas kontroli. Uruchom ją ponownie.")
        recognized_text = str(recognized.get("text", ""))
        return {
            "strref": strref, "sample_id": sample_id, "expected_text": str(expected_text),
            "recognized_text": recognized_text, "comparison": compare_transcripts(str(expected_text), recognized_text),
            "waveform": waveform, "audio_sha256": audio_hash, "informational_only": True,
        }
    finally:
        AUDIO_QUALITY_LOCK.release()


def _check_audio_quality_for_line(line_id: str, line: dict[str, Any]) -> dict[str, Any]:
    current_state = state_snapshot()
    if not has_saved_generated_audio(line, current_state):
        raise HTTPException(status_code=409, detail="Najpierw wygeneruj polskie audio dla tej kwestii.")
    audio_path = active_generated_path(line)
    try:
        audio_bytes = _read_bounded_quality_audio(audio_path)
    except OverflowError as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except OSError as error:
        raise HTTPException(status_code=404, detail="Nie można odczytać zapisanego audio.") from error
    expected_text = _quality_expected_text(line, current_state)
    if not expected_text:
        raise HTTPException(status_code=409, detail="Ta kwestia nie ma tekstu do porównania.")
    runtime = _asr_runtime()
    if not runtime.status().get("ready"):
        raise HTTPException(status_code=409, detail="Brakuje lokalnego modelu Whisper. Zainstaluj go w zakładce Dubbing hybrydowy.")
    try:
        recognized = runtime.transcribe(audio_bytes)
        waveform = analyze_audio(audio_bytes)
    except (ValueError, RuntimeError) as error:
        LOGGER.warning("Kontrola jakości audio dla STRREF %s nie powiodła się: %s", line["strref"], error)
        raise HTTPException(status_code=422, detail=str(error)[:400]) from error
    current_path = active_generated_path(line)
    try:
        latest_audio_hash = hashlib.sha256(_read_bounded_quality_audio(current_path)).hexdigest()
    except OverflowError as error:
        raise HTTPException(status_code=409, detail="Audio zmieniło się podczas kontroli. Uruchom ją ponownie.") from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail="Audio zmieniło się podczas kontroli. Uruchom ją ponownie.") from error
    except OSError as error:
        raise HTTPException(status_code=409, detail="Audio zmieniło się podczas kontroli. Uruchom ją ponownie.") from error
    latest_text = _quality_expected_text(line, state_snapshot())
    audio_hash = hashlib.sha256(audio_bytes).hexdigest()
    if latest_audio_hash != audio_hash or latest_text != expected_text:
        raise HTTPException(status_code=409, detail="Tekst lub audio zmieniło się podczas kontroli. Uruchom ją ponownie.")
    return {
        "line_id": line_id,
        "strref": line["strref"],
        "expected_text": expected_text,
        "recognized_text": str(recognized.get("text", "")),
        "comparison": compare_transcripts(expected_text, str(recognized.get("text", ""))),
        "waveform": waveform,
        "audio_sha256": audio_hash,
        "informational_only": True,
    }


@app.get("/api/media/voice/{speaker_id}")
def voice_audio(speaker_id: str, request: Request) -> Response:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    profile, path, _ = profile_reference(speaker_id)
    if profile and profile.get("kind") == "game_pl":
        return game_voice_audio(profile["game_resref"])
    if not path:
        message = "Narrator nie ma próbki referencyjnej." if speaker_id == NARRATOR_PROFILE_ID else "Postać nie ma próbki referencyjnej."
        raise HTTPException(status_code=404, detail=message)
    if path.suffix.lower() == ".wav":
        with path.open("rb") as handle:
            signature = handle.read(4)
    else:
        signature = b""
    media_type = "audio/ogg" if path.suffix.lower() == ".ogg" or signature == b"OggS" else "audio/wav"
    if path.suffix.lower() == ".flac":
        media_type = "audio/flac"
    return audio_response(path, media_type, request)


_game_voice_router, _game_voice_handlers = create_game_voice_router(
    GameVoiceRouterDependencies(
        game_root=lambda: GAME_ROOT_AT_START,
        characters=lambda: list(CHARACTER_BY_ID.values()),
        valid_profile_id=lambda speaker_id: valid_voice_profile_id(speaker_id),
        asr_runtime=lambda: _asr_runtime(),
        logger=LOGGER,
        audio_errors=lambda: game_audio_errors(),
    )
)
app.include_router(_game_voice_router)
list_game_voices = _game_voice_handlers.list_game_voices
game_voice_audio = _game_voice_handlers.game_voice_audio
suggest_game_voice_transcript = _game_voice_handlers.suggest_game_voice_transcript
_voice_reference_router, _voice_reference_handlers = create_voice_reference_router(
    VoiceReferenceRouterDependencies(
        game_root=lambda: GAME_ROOT_AT_START,
        nameless_profile_id=lambda: NAMELESS_PROFILE_ID,
        valid_profile_id=lambda speaker_id: valid_voice_profile_id(speaker_id),
        default_reference=lambda speaker_id, state: default_reference(speaker_id, state),
        voice_controls_for_speaker=lambda speaker_id, controls: voice_controls_for_speaker(speaker_id, controls),
        update_state=lambda transform: update_state(transform),
        audio_errors=lambda: game_audio_errors(),
    )
)
app.include_router(_voice_reference_router)
activate_game_voice = _voice_reference_handlers.activate_game_voice
_local_voice_file_router, _local_voice_file_handlers = create_local_voice_file_router(
    LocalVoiceFileDependencies(
        voice_directory=lambda: VOICE_DIR,
        sample_directory=lambda: VOICE_SAMPLE_DIR,
        voice_samples_lock=lambda: LOCAL_VOICE_IMPORT_LOCK,
        state_lock=lambda: STATE_LOCK,
        state_snapshot=lambda: state_snapshot(),
        update_state=lambda transform: update_state(transform),
        save_state=lambda state: save_state(state),
        valid_profile_id=lambda speaker_id: valid_voice_profile_id(speaker_id),
        character_by_id=lambda: CHARACTER_BY_ID,
        narrator_profile_id=lambda: NARRATOR_PROFILE_ID,
        project_default_voice_controls=lambda speaker_id, *args: project_default_voice_controls(speaker_id, *args),
        voice_controls_for_speaker=lambda speaker_id, controls: voice_controls_for_speaker(speaker_id, controls),
        audio_response=lambda path, media_type, request: audio_response(path, media_type, request),
        max_upload_bytes=MAX_UPLOAD_BYTES,
        max_import_bytes=MAX_LOCAL_VOICE_IMPORT_BYTES,
        logger=LOGGER,
    )
)
app.include_router(_local_voice_file_router)
_voice_local_file_owner = _local_voice_file_handlers.owner
_voice_local_file = _local_voice_file_handlers.path
_voice_local_filename_key = _local_voice_file_handlers.filename_key
_voice_local_active_files = _local_voice_file_handlers.active_files
_voice_local_files = _local_voice_file_handlers.files
_normalize_local_voice_wav = _local_voice_file_handlers.normalize_wav
_store_local_voice_sample = _local_voice_file_handlers.store_sample
_import_local_voice_files = _local_voice_file_handlers._import_local_voice_files
_profile_reference_router, _profile_reference_handlers = create_profile_reference_router(
    ProfileReferenceRouterDependencies(
        valid_profile_id=lambda speaker_id: valid_voice_profile_id(speaker_id),
        narrator_profile_id=lambda: NARRATOR_PROFILE_ID,
        state_snapshot=lambda: state_snapshot(),
        default_reference=lambda speaker_id, *args: default_reference(speaker_id, *args),
        reference_language=lambda payload, fallback: reference_language(payload, fallback),
        normalized_voice_controls=lambda payload, fallback: normalized_voice_controls(payload, fallback),
        voice_controls_for_speaker=lambda speaker_id, controls: voice_controls_for_speaker(speaker_id, controls),
        line_by_id=lambda line_id: LINE_BY_ID.get(line_id),
        voice_directory=lambda: VOICE_DIR,
        local_voice_import_lock=lambda: LOCAL_VOICE_IMPORT_LOCK,
        voice_local_file=lambda filename: _voice_local_file(filename),
        profile_reference=lambda speaker_id, state: profile_reference(speaker_id, state),
        update_state=lambda transform: update_state(transform),
        voice_profile_view=lambda speaker_id, **kwargs: voice_profile_view(speaker_id, **kwargs),
    )
)
app.include_router(_profile_reference_router)
set_voice_reference = _profile_reference_handlers.set_voice_reference
confirm_voice_reference = _profile_reference_handlers.confirm_voice_reference
reset_voice_reference = _profile_reference_handlers.reset_voice_reference
_voice_sample_router, _voice_sample_handlers = create_voice_sample_router(
    VoiceSampleRouterDependencies(
        valid_profile_id=lambda speaker_id: valid_voice_profile_id(speaker_id),
        local_voice_import_lock=lambda: LOCAL_VOICE_IMPORT_LOCK,
        state_snapshot=lambda: state_snapshot(),
        confirmed_sample_transcript=lambda sample: confirmed_voice_sample_transcript(sample),
        sample_directory=lambda: VOICE_SAMPLE_DIR,
        voice_directory=lambda: VOICE_DIR,
        default_reference=lambda speaker_id, *args: default_reference(speaker_id, *args),
        project_default_voice_controls=lambda speaker_id, *args: project_default_voice_controls(speaker_id, *args),
        voice_controls_for_speaker=lambda speaker_id, controls: voice_controls_for_speaker(speaker_id, controls),
        update_state=lambda transform: update_state(transform),
        voice_profile_view=lambda speaker_id: voice_profile_view(speaker_id),
        audio_response=lambda path, media_type, request: audio_response(path, media_type, request),
        narrator_profile_id=lambda: NARRATOR_PROFILE_ID,
        speaker_name=lambda speaker_id: (
            "Narrator" if speaker_id == NARRATOR_PROFILE_ID
            else CHARACTER_BY_ID.get(speaker_id, {}).get("speaker_name", speaker_id)
        ),
        logger=LOGGER,
    )
)
app.include_router(_voice_sample_router)
activate_voice_sample = _voice_sample_handlers.activate_voice_sample
assign_voice_sample = _voice_sample_handlers.assign_voice_sample
delete_voice_sample = _voice_sample_handlers.delete_voice_sample
voice_sample_audio = _voice_sample_handlers.voice_sample_audio
_dialogue_router, _dialogue_handlers = create_dialogue_router(
    DialogueRouterDependencies(
        state_snapshot=lambda: dialogue_state_snapshot(),
        excluded_strrefs=lambda state, replacements: excluded_strrefs(state, replacements),
        query_dependencies=lambda: _dialogue_query_dependencies(),
        query_dialogues=lambda **kwargs: query_dialogues(**kwargs),
        model_audio_storage_root=lambda: model_audio_storage_root(),
        read_model_audio=lambda line, engine, **kwargs: read_model_audio(line, engine, **kwargs),
        hybrid_record_items=lambda state: _hybrid_record_items(state),
        line_view=lambda *args: line_view(*args),
    )
)
app.include_router(_dialogue_router)
dialogues = _dialogue_handlers.dialogues
_character_router, _character_handlers = create_character_router(
    CharacterRouterDependencies(
        characters_data=lambda: _characters_data(),
        character_roster_data=lambda: _characters_roster_data(),
        stream_progress_response=lambda request, builder, operation: _stream_progress_response(request, builder, operation),
        game_root=lambda: GAME_ROOT_AT_START,
        characters=lambda: list(CHARACTER_BY_ID.values()),
        voice_assignments=lambda root, characters: game_voice_mapping.assignments(root, characters),
        logger=LOGGER,
    )
)
app.include_router(_character_router)
characters = _character_handlers.characters
character_localized_names = _character_handlers.character_localized_names
character_roster = _character_handlers.character_roster
character_roster_with_progress = _character_handlers.character_roster_with_progress
characters_with_progress = _character_handlers.characters_with_progress


def _set_pending_game_root(path: Path) -> None:
    global PENDING_GAME_ROOT
    PENDING_GAME_ROOT = path


def _set_pending_models_root(path: Path) -> None:
    global PENDING_MODELS_ROOT
    PENDING_MODELS_ROOT = path


def _validated_models_root_for_api(raw_path: Any) -> Path:
    try:
        return validate_models_root_directory(raw_path, ROOT)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


_location_router, _location_handlers = create_location_router(
    LocationRouterDependencies(
        job_lock=lambda: JOB_LOCK,
        project_jobs_active=lambda: project_jobs_active(),
        model_install_active=lambda: LOCAL_MODEL_INSTALL_MANAGER.snapshot().get("status") in ACTIVE_INSTALL_STATES,
        game_root=lambda: GAME_ROOT_AT_START,
        pending_game_root=lambda: PENDING_GAME_ROOT,
        set_pending_game_root=lambda path: _set_pending_game_root(path),
        game_language=lambda: str(CONFIG.get("game", {}).get("language", "pl_PL")),
        validate_game_root=lambda raw_path: validated_game_root(raw_path),
        write_game_root=lambda path: write_local_game_root(path),
        model_root=lambda: MODEL_ROOT,
        pending_models_root=lambda: PENDING_MODELS_ROOT,
        set_pending_models_root=lambda path: _set_pending_models_root(path),
        validate_models_root=lambda raw_path: _validated_models_root_for_api(raw_path),
        write_models_root=lambda path: write_local_models_root(path),
    )
)
app.include_router(_location_router)
get_game_location = _location_handlers.get_game_location
validate_game_location = _location_handlers.validate_game_location
save_game_location = _location_handlers.save_game_location
get_models_location = _location_handlers.get_models_location
validate_models_location = _location_handlers.validate_models_location
save_models_location = _location_handlers.save_models_location
_pronunciation_router, _pronunciation_handlers = create_pronunciation_router(
    PronunciationRouterDependencies(
        lexicon_lookup=lambda term: polish_lexicon.lookup(term),
        lexicon_source=polish_lexicon.SOURCE_URL,
        lexicon_license=polish_lexicon.LICENSE,
        state_snapshot=lambda: state_snapshot(),
        update_state=lambda transform: update_state(transform),
        job_lock=lambda: JOB_LOCK,
        valid_profile_id=lambda speaker_id: valid_voice_profile_id(speaker_id),
        narrator_profile_id=lambda: NARRATOR_PROFILE_ID,
        pronunciation_preview=lambda line_id: pronunciation_preview(line_id),
        strip_inline_voice_styles=lambda text: strip_inline_voice_styles(text),
        speech_text_for_speaker=lambda text, speaker_id, state: speech_text_for_speaker(text, speaker_id, state),
        clean_target_tts_text=lambda text: clean_target_tts_text(text),
    )
)
app.include_router(_pronunciation_router)
lookup_polish_lexicon = _pronunciation_handlers.lookup_lexicon
list_pronunciation_rules = _pronunciation_handlers.list_rules
create_pronunciation_rule = _pronunciation_handlers.create_rule
delete_pronunciation_rule = _pronunciation_handlers.delete_rule
get_tts_text_preview = _pronunciation_handlers.get_tts_preview
preview_pronunciation_text = _pronunciation_handlers.preview_text


def _read_bounded_quality_audio(path: Path) -> bytes:
    if path.is_symlink():
        raise ValueError("Nie można analizować pliku audio będącego dowiązaniem symbolicznym.")
    with path.open("rb") as source:
        audio_bytes = source.read(hybrid_dubbing.MAX_SOURCE_AUDIO_BYTES + 1)
    if len(audio_bytes) > hybrid_dubbing.MAX_SOURCE_AUDIO_BYTES:
        raise OverflowError("Plik audio przekracza limit 16 MB kontroli jakości.")
    return audio_bytes


def _quality_expected_text(line: dict[str, Any], state: dict[str, Any]) -> str:
    expected_source_text = package_polish_text(line, state)
    expected_source_text = OMNIVOICE_TAG_PATTERN.sub(
        lambda match: " " if match.group(1).strip().lower() in OMNIVOICE_NONVERBAL_TAGS else match.group(0),
        expected_source_text,
    )
    return clean_tts_text(expected_source_text)


def _is_audio_conversion_active() -> bool:
    with AUDIO_CONVERSION_LOCK:
        return any(job["state"] in ACTIVE_GENERATION_STATES for job in AUDIO_CONVERSION_JOBS.values())


_model_audio_router, _model_audio_handlers = create_model_audio_router(
    ModelAudioDependencies(
        line_by_id=lambda: LINE_BY_ID,
        mod_root=lambda: MOD_ROOT,
        model_audio_catalog=lambda: model_audio_catalog(),
        engines=lambda: TTS_ENGINES,
        read_model_audio=lambda *args: read_model_audio(*args),
        model_audio_record_path=lambda line, engine: model_audio_record_path(line, engine),
        legacy_model_audio=lambda line, engine, state: legacy_model_audio(line, engine, state),
        state_snapshot=lambda: state_snapshot(),
        job_lock=lambda: JOB_LOCK,
        project_jobs_active=lambda: project_jobs_active(),
        split_model_source=lambda source: split_model_source(source),
        write_model_audio_record=lambda path, record: write_model_audio_record(path, record),
        invalidate_model_audio_catalog=lambda: invalidate_model_audio_catalog(),
        invalidate_project_audio_status=lambda line_ids: invalidate_project_audio_status_cache(line_ids),
        update_state=lambda transform: update_state(transform),
        active_audio=lambda line, state: active_audio(line, state),
        audio_response=lambda path, media_type, request: audio_response(path, media_type, request),
        logger=LOGGER,
    )
)
app.include_router(_model_audio_router)
original_audio = _model_audio_handlers.original_audio
get_model_versions = _model_audio_handlers.get_model_versions
list_model_audio = _model_audio_handlers.list_model_audio
play_model_audio = _model_audio_handlers.play_model_audio
delete_model_audio_version = _model_audio_handlers.delete_model_audio_version
review_versioned_model_audio = _model_audio_handlers.review_versioned_model_audio
generated_audio = _model_audio_handlers.generated_audio
_project_settings_router, _project_settings_handlers = create_project_settings_router(
    ProjectSettingsDependencies(
        state_snapshot=lambda: state_snapshot(),
        update_state=lambda transform: update_state(transform),
        job_lock=lambda: JOB_LOCK,
        project_jobs_active=lambda: project_jobs_active(),
        audio_conversion_active=lambda: _is_audio_conversion_active(),
        generation_active=lambda: any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()),
        generation_lock=lambda: GENERATION_LOCK,
        normalize_audio_output_profile=lambda payload: normalize_audio_output_profile(payload),
        default_audio_output_profile=DEFAULT_AUDIO_OUTPUT_PROFILE,
        default_global_inference_steps=DEFAULT_GLOBAL_INFERENCE_STEPS,
        voice_quality_version=VOICE_QUALITY_VERSION,
        normalized_voice_controls=lambda payload, fallback: normalized_voice_controls(payload, fallback),
    )
)
app.include_router(_project_settings_router)
get_project_voice_quality = _project_settings_handlers.get_voice_quality
get_audio_output_settings = _project_settings_handlers.get_audio_output_settings
audio_conversion_active = _project_settings_handlers.audio_output_conversion_active
set_audio_output_settings = _project_settings_handlers.set_audio_output_settings
audio_output_settings = _project_settings_handlers.get_audio_output_settings
update_audio_output_settings = _project_settings_handlers.set_audio_output_settings
set_project_voice_quality = _project_settings_handlers.set_voice_quality
set_project_polish_articulation = _project_settings_handlers.set_polish_articulation

_selection_router, _selection_handlers = create_selection_router(
    SelectionDependencies(
        characters=lambda: CHARACTER_BY_ID,
        lines=lambda: LINES,
        lines_by_character=lambda: LINES_BY_CHARACTER,
        line_by_id=lambda: LINE_BY_ID,
        canonical_lines=lambda speaker_id: canonical_character_lines(speaker_id),
        line_selectable=lambda line, state: line_is_selectable_for_package(line, state),
        has_saved_audio=lambda line, state: has_saved_generated_audio(line, state),
        update_state=lambda transform: update_state(transform),
        state_snapshot=lambda: dialogue_state_snapshot(),
        query_dialogues=lambda **kwargs: query_dialogues(**kwargs),
        query_dependencies=lambda: _dialogue_query_dependencies(),
        excluded_strrefs=lambda state, replacements: excluded_strrefs(state, replacements),
        original_sounds=lambda: ORIGINAL_SOUNDS,
        line_voice_structure=lambda line, state: line_voice_structure(line, state),
        effective_polish_text=lambda line, state: effective_polish_text(line, state),
        has_polish_text=lambda text: has_polish_text(text),
        is_silent_strref=lambda line, state: is_silent_strref(line, state),
    )
)
app.include_router(_selection_router)
update_selection = _selection_handlers.update_selection
select_filtered_dialogues = _selection_handlers.select_filtered_dialogues
select_dialogues_without_audio = _selection_handlers.select_dialogues_without_audio
clear_selection = _selection_handlers.clear_selection
_review_router, _review_handlers = create_review_router(
    ReviewDependencies(
        line_by_id=lambda: LINE_BY_ID,
        lines_by_character=lambda: LINES_BY_CHARACTER,
        job_status=lambda: LINE_JOB_STATUS,
        job_lock=lambda: JOB_LOCK,
        state_snapshot=lambda: state_snapshot(),
        has_saved_audio=lambda line, state: has_saved_generated_audio(line, state),
        legacy_model_audio=lambda line, engine, state: legacy_model_audio(line, engine, state),
        update_state=lambda transform: update_state(transform),
        review_model_audio=lambda line, approved, state: review_model_audio(line, approved, state),
        current_audio=lambda line, state: current_generated_audio(line, state),
        counts_for_lines=lambda lines, state: counts_for_lines(lines, state),
        line_status=lambda line, state: line_status(line, state),
        review_candidates=lambda payload, state: review_bulk_candidate_lines(payload, state),
        start_bulk_job=lambda lines, state: start_review_bulk_job(lines, state),
        perform_bulk_review=lambda lines, **kwargs: perform_bulk_audio_review(lines, **kwargs),
        bulk_job=lambda operation_id: _review_bulk_job_snapshot(operation_id),
    )
)
app.include_router(_review_router)
review_line = _review_handlers.review_line
review_lines_bulk = _review_handlers.review_lines_bulk
get_review_bulk_job = _review_handlers.get_bulk_job

_dialogue_edit_router, _dialogue_edit_handlers = create_dialogue_edit_router(
    DialogueEditDependencies(
        line_by_id=lambda: LINE_BY_ID,
        lines=lambda: LINES,
        state_snapshot=lambda: state_snapshot(),
        job_lock=lambda: JOB_LOCK,
        project_jobs_active=lambda: project_jobs_active(),
        original_sounds=lambda: ORIGINAL_SOUNDS,
        project_excluded_strrefs=PROJECT_EXCLUDED_STRREFS,
        has_polish_text=lambda text: has_polish_text(text),
        parse_inline_voice_styles=lambda text: parse_inline_voice_styles(text),
        validated_dubbing_filters=lambda payload: validated_dubbing_bulk_filters(payload, CHARACTER_BY_ID),
        filtered_dubbing_lines=lambda filters, state, replacements: filtered_original_dubbing_lines(filters, state, replacements, line_count=len(LINES), original_strrefs=ORIGINAL_SOUNDS, query_dialogues=lambda **kwargs: query_dialogues(**kwargs), query_dependencies=lambda: _dialogue_query_dependencies(), excluded_strrefs=lambda current, values: excluded_strrefs(current, values)),
        voice_segments=lambda line, text: line_voice_segments(line, text),
        effective_text=lambda line, state: effective_polish_text(line, state),
        text_hash=lambda text: text_hash(text),
        update_state=lambda transform: update_state(transform),
        line_view=lambda line, state: line_view(line, state),
        acting_intents=ACTING_INTENTS,
        acting_deliveries=ACTING_DELIVERIES,
        max_instruction=MAX_ACTING_INSTRUCTION,
        narrator_profile_id=NARRATOR_PROFILE_ID,
    )
)
app.include_router(_dialogue_edit_router)
update_acting_direction = _dialogue_edit_handlers.update_acting_direction
update_translation = _dialogue_edit_handlers.update_translation
set_dialogue_dubbing_protection = _dialogue_edit_handlers.set_dubbing_protection
_sigil_router, _sigil_handlers = create_sigil_router(
    SigilDependencies(
        lines=lambda: LINES,
        original_strrefs=lambda: set(ORIGINAL_SOUNDS),
        state_snapshot=lambda: state_snapshot(),
        update_state=lambda transform: update_state(transform),
        job_lock=lambda: JOB_LOCK,
        project_jobs_active=lambda: project_jobs_active(),
    )
)
app.include_router(_sigil_router)
set_sigil_dubbing_protection = _sigil_handlers.set_dubbing_protection

_nameless_read_router, _nameless_read_handlers = create_nameless_read_router(
    NamelessReadDependencies(
        filtered_responses=lambda *args, **kwargs: filtered_nameless_responses(*args, **kwargs),
        audio_file_entries=lambda strref, version: nameless_audio_file_entries(strref, version),
        state_snapshot=lambda: state_snapshot(),
        response_is_eligible=lambda row, state: nameless_response_is_eligible(row, state),
        ogg_is_current=lambda path: nameless_ogg_is_current(path),
        record_path=lambda strref, version: safe_nameless_record_path(strref, version),
        samples=lambda root: player_responses.nameless_samples(root),
        game_root=lambda: GAME_ROOT_AT_START,
        summary=lambda: _nameless_summary(),
    )
)
app.include_router(_nameless_read_router)
list_nameless_responses = _nameless_read_handlers.list_responses
get_nameless_response = _nameless_read_handlers.get_response
list_selectable_nameless_refs = _nameless_read_handlers.list_selectable_refs
list_filtered_nameless_audio_files = _nameless_read_handlers.list_audio_files
list_nameless_samples = _nameless_read_handlers.list_samples
nameless_summary = _nameless_read_handlers.get_summary
_drama_settings_router, _drama_settings_handlers = create_drama_settings_router(
    DramaSettingsDependencies(
        valid_profile_id=lambda speaker_id: valid_voice_profile_id(speaker_id),
        state_snapshot=lambda: state_snapshot(),
        update_state=lambda transform: update_state(transform),
        normalize_reference_tuning=lambda payload: normalize_reference_tuning(payload),
        normalize_reference_gender=lambda payload: normalize_reference_gender(payload),
        effective_reference_tuning=lambda tuning, gender: effective_reference_tuning(tuning, gender),
        preview_lock=lambda: DRAMA_REFERENCE_PREVIEW_LOCK,
        profile_reference=lambda speaker_id, state: profile_reference(speaker_id, state),
        drama3_reference=lambda speaker_id, profile, state: drama3_reference(speaker_id, profile, state),
        synthesis_reference=lambda profile, path: synthesis_reference(profile, path),
        read_tuned_reference=lambda path, tuning: read_tuned_reference(path, tuning),
        normalize_drama3_settings=lambda value: normalize_drama3_settings(value),
        normalize_w4a8_resource_settings=lambda value: normalize_w4a8_resource_settings(value),
        job_lock=lambda: JOB_LOCK,
        generation_active=lambda: any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()),
        generation_lock=lambda: GENERATION_LOCK,
        current_model=lambda: TTS_MODEL,
        drama3_adapter_type=Drama3Adapter,
        w4a8_adapter_type=Drama3W4A8Adapter,
        w4a8_engine_id=W4A8_ENGINE_ID,
        set_model_status=lambda status, **values: set_model_status(status, **values),
        release_model=lambda: release_tts_model(),
        install_w4a8_disk_patch=lambda root: install_w4a8_disk_patch(root),
        project_root=ROOT,
    )
)
app.include_router(_drama_settings_router)
get_drama3_reference_tuning = _drama_settings_handlers.get_reference_tuning
save_drama3_reference_tuning = _drama_settings_handlers.save_reference_tuning
get_drama3_reference_gender = _drama_settings_handlers.get_reference_gender
save_drama3_reference_gender = _drama_settings_handlers.save_reference_gender
preview_drama3_reference_tuning = _drama_settings_handlers.preview_reference_tuning
get_drama3_settings = _drama_settings_handlers.get_drama3_settings
update_drama3_settings = _drama_settings_handlers.update_drama3_settings
w4a8_resource_settings_response = _drama_settings_handlers.w4a8_resource_settings_response
get_w4a8_resource_settings = _drama_settings_handlers.get_w4a8_resource_settings
update_w4a8_resource_settings = _drama_settings_handlers.update_w4a8_resource_settings
