"""Loopback-only API and job runner for the local voice studio."""

from __future__ import annotations

import asyncio
from array import array
import copy
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager, redirect_stderr
import gc
import hashlib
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
import unicodedata
import uuid
import zipfile
import ctypes
from collections import deque
from datetime import datetime
from functools import lru_cache
from pathlib import Path, PurePosixPath
from queue import Empty, Queue
from time import perf_counter, sleep, time
from typing import Any, Callable, Collection, Iterator
from urllib.parse import urlsplit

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
from app import model_audio_storage
from app.dialogue_query import DialogueQueryDependencies, query_dialogues
from app.original_dubbing import original_sounds
from app import hybrid_dubbing
from app import revoiced_coverage
from app.asr_runtime import AsrModelRuntime
from app.audio_quality import analyze_audio, compare_transcripts
from app.acting_cues import acting_cues_for_segments
from app.voice_markup import GAME_NOTE_PATTERN, INLINE_VOICE_STYLES, parse_inline_voice_styles, strip_inline_voice_styles
import soundfile as sf
from fastapi import BackgroundTasks, Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from app import game_voices, game_voice_library, game_voice_mapping, player_responses
from fastapi.responses import Response, FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from app.voice_segments import prepareVhailorSpeechText, split_text_for_synthesis, split_voice_segments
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
RUNTIME_STATS_PATH = Path(os.environ.get("PST_TEST_RUNTIME_STATS_PATH", ROOT / "manifests" / "generated" / "runtime-stats.json")).expanduser().resolve()
VERSION_PATH = ROOT / "VERSION"
WEIDU_EXE = ROOT / ".tools" / "weidu-v250" / "WeiDU-Windows" / "weidu.exe"
MOD_LAUNCHER_EXE = ROOT / ".tools" / "mod-launcher" / "PST_Voices_Launcher.exe"
MOD_LAUNCHER_NAME = "PST_Voices_Launcher.exe"
PST_FOREVER_RUNTIME_DIR = ROOT / ".tools" / "pst-ee-forever" / "runtime"
PST_FOREVER_RUNTIME_SOURCE = "https://github.com/b5635/pst-ee-forever/tree/aa8c23988a1d93a314ab1ba0b7380cb2e1e50d4e"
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
OMNIVOICE_NONVERBAL_TAGS = {"laughter", "sigh", "confirmation-en", "question-en", "question-ah", "question-oh", "question-ei", "question-yi", "surprise-ah", "surprise-oh", "surprise-wa", "surprise-yo", "dissatisfaction-hnn"}
REVOICED_READ_ALOUD_CATEGORIES = frozenset({"examine", "journal", "quest", "biography", "bestiary", "item", "spell"})
REVOICED_DIALOGUE_CATEGORIES = frozenset({"dialogue", "restored_dialogue"})
OMNIVOICE_TAG_PATTERN = re.compile(r"\[([^\]]+)\]")
ACTING_INTENT_INSTRUCTIONS = {
    "happy": "Convey warm, restrained happiness while keeping the character's identity.",
    "sad": "Convey quiet sadness without exaggerating or losing clear Polish pronunciation.",
    "angry": "Sound firmly angry and controlled, without shouting unless the text calls for it.",
    "afraid": "Convey apprehension and tension while keeping the words clear.",
    "ironic": "Use a subtly ironic, dry delivery without turning it into comedy.",
    "tender": "Convey gentle tenderness and warmth without becoming sentimental.",
    "curious": "Convey natural curiosity with light, conversational emphasis.",
    "reluctant": "Convey reluctance without contempt, while keeping the words clear.",
    "disgusted": "Convey restrained disgust without exaggeration or unclear diction.",
    "determined": "Convey calm determination with confident, deliberate phrasing.",
}
ACTING_DELIVERY_INSTRUCTIONS = {
    "whisper": "Speak in a quiet whisper.",
    "hiss": "Use a restrained, breathy hissing delivery while keeping every Polish word clear.",
    "raised": "Raise the voice with clear projection, without forcing the sound.",
    "calm": "Speak calmly with an even, relaxed pace.",
    "firm": "Speak with firm, deliberate emphasis.",
    "trembling": "Use a slight vocal tremble, without caricature.",
    "breathy": "Use a light, natural breathiness while keeping the words clear.",
    "crying": "Sound tearful but keep the words clear; do not add sobs that are not in the text.",
    "laughing": "Use a light smile or chuckle in the voice without adding words.",
    "slow": "Speak at a slightly slower, deliberate pace.",
    "quick": "Speak at a brisk but clearly intelligible pace.",
}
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


ENGINE_TAG_PATTERN = re.compile(r"<[^>]*>")
EDITORIAL_ANNOTATION_PATTERN = re.compile(r"\[(?:temporary text|tymczasowy tekst)[^\]]*\]", re.IGNORECASE)
ELLIPSIS_PATTERN = re.compile(r"(?:\.{2,}|…+)(?P<space>\s*)(?P<next>[^\W\d_])?", re.UNICODE)
CLEAN_ESCAPED_MARKUP_PATTERN = re.compile(r"\\(?=[*_`])")
CLEAN_MARKUP_PATTERN = re.compile(r"[*_`~\"“”„«»]")
CLEAN_REPEATED_PUNCTUATION_PATTERN = re.compile(r"([,;:]){2,}")
CLEAN_REPEATED_DASH_PATTERN = re.compile(r"[-–—]{2,}")
CLEAN_PUNCTUATION_SPACE_PATTERN = re.compile(r"\s+([,.;:!?])")
CLEAN_WHITESPACE_PATTERN = re.compile(r"\s+")
CLEAN_ALLOWED_PUNCTUATION = frozenset(".,!?;:'()–—-")
STRETCHED_WORD_START_PATTERN = re.compile(
    r"(?<!\w)(?P<run>(?P<letter>[^\W\d_])(?P=letter){2,})(?P<rest>[^\W\d_]+)",
    re.IGNORECASE | re.UNICODE,
)
STRETCHED_LETTER_SEPARATOR_PATTERN = re.compile(
    r"(?<!\w)(?P<letter>[^\W\d_])(?P=letter){1,}[,;:]\s*",
    re.IGNORECASE | re.UNICODE,
)
STRETCHED_LETTER_PATTERN = re.compile(r"([^\W\d_])\1{2,}", re.IGNORECASE | re.UNICODE)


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


def valid_voice_controls_shape(controls: Any) -> bool:
    if not isinstance(controls, dict):
        return False
    enum_values = {"mode": ("controlled", "faithful"), "accent": ("polish", "source"), "pitch": ("natural", "lower", "higher")}
    if any(key in controls and (not isinstance(controls[key], str) or controls[key] not in values) for key, values in enum_values.items()):
        return False
    if any(key in controls and (not isinstance(controls[key], str) or len(controls[key]) > 240) for key in ("timbre", "style")):
        return False
    integer_ranges = {"inference_steps": (4, 50), "retry_badcase_max_times": (0, 5), "reverb_steps": (1, 32)}
    if any(key in controls and (isinstance(controls[key], bool) or not isinstance(controls[key], int) or not low <= controls[key] <= high) for key, (low, high) in integer_ranges.items()):
        return False
    number_ranges = {"cfg_value": (1.0, 3.0), "retry_badcase_ratio_threshold": (1.0, 20.0), "reverb_speed": (0.7, 1.3)}
    if any(key in controls and (isinstance(controls[key], bool) or not isinstance(controls[key], (int, float)) or not math.isfinite(controls[key]) or not low <= controls[key] <= high) for key, (low, high) in number_ranges.items()):
        return False
    return all(key not in controls or isinstance(controls[key], bool) for key in ("normalize", "retry_badcase", "reverb_remasking"))


def valid_voice_design_sample_shape(sample: dict[str, Any]) -> bool:
    description = sample.get("description")
    spoken_text = sample.get("spoken_text")
    transcript = sample.get("transcript")
    return (
        isinstance(description, str) and 0 < len(description.strip()) <= MAX_VOICE_DESCRIPTION
        and isinstance(spoken_text, str) and 0 < len(spoken_text.strip()) <= MAX_SAMPLE_TEXT
        and isinstance(transcript, str) and len(transcript) <= 4000
        and isinstance(sample.get("transcript_verified"), bool)
        and sample.get("model_id") == "openbmb/VoxCPM2"
        and isinstance(sample.get("model_version"), str) and bool(sample["model_version"])
        and sample.get("engine_id") == "voxcpm2"
        and sample.get("language") == "pl"
        and (not sample["transcript_verified"] or bool(transcript.strip()))
    )


def valid_persisted_state_shape(state: Any) -> bool:
    if not isinstance(state, dict):
        return False
    expected_types = {
        "selected_ids": list,
        "approved_ids": list,
        "legacy_approved_ids": list,
        "legacy_audio_engine": str,
        "voice_profiles": dict,
        "drama3_reference_tuning": dict,
        "drama3_reference_gender": dict,
        "voice_samples": dict,
        "local_voice_names": dict,
        "acting_directions": dict,
        "polish_text_overrides": dict,
        "revoiced_categories": dict,
        "revoiced_voice_routes": dict,
        "pronunciation_rules": list,
        "excluded_strrefs": list,
        "included_strrefs": list,
        "replace_original_strrefs": list,
        "tts_engine": str,
        "global_inference_steps": int,
        "voice_quality_version": int,
        "audio_output_profile": dict,
        "w4a8_resource_settings": dict,
        "nameless_response_overrides": dict,
        "nameless_voice_assignments": dict,
    }
    if any(key in state and not isinstance(state[key], expected_type) for key, expected_type in expected_types.items()):
        return False
    if state.get("tts_engine", "voxcpm2") not in TTS_ENGINES:
        return False
    if "legacy_audio_engine" in state and state["legacy_audio_engine"] not in TTS_ENGINES:
        return False
    global_steps = state.get("global_inference_steps", DEFAULT_GLOBAL_INFERENCE_STEPS)
    if isinstance(global_steps, bool) or not isinstance(global_steps, int) or not 4 <= global_steps <= 50:
        return False
    quality_version = state.get("voice_quality_version", 1)
    if isinstance(quality_version, bool) or not isinstance(quality_version, int) or quality_version not in {1, 2, 3, 4, 5, 6, 7}:
        return False
    try:
        normalize_audio_output_profile(state.get("audio_output_profile", DEFAULT_AUDIO_OUTPUT_PROFILE))
        normalize_drama3_settings(state.get("drama3_settings", {}))
        normalize_w4a8_resource_settings(state.get("w4a8_resource_settings", {}))
        for tuning in state.get("drama3_reference_tuning", {}).values():
            normalize_reference_tuning(tuning)
        for gender in state.get("drama3_reference_gender", {}).values():
            normalize_reference_gender(gender)
    except ValueError:
        return False
    for key in ("selected_ids", "approved_ids"):
        if not all(isinstance(line_id, str) for line_id in state.get(key, [])):
            return False
    for key in ("excluded_strrefs", "included_strrefs", "replace_original_strrefs"):
        if not all(isinstance(value, (int, str)) and not isinstance(value, bool) and str(value).isdigit() for value in state.get(key, [])):
            return False
    categories = state.get("revoiced_categories", {})
    allowed_revoiced_categories = {"restored_dialogue", "examine", "journal", "quest", "biography", "bestiary", "item", "spell", "other", "unclassified"}
    if any(not isinstance(key, str) or not key.isdigit() or not isinstance(value, str) or value not in allowed_revoiced_categories for key, value in categories.items()):
        return False
    voice_routes = state.get("revoiced_voice_routes", {})
    known_voice_ids = {"narrator", "nameless", *CHARACTER_BY_ID.keys()}
    if any(not isinstance(key, str) or not key.isdigit() or not isinstance(value, str) or value not in known_voice_ids for key, value in voice_routes.items()):
        return False
    for rule in state.get("pronunciation_rules", []):
        if (
            not isinstance(rule, dict)
            or not isinstance(rule.get("id"), str)
            or not isinstance(rule.get("term"), str)
            or not isinstance(rule.get("spoken_as"), str)
            or not rule["id"] or not rule["term"].strip() or not rule["spoken_as"].strip()
            or (rule.get("speaker_id") is not None and not isinstance(rule.get("speaker_id"), str))
            or ("enabled" in rule and not isinstance(rule["enabled"], bool))
        ):
            return False
    if not all(isinstance(key, str) and isinstance(value, str) for key, value in state.get("polish_text_overrides", {}).items()):
        return False
    if not all(str(key).isdigit() and isinstance(value, bool) for key, value in state.get("nameless_response_overrides", {}).items()):
        return False
    if not all(str(key).isdigit() and isinstance(value, str)
               for key, value in state.get("nameless_voice_assignments", {}).items()):
        return False
    if not all(
        isinstance(filename, str)
        and re.fullmatch(r"[A-Za-z0-9._-]{1,180}\.wav", filename, re.IGNORECASE)
        and isinstance(name, str)
        and 0 < len(name.strip()) <= 120
        for filename, name in state.get("local_voice_names", {}).items()
    ):
        return False
    for line_id, directions in state.get("acting_directions", {}).items():
        if not isinstance(line_id, str) or not isinstance(directions, dict):
            return False
        for segment_index, direction in directions.items():
            if (
                not isinstance(segment_index, str)
                or not segment_index.isdigit()
                or not isinstance(direction, dict)
                or not isinstance(direction.get("intent", "neutral"), str)
                or direction.get("intent", "neutral") not in ACTING_INTENTS
                or not isinstance(direction.get("delivery", "neutral"), str)
                or direction.get("delivery", "neutral") not in ACTING_DELIVERIES
                or not isinstance(direction.get("role"), str)
                or direction.get("role") not in {"narrator", "character"}
                or not isinstance(direction.get("speaker_id"), str)
                or not isinstance(direction.get("segment_hash"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", direction.get("segment_hash", ""))
                or not isinstance(direction.get("custom_instruction", ""), str)
                or len(direction.get("custom_instruction", "")) > MAX_ACTING_INSTRUCTION
            ):
                return False
    if not all(
        isinstance(speaker_id, str)
        and isinstance(profile, dict)
        and isinstance(profile.get("kind"), str)
        and profile.get("kind") in ("mod", "upload", "missing", "game_pl")
        and (profile["kind"] != "game_pl" or isinstance(profile.get("game_resref"), str))
        and ("trim_accepted_by_user" not in profile or isinstance(profile["trim_accepted_by_user"], bool))
        and ("reference_confirmed_by_user" not in profile or isinstance(profile["reference_confirmed_by_user"], bool))
        and ("uses_default_reference" not in profile or isinstance(profile["uses_default_reference"], bool))
        and ("reference_language" not in profile or (isinstance(profile["reference_language"], str) and profile["reference_language"] in {"en", "pl", "de", "fr", "es", "it", "pt"}))
        and all(isinstance(profile[key], str) for key in ("line_id", "filename", "transcript", "source_line_id", "source_sample_id", "source_sample_speaker_id") if key in profile)
        and ("controls" not in profile or valid_voice_controls_shape(profile["controls"]))
        for speaker_id, profile in state.get("voice_profiles", {}).items()
    ):
        return False
    return all(
        isinstance(speaker_id, str)
        and isinstance(samples, list)
        and all(
            isinstance(sample, dict)
            and isinstance(sample.get("id"), str)
            and isinstance(sample.get("text"), str)
            and ("name" not in sample or isinstance(sample["name"], str) and len(sample["name"]) <= 120)
            and ("origin" not in sample or sample["origin"] in {"external", "active-reference", "voice-design"})
            and ("filename" not in sample or isinstance(sample["filename"], str))
            and ("created_at" not in sample or isinstance(sample["created_at"], str))
            and ("preview" not in sample or isinstance(sample["preview"], bool))
            and ("approved" not in sample or isinstance(sample["approved"], bool))
            and ("controls" not in sample or valid_voice_controls_shape(sample["controls"]))
            and all(isinstance(sample.get(key), str) for key in ("description", "spoken_text", "transcript") if key in sample)
            and ("transcript_verified" not in sample or isinstance(sample["transcript_verified"], bool))
            and all(isinstance(sample.get(key), str) for key in ("model_id", "model_version") if key in sample)
            and (sample.get("origin") != "voice-design" or valid_voice_design_sample_shape(sample))
            for sample in samples
        )
        for speaker_id, samples in state.get("voice_samples", {}).items()
    )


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


MANIFEST = load_manifest()
PROJECT_TRANSLATIONS = load_project_translations()
PROJECT_POLISH_TEXT_OVERRIDES = PROJECT_TRANSLATIONS["translations"]
PROJECT_EXCLUDED_STRREFS = set(PROJECT_TRANSLATIONS["excluded_strrefs"])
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
    empty_state = {"selected_ids": [], "approved_ids": [], "voice_profiles": {}, "voice_samples": {}, "local_voice_names": {}, "acting_directions": {}, "polish_text_overrides": {}, "revoiced_categories": {}, "revoiced_voice_routes": {}, "nameless_response_overrides": {}, "nameless_voice_assignments": {}, "pronunciation_rules": [], "excluded_strrefs": [], "included_strrefs": [], "replace_original_strrefs": [], "tts_engine": "voxcpm2", "global_inference_steps": DEFAULT_GLOBAL_INFERENCE_STEPS, "voice_quality_version": VOICE_QUALITY_VERSION, "audio_output_profile": DEFAULT_AUDIO_OUTPUT_PROFILE, "w4a8_resource_settings": normalize_w4a8_resource_settings({})}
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
        "nameless_response_overrides": state.get("nameless_response_overrides", {}),
        "nameless_voice_assignments": state.get("nameless_voice_assignments", {}),
        "voice_samples": state.get("voice_samples", {}),
        "local_voice_names": state.get("local_voice_names", {}),
        "acting_directions": state.get("acting_directions", {}),
        "polish_text_overrides": state.get("polish_text_overrides", {}),
        "revoiced_categories": state.get("revoiced_categories", {}),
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
STATE_LOCK = threading.RLock()
PROJECT_AUDIO_STATUS_LOCK = threading.RLock()
PROJECT_AUDIO_STATUS_BUILD_LOCK = threading.Lock()
AUDIO_LIBRARY_INDEX_BUILD_LOCK = threading.Lock()
PROJECT_AUDIO_STATUS_REVISION = 0
PROJECT_AUDIO_STATUS_CACHE: tuple[int, str, dict[str, tuple[tuple[Any, ...], dict[str, bool]]]] | None = None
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
    global STATE, MODEL_AUDIO_CATALOG_CACHE, MODEL_AUDIO_CATALOG_REVISION
    legacy_changed = any(STATE.get(key) != new_state.get(key) for key in ("legacy_audio_engine", "legacy_approved_ids"))
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = STATE_PATH.with_suffix(".tmp")
    temporary_path.write_text(json.dumps(new_state, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary_path.replace(STATE_PATH)
    STATE = new_state
    if legacy_changed:
        with PROJECT_AUDIO_STATUS_LOCK:
            MODEL_AUDIO_CATALOG_CACHE = None
            MODEL_AUDIO_CATALOG_REVISION += 1


def state_snapshot() -> dict[str, Any]:
    with STATE_LOCK:
        return copy.deepcopy(STATE)


def dialogue_state_snapshot() -> dict[str, Any]:
    with STATE_LOCK:
        dialogue_state = {
            key: copy.deepcopy(value)
            for key, value in STATE.items()
            if key not in {"legacy_approved_ids", "approved_ids", "selected_ids"}
        }
        dialogue_state["approved_ids"] = frozenset(STATE["approved_ids"])
        dialogue_state["selected_ids"] = frozenset(STATE["selected_ids"])
        return dialogue_state


def update_state(transform) -> dict[str, Any]:
    with STATE_LOCK:
        new_state = transform(copy.deepcopy(STATE))
        save_state(new_state)
        return copy.deepcopy(new_state)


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


def voice_instruction(controls: dict[str, Any]) -> str:
    parts = [
        "Read the Polish text clearly and exactly.",
        "Speak with native standard Polish pronunciation and Polish articulation, not English pronunciation patterns."
        if controls.get("accent", "polish") == "polish"
        else "Speak in Polish and preserve the accent of the voice reference.",
        "Preserve the reference speaker's vocal identity and timbre.",
    ]
    pitch = controls.get("pitch", "natural")
    if pitch == "lower":
        parts.append("Use a slightly lower pitch.")
    elif pitch == "higher":
        parts.append("Use a slightly higher pitch.")
    for key in ("timbre", "style"):
        value = re.sub(r"[()（）]", "", str(controls.get(key, ""))).strip()
        if value:
            parts.append(value)
    return " ".join(parts)


def controlled_text(text: str, controls: dict[str, Any]) -> str:
    instruction = voice_instruction(controls)
    return f"({instruction}){text}"


def _is_canonical_tts_text(text: str) -> bool:
    if not text:
        return True
    if not unicodedata.is_normalized("NFC", text) or text[0] == " " or text[-1] == " ":
        return False
    previous = ""
    for character in text:
        if character == " ":
            if previous == " ":
                return False
        elif character.isspace():
            return False
        elif not (
            character.isalnum()
            or unicodedata.category(character).startswith("M")
            or character in CLEAN_ALLOWED_PUNCTUATION
        ):
            return False
        if character in ",.;:!?" and previous == " ":
            return False
        if character in "!?" and previous in "!?":
            return False
        if character in ",;:" and previous in ",;:":
            return False
        if character in "-–—" and previous in "-–—":
            return False
        if character == "." and previous == ".":
            return False
        previous = character
    return True


def clean_tts_text(text: str) -> str:
    if _is_canonical_tts_text(text):
        return text
    cleaned = unicodedata.normalize("NFC", text)
    cleaned = GAME_NOTE_PATTERN.sub(" ", cleaned)
    cleaned = EDITORIAL_ANNOTATION_PATTERN.sub(" ", cleaned)
    cleaned = ENGINE_TAG_PATTERN.sub(" ", cleaned)
    cleaned = CLEAN_ESCAPED_MARKUP_PATTERN.sub("", cleaned)
    cleaned = CLEAN_MARKUP_PATTERN.sub("", cleaned)
    cleaned = ELLIPSIS_PATTERN.sub(_replace_ellipsis, cleaned)
    cleaned = re.sub(r"[!?]{2,}", lambda match: "?" if "?" in match.group() else "!", cleaned)
    cleaned = CLEAN_REPEATED_PUNCTUATION_PATTERN.sub(r"\1", cleaned)
    cleaned = CLEAN_REPEATED_DASH_PATTERN.sub("—", cleaned)
    cleaned = CLEAN_PUNCTUATION_SPACE_PATTERN.sub(r"\1", cleaned)
    cleaned = "".join(
        character
        if character.isalnum() or character.isspace() or unicodedata.category(character).startswith("M") or character in CLEAN_ALLOWED_PUNCTUATION
        else " "
        for character in cleaned
    )
    cleaned = CLEAN_PUNCTUATION_SPACE_PATTERN.sub(r"\1", cleaned)
    return CLEAN_WHITESPACE_PATTERN.sub(" ", cleaned).strip()


def clean_target_tts_text(text: str) -> str:
    without_separator_markers = STRETCHED_LETTER_SEPARATOR_PATTERN.sub("", text)
    normalized_word_starts = STRETCHED_WORD_START_PATTERN.sub(
        lambda match: match.group("letter") + match.group("rest"),
        without_separator_markers,
    )
    normalized_repetitions = STRETCHED_LETTER_PATTERN.sub(r"\1", normalized_word_starts)
    cleaned = clean_tts_text(normalized_repetitions)
    cleaned = re.sub(r"(?<!\w)'(?=\w)|(?<=\w)'(?!\w)", "", cleaned)
    cleaned = re.sub(r"^[.,;:!?]+\s*", "", cleaned)
    return cleaned


def pronunciation_rules_for_speaker(state: dict[str, Any], speaker_id: str) -> list[dict[str, Any]]:
    profile = state.get("voice_profiles", {}).get(speaker_id) or {}
    if profile.get("pronunciation_enabled", True) is False:
        return []
    rules = state.get("pronunciation_rules", [])
    return [
        rule for rule in rules
        if isinstance(rule, dict) and rule.get("enabled", True)
        and rule.get("speaker_id") in (None, speaker_id)
    ]


def apply_pronunciation_rules(text: str, rules: list[dict[str, Any]], speaker_id: str | None = None) -> str:
    return apply_pronunciation_rules_with_ids(text, rules, speaker_id)[0]


def apply_pronunciation_rules_with_ids(text: str, rules: list[dict[str, Any]], speaker_id: str | None = None) -> tuple[str, list[str]]:
    applicable = [
        rule for rule in rules
        if isinstance(rule.get("term"), str) and rule["term"].strip()
        and isinstance(rule.get("spoken_as"), str) and rule["spoken_as"].strip()
        and rule.get("enabled", True) and rule.get("speaker_id") in (None, speaker_id)
    ]
    ordered = sorted(applicable, key=lambda rule: (-len(rule["term"]), rule["speaker_id"] is None, rule["term"].casefold(), rule.get("id", "")))
    if not ordered:
        return text, []
    by_term = {}
    for rule in ordered:
        by_term.setdefault(rule["term"].casefold(), rule)
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(rule["term"]) for rule in ordered) + r")(?!\w)", re.IGNORECASE)
    applied_ids = []

    def replace(match: re.Match[str]) -> str:
        rule = by_term[match.group(0).casefold()]
        if rule["id"] not in applied_ids:
            applied_ids.append(rule["id"])
        spoken_as = rule["spoken_as"]
        if match.group(0).isupper():
            return spoken_as.upper()
        if match.group(0)[:1].isupper():
            return spoken_as[:1].upper() + spoken_as[1:]
        return spoken_as

    return pattern.sub(replace, text), applied_ids


def speech_text_for_speaker(text: str, speaker_id: str, state: dict[str, Any]) -> str:
    return apply_pronunciation_rules(text, pronunciation_rules_for_speaker(state, speaker_id), speaker_id)


def clean_omnivoice_text(text: str) -> str:
    tags: list[str] = []

    def preserve_tag(match: re.Match[str]) -> str:
        tag = match.group(1).strip().lower()
        if tag not in OMNIVOICE_NONVERBAL_TAGS:
            raise ValueError(f"Nieobsługiwany znacznik OmniVoice: [{match.group(1)}].")
        placeholder = f"OMNIVOICETAGTOKEN{len(tags)}END"
        tags.append(f"[{tag}]")
        return placeholder

    protected_text = OMNIVOICE_TAG_PATTERN.sub(preserve_tag, text)
    cleaned = clean_tts_text(protected_text)
    for index, tag in enumerate(tags):
        cleaned = cleaned.replace(f"OMNIVOICETAGTOKEN{index}END", tag)
    return cleaned


def _replace_ellipsis(match: re.Match[str]) -> str:
    punctuation = "," if match.group("next") and match.group("next").islower() else "."
    return punctuation + match.group("space") + (match.group("next") or "")


def acting_instruction(direction: dict[str, Any] | None) -> str:
    if not direction:
        return ""
    parts = []
    intent = direction.get("intent")
    delivery = direction.get("delivery")
    if intent in ACTING_INTENT_INSTRUCTIONS:
        parts.append(ACTING_INTENT_INSTRUCTIONS[intent])
    if delivery in ACTING_DELIVERY_INSTRUCTIONS:
        parts.append(ACTING_DELIVERY_INSTRUCTIONS[delivery])
    custom = str(direction.get("custom_instruction", "")).strip()
    if custom:
        parts.append(custom)
    return " ".join(parts)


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


def write_model_audio_record(path: Path, record: dict[str, Any]) -> None:
    global MODEL_AUDIO_CATALOG_CACHE, MODEL_AUDIO_CATALOG_REVISION

    def invalidate_catalog() -> None:
        global MODEL_AUDIO_CATALOG_CACHE, MODEL_AUDIO_CATALOG_REVISION
        with PROJECT_AUDIO_STATUS_LOCK:
            MODEL_AUDIO_CATALOG_CACHE = None
            MODEL_AUDIO_CATALOG_REVISION += 1

    model_audio_storage.write_record(path, record, invalidate_catalog)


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
) -> dict[str, tuple[dict[str, Any], Path]]:
    if engine not in TTS_ENGINES:
        return {}
    directory = GENERATED_DIR / "_models" / engine
    if not directory.is_dir():
        return {}
    model_root = model_audio_storage_root()
    directory = model_root / engine
    if len(lines) <= MODEL_AUDIO_INVENTORY_LINE_THRESHOLD:
        records = {}
        for line in lines:
            record, audio = read_model_audio(line, engine, model_root=model_root)
            if audio is not None:
                records[line["id"]] = (record, audio)
        return records
    lines_by_id = {line["id"]: line for line in lines}
    records = {}
    for path in directory.rglob("*.json"):
        if ".run-" in path.name:
            continue
        line = lines_by_id.get(path.stem)
        if line is None or path != model_audio_record_path(line, engine, model_root):
            continue
        record, audio = read_model_audio(line, engine, model_root=model_root)
        if audio is not None:
            records[line["id"]] = (record, audio)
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
                    if entry.is_dir(follow_symlinks=False):
                        directories.append(Path(entry.path))
                        continue
                    is_record = os.path.normcase(entry.name).endswith(".json")
                    is_audio = filename_pattern.fullmatch(entry.name) is not None
                    if not (is_record or is_audio) or not entry.is_file(follow_symlinks=False):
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
    root = GENERATED_DIR / "_models"
    filename_pattern = re.compile(r"[a-zA-Z0-9_-]+\.[a-f0-9]{32}\.(wav|flac|ogg)", re.IGNORECASE)
    for engine in TTS_ENGINES:
        directory = root / engine
        try:
            if directory.is_symlink():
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
    global AUDIO_LIBRARY_INDEX_CACHE, AUDIO_LIBRARY_INVENTORY_CACHE, PROJECT_AUDIO_STATUS_CACHE, PROJECT_AUDIO_STATUS_REVISION
    affected_ids = None if line_ids is None else frozenset(line_ids)
    if affected_ids is not None and any(not isinstance(line_id, str) for line_id in affected_ids):
        raise ValueError("Nieprawidłowy identyfikator kwestii do odświeżenia statusu audio.")
    if affected_ids == frozenset():
        return
    with PROJECT_AUDIO_STATUS_LOCK:
        previous_revision = PROJECT_AUDIO_STATUS_REVISION
        PROJECT_AUDIO_STATUS_REVISION += 1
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
) -> dict[str, dict[str, bool]]:
    requested_lines = LINES if lines is None else lines
    if len(requested_lines) <= MODEL_AUDIO_INVENTORY_LINE_THRESHOLD:
        return _project_audio_status_index_impl(state, requested_lines, progress_callback)
    # Prevent overlapping startup requests from building duplicate large indexes; later calls reuse the cache.
    with PROJECT_AUDIO_STATUS_BUILD_LOCK:
        return _project_audio_status_index_impl(state, requested_lines, progress_callback)


def _project_audio_status_index_impl(
    state: dict[str, Any],
    lines: list[dict[str, Any]] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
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
    strref_key = str(line["strref"])
    return state["polish_text_overrides"].get(strref_key, PROJECT_POLISH_TEXT_OVERRIDES.get(strref_key, line["polish_text"]))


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
    if not isinstance(package_scope, str) or package_scope not in {"full", "characters", "nameless"}:
        raise HTTPException(status_code=400, detail="Nieobsługiwany zakres paczki.")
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
        if base_release.get("package_scope", "full") != package_scope:
            raise HTTPException(status_code=400, detail="Wydanie bazowe musi należeć do tego samego zakresu moda.")
        base_version = base_release.get("version")
        if not isinstance(base_version, str) or not re.fullmatch(semver_pattern, base_version):
            raise HTTPException(status_code=409, detail="Wydanie bazowe ma nieprawidłowy numer wersji.")
        if tuple(map(int, version.split("."))) <= tuple(map(int, base_version.split("."))):
            raise HTTPException(status_code=400, detail="Wersja aktualizacji musi być wyższa od wersji bazowej.")
    include_weidu_exe = payload.get("include_weidu_exe", True)
    if include_weidu_exe and not WEIDU_EXE.is_file():
        raise HTTPException(status_code=409, detail="Nie znaleziono lokalnego WeiDU w .tools/weidu-v250. Pobierz WeiDU albo wybierz paczkę bez instalatora.")
    if include_weidu_exe and not MOD_LAUNCHER_EXE.is_file():
        raise HTTPException(status_code=409, detail="Nie znaleziono zbudowanego launchera w .tools/mod-launcher. Uruchom scripts/build_mod_launcher.ps1 albo wybierz paczkę bez instalatora.")
    return {"version": version, "notes": notes.strip(), "release_type": release_type, "package_scope": package_scope, "base_release_id": base_release_id, "base_version": base_release.get("version") if base_release else None, "audio_source": package_audio_source(payload.get("audio_source", "active")), "nameless_preview": payload.get("nameless_preview", True) if package_scope != "characters" else False, "game_strref_toggle": payload.get("game_strref_toggle", True), "include_weidu_exe": include_weidu_exe, "installer_type": "launcher" if include_weidu_exe else "none"}


def package_component_keys(release: dict[str, Any], nameless_refs: list[int] | None = None) -> list[str]:
    scope = release.get("package_scope")
    has_nameless_component = scope == "nameless" or bool(nameless_refs)
    core = ["nameless"] if scope == "nameless" else ["companions", "key_npcs", "side_npcs", "minor_npcs"] + (["nameless"] if nameless_refs else [])
    components = core + (["nameless_preview"] if release.get("nameless_preview") and has_nameless_component else [])
    if release.get("game_strref_toggle", True):
        components.append("game_strref_toggle")
    if release.get("revoiced_dialogue_count", 0):
        components.append("revoiced_dialogue")
    if release.get("revoiced_read_aloud_count", 0):
        components.append("revoiced_read_aloud")
    return components


def stage_pst_forever_runtime(work_dir: Path) -> None:
    if not PST_FOREVER_RUNTIME_DIR.is_dir():
        raise HTTPException(status_code=409, detail="Brak zbudowanego runtime'u PST:EE Forever. Uruchom scripts/build_pst_forever_runtime.ps1.")
    required = ("version.dll", "pst_forever.dll", "pst_forever/pst_forever.ini")
    missing = [name for name in required if not (PST_FOREVER_RUNTIME_DIR / name).is_file()]
    if missing:
        raise HTTPException(status_code=409, detail="Niekompletne pliki runtime'u PST:EE Forever: " + ", ".join(missing))
    destination = work_dir / "PST_Voice_Runtime"
    shutil.copytree(PST_FOREVER_RUNTIME_DIR, destination, dirs_exist_ok=True)
    for notice in ("PST-EE-Forever-GPL-2.0-or-later.txt", "PST-EE-Forever-SOURCE.txt", "PST-EE-Forever-source.tar.gz", "NOTICE.txt"):
        if not (destination / "THIRD_PARTY_LICENSES" / notice).is_file():
            raise HTTPException(status_code=409, detail=f"W paczce runtime'u brakuje informacji licencyjnej {notice}.")


def pst_forever_runtime_ready() -> bool:
    return PST_FOREVER_RUNTIME_DIR.is_dir() and all(
        (PST_FOREVER_RUNTIME_DIR / name).is_file()
        for name in (
            "version.dll", "pst_forever.dll", "pst_forever/pst_forever.ini",
            "THIRD_PARTY_LICENSES/PST-EE-Forever-GPL-2.0-or-later.txt",
            "THIRD_PARTY_LICENSES/PST-EE-Forever-SOURCE.txt",
            "THIRD_PARTY_LICENSES/PST-EE-Forever-source.tar.gz",
        )
    )


def package_installer_blockers(include_weidu_exe: bool) -> list[dict[str, Any]]:
    blockers = []
    if include_weidu_exe and not WEIDU_EXE.is_file():
        blockers.append({"code": "missing_weidu", "count": 1, "message": "Nie znaleziono lokalnego WeiDU w .tools/weidu-v250."})
    if include_weidu_exe and not MOD_LAUNCHER_EXE.is_file():
        blockers.append({"code": "missing_mod_launcher", "count": 1, "message": "Nie znaleziono zbudowanego launchera w .tools/mod-launcher. Uruchom scripts/build_mod_launcher.ps1."})
    return blockers


def launcher_manifest_payload(release: dict[str, Any], components: list[str], line_count: int) -> dict[str, Any]:
    scope = release.get("package_scope", "full")
    mod_root = "PST_Nameless" if scope == "nameless" else ("PST_PL_Characters" if scope == "characters" else "PST_PL_Voices")
    return {
        "schema_version": 1,
        "mod_id": mod_root,
        "mod_root": mod_root,
        "tp2_file": f"setup-{mod_root}.tp2",
        "mod_folder": mod_root,
        "version": release["version"],
        "release_type": release.get("release_type", "full"),
        "package_scope": scope,
        "line_count": line_count,
        "components": components,
        "payload": [f"setup-{mod_root}.tp2", mod_root],
        "source_notice": PST_FOREVER_RUNTIME_SOURCE if release.get("revoiced_read_aloud_count", 0) else None,
        "native_runtime": {
            "component": "revoiced_read_aloud",
            "source_dir": "PST_Voice_Runtime",
            "target_root": ".",
            "source": "PST:EE Forever · GPL-2.0-or-later",
            "supported_exe_sha256": "99ae15860cfdbcdaad0f48e005eee21444046b21de848c1deab9367e8246a3c5",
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
    lines = [{
        "strref": line["strref"],
        "resref": package_resref(line),
        "group_id": line["group_id"],
        "text_sha256": hashlib.sha256(package_polish_text(line, state).encode("utf-8")).hexdigest(),
    } for line in rows]
    if release.get("package_scope") == "nameless":
        nameless = nameless_rows()
        lines = [{
            "strref": ref,
            "resref": f"PN{ref:06X}",
            "group_id": "nameless",
            "text_sha256": hashlib.sha256(str(nameless[ref]["polish"]).encode("utf-8")).hexdigest(),
        } for ref in sorted(nameless_refs or [])]
    elif release.get("package_scope") == "full" and nameless_refs:
        nameless = nameless_rows()
        lines.extend({
            "strref": ref,
            "resref": f"PN{ref:06X}",
            "group_id": "nameless",
            "text_sha256": hashlib.sha256(str(nameless[ref]["polish"]).encode("utf-8")).hexdigest(),
        } for ref in sorted(nameless_refs))
    lines.extend({
        "strref": int(item["strref"]),
        "resref": f"VT{int(item['strref'])}" if item.get("category") in REVOICED_READ_ALOUD_CATEGORIES else str(item["resref"]),
        "group_id": "revoiced_read_aloud" if item.get("category") in REVOICED_READ_ALOUD_CATEGORIES else "revoiced_dialogue",
        "category": item.get("category", "dialogue"),
        "text_sha256": hashlib.sha256(str(item["text"]).encode("utf-8")).hexdigest(),
    } for item in revoiced_selected or [])
    return {
        "schema_version": 1,
        "mod_id": "PST_Nameless" if release.get("package_scope") == "nameless" else ("PST_PL_Characters" if release.get("package_scope") == "characters" else "PST_PL_Voices"),
        **release,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "components": package_component_keys(release, nameless_refs),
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


def update_package_job_current(job_id: str, current: dict[str, Any]) -> None:
    with JOB_LOCK:
        update = {**PACKAGE_JOBS[job_id], "current": current}
        PACKAGE_JOBS[job_id] = update
        if int(update.get("completed", 0)) % 25 == 0:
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


def package_readiness(
    state: dict[str, Any] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    include_weidu_exe: bool = True,
    include_revoiced: bool = False,
) -> dict[str, Any]:
    state = state if state is not None else state_snapshot()
    rows = canonical_package_lines()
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
    if missing_text:
        blockers.append({"code": "missing_text", "count": len(missing_text), "message": "Uzupełnij lub wyklucz wszystkie brakujące teksty polskie."})
    if missing_audio:
        blockers.append({"code": "missing_audio", "count": len(missing_audio), "message": "Wygeneruj brakujące nagrania albo odsłuchaj i zatwierdź zachowane pliki audio."})
    if conflicting_resrefs:
        blockers.append({"code": "conflicting_resref", "count": conflicting_resrefs, "message": "Ten sam ResRef ma różne polskie teksty; gra nie może odtworzyć dwóch plików pod tą samą nazwą."})
    if colliding_resrefs:
        blockers.append({"code": "resref_collision", "count": colliding_resrefs, "message": "Skrócenie długich nazw ResRef powoduje kolizję nazw zasobów."})
    if unsupported_resrefs:
        blockers.append({"code": "unsupported_resref", "count": len(unsupported_resrefs), "message": "Długie źródłowe ResRefy nie mają zatwierdzonego mapowania do ośmiu znaków."})
    blockers.extend(package_installer_blockers(include_weidu_exe))
    protected_originals = sum(line["strref"] in ORIGINAL_SOUNDS and line["strref"] not in {int(value) for value in state.get("replace_original_strrefs", [])} for line in rows)
    revoiced_selected, revoiced_missing_audio = revoiced_package_audio_selection(state, included) if include_revoiced else ([], 0)
    if revoiced_missing_audio:
        blockers.append({"code": "revoiced_missing_audio", "count": revoiced_missing_audio, "message": "Jedna lub więcej zatwierdzonych próbek EN2 zniknęła z dysku; odśwież próbki przed budową."})
    read_aloud_count = sum(item.get("category") in REVOICED_READ_ALOUD_CATEGORIES for item in revoiced_selected)
    if read_aloud_count and not pst_forever_runtime_ready():
        blockers.append({"code": "missing_pst_forever_runtime", "count": 1, "message": "Zbuduj i przygotuj wbudowany runtime odczytu PST:EE. Uruchom scripts/build_pst_forever_runtime.ps1."})
    return {"total": total, "included": len(included), "excluded": total - len(included), "silent": silent_count, "protected_originals": protected_originals, "missing_text": len(missing_text), "missing_audio": len(missing_audio), "missing_audio_strrefs": [line["strref"] for line in missing_audio[:50]], "revoiced_included": len(revoiced_selected), "revoiced_read_aloud": read_aloud_count, "native_runtime_included": bool(read_aloud_count), "ready": not blockers, "blockers": blockers}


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
            f"4. Launcher zawiera silnik WeiDU i zapisuje log instalacji. Nie uruchamiaj ręcznie pliku setup-{mod_root}.exe.",
            "",
            "MOD INSTALLATION",
            "1. Extract the entire ZIP into the main Planescape: Torment: Enhanced Edition folder.",
            f"2. Run {MOD_LAUNCHER_NAME}.",
            "3. Select the game folder if it is not detected automatically, choose components and click Install mod.",
            f"4. The launcher bundles the WeiDU engine and shows the installation log. Do not run setup-{mod_root}.exe manually.",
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
    for line in group_rows:
        check_package_build_cancelled(job_id)
        strref = line["strref"]
        resref = package_resref(line)
        current = {"group": group_name, "speaker": line["speaker_name"], "strref": strref, "resref": resref}
        update_package_job_current(job_id, current)
        text = package_polish_text(line, state).replace("~", "~~")
        silent_audio = is_silent_strref(line, state)
        if not silent_audio and not audio_ready_for_package(line, state):
            raise RuntimeError(f"Nagranie dla StrRef {strref} nie jest aktualne ani ręcznie zatwierdzone.")
        tra_lines.append(f"@{strref} = ~{text}~ [{resref}]")
        tp2.append(f"STRING_SET {strref} @{strref}")
        if resref not in copied_resrefs:
            destination = group_audio / f"{resref}.WAV"
            if silent_audio:
                write_silent_game_audio(destination)
            else:
                convert_game_audio(package_source_audio_path(line, state), destination)
            copied_resrefs.add(resref)
        with JOB_LOCK:
            job = PACKAGE_JOBS[job_id]
            completed = job["completed"] + 1
            total = PACKAGE_JOBS[job_id]["total"]
            PACKAGE_JOBS[job_id] = {**job, "completed": completed}
        if completed % 25 == 0 or completed == total:
            record_package_job_event(job_id, f"Przetworzono {completed} / {total} kwestii; ostatnia: {line['speaker_name']}, STRREF {strref}.")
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


def write_silent_game_audio(destination: Path) -> None:
    import numpy

    sf.write(destination, numpy.zeros(2205, dtype=numpy.float32), 22050, format="OGG", subtype="VORBIS")


def write_package_sources(work_dir: Path, rows: list[dict[str, Any]], state: dict[str, Any], job_id: str, version: str = "0.1", include_weidu_exe: bool = True, package_scope: str = "full", revoiced_selected: list[dict[str, Any]] | None = None) -> None:
    mod_root = "PST_PL_Characters" if package_scope == "characters" else "PST_PL_Voices"
    roots = write_package_scaffold(work_dir, version, include_weidu_exe, mod_root)
    for group_id, component in (("companions", 1), ("key_npcs", 2), ("side_npcs", 3), ("minor_npcs", 4)):
        write_package_component(group_id, component, rows, state, roots, job_id, mod_root)
    _, _, _, tp2 = roots
    if package_scope == "full":
        write_nameless_component(roots, state)
    if state.get("package_game_strref_toggle", True):
        tp2.extend(nameless_preview.strref_toggle_component_lines())
    if package_scope == "full" and revoiced_selected:
        if any(item.get("category") in REVOICED_READ_ALOUD_CATEGORIES for item in revoiced_selected):
            stage_pst_forever_runtime(work_dir)
        write_revoiced_package_component(roots, revoiced_selected, job_id, mod_root)
    (work_dir / f"setup-{mod_root}.tp2").write_text("\n".join(tp2), encoding="utf-8")


def write_revoiced_package_component(roots: tuple, selected: list[dict[str, Any]], job_id: str, mod_root: str) -> None:
    audio_root, tra_root, work_dir, tp2 = roots
    dialogue = [item for item in selected if item.get("category") in REVOICED_DIALOGUE_CATEGORIES]
    read_aloud = [item for item in selected if item.get("category") in REVOICED_READ_ALOUD_CATEGORIES]
    if dialogue:
        write_revoiced_component_group(audio_root, tra_root, tp2, dialogue, job_id, mod_root, "Dodatkowe dialogi EN2", "revoiced-dialogue")
    if read_aloud:
        write_revoiced_component_group(audio_root, tra_root, tp2, read_aloud, job_id, mod_root, "Dziennik, zadania i opisy", "read-aloud")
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
    for index, item in enumerate(selected, start=1):
        check_package_build_cancelled(job_id)
        strref = int(item["strref"])
        read_aloud_item = folder == "read-aloud"
        resref = f"VT{strref}" if read_aloud_item else str(item["resref"])
        text = str(item["text"]).replace("~", "~~")
        current = {"group": group_name, "speaker": item["speaker_id"], "strref": strref, "resref": resref, "category": item["category"]}
        update_package_job_current(job_id, current)
        tra_lines.append(f"@{strref} = ~{text}~ [{resref}]")
        if not read_aloud_item:
            tp2.append(f"STRING_SET {strref} @{strref}")
        source = prefer_current_ogg(Path(item["source"]))
        convert_game_audio(source, component_audio / f"{resref}.WAV")
        with JOB_LOCK:
            job = PACKAGE_JOBS[job_id]
            PACKAGE_JOBS[job_id] = {**job, "completed": job["completed"] + 1}
        if index % 25 == 0 or index == len(selected):
            record_package_job_event(job_id, f"{group_name}: przetworzono {index} / {len(selected)}; STRREF {strref}.", stage=stage)
    (tra_root / f"{tra_name}.tra").write_text("\n".join(tra_lines) + "\n", encoding="utf-8")
    tp2.append("")


def append_read_aloud_readme(work_dir: Path) -> None:
    readme_path = work_dir / "README.txt"
    readme = readme_path.read_text(encoding="utf-8-sig") if readme_path.is_file() else ""
    manual = not (work_dir / MOD_LAUNCHER_NAME).is_file()
    manual_install = "\nINSTALACJA RUNTIME'U BEZ LAUNCHERA\nPrzed kopiowaniem wykonaj kopię zapasową istniejących version.dll, pst_forever.dll i folderu pst_forever. Z PST_Voice_Runtime skopiuj version.dll oraz pst_forever.dll do katalogu gry, a folder pst_forever skopiuj do katalogu gry. Potem uruchom setup-*.exe przez WeiDU. Przed instalacją upewnij się, że nie używasz innego proxy version.dll; dwa proxy mogą się ze sobą konfliktować.\n" if manual else ""
    readme += "\nODCZYT DZIENNIKA, ZADAŃ I OPISÓW\nPełna paczka zawiera runtime odczytu w grze, więc nie wymaga osobnej instalacji PST:EE Forever. Wybierz komponent „Dziennik, zadania i opisy”. Launcher zapisuje kopię istniejących plików version.dll, pst_forever.dll i ustawień PST:EE Forever, a przy odinstalowaniu przywraca je. Runtime obsługuje PST:EE 3.2.2.0 x64. Dołączone nagrania mają nazwy VT<dziesiętny STRREF>.WAV. Licencję GPL-2.0-or-later i dokładne źródło znajdziesz w PST_Voice_Runtime/THIRD_PARTY_LICENSES. Inne proxy version.dll mogą być niezgodne z wbudowanym loaderem.\n" + manual_install + "\nJOURNAL, QUEST AND DESCRIPTION READ-ALOUD\nThe full package includes its read-aloud runtime and does not require PST:EE Forever to be installed separately. Select “Journal, quests and descriptions”. The launcher backs up existing version.dll, pst_forever.dll and PST:EE Forever settings, then restores them when the mod is uninstalled. The runtime supports PST:EE 3.2.2.0 x64. Included recordings are named VT<decimal STRREF>.WAV. The GPL-2.0-or-later license and exact source are in PST_Voice_Runtime/THIRD_PARTY_LICENSES. Other version.dll proxy mods may conflict with the bundled loader.\n"
    readme_path.write_text(readme, encoding="utf-8-sig")


def archive_package(work_dir: Path, job_id: str | None = None, package_scope: str = "full") -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    mod_name = "PST_Nameless" if package_scope == "nameless" else ("PST_PL_Characters" if package_scope == "characters" else "PST_PL_Voices")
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
    language = str(CONFIG.get("game", {}).get("language", "pl_PL"))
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
        raise HTTPException(status_code=400, detail="Pliki dialogowe gry TLK lub KEY są uszkodzone albo mają nieobsługiwany format.") from error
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


def write_local_game_root(game_root: Path) -> None:
    if not CONFIG_PATH.is_file():
        raise HTTPException(status_code=409, detail="Brak config/local.toml. Uruchom ponownie kreator pierwszego uruchomienia.")
    try:
        config_text = CONFIG_PATH.read_text(encoding="utf-8")
        updated_text = replace_game_root_in_config(config_text, game_root)
        backup_directory = Path(tempfile.gettempdir()) / "planescape-voice-studio" / hashlib.sha256(str(ROOT).encode("utf-8")).hexdigest()[:12]
        backup_directory.mkdir(parents=True, exist_ok=True)
        backup_path = backup_directory / "local.toml.bak"
        temporary_path: Path | None = None
        try:
            shutil.copy2(CONFIG_PATH, backup_path)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=CONFIG_PATH.parent, prefix=".local-", suffix=".toml.tmp", delete=False) as handle:
                temporary_path = Path(handle.name)
                handle.write(updated_text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, CONFIG_PATH)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()
    except HTTPException:
        raise
    except OSError as error:
        raise HTTPException(status_code=500, detail="Nie udało się bezpiecznie zapisać lokalnej konfiguracji gry.") from error


def replace_models_root_in_config(config_text: str, models_root: Path) -> str:
    lines = config_text.splitlines(keepends=True)
    paths_section = next((index for index, line in enumerate(lines) if re.match(r"^\s*\[paths\]\s*(?:#.*)?(?:\r?\n)?$", line)), None)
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


def write_local_models_root(models_root: Path) -> None:
    if not CONFIG_PATH.is_file():
        raise HTTPException(status_code=409, detail="Brakuje lokalnej konfiguracji config/local.toml.")
    try:
        updated_text = replace_models_root_in_config(CONFIG_PATH.read_text(encoding="utf-8"), models_root)
        tomllib.loads(updated_text)
        backup_directory = Path(tempfile.gettempdir()) / "planescape-voice-studio" / hashlib.sha256(str(ROOT).encode("utf-8")).hexdigest()[:12]
        backup_directory.mkdir(parents=True, exist_ok=True)
        backup_path = backup_directory / "local-models.toml.bak"
        temporary_path: Path | None = None
        try:
            shutil.copy2(CONFIG_PATH, backup_path)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=CONFIG_PATH.parent, prefix=".local-models-", suffix=".toml.tmp", delete=False) as handle:
                temporary_path = Path(handle.name)
                handle.write(updated_text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, CONFIG_PATH)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()
    except tomllib.TOMLDecodeError as error:
        raise HTTPException(status_code=409, detail="Lokalna konfiguracja jest nieprawidłowym TOML; lokalizacja modeli nie została zapisana.") from error
    except HTTPException:
        raise
    except OSError as error:
        raise HTTPException(status_code=500, detail="Nie udało się bezpiecznie zapisać lokalizacji modeli.") from error


def project_jobs_active(include_hybrid_batch: bool = True) -> bool:
    with AUDIO_CONVERSION_LOCK:
        conversion_active = any(job["state"] in ACTIVE_GENERATION_STATES for job in AUDIO_CONVERSION_JOBS.values())
    with HYBRID_DUBBING_LOCK:
        hybrid_active = any(job["state"] in ACTIVE_GENERATION_STATES for job in HYBRID_DUBBING_JOBS.values())
    with JOB_LOCK:
        refresh_package_jobs()
        package_build_active = any(job["state"] in {"queued", "running", "cancelling"} for job in PACKAGE_JOBS.values())
    hybrid_batch_jobs = _hybrid_batch_data().get("jobs", {}) if include_hybrid_batch else {}
    batch_active = any(job.get("state") in {"queued", "running", "cancelling"} for job in hybrid_batch_jobs.values())
    return (
        any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values())
        or hybrid_active
        or batch_active
        or package_build_active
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
            "4. Launcher zawiera silnik WeiDU i zapisuje log instalacji. Nie uruchamiaj ręcznie pliku setup-PST_Nameless.exe.",
            "",
            "MOD INSTALLATION",
            "1. Extract the entire ZIP into the main game folder.",
            f"2. Run {MOD_LAUNCHER_NAME}.",
            "3. Select the game folder if it is not detected automatically, choose the Nameless One responses component and click Install mod.",
            "4. The launcher bundles the WeiDU engine and shows the installation log. Do not run setup-PST_Nameless.exe manually.",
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
        f"VERSION ~v{release['version']}~", "LANGUAGE ~Polski~ ~pl_PL~ ~PST_Nameless/tra/choices.tra~",
        "BEGIN ~Odpowiedzi Bezimiennego~", "COPY ~PST_Nameless/audio~ ~override~",
        "LOAD_TRA ~PST_Nameless/tra/choices.tra~",
    ]
    record_package_job_event(job_id, f"Przygotowuję osobny mod Bezimiennego: {len(selected)} kwestii.", stage="nameless", current={}, nameless_completed=0, nameless_total=len(selected))
    write_nameless_assets(root, rows, selected, job_id=job_id)
    tp2.extend(f"STRING_SET {ref} @{ref}" for ref, _ in sorted(selected))
    tp2.extend(nameless_preview.click_playback_patch_lines("PST_Nameless"))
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
            rows = [line for line in canonical_package_lines() if line["strref"] not in excluded_strrefs(state)]
            package_scope = job.get("package_scope", "full")
            nameless_data = package_nameless_selection(state) if package_scope == "nameless" else None
            revoiced_selected, revoiced_missing_audio = revoiced_package_audio_selection(state, rows) if package_scope == "full" else ([], 0)
            if package_scope == "nameless":
                nameless_rows_data, nameless_selected = nameless_data
                readiness = nameless_package_readiness(state, nameless_selected, bool(job.get("include_weidu_exe", True)))
            else:
                nameless_rows_data, nameless_selected = package_nameless_selection(state) if package_scope == "full" else ({}, [])
                readiness = package_readiness(state, include_weidu_exe=bool(job.get("include_weidu_exe", True)), include_revoiced=package_scope == "full")
            if not readiness["ready"]:
                raise RuntimeError("Paczka nie jest gotowa: " + "; ".join(blocker["message"] for blocker in readiness["blockers"]))
            audio_snapshot = nameless_audio_snapshot(nameless_selected) if package_scope in {"full", "nameless"} else []
            npc_audio_snapshot = package_audio_snapshot([line for line in rows if not is_silent_strref(line, state)], state) if package_scope != "nameless" else []
            revoiced_snapshot = revoiced_audio_snapshot(revoiced_selected)
            line_count = len(nameless_selected) if package_scope == "nameless" else len(rows) + (len(nameless_selected) if package_scope == "full" else 0) + len(revoiced_selected)
            read_aloud_count = sum(item.get("category") in REVOICED_READ_ALOUD_CATEGORIES for item in revoiced_selected)
            record_package_job_event(job_id, f"Dane gotowe: {line_count} kwestii; dodatkowe teksty EN2: {len(revoiced_selected)} (odczyt dziennika i opisów: {read_aloud_count}); nagrania Bezimiennego: {len(audio_snapshot)}.", current={})
            work_dir.mkdir(parents=True, exist_ok=False)
            release = {key: job[key] for key in ("version", "release_type", "package_scope", "base_release_id", "base_version", "notes") if key in job}
            release["include_weidu_exe"] = bool(job.get("include_weidu_exe", True))
            release["installer_type"] = "launcher" if release["include_weidu_exe"] else "none"
            release["nameless_preview"] = state["package_nameless_preview"]
            release["game_strref_toggle"] = state["package_game_strref_toggle"]
            release["audio_source"] = state["package_audio_source"]
            release["revoiced_dialogue_count"] = sum(item.get("category") in REVOICED_DIALOGUE_CATEGORIES for item in revoiced_selected)
            release["revoiced_read_aloud_count"] = read_aloud_count
            record_package_job_event(job_id, "Przygotowuję pliki instalatora WeiDU.", stage="building", current={}, completed=0)
            if package_scope == "nameless":
                write_nameless_package(work_dir, release, nameless_rows_data, nameless_selected, job_id)
            else:
                write_package_sources(work_dir, rows, state, job_id, release["version"], release["include_weidu_exe"], package_scope=package_scope, revoiced_selected=revoiced_selected)
            current_state = state_snapshot()
            current_nameless_selected = package_nameless_selection({**current_state, "package_audio_source": state["package_audio_source"]})[1] if package_scope in {"full", "nameless"} else []
            current_revoiced_selected = revoiced_package_audio_selection(current_state, rows)[0] if package_scope == "full" else []
            audio_matches = (
                (package_scope == "nameless" or package_audio_snapshot_matches([line for line in rows if not is_silent_strref(line, state)], npc_audio_snapshot, state))
                and (package_scope == "characters" or nameless_audio_snapshot(current_nameless_selected) == audio_snapshot)
                and (package_scope != "full" or revoiced_audio_snapshot(current_revoiced_selected) == revoiced_snapshot)
            )
            if (package_scope == "full" and not package_text_state_matches(state)) or not audio_matches:
                raise RuntimeError("Teksty, wykluczenia lub pliki audio zmieniły się podczas kompilacji. Uruchom ją ponownie.")
            check_package_build_cancelled(job_id)
            record_package_job_event(job_id, "Tworzę manifest wydania i weryfikuję sumy plików.", stage="manifest", current={})
            nameless_refs = [ref for ref, _ in nameless_selected] if package_scope in {"full", "nameless"} else None
            if release["include_weidu_exe"]:
                manifest_line_count = line_count
                launcher_manifest = launcher_manifest_payload(release, package_component_keys(release, nameless_refs), manifest_line_count)
                (work_dir / "launcher-manifest.json").write_text(json.dumps(launcher_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            manifest = package_release_manifest(work_dir, release, rows, state, job_id, nameless_refs, revoiced_selected)
            manifest_root = "PST_Nameless" if package_scope == "nameless" else ("PST_PL_Characters" if package_scope == "characters" else "PST_PL_Voices")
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


@app.on_event("shutdown")
def release_persistent_tts_processes() -> None:
    if isinstance(TTS_MODEL, (Drama3Adapter, Drama3W4A8Adapter)):
        release_tts_model()


@app.get("/api/config/game")
def get_game_location() -> dict[str, Any]:
    with JOB_LOCK:
        tasks_active = project_jobs_active()
    return {
        "game_root": str(PENDING_GAME_ROOT),
        "active_root": str(GAME_ROOT_AT_START),
        "restart_required": PENDING_GAME_ROOT != GAME_ROOT_AT_START,
        "tasks_active": tasks_active,
        "language": str(CONFIG.get("game", {}).get("language", "pl_PL")),
    }


@app.post("/api/config/game/validate")
def validate_game_location(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Sprawdź lokalizację po zakończeniu generowania i kompilacji paczki.")
    game_root = validated_game_root(payload.get("game_root"))
    language = str(CONFIG.get("game", {}).get("language", "pl_PL"))
    with JOB_LOCK:
        tasks_active = project_jobs_active()
    return {
        "game_root": str(game_root),
        "tlk_path": str(game_root / "lang" / language / "dialog.tlk"),
        "message": "Katalog gry jest poprawny.",
        "tasks_active": tasks_active,
    }


@app.put("/api/config/game")
def save_game_location(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    global PENDING_GAME_ROOT
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Zapisz lokalizację po zakończeniu generowania i kompilacji paczki.")
    game_root = validated_game_root(payload.get("game_root"))
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Zapisz lokalizację po zakończeniu generowania i kompilacji paczki.")
        write_local_game_root(game_root)
        PENDING_GAME_ROOT = game_root
        return {
            "game_root": str(PENDING_GAME_ROOT),
            "active_root": str(GAME_ROOT_AT_START),
            "restart_required": PENDING_GAME_ROOT != GAME_ROOT_AT_START,
        }


@app.get("/api/config/models")
def get_models_location() -> dict[str, Any]:
    with JOB_LOCK:
        tasks_active = project_jobs_active()
    return {
        "active_root": str(MODEL_ROOT.resolve()),
        "models_root": str(PENDING_MODELS_ROOT.resolve()),
        "restart_required": PENDING_MODELS_ROOT.resolve() != MODEL_ROOT.resolve(),
        "tasks_active": tasks_active,
    }


@app.post("/api/config/models/validate")
def validate_models_location(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Sprawdź lokalizację po zakończeniu bieżących zadań.")
    try:
        models_root = validate_models_root_directory(payload.get("models_root"), ROOT)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"models_root": str(models_root), "writable": True}


@app.put("/api/config/models")
def save_models_location(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    global PENDING_MODELS_ROOT
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Zapisz lokalizację po zakończeniu bieżących zadań.")
        if LOCAL_MODEL_INSTALL_MANAGER.snapshot().get("status") in ACTIVE_INSTALL_STATES:
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie instalacji modelu.")
    try:
        models_root = validate_models_root_directory(payload.get("models_root"), ROOT)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Zapisz lokalizację po zakończeniu bieżących zadań.")
        write_local_models_root(models_root)
        PENDING_MODELS_ROOT = models_root
        return {
            "active_root": str(MODEL_ROOT.resolve()),
            "models_root": str(PENDING_MODELS_ROOT),
            "restart_required": PENDING_MODELS_ROOT.resolve() != MODEL_ROOT.resolve(),
        }


@app.get("/api/voice-settings/quality")
def get_project_voice_quality() -> dict[str, int]:
    state = state_snapshot()
    return {"inference_steps": state.get("global_inference_steps", DEFAULT_GLOBAL_INFERENCE_STEPS)}


def get_audio_output_settings() -> dict[str, str]:
    state = state_snapshot()
    return normalize_audio_output_profile(state.get("audio_output_profile", DEFAULT_AUDIO_OUTPUT_PROFILE))


def audio_conversion_active() -> bool:
    with AUDIO_CONVERSION_LOCK:
        return any(job["state"] in ACTIVE_GENERATION_STATES for job in AUDIO_CONVERSION_JOBS.values())


def set_audio_output_settings(payload: Any) -> dict[str, str]:
    try:
        profile = normalize_audio_output_profile(payload)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    with JOB_LOCK:
        if project_jobs_active() or audio_conversion_active():
            raise HTTPException(status_code=409, detail="Nie można zmienić domyślnej jakości podczas generowania, konwersji lub kompilacji.")
        update_state(lambda current: {**current, "audio_output_profile": profile})
    return profile


@app.get("/api/audio/settings")
def audio_output_settings() -> dict[str, str]:
    return get_audio_output_settings()


@app.put("/api/audio/settings")
def update_audio_output_settings(payload: dict[str, Any] = Body(...)) -> dict[str, str]:
    return set_audio_output_settings(payload)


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


@app.put("/api/voice-settings/quality")
def set_project_voice_quality(payload: dict[str, Any] = Body(...)) -> dict[str, int]:
    inference_steps = payload.get("inference_steps")
    if isinstance(inference_steps, bool) or not isinstance(inference_steps, int) or not 4 <= inference_steps <= 50:
        raise HTTPException(status_code=400, detail="Globalna liczba kroków musi mieścić się w zakresie 4–50.")
    def apply_quality(state: dict[str, Any]) -> dict[str, Any]:
        profiles = {
            speaker_id: {
                **profile,
                "controls": {**normalized_voice_controls({}, profile.get("controls")), "inference_steps": inference_steps},
            }
            for speaker_id, profile in state["voice_profiles"].items()
        }
        return {
            **state,
            "voice_profiles": profiles,
            "global_inference_steps": inference_steps,
            "voice_quality_version": VOICE_QUALITY_VERSION,
        }

    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Nie można zmienić jakości projektu podczas generowania.")
        updated = update_state(apply_quality)
    return {"inference_steps": updated["global_inference_steps"]}


@app.put("/api/voice-settings/polish-articulation")
def set_project_polish_articulation() -> dict[str, Any]:
    def apply_articulation(state: dict[str, Any]) -> dict[str, Any]:
        profiles = {
            speaker_id: {
                **profile,
                "controls": {**normalized_voice_controls({}, profile.get("controls")), "mode": "controlled", "accent": "polish"},
            }
            for speaker_id, profile in state["voice_profiles"].items()
        }
        return {**state, "voice_profiles": profiles}

    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Nie można zmienić artykulacji podczas generowania.")
        if not GENERATION_LOCK.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="Silnik audio jest zajęty. Spróbuj po zakończeniu syntezy.")
        try:
            updated = update_state(apply_articulation)
        finally:
            GENERATION_LOCK.release()
    return {"updated_profiles": len(updated["voice_profiles"]), "mode": "controlled", "accent": "polish"}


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
            result = calculate(report_progress)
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


def revoiced_voice_audio_index(state: dict[str, Any]) -> dict[int, list[dict[str, Any]]]:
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
    valid_groups = {"all", "dialogue", "restored_dialogue", "examine", "journal", "quest", "biography", "bestiary", "item", "spell", "other", "unclassified"}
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
    audio_by_strref = revoiced_voice_audio_index(state)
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
    valid_groups = {"all", "dialogue", "restored_dialogue", "examine", "journal", "quest", "biography", "bestiary", "item", "spell", "other", "unclassified"}
    if scope not in valid_scopes or compatibility not in valid_compatibility or group not in valid_groups or voice_use not in {"all", "dialogue", "read_aloud", "other", "unclassified"} or quote_structure not in {"all", "quoted", "no_quotes", "mixed"} or (dialog_resource != "all" and not re.fullmatch(r"[A-Za-z0-9_]{1,16}", dialog_resource)) or audio_status not in {"all", "missing", "has_audio"}:
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry wyboru EN2.")
    report_data = get_revoiced_coverage_report()
    if report_data.get("error"):
        return {"items": [], "total": 0, "skipped_missing_polish_text": 0, "skipped_unclassified": 0}
    state = state_snapshot()
    categories = state.get("revoiced_categories", {})
    voice_routes = state.get("revoiced_voice_routes", {})
    voice_audio_by_strref = {
        strref: {
            polish_key
            for sample in samples
            if (polish_key := revoiced_coverage.normalized_text(sample.get("text")))
        }
        for strref, samples in revoiced_voice_audio_index(state).items()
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
        has_audio = polish_key in voice_audio_by_strref.get(strref, set()) or (english_key, polish_key) in project_audio_text_keys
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
    if strref not in revoiced_source_strrefs(get_revoiced_coverage_report()):
        raise HTTPException(status_code=404, detail="Nie znaleziono wpisu PST Revoiced EE.")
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


def revoiced_text_structure(text: str) -> str:
    segments = revoiced_speech_segments(text, "quoted-speaker")
    has_quoted = any(segment["speaker_id"] == "quoted-speaker" for segment in segments)
    has_narration = any(segment["speaker_id"] == "narrator" for segment in segments)
    if has_quoted and has_narration:
        return "mixed"
    return "quoted" if has_quoted else "no_quotes"


REVOICED_CATEGORIES = {"restored_dialogue", "examine", "journal", "quest", "biography", "bestiary", "item", "spell", "other", "unclassified"}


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
    if strref not in revoiced_source_strrefs(report_data):
        raise HTTPException(status_code=404, detail="Nie znaleziono wpisu PST Revoiced EE.")
    speaker_id = payload.get("speaker_id")
    text = str(payload.get("text", "")).strip()
    if not isinstance(speaker_id, str) or not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=400, detail="Wybierz postać z aktywnym profilem głosu.")
    if not text:
        raise HTTPException(status_code=400, detail="Wpisz polski tekst do wygenerowania.")
    segments = revoiced_speech_segments(text, speaker_id)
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
    sample_match = next((
        (speaker_id, sample)
        for speaker_id, samples in state.get("voice_samples", {}).items()
        for sample in samples
        if sample.get("id") == sample_id
        and sample.get("purpose") == "revoiced-polish"
        and sample.get("revoiced_strref") == strref
    ), None)
    if sample_match is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono próbki EN2 dla tego STRREF.")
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
            if sample.get("purpose") == "revoiced-polish" and sample.get("approved") is True and isinstance(strref, int):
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


def nameless_package_readiness(state: dict[str, Any], selected: list[tuple[int, Path]] | None = None, include_weidu_exe: bool = True) -> dict[str, Any]:
    _, available = package_nameless_selection(state) if selected is None else ({}, selected)
    blockers = []
    if not available:
        blockers.append({"code": "missing_nameless_audio", "count": 1, "message": "Brak aktualnych, zatwierdzonych nagrań Bezimiennego dla wybranego źródła."})
    blockers.extend(package_installer_blockers(include_weidu_exe))
    return {"total": len(available), "included": len(available), "excluded": 0, "silent": 0, "protected_originals": 0, "missing_text": 0, "missing_audio": 0 if available else 1, "missing_audio_strrefs": [], "ready": not blockers, "blockers": blockers}


def package_scope_readiness(package_scope: str, audio_source: str, include_weidu_exe: bool) -> dict[str, Any]:
    state = {**state_snapshot(), "package_audio_source": package_audio_source(audio_source)}
    if package_scope == "nameless":
        return nameless_package_readiness(state, include_weidu_exe=include_weidu_exe)
    return package_readiness(state, include_weidu_exe=include_weidu_exe, include_revoiced=package_scope == "full")


@app.get("/api/package/readiness")
def get_package_readiness(audio_source: str = "active", include_weidu_exe: bool = True, package_scope: str = "full") -> dict[str, Any]:
    if package_scope not in {"full", "characters", "nameless"}:
        raise HTTPException(400, "Nieobsługiwany zakres paczki.")
    return package_scope_readiness(package_scope, audio_source, include_weidu_exe)


@app.get("/api/package/readiness/progress")
async def package_readiness_with_progress(request: Request, include_weidu_exe: bool = True) -> StreamingResponse:
    package_scope = request.query_params.get("package_scope", "full")
    if package_scope not in {"full", "characters", "nameless"}:
        raise HTTPException(400, "Nieobsługiwany zakres paczki.")
    return _stream_progress_response(
        request,
            lambda progress: package_scope_readiness(package_scope, request.query_params.get("audio_source", "active"), include_weidu_exe),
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
    archive_roots = {"full": "PST_PL_Voices", "characters": "PST_PL_Characters", "nameless": "PST_Nameless"}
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
            manifest_name = f"{root_name}/release-manifest.json"
            manifest_info = info_by_name.get(manifest_name)
            if manifest_info is None or manifest_info.file_size > 32 * 1024 * 1024:
                return {"status": "invalid", "archive_exists": True, "archive_size": archive_size, "missing_files": 0, "size_mismatches": 0, "message": "Brak manifestu lub przekracza dozwolony rozmiar."}
            manifest = json.loads(archive.read(manifest_name).decode("utf-8"))
            if not isinstance(manifest, dict) or manifest.get("version") != release.get("version") or manifest.get("package_scope", "full") != package_scope or not isinstance(manifest.get("files"), list):
                return {"status": "invalid", "archive_exists": True, "archive_size": archive_size, "missing_files": 0, "size_mismatches": 0, "message": "Manifest nie odpowiada danym wydania."}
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
                    "characters": r"PST_PL_Characters_\d{8}_\d{6}_\d{6}\.zip",
                    "nameless": r"PST_Nameless_\d{8}_\d{6}_\d{6}\.zip",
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
    if package_scope == "full":
        build_rows = [line for line in package_lines if line["strref"] not in excluded]
        revoiced_selected, _ = revoiced_package_audio_selection(startup_state, build_rows)
        scoped_state = {**startup_state, "package_audio_source": release["audio_source"]}
        nameless_selected = package_nameless_selection(scoped_state)[1]
        included_total += len(revoiced_selected) + len(nameless_selected)
    if package_scope == "nameless":
        protected_total = 0
        scoped_state = {**startup_state, "package_audio_source": release["audio_source"]}
        scoped_total = len(package_nameless_selection(scoped_state)[1])
        if scoped_total == 0:
            raise HTTPException(409, "Brak aktualnych, zatwierdzonych nagrań Bezimiennego dla wybranego źródła.")
        included_total = scoped_total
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
    if not re.fullmatch(r"PST_PL_Voices_\d{8}_\d{6}_\d{6}\.zip", filename):
        raise HTTPException(status_code=400, detail="Nieprawidłowa nazwa paczki.")
    path = (PACKAGE_DIR / filename).resolve()
    if path.parent != PACKAGE_DIR.resolve() or not path.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono gotowej paczki.")
    return FileResponse(path, filename=filename, media_type="application/zip")


@app.get("/api/characters")
def characters() -> list[dict[str, Any]]:
    return _characters_data()


@app.get("/api/characters/localized-names")
def character_localized_names() -> dict[str, dict[str, str]]:
    try:
        assignments = game_voice_mapping.assignments(GAME_ROOT_AT_START, list(CHARACTER_BY_ID.values()))
    except (OSError, ValueError, struct.error) as error:
        LOGGER.warning("Nie udało się odczytać polskich nazw postaci z danych gry: %s", error)
        return {"names": {}}
    names_by_speaker: dict[str, set[str]] = {}
    for assignment in assignments.values():
        speaker_id = assignment.get("speaker_id")
        localized_name = assignment.get("speaker_name")
        if speaker_id not in CHARACTER_BY_ID or not isinstance(localized_name, str) or not localized_name.strip():
            continue
        names_by_speaker.setdefault(speaker_id, set()).add(" ".join(localized_name.split()))
    localized_names = {
        speaker_id: next(iter(names))
        for speaker_id, names in names_by_speaker.items()
        if len(names) == 1
        and next(iter(names)).casefold() != str(CHARACTER_BY_ID[speaker_id].get("speaker_name", "")).casefold()
    }
    return {"names": localized_names}


@app.get("/api/characters/roster")
def character_roster() -> dict[str, Any]:
    return _characters_roster_data()


@app.get("/api/characters/roster/progress")
async def character_roster_with_progress(request: Request) -> StreamingResponse:
    return _stream_progress_response(request, _characters_roster_data, "startup-character-roster")


def _characters_roster_data(progress_callback: Callable[[int, int], None] | None = None) -> dict[str, Any]:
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
            progress_callback(total + index, progress_total)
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


@app.get("/api/characters/progress")
async def characters_with_progress(request: Request) -> StreamingResponse:
    return _stream_progress_response(request, _characters_data, "startup-characters")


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


@app.get("/api/dialogues")
def dialogues(
    speaker_id: str | None = None,
    group_id: str | None = None,
    q: str = "",
    missing_only: bool = False,
    dubbing: str | None = None,
    hide_polish_audio: bool = False,
    long_resref_only: bool = False,
    audio_status: str | None = None,
    voice_structure: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(35, ge=1, le=100),
    background_tasks: BackgroundTasks = None,  # type: ignore[assignment]
) -> dict[str, Any]:
    normalized_query = q.strip().casefold()
    strref_match = re.fullmatch(r"(?:strref\s*[:#]?\s*)?(\d+)", normalized_query)
    search_strref = int(strref_match.group(1)) if strref_match else None
    if search_strref is not None:
        normalized_query = ""
    state = dialogue_state_snapshot()
    replacement_strrefs = {int(value) for value in state.get("replace_original_strrefs", [])}
    excluded = excluded_strrefs(state, replacement_strrefs)
    if audio_status not in {None, "review", "approved"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr statusu audio.")
    if dubbing not in {None, "original", "protected", "override", "none"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr oryginalnego dubbingu.")
    if voice_structure not in {None, "", "mixed", "narrator", "character"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr struktury głosów.")
    query_dependencies = _dialogue_query_dependencies()
    result = query_dialogues(
        speaker_id=speaker_id,
        group_id=group_id,
        query=normalized_query,
        strref=search_strref,
        missing_only=missing_only,
        dubbing=dubbing,
        hide_polish_audio=hide_polish_audio,
        long_resref_only=long_resref_only,
        audio_status=audio_status,
        voice_structure=voice_structure,
        page=page,
        page_size=page_size,
        state=state,
        replacement_strrefs=replacement_strrefs,
        excluded_strrefs=excluded,
        dependencies=query_dependencies,
        background_tasks=background_tasks,
    )
    engine = state.get("tts_engine", "voxcpm2")
    model_root = model_audio_storage_root()
    model_audio_records = {
        line["id"]: read_model_audio(line, engine, model_root=model_root)
        for line in result.items
    }
    hybrid_records = _hybrid_record_items(state)
    return {
        "items": [line_view(line, state, hybrid_records, model_audio_records, excluded, replacement_strrefs) for line in result.items],
        "page": result.page,
        "page_size": result.page_size,
        "total": result.total,
        "pages": result.pages,
    }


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


@app.put("/api/dialogues/dubbing-protection")
def set_dialogue_dubbing_protection(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    filters = _validated_dubbing_bulk_filters(payload)
    replacing = filters["replace_original"]
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Nie można zmienić ochrony dubbingu podczas aktywnego zadania.")
        state = dialogue_state_snapshot()
        replacement_strrefs = {int(value) for value in state.get("replace_original_strrefs", [])}
        target_lines = _filtered_dubbing_bulk_lines(filters, state, replacement_strrefs)
        target_strrefs = {line["strref"] for line in target_lines}
        changed_strrefs = {
            strref for strref in target_strrefs
            if (strref in replacement_strrefs) != replacing
        }
        affected_ids = {line["id"] for line in LINES if line["strref"] in changed_strrefs}

        def transform(current: dict[str, Any]) -> dict[str, Any]:
            replacements = {int(value) for value in current.get("replace_original_strrefs", [])}
            if replacing:
                replacements.update(changed_strrefs)
            else:
                replacements.difference_update(changed_strrefs)
            return {
                **current,
                "replace_original_strrefs": sorted(replacements),
                "selected_ids": [line_id for line_id in current["selected_ids"] if line_id not in affected_ids],
                "approved_ids": [line_id for line_id in current["approved_ids"] if line_id not in affected_ids],
            }

        updated_state = update_state(transform)
    return {
        "updated": len(changed_strrefs),
        "matched": len(target_lines),
        "replace_original": replacing,
        "selected": len(updated_state["selected_ids"]),
    }


def _validated_dubbing_bulk_filters(payload: dict[str, Any]) -> dict[str, Any]:
    filters = {
        "replace_original": payload.get("replace_original"),
        "speaker_id": payload.get("speaker_id", ""),
        "group_id": payload.get("group_id", ""),
        "query": payload.get("q", ""),
        "missing_only": payload.get("missing_only", False),
        "hide_polish_audio": payload.get("hide_polish_audio", False),
        "long_resref_only": payload.get("long_resref_only", False),
        "audio_status": payload.get("audio_status", ""),
        "dubbing": payload.get("dubbing", ""),
        "voice_structure": payload.get("voice_structure", ""),
    }
    if not isinstance(filters["replace_original"], bool):
        raise HTTPException(status_code=400, detail="Nieprawidłowe ustawienie zastępowania oryginalnego dubbingu.")
    if not isinstance(filters["speaker_id"], str) or not isinstance(filters["group_id"], str):
        raise HTTPException(status_code=400, detail="Nieprawidłowy zakres aktualizacji dubbingu.")
    if filters["speaker_id"] and filters["speaker_id"] not in CHARACTER_BY_ID:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    if filters["group_id"] and filters["group_id"] not in {"companions", "key_npcs", "side_npcs", "minor_npcs", "silent"}:
        raise HTTPException(status_code=400, detail="Nieznana grupa postaci.")
    if not isinstance(filters["query"], str) or len(filters["query"]) > 500:
        raise HTTPException(status_code=400, detail="Nieprawidłowy tekst wyszukiwania.")
    boolean_filters = ("missing_only", "hide_polish_audio", "long_resref_only")
    if any(not isinstance(filters[key], bool) for key in boolean_filters):
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry aktualizacji dubbingu.")
    string_filters = ("audio_status", "dubbing", "voice_structure")
    if any(filters[key] is not None and not isinstance(filters[key], str) for key in string_filters):
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry aktualizacji dubbingu.")
    filters = {**filters, **{key: filters[key] or None for key in string_filters}}
    if filters["audio_status"] not in {None, "review", "approved"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr statusu audio.")
    if filters["dubbing"] not in {None, "original", "protected", "override", "none"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr oryginalnego dubbingu.")
    if filters["voice_structure"] not in {None, "mixed", "narrator", "character"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr struktury głosów.")
    return filters


def _filtered_dubbing_bulk_lines(
    filters: dict[str, Any], state: dict[str, Any], replacement_strrefs: set[int],
) -> list[dict[str, Any]]:
    result = query_dialogues(
        speaker_id=filters["speaker_id"] or None,
        group_id=filters["group_id"] or None,
        query=filters["query"].strip().casefold(),
        missing_only=filters["missing_only"],
        dubbing=filters["dubbing"],
        hide_polish_audio=filters["hide_polish_audio"],
        long_resref_only=filters["long_resref_only"],
        audio_status=filters["audio_status"],
        voice_structure=filters["voice_structure"],
        page=1,
        page_size=max(1, len(LINES)),
        state=state,
        replacement_strrefs=replacement_strrefs,
        excluded_strrefs=excluded_strrefs(state, replacement_strrefs),
        dependencies=_dialogue_query_dependencies(),
    )
    return [line for line in result.items if line["strref"] in ORIGINAL_SOUNDS]


@app.put("/api/dialogues/{line_id}/translation")
def update_translation(line_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    if "replace_original" in payload:
        replacing = payload["replace_original"]
        if not isinstance(replacing, bool) or line["strref"] not in ORIGINAL_SOUNDS:
            raise HTTPException(status_code=400, detail="Nieprawidłowe ustawienie zastępowania oryginalnego dubbingu.")
        with JOB_LOCK:
            if project_jobs_active():
                raise HTTPException(status_code=409, detail="Nie można zmienić ochrony dubbingu podczas aktywnego zadania.")

            def transform(current: dict[str, Any]) -> dict[str, Any]:
                replacements = {int(value) for value in current.get("replace_original_strrefs", [])}
                if replacing:
                    replacements.add(line["strref"])
                else:
                    replacements.discard(line["strref"])
                selected = [item_id for item_id in current["selected_ids"] if LINE_BY_ID[item_id]["strref"] != line["strref"]]
                approved = [item_id for item_id in current["approved_ids"] if LINE_BY_ID[item_id]["strref"] != line["strref"]]
                return {**current, "replace_original_strrefs": sorted(replacements), "selected_ids": selected, "approved_ids": approved}

            updated = update_state(transform)
        return line_view(line, updated)
    strref_key = str(line["strref"])
    if isinstance(payload.get("text"), str):
        text = payload["text"].strip()
        if len(text) > 4000 or not has_polish_text(text):
            raise HTTPException(status_code=400, detail="Wpisz poprawny polski tekst (maksymalnie 4000 znaków).")
        try:
            for segment in line_voice_segments(line, text):
                parse_inline_voice_styles(segment["text"])
        except ValueError as error:
            raise HTTPException(status_code=400, detail=f"Popraw znaczniki wykonania: {error}") from error
        def transform(current: dict[str, Any]) -> dict[str, Any]:
            affected = {item["id"] for item in LINES if item["strref"] == line["strref"]}
            approved = [item_id for item_id in current["approved_ids"] if item_id not in affected]
            included = {int(value) for value in current.get("included_strrefs", [])}
            if line["strref"] in PROJECT_EXCLUDED_STRREFS:
                included.add(line["strref"])
            return {
                **current,
                "polish_text_overrides": {**current["polish_text_overrides"], strref_key: text},
                    "legacy_approved_ids": [item_id for item_id in current.get("legacy_approved_ids", []) if item_id not in affected],
                "acting_directions": {
                    key: value for key, value in current.get("acting_directions", {}).items()
                    if key not in affected
                },
                "excluded_strrefs": [value for value in current["excluded_strrefs"] if int(value) != line["strref"]],
                "included_strrefs": sorted(included),
                "approved_ids": approved,
            }
        updated = update_state(transform)
    elif isinstance(payload.get("excluded"), bool):
        def transform(current: dict[str, Any]) -> dict[str, Any]:
            excluded = {int(value) for value in current.get("excluded_strrefs", [])}
            included = {int(value) for value in current.get("included_strrefs", [])}
            if payload["excluded"]:
                excluded.add(line["strref"])
                included.discard(line["strref"])
            else:
                excluded.discard(line["strref"])
                if line["strref"] in PROJECT_EXCLUDED_STRREFS:
                    included.add(line["strref"])
            selected = [item_id for item_id in current["selected_ids"] if LINE_BY_ID[item_id]["strref"] != line["strref"]]
            return {**current, "excluded_strrefs": sorted(excluded), "included_strrefs": sorted(included), "selected_ids": selected}
        updated = update_state(transform)
    else:
        raise HTTPException(status_code=400, detail="Wymagane jest pole text albo excluded.")
    return line_view(line, updated)


@app.put("/api/dialogues/{line_id}/acting-direction")
def update_acting_direction(line_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    segment_index = payload.get("segment_index")
    if isinstance(segment_index, bool) or not isinstance(segment_index, int) or segment_index < 0:
        raise HTTPException(status_code=400, detail="Nieprawidłowy numer segmentu.")
    intent = payload.get("intent", "neutral")
    delivery = payload.get("delivery", "neutral")
    custom_instruction = payload.get("custom_instruction", "")
    if not isinstance(intent, str) or intent not in ACTING_INTENTS:
        raise HTTPException(status_code=400, detail="Nieznana intencja wypowiedzi.")
    if not isinstance(delivery, str) or delivery not in ACTING_DELIVERIES:
        raise HTTPException(status_code=400, detail="Nieznany sposób mówienia.")
    if not isinstance(custom_instruction, str) or len(custom_instruction) > MAX_ACTING_INSTRUCTION:
        raise HTTPException(status_code=400, detail=f"Własna instrukcja może mieć maksymalnie {MAX_ACTING_INSTRUCTION} znaków.")
    state = state_snapshot()
    segments = line_voice_segments(line, effective_polish_text(line, state))
    if segment_index >= len(segments):
        raise HTTPException(status_code=400, detail="Ten segment nie istnieje w aktualnym tekście.")
    segment = segments[segment_index]
    segment_key = str(segment_index)
    normalized_custom = custom_instruction.strip()
    direction = {
        "role": segment["role"],
        "speaker_id": segment.get("speaker_id", NARRATOR_PROFILE_ID),
        "segment_hash": text_hash(segment["text"]),
        "intent": intent,
        "delivery": delivery,
        "custom_instruction": normalized_custom,
    }
    should_remove = intent == "neutral" and delivery == "neutral" and not normalized_custom

    def transform(current: dict[str, Any]) -> dict[str, Any]:
        existing = current.get("acting_directions", {}).get(line_id, {})
        updated_line = {**existing}
        if should_remove:
            updated_line.pop(segment_key, None)
        else:
            updated_line[segment_key] = direction
        all_directions = {**current.get("acting_directions", {})}
        if updated_line:
            all_directions[line_id] = updated_line
        else:
            all_directions.pop(line_id, None)
        return {**current, "acting_directions": all_directions}

    updated = update_state(transform)
    return line_view(line, updated)


@app.put("/api/selection")
def update_selection(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ids = payload.get("ids")
    selected = payload.get("selected")
    speaker_id = payload.get("speaker_id")
    if not isinstance(selected, bool):
        raise HTTPException(status_code=400, detail="Wymagane jest pole selected (bool).")
    if isinstance(speaker_id, str):
        if speaker_id not in CHARACTER_BY_ID:
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        target_ids = [line["id"] for line in LINES_BY_CHARACTER[speaker_id]]
        candidate_ids = [line["id"] for line in canonical_character_lines(speaker_id)]
        affected_speakers = {speaker_id}
    else:
        if not isinstance(ids, list):
            raise HTTPException(status_code=400, detail="Wymagane jest pole ids (lista) albo speaker_id.")
        if any(line_id not in LINE_BY_ID for line_id in ids):
            raise HTTPException(status_code=400, detail="Lista zawiera nieznany identyfikator dialogu.")
        target_ids = list(dict.fromkeys(ids))
        candidate_ids = target_ids
        affected_speakers = {LINE_BY_ID[line_id]["speaker_id"] for line_id in target_ids}

    def transform(current: dict[str, Any]) -> dict[str, Any]:
        selected_ids = set(current["selected_ids"])
        selectable_ids = {line_id for line_id in candidate_ids if line_is_selectable_for_package(LINE_BY_ID[line_id], current)}
        selected_ids.difference_update(target_ids) if not selected else selected_ids.update(selectable_ids)
        return {**current, "selected_ids": sorted(selected_ids)}

    updated = update_state(transform)
    selectable_ids = {line_id for line_id in candidate_ids if line_is_selectable_for_package(LINE_BY_ID[line_id], updated)}
    selection_summary = {}
    for affected_speaker in affected_speakers:
        package_lines = canonical_character_lines(affected_speaker)
        all_character_lines = LINES_BY_CHARACTER[affected_speaker]
        selection_summary[affected_speaker] = {
            "package_total": len(package_lines),
            "package_selectable": sum(line_is_selectable_for_package(line, updated) for line in package_lines),
            "package_selected": sum(line["id"] in updated["selected_ids"] for line in package_lines),
            "character_selected": sum(line["id"] in updated["selected_ids"] for line in all_character_lines),
        }
    return {"selected": len(updated["selected_ids"]), "skipped": len(candidate_ids) - len(selectable_ids) if selected else 0, "character_selection": selection_summary}


@app.put("/api/selection/filtered")
def select_filtered_dialogues(payload: dict[str, Any] = Body(...)) -> dict[str, int]:
    selected = payload.get("selected")
    if not isinstance(selected, bool):
        raise HTTPException(status_code=400, detail="Wymagane jest pole selected (bool).")
    filters = _validated_dialogue_selection_filters(payload)
    state = dialogue_state_snapshot()
    replacement_strrefs = {int(value) for value in state.get("replace_original_strrefs", [])}
    result = query_dialogues(
        speaker_id=filters["speaker_id"] or None,
        group_id=filters["group_id"] or None,
        query=filters["q"].strip().casefold(),
        missing_only=filters["missing_only"],
        dubbing=filters["dubbing"],
        hide_polish_audio=filters["hide_polish_audio"],
        long_resref_only=filters["long_resref_only"],
        audio_status=filters["audio_status"],
        voice_structure=filters["voice_structure"],
        page=1,
        page_size=max(1, len(LINES)),
        state=state,
        replacement_strrefs=replacement_strrefs,
        excluded_strrefs=excluded_strrefs(state, replacement_strrefs),
        dependencies=_dialogue_query_dependencies(),
    )
    target_ids = {line["id"] for line in result.items}
    actionable_ids = {
        line_id for line_id in target_ids
        if line_is_selectable_for_package(LINE_BY_ID[line_id], state)
        or has_saved_generated_audio(LINE_BY_ID[line_id], state)
    }

    def transform(current: dict[str, Any]) -> dict[str, Any]:
        existing_ids = set(current["selected_ids"])
        selected_ids = existing_ids | actionable_ids if selected else existing_ids - target_ids
        return {**current, "selected_ids": sorted(selected_ids)}

    updated = update_state(transform)
    selected_in_scope = len(actionable_ids & set(updated["selected_ids"]))
    return {
        "selected": len(updated["selected_ids"]),
        "matched": len(target_ids),
        "selected_in_scope": selected_in_scope,
        "skipped": len(target_ids - actionable_ids) if selected else 0,
    }


def _validated_dialogue_selection_filters(payload: dict[str, Any]) -> dict[str, Any]:
    filters = {
        "speaker_id": payload.get("speaker_id", ""),
        "group_id": payload.get("group_id", ""),
        "q": payload.get("q", ""),
        "missing_only": payload.get("missing_only", False),
        "hide_polish_audio": payload.get("hide_polish_audio", False),
        "long_resref_only": payload.get("long_resref_only", False),
        "audio_status": payload.get("audio_status", ""),
        "dubbing": payload.get("dubbing", ""),
        "voice_structure": payload.get("voice_structure", ""),
    }
    if any(not isinstance(filters[key], str) for key in ("speaker_id", "group_id", "q", "audio_status", "dubbing", "voice_structure")):
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry zaznaczania.")
    if filters["speaker_id"] and filters["speaker_id"] not in CHARACTER_BY_ID:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    if filters["group_id"] and filters["group_id"] not in {"companions", "key_npcs", "side_npcs", "minor_npcs", "silent"}:
        raise HTTPException(status_code=400, detail="Nieznana grupa postaci.")
    if len(filters["q"]) > 500:
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry zaznaczania.")
    if any(not isinstance(filters[key], bool) for key in ("missing_only", "hide_polish_audio", "long_resref_only")):
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry zaznaczania.")
    normalized = {
        **filters,
        "audio_status": filters["audio_status"] or None,
        "dubbing": filters["dubbing"] or None,
        "voice_structure": filters["voice_structure"] or None,
    }
    if normalized["audio_status"] not in {None, "review", "approved"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr statusu audio.")
    if normalized["dubbing"] not in {None, "original", "protected", "override", "none"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr oryginalnego dubbingu.")
    if normalized["voice_structure"] not in {None, "mixed", "narrator", "character"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr struktury głosów.")
    return normalized


@app.put("/api/selection/without-audio")
def select_dialogues_without_audio(payload: dict[str, Any] = Body(...)) -> dict[str, int]:
    speaker_id = payload.get("speaker_id", "")
    group_id = payload.get("group_id", "")
    query = payload.get("q", "")
    missing_only = payload.get("missing_only", False)
    long_resref_only = payload.get("long_resref_only", False)
    audio_status = payload.get("audio_status", "")
    dubbing = payload.get("dubbing", "")
    voice_structure = payload.get("voice_structure", "")
    if not isinstance(speaker_id, str) or not isinstance(group_id, str):
        raise HTTPException(status_code=400, detail="Nieprawidłowy zakres zaznaczania.")
    speaker_id = speaker_id or None
    group_id = group_id or None
    if speaker_id and speaker_id not in CHARACTER_BY_ID:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    valid_groups = {"companions", "key_npcs", "side_npcs", "minor_npcs"}
    if group_id and group_id not in valid_groups:
        raise HTTPException(status_code=400, detail="Nieznana grupa postaci.")
    if not isinstance(query, str) or len(query) > 500 or not isinstance(missing_only, bool) or not isinstance(long_resref_only, bool):
        raise HTTPException(status_code=400, detail="Nieprawidłowe filtry zaznaczania.")
    if not isinstance(audio_status, str):
        raise HTTPException(status_code=400, detail="Nieznany filtr statusu audio.")
    if audio_status == "":
        audio_status = None
    if audio_status not in {None, "review", "approved"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr statusu audio.")
    if dubbing not in {"", "original", "protected", "override", "none"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr oryginalnego dubbingu.")
    if not isinstance(voice_structure, str) or voice_structure not in {"", "mixed", "narrator", "character"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr struktury głosów.")
    if audio_status is not None:
        return {"selected": len(state_snapshot()["selected_ids"]), "matched": 0}

    normalized_query = query.strip().casefold()
    def candidates(current: dict[str, Any]) -> list[dict[str, Any]]:
        excluded = excluded_strrefs(current)
        return [
            line for line in LINES
            if (not speaker_id or line["speaker_id"] == speaker_id)
            and (not group_id or line["group_id"] == group_id)
            and (not long_resref_only or len(str(line.get("resref") or "")) > 8)
            and (not voice_structure or line_voice_structure(line, current) == voice_structure)
            and (not dubbing or (dubbing == "original" and line["strref"] in ORIGINAL_SOUNDS) or (dubbing == "protected" and line["strref"] in ORIGINAL_SOUNDS and line["strref"] in excluded_strrefs(current)) or (dubbing == "override" and line["strref"] in ORIGINAL_SOUNDS and line["strref"] not in excluded_strrefs(current)) or (dubbing == "none" and line["strref"] not in ORIGINAL_SOUNDS))
            and (not missing_only or (not has_polish_text(effective_polish_text(line, current)) and not is_silent_strref(line, current) and line["strref"] not in excluded))
            and (not normalized_query or normalized_query in line["english_text"].casefold() or normalized_query in effective_polish_text(line, current).casefold() or normalized_query in str(line["strref"]) or normalized_query in line["speaker_name"].casefold())
            and (audio_status is None or (audio_status == "review" and line["id"] not in current["approved_ids"] and has_saved_generated_audio(line, current)) or (audio_status == "approved" and line["id"] in current["approved_ids"] and has_saved_generated_audio(line, current)))
        ]

    def selectable_candidates(current: dict[str, Any]) -> list[dict[str, Any]]:
        return [line for line in candidates(current) if not has_saved_generated_audio(line, current) and line_is_selectable_for_package(line, current)]

    def transform(current: dict[str, Any]) -> dict[str, Any]:
        target_ids = {line["id"] for line in candidates(current)}
        selectable_ids = {line["id"] for line in selectable_candidates(current)}
        selected_ids = set(current["selected_ids"]) - target_ids
        selected_ids.update(selectable_ids)
        return {**current, "selected_ids": sorted(selected_ids)}

    updated = update_state(transform)
    return {"selected": len(updated["selected_ids"]), "matched": len(selectable_candidates(updated))}


@app.delete("/api/selection")
def clear_selection() -> dict[str, int]:
    updated = update_state(lambda state: {**state, "selected_ids": []})
    return {"selected": len(updated["selected_ids"])}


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


@app.get("/api/game-voices")
def list_game_voices(query: str = "", offset: int = 0, limit: int = 60,
                     speaker_id: str = "", scope: str = "all", owner: str = "",
                     evidence: str = "", quality: str = "") -> dict[str, Any]:
    if not 1 <= limit <= 200 or offset < 0 or len(query) > 500 or len(owner) > 500:
        raise HTTPException(400, "Nieprawidłowy zakres wyszukiwania.")
    if evidence and evidence not in game_voice_library.EVIDENCE_ORDER:
        raise HTTPException(400, "Nieprawidłowe źródło przypisania.")
    if quality and quality not in game_voice_library.QUALITY_ORDER:
        raise HTTPException(400, "Nieprawidłowa ocena nagrania.")
    if scope not in ("all", "confirmed", "probable") or (scope != "all" and not speaker_id):
        raise HTTPException(400, "Wybierz postać i rodzaj nagrań.")
    if speaker_id and not valid_voice_profile_id(speaker_id):
        raise HTTPException(404, "Nie znaleziono postaci.")
    with game_audio_errors():
        root = GAME_ROOT_AT_START
        items = game_voices.catalog(root)
        owners = game_voice_mapping.assignments(root, list(CHARACTER_BY_ID.values()))
        lengths = game_voice_library.durations(root)
        return game_voice_library.page(items, owners, lengths, speaker_id, scope, query, offset, limit,
                                       owner_name=owner, source=evidence, rating=quality)


@app.get("/api/game-voices/{resref}/audio")
def game_voice_audio(resref: str) -> Response:
    with game_audio_errors():
        audio = game_voices.wav(GAME_ROOT_AT_START, resref)
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@app.post("/api/game-voices/{resref}/transcript/suggest")
def suggest_game_voice_transcript(resref: str) -> dict[str, Any]:
    with game_audio_errors():
        audio = game_voices.wav(GAME_ROOT_AT_START, resref)
    if len(audio) > hybrid_dubbing.MAX_SOURCE_AUDIO_BYTES:
        raise HTTPException(413, "Nagranie przekracza limit lokalnego Whispera.")
    runtime = _asr_runtime()
    if not runtime.status().get("ready"):
        raise HTTPException(409, "Zainstaluj lokalny Whisper w zakładce Dubbing hybrydowy.")
    try:
        result = runtime.transcribe(audio)
    except Exception as error:
        LOGGER.exception("Whisper nie rozpoznał nagrania %s.", resref)
        raise HTTPException(500, "Nie udało się rozpoznać nagrania lokalnym Whisperem.") from error
    text = str(result.get("text", "")).strip()
    if not text:
        raise HTTPException(422, "Whisper nie rozpoznał słów. Wpisz transkrypcję ręcznie.")
    return {"text": text, "language": "pl", "confirmed": False, "source": "local-whisper"}


@app.post("/api/voices/{speaker_id}/game-reference")
def activate_game_voice(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, bool]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(404, "Nie znaleziono postaci.")
    key = payload.get("id")
    transcript = payload.get("transcript", "")
    if not isinstance(transcript, str) or len(transcript) > 4000 or not isinstance(key, str):
        raise HTTPException(400, "Sprawdź identyfikator i transkrypcję nagrania.")
    if speaker_id == NAMELESS_PROFILE_ID and key not in {sample["id"] for sample in player_responses.nameless_samples(GAME_ROOT_AT_START)}:
        raise HTTPException(400, "Wybierz próbkę z slotów Bezimiennego lub wgraj własny plik.")
    with game_audio_errors():
        if not any(item["id"] == key for item in game_voices.catalog(GAME_ROOT_AT_START)):
            raise HTTPException(404, "Brak nagrania w polskim archiwum gry.")
        game_voices.wav(GAME_ROOT_AT_START, key)

    def transform(state: dict[str, Any]) -> dict[str, Any]:
        current = state["voice_profiles"].get(speaker_id) or default_reference(speaker_id, state) or {}
        profile = {
            "kind": "game_pl", "source": "game_pl", "game_resref": key, "label": key,
            "reference_language": "pl", "transcript": transcript.strip(),
            **{name: current[name] for name in ("hifi_prompt_sample_id", "pronunciation_enabled") if name in current},
            **({"reference_confirmed_by_user": True} if current.get("reference_confirmed_by_user") and current.get("kind") == "game_pl" and current.get("game_resref") == key else {}),
            "controls": voice_controls_for_speaker(speaker_id, current.get("controls")),
        }
        return {**state, "voice_profiles": {**state["voice_profiles"], speaker_id: profile}}

    update_state(transform)
    return {"ok": True}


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


@app.put("/api/voices/{speaker_id}/reference")
def set_voice_reference(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    line_id = payload.get("line_id")
    current_profile = state_snapshot()["voice_profiles"].get(speaker_id) or default_reference(speaker_id) or {}
    source_language = reference_language(payload, current_profile.get("reference_language", "en"))
    if speaker_id == NARRATOR_PROFILE_ID and not line_id and not payload.get("filename"):
        transcript = str(payload.get("transcript", "")).strip()
        if len(transcript) > 4000:
            raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
        profile = {"kind": "missing", "transcript": transcript, "reference_language": source_language, "controls": voice_controls_for_speaker(speaker_id, normalized_voice_controls(payload, current_profile.get("controls")))}
    elif line_id:
        line = LINE_BY_ID.get(line_id)
        if not line or (speaker_id != NARRATOR_PROFILE_ID and line["speaker_id"] != speaker_id) or not line["original_audio"]:
            message = "Wybierz nagranie moda z oryginalnym audio." if speaker_id == NARRATOR_PROFILE_ID else "Próbka musi należeć do tej postaci i mieć oryginalne audio."
            raise HTTPException(status_code=400, detail=message)
        transcript = str(payload.get("transcript", line["english_text"])).strip()
        if len(transcript) > 4000:
            raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
        profile = {"kind": "mod", "line_id": line_id, "transcript": transcript, "reference_language": "en"}
    else:
        filename = Path(str(payload.get("filename", ""))).name
        uploaded_path = (VOICE_DIR / filename).resolve()
        if uploaded_path.parent != VOICE_DIR.resolve() or not uploaded_path.is_file():
            raise HTTPException(status_code=400, detail="Nie znaleziono wgranego pliku próbki.")
        transcript = str(payload.get("transcript", "")).strip()
        if len(transcript) > 4000:
            raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
        profile = {"kind": "upload", "filename": filename, "transcript": transcript, "reference_language": source_language}
    if not (speaker_id == NARRATOR_PROFILE_ID and profile.get("kind") == "missing"):
        current_profile = state_snapshot()["voice_profiles"].get(speaker_id) or default_reference(speaker_id) or {}
        profile["controls"] = voice_controls_for_speaker(speaker_id, normalized_voice_controls(payload, current_profile.get("controls")))
        reference_keys = ("kind", "game_resref", "line_id", "filename", "source_line_id")
        if current_profile.get("reference_confirmed_by_user") and all(profile.get(key) == current_profile.get(key) for key in reference_keys):
            profile["reference_confirmed_by_user"] = True

    def transform(state: dict[str, Any]) -> dict[str, Any]:
        return {**state, "voice_profiles": {**state["voice_profiles"], speaker_id: profile}}

    with LOCAL_VOICE_IMPORT_LOCK:
        if profile.get("kind") == "upload" and profile.get("filename"):
            if Path(profile["filename"]).suffix.casefold() == ".wav":
                _voice_local_file(profile["filename"])
            else:
                uploaded_path = (VOICE_DIR / profile["filename"]).resolve()
                if uploaded_path.parent != VOICE_DIR.resolve() or not uploaded_path.is_file():
                    raise HTTPException(status_code=400, detail="Nie znaleziono wgranego pliku próbki.")
        update_state(transform)
    return voice_profile_view(speaker_id, include_audio_counts=True)


@app.post("/api/voices/{speaker_id}/reference/confirm")
def confirm_voice_reference(speaker_id: str) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono profilu głosu.")
    state = state_snapshot()
    profile, path, _ = profile_reference(speaker_id, state)
    if not profile or profile.get("kind") == "missing" or not path:
        raise HTTPException(status_code=409, detail="Najpierw wybierz dostępną próbkę głosu i odsłuchaj ją.")
    identity_keys = ("kind", "game_resref", "line_id", "filename", "source_line_id", "source_start_seconds", "source_end_seconds")
    identity = tuple(profile.get(key) for key in identity_keys)

    def transform(current: dict[str, Any]) -> dict[str, Any]:
        profiles = current.get("voice_profiles", {})
        latest = profiles.get(speaker_id) or default_reference(speaker_id, current) or {}
        if tuple(latest.get(key) for key in identity_keys) != identity:
            raise HTTPException(status_code=409, detail="Próbka zmieniła się. Odsłuchaj i potwierdź aktualną próbkę.")
        return {**current, "voice_profiles": {**profiles, speaker_id: {**latest, "reference_confirmed_by_user": True}}}

    update_state(transform)
    return voice_profile_view(speaker_id)


@app.delete("/api/voices/{speaker_id}/reference")
def reset_voice_reference(speaker_id: str) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    state = state_snapshot()
    default_profile = default_reference(speaker_id, state)
    if not default_profile:
        raise HTTPException(status_code=409, detail="Ta postać nie ma domyślnego wzorca, do którego można wrócić.")

    def restore_default(current: dict[str, Any]) -> dict[str, Any]:
        latest_profile = current["voice_profiles"].get(speaker_id)
        if not latest_profile or latest_profile.get("uses_default_reference"):
            return current
        latest_default = default_reference(speaker_id, current)
        if not latest_default:
            raise HTTPException(status_code=409, detail="Ta postać nie ma domyślnego wzorca, do którego można wrócić.")
        controls = voice_controls_for_speaker(speaker_id, latest_profile.get("controls", latest_default.get("controls")))
        restored_profile = {**latest_default, "controls": controls, "uses_default_reference": True}
        return {**current, "voice_profiles": {**current["voice_profiles"], speaker_id: restored_profile}}

    update_state(restore_default)
    return voice_profile_view(speaker_id)


def _voice_local_file_owner(filename: str) -> tuple[str | None, str | None]:
    speaker_ids = sorted([NARRATOR_PROFILE_ID, *CHARACTER_BY_ID], key=len, reverse=True)
    speaker_id = next((candidate for candidate in speaker_ids if filename.startswith(candidate + "-")), None)
    if not speaker_id:
        return None, None
    name = "Narrator" if speaker_id == NARRATOR_PROFILE_ID else CHARACTER_BY_ID[speaker_id]["speaker_name"]
    return speaker_id, name


def _voice_local_file(filename: str) -> Path:
    if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,180}\.wav", filename, re.IGNORECASE):
        raise HTTPException(status_code=404, detail="Nie znaleziono lokalnego pliku głosu.")
    voice_directory = VOICE_DIR.resolve()
    path = VOICE_DIR / filename
    if path.is_symlink():
        raise HTTPException(status_code=404, detail="Nie znaleziono lokalnego pliku głosu.")
    resolved = path.resolve()
    if resolved.parent != voice_directory or not resolved.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono lokalnego pliku głosu.")
    return resolved


def _voice_local_filename_key(filename: Any) -> str:
    return Path(filename).name.casefold() if isinstance(filename, str) and filename else ""


def _voice_local_active_files(state: dict[str, Any]) -> dict[str, list[str]]:
    sample_source_files = {
        (speaker_id, sample.get("id")): _voice_local_filename_key(sample["source_filename"])
        for speaker_id, samples in state.get("voice_samples", {}).items()
        for sample in samples
        if sample.get("source_kind") == "models/voices" and isinstance(sample.get("source_filename"), str) and sample.get("source_filename")
    }
    active_by_filename: dict[str, set[str]] = {}
    for speaker_id, profile in state.get("voice_profiles", {}).items():
        filename = _voice_local_filename_key(profile.get("filename")) if profile.get("kind") == "upload" else None
        if filename:
            active_by_filename.setdefault(filename, set()).add(speaker_id)
        sample_id = profile.get("source_sample_id")
        source_speaker_id = profile.get("source_sample_speaker_id") or speaker_id
        source_filename = sample_source_files.get((source_speaker_id, sample_id)) if sample_id else None
        if source_filename:
            active_by_filename.setdefault(source_filename, set()).add(speaker_id)
    return {
        filename: sorted(
            "Narrator" if speaker_id == NARRATOR_PROFILE_ID else CHARACTER_BY_ID.get(speaker_id, {}).get("speaker_name", speaker_id)
            for speaker_id in speaker_ids
        )
        for filename, speaker_ids in active_by_filename.items()
    }


def _voice_local_files(state: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if not VOICE_DIR.is_dir():
        return []
    current_state = state if state is not None else state_snapshot()
    local_names = current_state.get("local_voice_names", {})
    active_files = _voice_local_active_files(current_state)
    imported_names = {
        _voice_local_filename_key(sample.get("source_filename"))
        for samples in current_state.get("voice_samples", {}).values()
        for sample in samples
        if sample.get("source_kind") == "models/voices"
    }
    files = []
    for path in VOICE_DIR.iterdir():
        if path.suffix.lower() != ".wav" or path.is_symlink() or not path.is_file() or not re.fullmatch(r"[A-Za-z0-9._-]{1,180}\.wav", path.name, re.IGNORECASE):
            continue
        filename = path.name
        speaker_id, speaker_name = _voice_local_file_owner(filename)
        try:
            resolved = _voice_local_file(filename)
            size_bytes = resolved.stat().st_size
            with sf.SoundFile(resolved) as audio:
                duration = audio.frames / audio.samplerate if audio.samplerate else None
        except (OSError, RuntimeError, ValueError, HTTPException):
            size_bytes = path.stat().st_size
            duration = None
        files.append({
            "filename": filename,
            "display_name": local_names.get(filename, ""),
            "speaker_id": speaker_id,
            "speaker_name": speaker_name,
            "active_for": active_files.get(filename.casefold(), []),
            "size_bytes": size_bytes,
            "duration_seconds": duration,
            "imported": filename.casefold() in imported_names,
            "audio_url": f"/api/voice-library/local-files/{filename}/audio",
        })
    return sorted(files, key=lambda item: (item["speaker_name"] or "", item["filename"].casefold()))


def _normalize_local_voice_wav(source_path: Path, temporary_path: Path) -> None:
    if source_path.stat().st_size > MAX_UPLOAD_BYTES:
        raise ValueError("Próbka głosu przekracza limit 50 MB.")
    with sf.SoundFile(source_path) as source:
        if source.frames <= 0 or not 8000 <= source.samplerate <= 96000 or not 1 <= source.channels <= 2 or source.frames / source.samplerate > 600:
            raise ValueError("Nieprawidłowa długość albo częstotliwość próbki.")
        expected_frames = source.frames
        sample_rate = source.samplerate
        channel_count = source.channels
    frames_written = 0
    with sf.SoundFile(source_path) as source, sf.SoundFile(temporary_path, mode="w", samplerate=sample_rate, channels=channel_count, format="WAV", subtype="PCM_16") as normalized:
        while True:
            chunk = source.read(65536, dtype="float32", always_2d=True)
            if not len(chunk):
                break
            normalized.write(chunk)
            frames_written += len(chunk)
    if frames_written != expected_frames:
        raise ValueError("Nie udało się odczytać całego audio.")


def _store_local_voice_sample(filename: str, speaker_id: str, state: dict[str, Any]) -> dict[str, Any]:
    sample_id = uuid.uuid4().hex
    sample_directory = VOICE_SAMPLE_DIR / speaker_id
    sample_directory.mkdir(parents=True, exist_ok=True)
    destination = sample_directory / f"{sample_id}.wav"
    temporary = sample_directory / f".{sample_id}.tmp.wav"
    try:
        _normalize_local_voice_wav(_voice_local_file(filename), temporary)
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    profile = state.get("voice_profiles", {}).get(speaker_id) or {"controls": project_default_voice_controls(speaker_id)}
    sample = {
        "id": sample_id,
        "name": state.get("local_voice_names", {}).get(filename) or Path(filename).stem[:120],
        "text": "",
        "language": "en",
        "origin": "external",
        "filename": filename,
        "source_filename": filename,
        "source_kind": "models/voices",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "controls": voice_controls_for_speaker(speaker_id, profile.get("controls", project_default_voice_controls(speaker_id))),
    }
    try:
        def append_local_sample(current: dict[str, Any]) -> dict[str, Any]:
            owner_samples = current.get("voice_samples", {}).get(speaker_id, [])
            if any(item.get("source_kind") == "models/voices" and _voice_local_filename_key(item.get("source_filename")) == filename.casefold() for item in owner_samples):
                return current
            return {**current, "voice_samples": {**current.get("voice_samples", {}), speaker_id: [*owner_samples, sample]}}

        update_state(append_local_sample)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return sample


@app.get("/api/voice-library/local-files")
def list_local_voice_files() -> dict[str, Any]:
    files = _voice_local_files()
    return {"files": files, "total": len(files)}


@app.put("/api/voice-library/local-files/{filename}/name")
def rename_local_voice_file(filename: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    name = payload.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120 or any(ord(char) < 32 for char in name):
        raise HTTPException(status_code=400, detail="Nazwa głosu musi mieć od 1 do 120 znaków.")
    display_name = name.strip()
    with LOCAL_VOICE_IMPORT_LOCK:
        _voice_local_file(filename)
        def update_name(current: dict[str, Any]) -> dict[str, Any]:
            samples = {
                speaker_id: [
                    {**sample, "name": display_name}
                    if sample.get("source_kind") == "models/voices" and _voice_local_filename_key(sample.get("source_filename")) == filename.casefold()
                    else sample
                    for sample in items
                ]
                for speaker_id, items in current.get("voice_samples", {}).items()
            }
            return {
                **current,
                "local_voice_names": {**current.get("local_voice_names", {}), filename: display_name},
                "voice_samples": samples,
            }

        update_state(update_name)
    return {"filename": filename, "display_name": display_name}


@app.delete("/api/voice-library/local-files/{filename}")
def delete_local_voice_file(filename: str) -> dict[str, Any]:
    with LOCAL_VOICE_IMPORT_LOCK, STATE_LOCK:
        path = _voice_local_file(filename)
        current = copy.deepcopy(STATE)
        active_owners = _voice_local_active_files(current).get(filename.casefold(), [])
        if active_owners:
            raise HTTPException(status_code=409, detail="Głos jest aktywny dla: " + ", ".join(active_owners) + ". Najpierw zmień aktywny głos.")
        imported_copy = any(
            sample.get("source_kind") == "models/voices" and _voice_local_filename_key(sample.get("source_filename")) == filename.casefold()
            for samples in current.get("voice_samples", {}).values()
            for sample in samples
        )
        tombstone = path.with_name(f".{filename}.{uuid.uuid4().hex}.deleting")
        try:
            path.rename(tombstone)
        except OSError as error:
            raise HTTPException(status_code=409, detail="Nie można teraz usunąć pliku. Zamknij odtwarzanie i ponów próbę.") from error

        local_names = {key: value for key, value in current.get("local_voice_names", {}).items() if key != filename}
        voice_samples = {
            speaker_id: [
                {**sample, "source_filename": ""}
                if sample.get("source_kind") == "models/voices" and _voice_local_filename_key(sample.get("source_filename")) == filename.casefold()
                else sample
                for sample in samples
            ]
            for speaker_id, samples in current.get("voice_samples", {}).items()
        }
        try:
            save_state({**current, "local_voice_names": local_names, "voice_samples": voice_samples})
        except Exception:
            tombstone.rename(path)
            raise
        try:
            tombstone.unlink()
        except OSError as error:
            LOGGER.error("Nie udało się trwale usunąć lokalnego głosu %s: %s", filename, error)
            try:
                tombstone.rename(path)
                save_state(current)
            except OSError as rollback_error:
                LOGGER.error("Nie udało się przywrócić lokalnego głosu %s: %s", filename, rollback_error)
            raise HTTPException(status_code=500, detail="Nie udało się trwale usunąć pliku głosu.") from error
    return {"deleted": True, "imported_copy_preserved": imported_copy}


@app.get("/api/voice-library/local-files/{filename}/audio")
def local_voice_file_audio(filename: str, request: Request) -> StreamingResponse:
    path = _voice_local_file(filename)
    if path.suffix.lower() != ".wav":
        raise HTTPException(status_code=404, detail="Nie znaleziono lokalnego pliku głosu.")
    return audio_response(path, "audio/wav", request)


@app.post("/api/voice-library/local-files/import")
def import_local_voice_files(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    with LOCAL_VOICE_IMPORT_LOCK:
        return _import_local_voice_files(payload)


def _import_local_voice_files(payload: dict[str, Any]) -> dict[str, Any]:
    filenames = payload.get("filenames")
    if not isinstance(filenames, list) or not filenames or len(filenames) > 100 or any(not isinstance(item, str) for item in filenames):
        raise HTTPException(status_code=400, detail="Wybierz od 1 do 100 lokalnych plików WAV.")
    unique_names = list(dict.fromkeys(filenames))
    catalog_items = []
    estimated_output_bytes = 0
    for filename in unique_names:
        path = _voice_local_file(filename)
        speaker_id, speaker_name = _voice_local_file_owner(filename)
        if not speaker_id or not valid_voice_profile_id(speaker_id):
            raise HTTPException(status_code=409, detail=f"Nie można ustalić postaci dla pliku {filename}.")
        item_error = ""
        estimated_bytes = 0
        try:
            if path.stat().st_size > MAX_UPLOAD_BYTES:
                raise ValueError("Próbka głosu przekracza limit 50 MB.")
            metadata = sf.info(path)
            if metadata.frames <= 0 or not 8000 <= metadata.samplerate <= 96000 or not 1 <= metadata.channels <= 2 or metadata.frames / metadata.samplerate > 600:
                raise ValueError("Nieprawidłowa długość albo częstotliwość próbki.")
            estimated_bytes = metadata.frames * metadata.channels * 2 + 4096
        except (OSError, RuntimeError, ValueError) as error:
            item_error = str(error) or "Plik nie jest poprawnym audio WAV."
        estimated_output_bytes += estimated_bytes
        catalog_items.append((filename, speaker_id, speaker_name, item_error))
    if estimated_output_bytes > MAX_LOCAL_VOICE_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="Przewidywany łączny rozmiar kopii WAV przekracza limit importu 500 MB.")
    state = state_snapshot()
    existing = {
        _voice_local_filename_key(sample.get("source_filename"))
        for samples in state.get("voice_samples", {}).values()
        for sample in samples
        if sample.get("source_kind") == "models/voices"
    }
    results: list[dict[str, Any]] = []
    for filename, speaker_id, speaker_name, item_error in catalog_items:
        filename_key = filename.casefold()
        if filename_key in existing:
            results.append({"filename": filename, "speaker_id": speaker_id, "already_imported": True})
            continue
        if item_error:
            results.append({"filename": filename, "speaker_id": speaker_id, "error": item_error})
            continue
        try:
            sample = _store_local_voice_sample(filename, speaker_id, state)
            existing.add(filename_key)
            results.append({
                "filename": filename,
                "speaker_id": speaker_id,
                "speaker_name": speaker_name,
                "sample": {**sample, "audio_url": f"/api/voices/{speaker_id}/samples/{sample['id']}/audio"},
            })
        except (OSError, RuntimeError, ValueError) as error:
            results.append({"filename": filename, "speaker_id": speaker_id, "error": str(error) or "Nie udało się dodać próbki."})
    return {"items": results, "added": sum("sample" in item for item in results), "already_imported": sum(item.get("already_imported", False) for item in results), "failed": sum("error" in item for item in results)}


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
            if NAMELESS_CATALOG_CACHE and NAMELESS_CATALOG_CACHE[0] is catalog:
                return NAMELESS_CATALOG_CACHE[1]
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
        return mapped
    except (OSError, ValueError, struct.error) as error:
        raise HTTPException(503, "Nie można odczytać katalogu odpowiedzi gry.") from error


def nameless_response_is_eligible(row: dict, state: dict) -> bool:
    if is_npc_owned_nameless_strref(row.get("strref")):
        return False
    if row.get("has_tokens"):
        return False
    if not (row.get("shared_with_npc") or row.get("uncertain_context")):
        return True
    ref = str(row.get("strref", ""))
    return state.get("nameless_response_overrides", {}).get(ref) is True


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
        for segment in nameless_routed_segments(rows[ref], state)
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


@app.get("/api/nameless/responses")
def list_nameless_responses(query: str = "", speaker: str = "", dialogue: str = "", status: str = "all", structure: str = "all", assignment: str = "all", offset: int = 0, limit: int = 50) -> dict:
    if offset < 0 or not 1 <= limit <= 100 or status not in {"all", "missing", "has_audio", "outdated", "review", "approved", "uncertain"} or structure not in {"all", "mixed", "narration", "quoted"} or assignment not in {"all", "unassigned", "assigned"}:
        raise HTTPException(400, "Nieprawidłowe filtry odpowiedzi.")
    filtered = filtered_nameless_responses(query, speaker, dialogue, status, structure, assignment)
    page = filtered[offset:offset + limit]
    items = [{**row, "versions": [{**version, "files": nameless_audio_file_entries(row["strref"], version["id"])} for version in row["versions"]]} for row in page]
    return {"total": len(filtered), "items": items, "active_engine": state_snapshot().get("tts_engine", "voxcpm2")}


def filtered_nameless_responses(query: str, speaker: str, dialogue: str, status: str, structure: str = "all", assignment: str = "all") -> list[dict]:
    rows = nameless_rows()
    snapshot = state_snapshot()
    records = snapshot.get("nameless_responses", {})
    engine = snapshot.get("tts_engine", "voxcpm2")
    query_folded, speaker_folded, dialogue_folded = query.casefold(), speaker.casefold(), dialogue.casefold()
    candidates = []
    for ref, row in rows.items():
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
        if status == "has_audio" and not versions:
            continue
        if status in {"missing", "outdated", "review", "approved"} and state != status:
            continue
        filtered.append({**row, "resref": f"PN{ref:06X}", "status": state, "text_structure": text_structure,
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


@app.get("/api/nameless/selectable-refs")
def list_selectable_nameless_refs(query: str = "", speaker: str = "", dialogue: str = "", status: str = "all", structure: str = "all", assignment: str = "all") -> dict:
    if status not in {"all", "missing", "has_audio", "outdated", "review", "approved", "uncertain"} or structure not in {"all", "mixed", "narration", "quoted"} or assignment not in {"all", "unassigned", "assigned"}:
        raise HTTPException(400, "Nieprawidłowe filtry odpowiedzi.")
    rows = filtered_nameless_responses(query, speaker, dialogue, status, structure, assignment)
    state = state_snapshot()
    refs = [row["strref"] for row in rows if nameless_response_is_eligible(row, state)]
    return {"total": len(rows), "selectable_total": len(refs), "refs": refs}


@app.get("/api/nameless/audio-files")
def list_filtered_nameless_audio_files(query: str = "", speaker: str = "", dialogue: str = "", status: str = "all", structure: str = "all", assignment: str = "all", format: str = "all") -> dict:
    if status not in {"all", "missing", "has_audio", "outdated", "review", "approved", "uncertain"} or structure not in {"all", "mixed", "narration", "quoted"} or assignment not in {"all", "unassigned", "assigned"} or format not in {"all", "has_ogg", "missing_ogg"}:
        raise HTTPException(400, "Nieprawidłowe filtry odpowiedzi.")
    rows = filtered_nameless_responses(query, speaker, dialogue, status, structure, assignment)
    items = []
    for row in rows:
        for version in row.get("versions", []):
            has_ogg = nameless_ogg_is_current(safe_nameless_record_path(row["strref"], version["id"]))
            if format == "has_ogg" and not has_ogg or format == "missing_ogg" and has_ogg:
                continue
            items.append({"strref": row["strref"], "version": version["id"],
                          "engine": version.get("engine", ""), "current": version.get("current", False),
                          "approved": version.get("approved", False), "has_ogg": has_ogg})
    return {"total": len(items), "items": items, "active_engine": state_snapshot().get("tts_engine", "voxcpm2")}


@app.get("/api/nameless/samples")
def list_nameless_samples() -> dict:
    try:
        return {"items": [{**sample, "audio_url": f"/api/game-voices/{sample['id']}/audio"}
                          for sample in player_responses.nameless_samples(GAME_ROOT_AT_START)]}
    except (OSError, ValueError, struct.error) as error:
        raise HTTPException(503, "Nie można odczytać głosu Bezimiennego.") from error


@app.get("/api/nameless/summary")
def nameless_summary() -> dict:
    rows = nameless_rows()
    state = state_snapshot()
    records = state.get("nameless_responses", {})
    models = {engine: {"generated": 0, "approved": 0} for engine in TTS_ENGINES}
    for versions in records.values():
        for engine, counts in models.items():
            matching = [v for v in versions if v.get("engine") == engine]
            counts["generated"] += bool(matching)
            counts["approved"] += any(v.get("approved") for v in matching)
    return {"total": len(rows), "models": models, "active_engine": state.get("tts_engine", "voxcpm2")}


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
    row = nameless_rows().get(strref)
    record = next((item for item in state.get("nameless_responses", {}).get(str(strref), []) if item.get("id") == version), None)
    if approved and (not row or not record or not nameless_response_is_eligible({**row, "strref": strref}, state)
                     or not nameless_version_is_current(row, record, state)):
        raise HTTPException(409, "Ta wersja używa wcześniejszego podziału tekstu lub głosu. Wygeneruj ją ponownie przed zatwierdzeniem.")
    def update(current):
        records = current.get("nameless_responses", {})
        versions = records.get(str(strref), [])
        candidate = next((item for item in versions if item.get("id") == version), None)
        if not candidate:
            raise HTTPException(404, "Nie znaleziono wersji.")
        if approved and (not row or not nameless_response_is_eligible({**row, "strref": strref}, current)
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
    signature_state = state if audio_source == state.get("tts_engine", "voxcpm2") else {**state, "tts_engine": audio_source}
    references = [int(ref) for ref, versions in state.get("nameless_responses", {}).items()
                  if str(ref).isdigit() and int(ref) in rows and any(v.get("approved") and v.get("engine") == audio_source for v in versions)]
    profile_signatures = nameless_profile_signatures(rows, signature_state, references)
    for ref, versions in state.get("nameless_responses", {}).items():
        if not str(ref).isdigit():
            continue
        numeric_ref = int(ref)
        row = rows.get(numeric_ref)
        version = next((v for v in reversed(versions) if v.get("approved") and v.get("engine") == audio_source and (not version_id or v.get("run_id") == version_id)), None)
        if not version or not row or not nameless_response_is_eligible({**row, "strref": numeric_ref}, state) or not nameless_version_is_current(row, version, signature_state, profile_signatures):
            continue
        path = safe_nameless_record_path(numeric_ref, version["id"])
        if path.is_file():
            selected.append((numeric_ref, nameless_package_audio_path(path)))
    return selected


def write_nameless_assets(root: Path, rows: dict, selected: list, job_id: str | None = None) -> None:
    audio = root / "audio"
    tra_dir = root / "tra"
    audio.mkdir(parents=True, exist_ok=True)
    tra_dir.mkdir(parents=True, exist_ok=True)
    tra = []
    total = len(selected)
    for index, (ref, source) in enumerate(sorted(selected), start=1):
        name = f"PN{ref:06X}"
        if len(name) != 8:
            raise HTTPException(409, "StrRef przekracza zakres nazwy zasobu.")
        current = {"group": "Odpowiedzi Bezimiennego", "speaker": "Bezimienny", "strref": ref, "resref": name}
        if job_id is not None:
            check_package_build_cancelled(job_id)
            record_package_job_event(
                job_id, None, stage="nameless", current=current,
                nameless_completed=index - 1, nameless_total=total,
            )
        convert_game_audio(source, audio / (name + ".wav"))
        text = rows[ref]["polish"].replace("~", "~~")
        tra.append(f"@{ref} = ~{text}~")
        if job_id is not None and (index % 25 == 0 or index == total):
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


def write_nameless_component(roots: tuple, state: dict) -> None:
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
        tp2.extend([*nameless_preview.preview_component_lines("setup-PST_PL_Voices.tp2", 4), ""])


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


@app.get("/api/polish-lexicon")
def lookup_polish_lexicon(term: str = Query(..., min_length=1, max_length=120)) -> dict[str, Any]:
    return {"term": term, "pronunciations": polish_lexicon.lookup(term), "source": polish_lexicon.SOURCE_URL, "license": polish_lexicon.LICENSE}


@app.get("/api/pronunciation-rules")
def list_pronunciation_rules(speaker_id: str | None = None) -> dict[str, Any]:
    rules = state_snapshot().get("pronunciation_rules", [])
    if speaker_id is not None:
        if not valid_voice_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        rules = [rule for rule in rules if rule.get("speaker_id") in (None, speaker_id)]
    return {"rules": rules}


@app.post("/api/pronunciation-rules", status_code=201)
def create_pronunciation_rule(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    term = payload.get("term")
    spoken_as = payload.get("spoken_as")
    speaker_id = payload.get("speaker_id") or None
    if not isinstance(term, str) or not term.strip() or len(term.strip()) > 120 or "\n" in term:
        raise HTTPException(status_code=400, detail="Wpisz frazę do 120 znaków w jednym wierszu.")
    if not isinstance(spoken_as, str) or not spoken_as.strip() or len(spoken_as.strip()) > 160 or "\n" in spoken_as:
        raise HTTPException(status_code=400, detail="Wpisz zapis wymowy do 160 znaków w jednym wierszu.")
    if any(character in term + spoken_as for character in "<>[]"):
        raise HTTPException(status_code=400, detail="Reguła nie może zawierać znaczników ani nawiasów sterujących.")
    if speaker_id and not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    rule = {"id": uuid.uuid4().hex, "term": term.strip(), "spoken_as": spoken_as.strip(), "speaker_id": speaker_id, "enabled": True}
    with JOB_LOCK:
        def append_rule(current: dict[str, Any]) -> dict[str, Any]:
            rules = current.get("pronunciation_rules", [])
            if len(rules) >= 500:
                raise HTTPException(status_code=409, detail="Osiągnięto limit 500 reguł wymowy.")
            return {**current, "pronunciation_rules": [*rules, rule]}
        update_state(append_rule)
    return rule


@app.delete("/api/pronunciation-rules/{rule_id}")
def delete_pronunciation_rule(rule_id: str) -> dict[str, Any]:
    with JOB_LOCK:
        found = any(item.get("id") == rule_id for item in state_snapshot().get("pronunciation_rules", []))
        if not found:
            raise HTTPException(status_code=404, detail="Nie znaleziono reguły wymowy.")
        update_state(lambda current: {**current, "pronunciation_rules": [item for item in current.get("pronunciation_rules", []) if item.get("id") != rule_id]})
    return {"deleted": rule_id}


@app.get("/api/dialogues/{line_id}/tts-preview")
def get_tts_text_preview(line_id: str) -> dict[str, Any]:
    return pronunciation_preview(line_id)


@app.post("/api/pronunciation-preview")
def preview_pronunciation_text(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    text = payload.get("text")
    speaker_id = payload.get("speaker_id", NARRATOR_PROFILE_ID)
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        raise HTTPException(status_code=400, detail="Wpisz tekst do podglądu (maksymalnie 4000 znaków).")
    if not isinstance(speaker_id, str) or not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    state = state_snapshot()
    plain_text = strip_inline_voice_styles(text)
    speech_text = speech_text_for_speaker(plain_text, speaker_id, state)
    return {"source_text": text, "speech_text": clean_target_tts_text(speech_text), "speaker_id": speaker_id}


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
    if revoiced_strref is not None:
        if isinstance(revoiced_strref, bool) or not isinstance(revoiced_strref, int):
            raise HTTPException(status_code=400, detail="Nieprawidłowy STRREF wpisu EN2.")
        if revoiced_strref not in revoiced_source_strrefs(get_revoiced_coverage_report()):
            raise HTTPException(status_code=404, detail="Nie znaleziono wpisu PST Revoiced EE.")
    if not text or len(text) > MAX_SAMPLE_TEXT:
        raise HTTPException(status_code=400, detail=f"Wpisz tekst próbki o długości do {MAX_SAMPLE_TEXT} znaków.")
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
                options = engine_generation_options(model.engine_id, model, speech_text, current_profile, wav_path, preview=preview, prompt_path=prompt_path, prompt_transcript=prompt_transcript)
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
        sample = {"id": sample_id, "text": text, "language": "pl", "engine_id": model.engine_id, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"), "controls": controls, "preview": preview, "generation_seconds": round(perf_counter() - started_at, 1), **({"purpose": "revoiced-polish", "revoiced_strref": revoiced_strref} if revoiced_strref is not None else {})}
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


@app.post("/api/voices/{speaker_id}/samples/{sample_id}/activate")
def activate_voice_sample(speaker_id: str, sample_id: str) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    with LOCAL_VOICE_IMPORT_LOCK:
        state = state_snapshot()
        sample = next((item for item in state["voice_samples"].get(speaker_id, []) if item["id"] == sample_id), None)
        transcript = confirmed_voice_sample_transcript(sample) if sample else ""
        if sample and (sample.get("origin") == "voice-design" or sample.get("source_kind") == "models/voices") and state.get("tts_engine") == "reverb" and not transcript:
            raise HTTPException(status_code=409, detail="Przed aktywacją dla Reverb odsłuchaj próbkę i potwierdź jej dokładną transkrypcję.")
        source = (VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav").resolve()
        if not sample or source.parent != (VOICE_SAMPLE_DIR / speaker_id).resolve() or not source.is_file():
            raise HTTPException(status_code=404, detail="Nie znaleziono wygenerowanej próbki.")
        VOICE_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"{speaker_id}-{uuid.uuid4().hex[:10]}.wav"
        destination = VOICE_DIR / filename
        try:
            shutil.copyfile(source, destination)
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="Próbka została już usunięta.") from error
        current = state_snapshot()["voice_profiles"].get(speaker_id) or {"controls": project_default_voice_controls(speaker_id)}
        profile = {"kind": "upload", "filename": filename, "transcript": transcript, "reference_language": sample.get("language", "pl"), "controls": voice_controls_for_speaker(speaker_id, sample.get("controls", current.get("controls", project_default_voice_controls(speaker_id)))), "source_sample_id": sample_id}
        update_state(lambda state: {**state, "voice_profiles": {**state["voice_profiles"], speaker_id: profile}})
    return voice_profile_view(speaker_id)


@app.post("/api/voices/{speaker_id}/samples/assign")
def assign_voice_sample(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    source_speaker_id = payload.get("source_speaker_id")
    sample_id = payload.get("sample_id")
    if not isinstance(source_speaker_id, str) or not valid_voice_profile_id(source_speaker_id) or not isinstance(sample_id, str):
        raise HTTPException(status_code=400, detail="Wybierz próbkę z biblioteki głosów.")

    with LOCAL_VOICE_IMPORT_LOCK:
        state = state_snapshot()
        sample = next((item for item in state["voice_samples"].get(source_speaker_id, []) if item["id"] == sample_id), None)
        sample_directory = (VOICE_SAMPLE_DIR / source_speaker_id).resolve()
        sample_path = (sample_directory / f"{sample_id}.wav").resolve()
        if not sample or sample_path.parent != sample_directory or not sample_path.is_file():
            raise HTTPException(status_code=404, detail="Nie znaleziono próbki audio w bibliotece.")

        current_profile = state["voice_profiles"].get(speaker_id) or default_reference(speaker_id, state) or {}
        transcript = confirmed_voice_sample_transcript(sample)
        if (sample.get("origin") == "voice-design" or sample.get("source_kind") == "models/voices") and state.get("tts_engine") == "reverb" and not transcript:
            raise HTTPException(status_code=409, detail="Przed przypisaniem dla Reverb odsłuchaj próbkę i potwierdź jej dokładną transkrypcję.")
        profile = {
            "kind": "upload",
            "filename": Path(sample.get("filename") or f"{sample_id}.wav").name,
            "transcript": transcript,
            "reference_language": sample.get("language", "pl"),
            "controls": voice_controls_for_speaker(speaker_id, current_profile.get("controls", project_default_voice_controls(speaker_id, state))),
            "source_sample_speaker_id": source_speaker_id,
            "source_sample_id": sample_id,
        }

        def assign(current: dict[str, Any]) -> dict[str, Any]:
            current_sample = next((item for item in current["voice_samples"].get(source_speaker_id, []) if item["id"] == sample_id), None)
            if not current_sample or not sample_path.is_file():
                raise HTTPException(status_code=409, detail="Próbka została usunięta podczas przypisywania.")
            return {**current, "voice_profiles": {**current["voice_profiles"], speaker_id: profile}}

        update_state(assign)
    return voice_profile_view(speaker_id)


@app.delete("/api/voices/{speaker_id}/samples/{sample_id}")
def delete_voice_sample(speaker_id: str, sample_id: str) -> dict[str, Any]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    state = state_snapshot()
    samples = state["voice_samples"].get(speaker_id, [])
    if not any(item["id"] == sample_id for item in samples):
        raise HTTPException(status_code=404, detail="Nie znaleziono próbki kandydackiej.")
    sample_dir = (VOICE_SAMPLE_DIR / speaker_id).resolve()
    audio_path = (VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav").resolve()
    if audio_path.parent != sample_dir:
        raise HTTPException(status_code=404, detail="Nie znaleziono próbki kandydackiej.")

    def remove_sample(current: dict[str, Any]) -> dict[str, Any]:
        current_samples = current["voice_samples"].get(speaker_id, [])
        if not any(item["id"] == sample_id for item in current_samples):
            raise HTTPException(status_code=404, detail="Nie znaleziono próbki kandydackiej.")
        using_speakers = [
            profile_speaker_id
            for profile_speaker_id, profile in current["voice_profiles"].items()
            if profile.get("source_sample_id") == sample_id
            and (
                profile.get("source_sample_speaker_id") == speaker_id
                or (profile.get("source_sample_speaker_id") is None and profile_speaker_id == speaker_id)
            )
        ]
        if using_speakers:
            names = ["Narrator" if profile_speaker_id == NARRATOR_PROFILE_ID else CHARACTER_BY_ID.get(profile_speaker_id, {}).get("speaker_name", profile_speaker_id) for profile_speaker_id in using_speakers]
            raise HTTPException(status_code=409, detail="Próbka jest aktywnym głosem: " + ", ".join(names) + ". Najpierw zmień przypisanie.")
        remaining = [item for item in current_samples if item["id"] != sample_id]
        profiles = {
            profile_speaker_id: {**profile, "hifi_prompt_sample_id": None}
            if profile_speaker_id == speaker_id and profile.get("hifi_prompt_sample_id") == sample_id
            else profile
            for profile_speaker_id, profile in current["voice_profiles"].items()
        }
        return {**current, "voice_profiles": profiles, "voice_samples": {**current["voice_samples"], speaker_id: remaining}}

    update_state(remove_sample)
    cleanup_warning = None
    try:
        audio_path.unlink(missing_ok=True)
    except OSError as error:
        cleanup_warning = str(error)
        LOGGER.error("Usunięto próbkę %s ze stanu, ale nie udało się skasować audio: %s", sample_id, error)
    return {"deleted": True, "cleanup_warning": cleanup_warning}


@app.get("/api/voices/{speaker_id}/samples/{sample_id}/audio")
def voice_sample_audio(speaker_id: str, sample_id: str, request: Request) -> StreamingResponse:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    sample = next((item for item in state_snapshot()["voice_samples"].get(speaker_id, []) if item["id"] == sample_id), None)
    path = (VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav").resolve()
    if not sample or path.parent != (VOICE_SAMPLE_DIR / speaker_id).resolve():
        raise HTTPException(status_code=404, detail="Nie znaleziono próbki audio.")
    return audio_response(path, "audio/wav", request)


@app.put("/api/review/{line_id}")
def review_line(line_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if line_id not in LINE_BY_ID or not isinstance(payload.get("approved"), bool):
        raise HTTPException(status_code=400, detail="Nieprawidłowa kwestia albo brak pola approved.")
    line = LINE_BY_ID[line_id]
    with JOB_LOCK:
        state = state_snapshot()
        if payload["approved"]:
            if LINE_JOB_STATUS.get(line_id) in {"queued", "generating"}:
                raise HTTPException(status_code=409, detail="Kwestia jest właśnie generowana. Zatwierdź ją po zakończeniu i odsłuchu.")
            if not has_saved_generated_audio(line, state):
                raise HTTPException(status_code=409, detail="Nie ma zapisanego pliku WAV do zatwierdzenia.")

        def transform(current: dict[str, Any]) -> dict[str, Any]:
            approved_ids = set(current["approved_ids"])
            approved_ids.add(line_id) if payload["approved"] else approved_ids.discard(line_id)
            legacy_ids = set(current.get("legacy_approved_ids", []))
            if legacy_model_audio(line, current.get("tts_engine", "voxcpm2"), current):
                legacy_ids.add(line_id) if payload["approved"] else legacy_ids.discard(line_id)
            return {**current, "approved_ids": sorted(approved_ids), "legacy_approved_ids": sorted(legacy_ids)}

        updated = update_state(transform)
        approved_now = line_id in updated["approved_ids"]
        review_model_audio(line, approved_now, updated)
    saved_audio = has_saved_generated_audio(line, updated)
    current_audio = current_generated_audio(line, updated)
    approved_before = saved_audio and line_id in state["approved_ids"]
    approved_after = saved_audio and approved_now
    ready_before = current_audio or approved_before
    ready_after = current_audio or approved_after
    pending_before = saved_audio and not approved_before
    pending_after = saved_audio and not approved_after
    summary_delta = {
        "approved": int(approved_after) - int(approved_before),
        "generated": int(ready_after) - int(ready_before),
        "completed": int(ready_after) - int(ready_before),
        "to_review": int(pending_after) - int(pending_before),
        "group_id": line["group_id"],
    }
    character_counts = counts_for_lines(LINES_BY_CHARACTER[line["speaker_id"]], updated)
    return {
        "approved": approved_now,
        "speaker_id": line["speaker_id"],
        "status": line_status(line, updated),
        "audio_counts": character_counts,
        "summary_delta": summary_delta,
    }


@app.post("/api/review/bulk")
def review_lines_bulk(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    track_progress = payload.get("track_progress", False)
    if not isinstance(track_progress, bool):
        raise HTTPException(status_code=400, detail="Nieprawidłowy tryb raportowania postępu.")
    candidate_lines = review_bulk_candidate_lines(payload, state_snapshot())
    if track_progress:
        return JSONResponse(start_review_bulk_job(candidate_lines), status_code=202)
    return perform_bulk_audio_review(candidate_lines)


def review_bulk_candidate_lines(payload: dict[str, Any], state: dict[str, Any]) -> list[dict[str, Any]]:
    scope = payload.get("scope")
    if scope == "selected":
        candidate_ids = set(state["selected_ids"])
    elif scope == "all":
        candidate_ids = {line["id"] for line in LINES}
    elif scope == "speaker":
        speaker_id = payload.get("speaker_id")
        if not isinstance(speaker_id, str) or speaker_id not in LINES_BY_CHARACTER:
            raise HTTPException(status_code=400, detail="Nieprawidłowa postać do zatwierdzenia.")
        candidate_ids = {line["id"] for line in LINES_BY_CHARACTER[speaker_id]}
    elif scope == "group":
        group_id = payload.get("group_id")
        group_ids = {"companions", "key_npcs", "side_npcs", "minor_npcs"}
        if not isinstance(group_id, str) or group_id not in group_ids:
            raise HTTPException(status_code=400, detail="Nieprawidłowa grupa do zatwierdzenia.")
        candidate_ids = {line["id"] for line in LINES if line["group_id"] == group_id}
    else:
        raise HTTPException(status_code=400, detail="Wybierz zaznaczone kwestie, postać albo grupę.")

    if not candidate_ids:
        raise HTTPException(status_code=400, detail="Nie ma zaznaczonych kwestii do sprawdzenia.")
    return [LINE_BY_ID[line_id] for line_id in candidate_ids if line_id in LINE_BY_ID]


def perform_bulk_audio_review(
    candidate_lines: list[dict[str, Any]],
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, int]:
    candidate_count = len(candidate_lines)
    candidate_ids = {line["id"] for line in candidate_lines}
    with JOB_LOCK:
        current = state_snapshot()
        before = set(current["approved_ids"])
        eligible_ids = set()
        check_interval = max(1, candidate_count // 100)
        for index, line in enumerate(candidate_lines, start=1):
            if (
                line["id"] not in current["approved_ids"]
                and LINE_JOB_STATUS.get(line["id"]) not in {"queued", "generating"}
                and has_saved_generated_audio(line, current)
            ):
                eligible_ids.add(line["id"])
            if progress_callback and (index % check_interval == 0 or index == candidate_count):
                progress_callback({
                    "phase": "checking", "processed": index, "total": candidate_count,
                    "eligible_total": len(eligible_ids), "approved": 0, "failed": 0,
                    "progress": min(30, round(index * 30 / max(1, candidate_count))),
                })

        eligible_lines = [line for line in candidate_lines if line["id"] in eligible_ids]
        approve_interval = max(1, len(eligible_lines) // 100)
        reviewed_ids = set()
        failed_count = 0
        for index, line in enumerate(eligible_lines, start=1):
            try:
                review_model_audio(line, True, current)
                reviewed_ids.add(line["id"])
            except Exception:
                failed_count += 1
                LOGGER.exception("Nie udało się zapisać zatwierdzenia audio dla StrRef %s.", line["strref"])
            if progress_callback and (index % approve_interval == 0 or index == len(eligible_lines)):
                progress_callback({
                    "phase": "approving", "processed": index, "total": candidate_count,
                    "eligible_total": len(eligible_lines), "approved": len(reviewed_ids),
                    "failed": failed_count,
                    "progress": min(99, 30 + round(index * 69 / max(1, len(eligible_lines)))),
                })

        def approve_scope(current_state: dict[str, Any]) -> dict[str, Any]:
            legacy = {line_id for line_id in reviewed_ids
                      if legacy_model_audio(LINE_BY_ID[line_id], current_state.get("tts_engine", "voxcpm2"), current_state)}
            return {**current_state, "approved_ids": sorted(set(current_state["approved_ids"]) | reviewed_ids),
                    "legacy_approved_ids": sorted(set(current_state.get("legacy_approved_ids", [])) | legacy)}

        updated = update_state(approve_scope)
    after = set(updated["approved_ids"])
    approved_count = len((after - before) & candidate_ids)
    result = {
        "approved": approved_count,
        "skipped": max(0, candidate_count - approved_count - failed_count),
        "requested": candidate_count,
    }
    if failed_count:
        result["failed"] = failed_count
    return result


def start_review_bulk_job(candidate_lines: list[dict[str, Any]]) -> dict[str, str]:
    operation_id = uuid.uuid4().hex
    job = {
        "operation_id": operation_id, "status": "queued", "phase": "checking",
        "processed": 0, "total": len(candidate_lines), "eligible_total": 0,
        "approved": 0, "failed": 0, "progress": 0,
    }
    with REVIEW_BULK_JOBS_LOCK:
        if any(item["status"] in {"queued", "running"} for item in REVIEW_BULK_JOBS.values()):
            raise HTTPException(status_code=409, detail="Trwa już zbiorcze zatwierdzanie nagrań.")
        REVIEW_BULK_JOBS[operation_id] = job
        terminal_ids = [
            key for key, item in REVIEW_BULK_JOBS.items()
            if item["status"] in {"completed", "failed"}
        ]
        for old_id in terminal_ids[:-REVIEW_BULK_JOB_HISTORY_LIMIT]:
            REVIEW_BULK_JOBS.pop(old_id, None)
    REVIEW_BULK_EXECUTOR.submit(run_review_bulk_job, operation_id, candidate_lines)
    return {"operation_id": operation_id, "status": "queued"}


def run_review_bulk_job(operation_id: str, candidate_lines: list[dict[str, Any]]) -> None:
    update_review_bulk_job(operation_id, status="running")
    try:
        result = perform_bulk_audio_review(
            candidate_lines,
            progress_callback=lambda progress: update_review_bulk_job(operation_id, **progress),
        )
    except Exception as error:
        LOGGER.exception("Zbiorowe zatwierdzanie nagrań nie powiodło się (%s).", operation_id)
        update_review_bulk_job(operation_id, status="failed", error=str(error))
        return
    update_review_bulk_job(
        operation_id,
        status="completed",
        phase="completed",
        processed=result["requested"],
        eligible_total=result["approved"] + result.get("failed", 0),
        approved=result["approved"],
        failed=result.get("failed", 0),
        progress=100,
        result=result,
    )


def update_review_bulk_job(operation_id: str, **changes: Any) -> None:
    with REVIEW_BULK_JOBS_LOCK:
        current = REVIEW_BULK_JOBS.get(operation_id)
        if current is not None:
            REVIEW_BULK_JOBS[operation_id] = {**current, **changes}


@app.get("/api/review/bulk/{operation_id}")
def get_review_bulk_job(operation_id: str) -> dict[str, Any]:
    with REVIEW_BULK_JOBS_LOCK:
        job = REVIEW_BULK_JOBS.get(operation_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono zadania zatwierdzania nagrań.")
    return dict(job)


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


@app.get("/api/voices/{speaker_id}/drama3-reference-tuning")
def get_drama3_reference_tuning(speaker_id: str) -> dict[str, float]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(404, "Nie znaleziono postaci.")
    return normalize_reference_tuning(state_snapshot().get("drama3_reference_tuning", {}).get(speaker_id, {}))


@app.put("/api/voices/{speaker_id}/drama3-reference-tuning")
def save_drama3_reference_tuning(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, float]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(404, "Nie znaleziono postaci.")
    try:
        tuning = normalize_reference_tuning(payload)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    update_state(lambda current: {**current, "drama3_reference_tuning": {
        **current.get("drama3_reference_tuning", {}), speaker_id: tuning}})
    return tuning


@app.get("/api/voices/{speaker_id}/drama3-reference-gender")
def get_drama3_reference_gender(speaker_id: str) -> dict[str, str]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(404, "Nie znaleziono postaci.")
    return normalize_reference_gender(state_snapshot().get("drama3_reference_gender", {}).get(speaker_id, {}))


@app.put("/api/voices/{speaker_id}/drama3-reference-gender")
def save_drama3_reference_gender(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, str]:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(404, "Nie znaleziono postaci.")
    try:
        gender = normalize_reference_gender(payload)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    update_state(lambda current: {**current, "drama3_reference_gender": {
        **current.get("drama3_reference_gender", {}), speaker_id: gender}})
    return gender


@app.post("/api/voices/{speaker_id}/drama3-reference-tuning/preview")
def preview_drama3_reference_tuning(speaker_id: str, payload: dict[str, Any] = Body(...)) -> Response:
    if not valid_voice_profile_id(speaker_id):
        raise HTTPException(404, "Nie znaleziono postaci.")
    if not DRAMA_REFERENCE_PREVIEW_LOCK.acquire(blocking=False):
        raise HTTPException(409, "Trwa podgląd próbki. Najnowszy podgląd zostanie ponowiony automatycznie.")
    try:
        raw_tuning = payload.get("tuning", payload)
        raw_gender = payload.get("gender", {}) if "tuning" in payload else state_snapshot().get("drama3_reference_gender", {}).get(speaker_id, {})
        tuning = effective_reference_tuning(raw_tuning, raw_gender)
        state = state_snapshot()
        profile, reference, _ = profile_reference(speaker_id, state)
        if not profile or not reference:
            raise HTTPException(404, "Brak próbki referencyjnej.")
        prompt, _ = drama3_reference(speaker_id, profile, state)
        with synthesis_reference({"kind": "upload"} if prompt else profile, prompt or reference) as path:
            samples, rate = read_tuned_reference(path, tuning)
        output = io.BytesIO()
        sf.write(output, samples, rate, format="WAV", subtype="PCM_16")
        return Response(output.getvalue(), media_type="audio/wav", headers={"Cache-Control": "no-store"})
    except (ValueError, RuntimeError, OSError) as error:
        raise HTTPException(400, str(error)) from error
    finally:
        DRAMA_REFERENCE_PREVIEW_LOCK.release()


@app.get("/api/drama3/settings")
def get_drama3_settings() -> dict[str, Any]:
    return normalize_drama3_settings(state_snapshot().get("drama3_settings", {}))


@app.put("/api/drama3/settings")
def update_drama3_settings(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    try:
        settings = normalize_drama3_settings(payload)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()) or not GENERATION_LOCK.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie syntezy.")
        try:
            previous = normalize_drama3_settings(state_snapshot().get("drama3_settings", {}))
            if settings != previous and isinstance(TTS_MODEL, Drama3Adapter):
                current_engine = TTS_MODEL.engine_id
                set_model_status("unloading", engine_id=current_engine)
                release_tts_model()
                set_model_status("unloaded", engine_id=current_engine, loaded_at=None, device=None, last_error=None)
            update_state(lambda current: {**current, "drama3_settings": settings})
        finally:
            GENERATION_LOCK.release()
    return settings


def w4a8_resource_settings_response(settings: dict[str, Any]) -> dict[str, Any]:
    return {
        **settings,
        "ram_budget_enforced": False,
        "ram_budget_message": "Budżet RAM jest celem informacyjnym. Wyłączenie pinowania pozwala systemowi stronicować pamięć, ale cały bank ekspertów nadal jest ładowany do RAM; nie ma twardego limitu ani cache'u RAM.",
        "disk_cache_enforced": settings["storage_mode"] == "disk_cache",
        "disk_cache_message": "Tryb dyskowy używa odczytu ekspertów z pliku i ograniczonego cache'u RAM; system może dodatkowo buforować odczyty.",
        "vram_cache_message": "VRAM określa limit cache ekspertów w runtime, nie całkowity limit użycia GPU.",
    }


@app.get("/api/drama3/w4a8/resources")
def get_w4a8_resource_settings() -> dict[str, Any]:
    settings = normalize_w4a8_resource_settings(state_snapshot().get("w4a8_resource_settings", {}))
    return w4a8_resource_settings_response(settings)


@app.put("/api/drama3/w4a8/resources")
def update_w4a8_resource_settings(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    try:
        settings = normalize_w4a8_resource_settings(payload)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    with JOB_LOCK:
        if any(job["state"] in ACTIVE_GENERATION_STATES for job in JOBS.values()) or not GENERATION_LOCK.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie syntezy.")
        try:
            current_state = state_snapshot()
            previous = normalize_w4a8_resource_settings(current_state.get("w4a8_resource_settings", {}))
            if settings != previous and isinstance(TTS_MODEL, Drama3W4A8Adapter):
                set_model_status("unloading", engine_id=W4A8_ENGINE_ID)
                release_tts_model()
                set_model_status("unloaded", engine_id=W4A8_ENGINE_ID, loaded_at=None, device=None, last_error=None)
            if settings["storage_mode"] == "disk_cache" or settings["parallel_lines"] > 1:
                try:
                    install_w4a8_disk_patch(ROOT)
                except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                    raise HTTPException(status_code=409, detail=f"Nie można przygotować rozszerzeń W4A8: {error}") from error
            update_state(lambda current: {**current, "w4a8_resource_settings": settings})
        finally:
            GENERATION_LOCK.release()
    return w4a8_resource_settings_response(settings)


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


@app.get("/api/media/original/{line_id}")
def original_audio(line_id: str, request: Request) -> StreamingResponse:
    line = LINE_BY_ID.get(line_id)
    if not line or not line["original_audio"]:
        raise HTTPException(status_code=404, detail="Ta kwestia nie ma oryginalnego nagrania.")
    path = (MOD_ROOT / line["original_audio"]).resolve()
    if not path.is_relative_to(MOD_ROOT.resolve()):
        raise HTTPException(status_code=400, detail="Nieprawidłowa ścieżka audio.")
    return audio_response(path, "audio/ogg", request)


@app.get("/api/audio/model-versions")
def get_model_versions() -> dict[str, Any]:
    return {"models": model_audio_catalog()}


@app.get("/api/dialogues/{line_id}/model-audio")
def list_model_audio(line_id: str) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    recordings = []
    state = state_snapshot()
    for engine, label in TTS_ENGINES.items():
        record, path = read_model_audio(line, engine)
        if path:
            base = model_audio_record_path(line, engine)
            versions = []
            for entry in base.parent.glob(base.stem + ".run-*.json"):
                version = entry.stem.rsplit(".run-", 1)[-1]
                item, audio = read_model_audio(line, engine, version)
                if audio:
                    versions.append({
                        "version": version, "approved": item.get("approved") is True,
                        "created_at": item.get("created_at"),
                        "audio_url": f"/api/dialogues/{line_id}/model-audio/{engine}?version={version}",
                    })
            versions.sort(key=lambda item: item.get("created_at") or 0, reverse=True)
            recordings.append({
                "engine": engine, "label": label, "approved": record.get("approved") is True,
                "version": record.get("version"),
                "versions": versions,
                "audio_url": f"/api/dialogues/{line_id}/model-audio/{engine}",
            })
        elif legacy_model_audio(line, engine, state):
            recordings.append({
                "engine": engine, "label": label,
                "approved": line_id in state.get("legacy_approved_ids", []),
                "version": None, "versions": [],
                "audio_url": f"/api/dialogues/{line_id}/model-audio/{engine}",
            })
    return {"recordings": recordings}


@app.get("/api/dialogues/{line_id}/model-audio/{engine}")
def play_model_audio(line_id: str, engine: str, request: Request, version: str | None = None) -> StreamingResponse:
    line = LINE_BY_ID.get(line_id)
    if not line or engine not in TTS_ENGINES:
        raise HTTPException(status_code=404, detail="Nie znaleziono nagrania.")
    _, path = read_model_audio(line, engine, version)
    if not path and version is None:
        path = legacy_model_audio(line, engine, state_snapshot())
    if not path:
        raise HTTPException(status_code=404, detail="Brak nagrania wybranego modelu.")
    media_types = {".wav": "audio/wav", ".flac": "audio/flac", ".ogg": "audio/ogg"}
    return audio_response(path, media_types[path.suffix.lower()], request)


@app.delete("/api/dialogues/{line_id}/model-audio/{engine}/versions/{version}")
def delete_model_audio_version(line_id: str, engine: str, version: str) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    if not line or engine not in TTS_ENGINES or not re.fullmatch(r"[a-f0-9]{32}", version):
        raise HTTPException(status_code=400, detail="Nieprawidłowa wersja nagrania.")
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie bieżącej operacji.")
        record, path = read_model_audio(line, engine, version)
        if not path:
            raise HTTPException(status_code=404, detail="Nie znaleziono wersji nagrania.")
        if record.get("approved"):
            raise HTTPException(status_code=409, detail="Najpierw cofnij zatwierdzenie wersji.")
        source = state_snapshot().get("package_audio_source", "active")
        if source != "active" and split_model_source(source) == (engine, version):
            raise HTTPException(status_code=409, detail="Ta wersja jest wybrana do paczki moda. Zmień źródło przed usunięciem.")
        base = model_audio_record_path(line, engine)
        current, _ = read_model_audio(line, engine)
        if current.get("version") == version:
            alternatives = []
            for entry in base.parent.glob(base.stem + ".run-*.json"):
                other_version = entry.stem.rsplit(".run-", 1)[-1]
                other, audio = read_model_audio(line, engine, other_version)
                if other_version != version and audio:
                    alternatives.append(other)
            replacement = max(alternatives, key=lambda item: item.get("created_at") or 0) if alternatives else None
            if replacement:
                write_model_audio_record(base, replacement)
            else:
                base.unlink(missing_ok=True)
                with PROJECT_AUDIO_STATUS_LOCK:
                    global MODEL_AUDIO_CATALOG_CACHE, MODEL_AUDIO_CATALOG_REVISION
                    MODEL_AUDIO_CATALOG_CACHE = None
                    MODEL_AUDIO_CATALOG_REVISION += 1
            if state_snapshot().get("tts_engine") == engine:
                update_state(lambda state: {**state, "approved_ids": sorted(
                    (set(state["approved_ids"]) | {line_id}) if replacement and replacement.get("approved") else (set(state["approved_ids"]) - {line_id})
                )})
        base.with_name(base.stem + ".run-" + version + ".json").unlink()
        invalidate_project_audio_status_cache({line_id})
        try:
            path.unlink()
        except OSError as error:
            LOGGER.warning("Nie udało się usunąć osieroconego pliku %s: %s", path, error)
            return {"deleted": True, "cleanup_warning": "Nie udało się usunąć pliku audio z dysku."}
    return {"deleted": True}


@app.put("/api/dialogues/{line_id}/model-audio/{engine}/review")
def review_versioned_model_audio(line_id: str, engine: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    version = payload.get("version")
    approved = payload.get("approved")
    if not line or engine not in TTS_ENGINES or not isinstance(version, str) or not re.fullmatch(r"[a-f0-9]{32}", version) or not isinstance(approved, bool):
        raise HTTPException(status_code=400, detail="Nieprawidłowa wersja nagrania lub zatwierdzenie.")
    with JOB_LOCK:
        if project_jobs_active():
            raise HTTPException(status_code=409, detail="Poczekaj na zakończenie bieżącej operacji.")
        record, path = read_model_audio(line, engine, version)
        if not path:
            raise HTTPException(status_code=404, detail="Nie znaleziono wersji nagrania.")
        base = model_audio_record_path(line, engine)
        updated = {**record, "approved": approved}
        write_model_audio_record(base.with_name(base.stem + ".run-" + version + ".json"), updated)
        latest, _ = read_model_audio(line, engine)
        if latest.get("version") == version:
            write_model_audio_record(base, updated)
            if state_snapshot().get("tts_engine") == engine:
                update_state(lambda current: {**current, "approved_ids": sorted(
                    (set(current["approved_ids"]) | {line_id}) if approved else (set(current["approved_ids"]) - {line_id})
                )})
        invalidate_project_audio_status_cache({line_id})
    return {"approved": approved, "version": version}


@app.get("/api/media/generated/{line_id}")
def generated_audio(line_id: str, request: Request) -> StreamingResponse:
    line = LINE_BY_ID.get(line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    path = active_audio(line, state_snapshot())
    if not path:
        raise HTTPException(status_code=404, detail="Polskie nagranie nie zostało jeszcze wygenerowane.")
    media_types = {".wav": "audio/wav", ".flac": "audio/flac", ".ogg": "audio/ogg"}
    return audio_response(path, media_types.get(path.suffix.lower(), "application/octet-stream"), request)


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
