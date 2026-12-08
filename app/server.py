"""Loopback-only API and job runner for the local voice studio."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import logging
import math
import os
import re
import shutil
import threading
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlsplit

import soundfile as sf
from fastapi import Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from scripts.build_dialogue_manifest import CONFIG_PATHS, ROOT, build_manifest, configured_path, has_polish_text, load_config


CONFIG, CONFIG_DIR = load_config()
CONFIG_PATH = next((path for path in CONFIG_PATHS if path.exists()), CONFIG_PATHS[-1])
MANIFEST_PATH = configured_path(CONFIG, "paths", "manifest", CONFIG_DIR, "../manifests/generated/dialogues.json")
STATE_PATH = ROOT / "manifests" / "generated" / "studio-state.json"
PROJECT_TRANSLATIONS_PATH = ROOT / "translations" / "pl_PL" / "dialogue-overrides.json"
VOICE_DIR = ROOT / "models" / "voices"
VOICE_SAMPLE_DIR = ROOT / "generated" / "voice-samples"
PILOT_DIR = ROOT / "audio" / "pilot"
PACKAGE_RESREF_ALIASES = {"HA106497V": "HA106497", "VH106513V": "VH106513"}
WEB_DIR = ROOT / "web"
MOD_ROOT = configured_path(CONFIG, "source_mod", "english_root", CONFIG_DIR, "../EN") / "PST_AI_Voices"
GENERATED_DIR = configured_path(CONFIG, "paths", "generated_audio", CONFIG_DIR, "../generated/audio")
PACKAGE_DIR = ROOT / "generated" / "packages"
WEIDU_EXE = ROOT / ".tools" / "weidu-v250" / "WeiDU-Windows" / "weidu.exe"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
ALLOWED_VOICE_SUFFIXES = {".wav", ".ogg", ".flac"}
LOCAL_HOSTNAMES = {"127.0.0.1", "localhost"}
DEFAULT_VOICE_CONTROLS = {"mode": "controlled", "accent": "polish", "pitch": "natural", "timbre": "", "style": ""}
MAX_SAMPLE_TEXT = 1200
LOGGER = logging.getLogger(__name__)


def load_manifest() -> dict[str, Any]:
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


def is_local_mutation_origin(request: Request, origin: str | None) -> bool:
    try:
        host = urlsplit(f"http://{request.headers.get('host', '')}")
        if host.hostname not in LOCAL_HOSTNAMES or host.port is None:
            return False
        if not origin:
            return True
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
LINES = MANIFEST["lines"]
LINE_BY_ID = {line["id"]: line for line in LINES}
CHARACTER_BY_ID = {character["speaker_id"]: character for character in MANIFEST["characters"]}
LINES_BY_CHARACTER: dict[str, list[dict[str, Any]]] = {}
for _line in LINES:
    LINES_BY_CHARACTER.setdefault(_line["speaker_id"], []).append(_line)


def read_state() -> dict[str, Any]:
    empty_state = {"selected_ids": [], "approved_ids": [], "voice_profiles": {}, "voice_samples": {}, "polish_text_overrides": {}, "excluded_strrefs": [], "included_strrefs": []}
    if not STATE_PATH.is_file():
        return empty_state
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return empty_state
    return {
        "selected_ids": state.get("selected_ids", []),
        "approved_ids": state.get("approved_ids", []),
        "voice_profiles": state.get("voice_profiles", {}),
        "voice_samples": state.get("voice_samples", {}),
        "polish_text_overrides": state.get("polish_text_overrides", {}),
        "excluded_strrefs": state.get("excluded_strrefs", []),
        "included_strrefs": state.get("included_strrefs", []),
    }


STATE = read_state()
STATE_LOCK = threading.RLock()
JOB_LOCK = threading.RLock()
MODEL_LOCK = threading.Lock()
GENERATION_LOCK = threading.Lock()
JOBS: dict[str, dict[str, Any]] = {}
PACKAGE_JOBS: dict[str, dict[str, Any]] = {}
LINE_JOB_STATUS: dict[str, str] = {}
TTS_MODEL: Any = None
PILOT_INDEX: dict[str, Path] = {}
if PILOT_DIR.is_dir():
    for _path in sorted(PILOT_DIR.glob("*_PL*.wav"), key=lambda path: path.stat().st_mtime, reverse=True):
        _resref = _path.name.split("_PL", 1)[0].upper()
        PILOT_INDEX.setdefault(_resref, _path)


def save_state(new_state: dict[str, Any]) -> None:
    global STATE
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = STATE_PATH.with_suffix(".tmp")
    temporary_path.write_text(json.dumps(new_state, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary_path.replace(STATE_PATH)
    STATE = new_state


def state_snapshot() -> dict[str, Any]:
    with STATE_LOCK:
        return copy.deepcopy(STATE)


def update_state(transform) -> dict[str, Any]:
    with STATE_LOCK:
        new_state = transform(copy.deepcopy(STATE))
        save_state(new_state)
        return copy.deepcopy(new_state)


def default_reference(speaker_id: str) -> dict[str, Any] | None:
    line = next((item for item in LINES_BY_CHARACTER.get(speaker_id, []) if item["original_audio"]), None)
    if not line:
        return None
    return {"kind": "mod", "line_id": line["id"], "transcript": line["english_text"], "controls": DEFAULT_VOICE_CONTROLS}


def normalized_voice_controls(payload: dict[str, Any], fallback: dict[str, Any] | None = None) -> dict[str, str]:
    current = fallback or DEFAULT_VOICE_CONTROLS
    mode = payload.get("mode", current.get("mode", "controlled"))
    accent = payload.get("accent", current.get("accent", "polish"))
    pitch = payload.get("pitch", current.get("pitch", "natural"))
    if mode not in {"controlled", "faithful"} or accent not in {"polish", "source"} or pitch not in {"natural", "lower", "higher"}:
        raise HTTPException(status_code=400, detail="Nieprawidłowe ustawienie wymowy lub tonu.")
    timbre = str(payload.get("timbre", current.get("timbre", ""))).strip()
    style = str(payload.get("style", current.get("style", ""))).strip()
    if len(timbre) > 240 or len(style) > 240:
        raise HTTPException(status_code=400, detail="Opis barwy lub stylu może mieć maksymalnie 240 znaków.")
    return {"mode": mode, "accent": accent, "pitch": pitch, "timbre": timbre, "style": style}


def voice_instruction(controls: dict[str, Any]) -> str:
    parts = [
        "Speak in Polish with natural standard Polish pronunciation and no English accent."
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
    return f"({voice_instruction(controls)}){text}"


def generation_options(text: str, profile: dict[str, Any], reference_path: Path) -> dict[str, Any]:
    controls = normalized_voice_controls({}, profile.get("controls"))
    options: dict[str, Any] = {
        "text": text if controls["mode"] == "faithful" else controlled_text(text, controls),
        "reference_wav_path": str(reference_path),
        "inference_timesteps": 50,
        "cfg_value": 2.0,
        "retry_badcase": True,
        "retry_badcase_max_times": 2,
    }
    if controls["mode"] == "faithful":
        transcript = str(profile.get("transcript", "")).strip()
        if not transcript:
            raise RuntimeError("Tryb wiernego klonowania wymaga transkrypcji próbki referencyjnej.")
        options["prompt_wav_path"] = str(reference_path)
        options["prompt_text"] = transcript
    return options


def samples_for_character(speaker_id: str) -> list[dict[str, Any]]:
    samples = state_snapshot()["voice_samples"].get(speaker_id, [])
    return [
        {**sample, "audio_url": f"/api/voices/{speaker_id}/samples/{sample['id']}/audio"}
        for sample in samples[-5:]
    ]


def profile_reference(speaker_id: str) -> tuple[dict[str, Any] | None, Path | None, str | None]:
    profiles = state_snapshot()["voice_profiles"]
    profile = profiles.get(speaker_id) or default_reference(speaker_id)
    if not profile:
        return None, None, None
    if profile.get("kind") == "upload":
        filename = Path(profile.get("filename", "")).name
        path = (VOICE_DIR / filename).resolve()
        if path.parent != VOICE_DIR.resolve() or not path.is_file():
            return profile, None, profile.get("transcript", "")
        return profile, path, profile.get("transcript", "")
    line = LINE_BY_ID.get(profile.get("line_id", ""))
    if not line or not line.get("original_audio"):
        return profile, None, None
    path = (MOD_ROOT / line["original_audio"]).resolve()
    if not path.is_relative_to(MOD_ROOT.resolve()) or not path.is_file():
        return profile, None, None
    return profile, path, profile.get("transcript", line["english_text"])


def generated_path(line: dict[str, Any]) -> Path:
    return GENERATED_DIR / line["group_id"] / line["speaker_id"] / f"{line['id']}.wav"


def audio_text_marker_path(line: dict[str, Any]) -> Path:
    return generated_path(line).with_suffix(".json")


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def generated_audio_is_current(line: dict[str, Any], text: str) -> bool:
    audio = generated_path(line)
    marker = audio_text_marker_path(line)
    if not audio.is_file() or not marker.is_file():
        return False
    try:
        return json.loads(marker.read_text(encoding="utf-8")).get("text_sha256") == text_hash(text)
    except (OSError, json.JSONDecodeError):
        return False


def current_generated_audio(line: dict[str, Any], state: dict[str, Any]) -> bool:
    return generated_audio_is_current(line, effective_polish_text(line, state))


def effective_polish_text(line: dict[str, Any], state: dict[str, Any]) -> str:
    strref_key = str(line["strref"])
    return state["polish_text_overrides"].get(strref_key, PROJECT_POLISH_TEXT_OVERRIDES.get(strref_key, line["polish_text"]))


def is_silent_strref(line: dict[str, Any], state: dict[str, Any]) -> bool:
    return line["strref"] in PROJECT_SILENT_STRREFS and effective_polish_text(line, state).strip() == "."


def line_is_selectable_for_package(line: dict[str, Any], state: dict[str, Any]) -> bool:
    return (
        line["strref"] not in excluded_strrefs(state)
        and not is_silent_strref(line, state)
        and has_polish_text(effective_polish_text(line, state))
    )


def canonical_character_lines(speaker_id: str) -> list[dict[str, Any]]:
    return [
        line for line in LINES_BY_CHARACTER[speaker_id]
        if line.get("canonical_for_package") and line.get("canonical_speaker_id") == speaker_id
    ]


def excluded_strrefs(state: dict[str, Any]) -> set[int]:
    excluded = {int(value) for value in state.get("excluded_strrefs", [])}
    included = {int(value) for value in state.get("included_strrefs", [])}
    return excluded | (PROJECT_EXCLUDED_STRREFS - included)


def pilot_path(line: dict[str, Any]) -> Path | None:
    resref = line.get("resref")
    if not resref or not PILOT_DIR.is_dir():
        return None
    return PILOT_INDEX.get(resref.upper())


def active_audio(line: dict[str, Any], state: dict[str, Any] | None = None) -> Path | None:
    selected_state = state or state_snapshot()
    if is_silent_strref(line, selected_state):
        return None
    generated = generated_path(line)
    if current_generated_audio(line, selected_state):
        return generated
    pilot = pilot_path(line)
    return pilot if pilot and pilot.is_file() else None


def line_status(line: dict[str, Any], state: dict[str, Any]) -> str:
    job_status = LINE_JOB_STATUS.get(line["id"])
    if job_status in {"queued", "generating", "error"}:
        return job_status
    if is_silent_strref(line, state):
        return "silent"
    if line["id"] in state["approved_ids"]:
        return "approved"
    return "generated" if current_generated_audio(line, state) else "waiting"


def line_view(line: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    polish_text = effective_polish_text(line, state)
    audio = active_audio(line, state)
    excluded = line["strref"] in excluded_strrefs(state)
    return {
        **line,
        "polish_text": polish_text,
        "source_polish_text": line["polish_text"],
        "polish_text_missing": not has_polish_text(polish_text) and not is_silent_strref(line, state),
        "silent_audio": is_silent_strref(line, state),
        "translation_overridden": str(line["strref"]) in state["polish_text_overrides"] or str(line["strref"]) in PROJECT_POLISH_TEXT_OVERRIDES,
        "excluded": excluded,
        "resref_exceeds_limit": len(str(line.get("resref") or "")) > 8,
        "package_resref": package_resref(line),
        "selected": line["id"] in state["selected_ids"],
        "status": line_status(line, state),
        "reviewable_audio": current_generated_audio(line, state),
        "original_audio_url": f"/api/media/original/{line['id']}" if line["original_audio"] else None,
        "generated_audio_url": f"/api/media/generated/{line['id']}" if audio else None,
    }


def counts_for_lines(lines: list[dict[str, Any]]) -> dict[str, int]:
    state = state_snapshot()
    generated = sum(current_generated_audio(line, state) for line in lines)
    approved = sum(line["id"] in state["approved_ids"] for line in lines)
    return {"total": len(lines), "generated": generated, "approved": approved}


def canonical_package_lines() -> list[dict[str, Any]]:
    by_strref: dict[int, dict[str, Any]] = {}
    for line in LINES:
        if line.get("canonical_for_package") and line.get("resref"):
            by_strref.setdefault(line["strref"], line)
    return list(by_strref.values())


def package_resref(line: dict[str, Any]) -> str:
    source_resref = str(line["resref"]).upper()
    return PACKAGE_RESREF_ALIASES.get(source_resref, source_resref[:8])


def package_readiness(state: dict[str, Any] | None = None) -> dict[str, Any]:
    state = state or state_snapshot()
    rows = canonical_package_lines()
    excluded = excluded_strrefs(state)
    included = [line for line in rows if line["strref"] not in excluded]
    missing_text = [line for line in included if not has_polish_text(effective_polish_text(line, state)) and not is_silent_strref(line, state)]
    missing_audio = [line for line in included if not is_silent_strref(line, state) and not generated_audio_is_current(line, effective_polish_text(line, state))]
    resref_texts: dict[str, set[tuple[str, bool]]] = {}
    for line in included:
        key = package_resref(line)
        resref_texts.setdefault(key, set()).add((effective_polish_text(line, state), is_silent_strref(line, state)))
    resref_sources: dict[str, set[str]] = {}
    unsupported_resrefs: set[str] = set()
    for line in included:
        key = package_resref(line)
        resref_sources.setdefault(key, set()).add(str(line["resref"]).upper())
        source_resref = str(line["resref"]).upper()
        if len(source_resref) > 8 and source_resref not in PACKAGE_RESREF_ALIASES:
            unsupported_resrefs.add(source_resref)
    conflicting_resrefs = sum(len(texts) > 1 for texts in resref_texts.values())
    colliding_resrefs = sum(len(names) > 1 for names in resref_sources.values())
    blockers = []
    if missing_text:
        blockers.append({"code": "missing_text", "count": len(missing_text), "message": "Uzupełnij lub wyklucz wszystkie brakujące teksty polskie."})
    if missing_audio:
        blockers.append({"code": "missing_audio", "count": len(missing_audio), "message": "Wygeneruj wszystkie polskie nagrania dla kwestii uwzględnianych w paczce."})
    if conflicting_resrefs:
        blockers.append({"code": "conflicting_resref", "count": conflicting_resrefs, "message": "Ten sam ResRef ma różne polskie teksty; gra nie może odtworzyć dwóch plików pod tą samą nazwą."})
    if colliding_resrefs:
        blockers.append({"code": "resref_collision", "count": colliding_resrefs, "message": "Skrócenie długich nazw ResRef powoduje kolizję nazw zasobów."})
    if unsupported_resrefs:
        blockers.append({"code": "unsupported_resref", "count": len(unsupported_resrefs), "message": "Długie źródłowe ResRefy nie mają zatwierdzonego mapowania do ośmiu znaków."})
    if not WEIDU_EXE.is_file():
        blockers.append({"code": "missing_weidu", "count": 1, "message": "Nie znaleziono lokalnego WeiDU w .tools/weidu-v250."})
    return {"total": len(rows), "included": len(included), "excluded": len(rows) - len(included), "silent": sum(is_silent_strref(line, state) for line in included), "missing_text": len(missing_text), "missing_audio": len(missing_audio), "ready": not blockers, "blockers": blockers}


def write_package_scaffold(work_dir: Path) -> tuple[Path, Path, Path, list[str]]:
    root = work_dir / "PST_PL_Voices"
    audio_root = root / "audio"
    tra_root = root / "tra" / "pl_PL"
    tra_root.mkdir(parents=True)
    (work_dir / "setup-PST_PL_Voices.exe").write_bytes(WEIDU_EXE.read_bytes())
    (tra_root / "setup.tra").write_text("@1 = ~Towarzysze~\n@2 = ~Ważni NPC~\n@3 = ~NPC poboczni~\n@4 = ~NPC pomniejsi~\n", encoding="utf-8")
    tp2 = ["BACKUP ~PST_PL_Voices/backup~", "AUTHOR ~Polski dubbing fanowski~", "VERSION ~v0.1~", "LANGUAGE ~Polski~ ~pl_PL~ ~PST_PL_Voices/tra/pl_PL/setup.tra~", ""]
    return audio_root, tra_root, work_dir, tp2


def write_package_component(group_id: str, component: int, rows: list[dict[str, Any]], state: dict[str, Any], roots: tuple[Path, Path, Path, list[str]], job_id: str) -> None:
    audio_root, tra_root, work_dir, tp2 = roots
    group_rows = sorted((line for line in rows if line["group_id"] == group_id), key=lambda item: item["strref"])
    tp2.extend([f"BEGIN @{component}", f"COPY ~PST_PL_Voices/audio/{group_id}~ ~override~", f"LOAD_TRA ~PST_PL_Voices/tra/pl_PL/{group_id}.tra~"])
    tra_lines = []
    copied_resrefs: set[str] = set()
    group_audio = audio_root / group_id
    group_audio.mkdir(parents=True, exist_ok=True)
    for line in group_rows:
        strref = line["strref"]
        resref = package_resref(line)
        text = effective_polish_text(line, state).replace("~", "~~")
        silent_audio = is_silent_strref(line, state)
        if not silent_audio and not generated_audio_is_current(line, effective_polish_text(line, state)):
            raise RuntimeError(f"Nagranie dla StrRef {strref} zmieniło się podczas kompilacji.")
        tra_lines.append(f"@{strref} = ~{text}~ [{resref}]")
        tp2.append(f"STRING_SET {strref} @{strref}")
        if resref not in copied_resrefs:
            destination = group_audio / f"{resref}.WAV"
            if silent_audio:
                write_silent_game_audio(destination)
            else:
                convert_game_audio(generated_path(line), destination)
            copied_resrefs.add(resref)
        with JOB_LOCK:
            PACKAGE_JOBS[job_id] = {**PACKAGE_JOBS[job_id], "completed": PACKAGE_JOBS[job_id]["completed"] + 1}
    (tra_root / f"{group_id}.tra").write_text("\n".join(tra_lines) + "\n", encoding="utf-8")
    tp2.append("")


def convert_game_audio(source: Path, destination: Path) -> None:
    import numpy
    import soundfile
    from scipy.signal import resample_poly

    audio, sample_rate = soundfile.read(source, dtype="float32", always_2d=True)
    mono = audio.mean(axis=1) if audio.shape[1] > 1 else audio[:, 0]
    divisor = math.gcd(sample_rate, 22050)
    converted = resample_poly(mono, 22050 // divisor, sample_rate // divisor) if sample_rate != 22050 else mono
    soundfile.write(destination, numpy.clip(converted, -1.0, 1.0), 22050, format="OGG", subtype="VORBIS")


def write_silent_game_audio(destination: Path) -> None:
    import numpy

    sf.write(destination, numpy.zeros(2205, dtype=numpy.float32), 22050, format="OGG", subtype="VORBIS")


def write_package_sources(work_dir: Path, rows: list[dict[str, Any]], state: dict[str, Any], job_id: str) -> None:
    roots = write_package_scaffold(work_dir)
    for group_id, component in (("companions", 1), ("key_npcs", 2), ("side_npcs", 3), ("minor_npcs", 4)):
        write_package_component(group_id, component, rows, state, roots, job_id)
    _, _, _, tp2 = roots
    (work_dir / "setup-PST_PL_Voices.tp2").write_text("\n".join(tp2), encoding="utf-8")


def archive_package(work_dir: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    archive = PACKAGE_DIR / f"PST_PL_Voices_{stamp}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as output:
        for path in sorted(work_dir.rglob("*")):
            if path.is_file():
                output.write(path, path.relative_to(work_dir).as_posix())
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


def package_text_state_matches(state: dict[str, Any]) -> bool:
    current = state_snapshot()
    return (
        current["polish_text_overrides"] == state["polish_text_overrides"]
        and excluded_strrefs(current) == excluded_strrefs(state)
    )


def build_package_archive(job_id: str) -> None:
    work_dir = PACKAGE_DIR / f".build-{job_id}"
    try:
        with JOB_LOCK:
            PACKAGE_JOBS[job_id] = {**PACKAGE_JOBS[job_id], "state": "running"}
        with GENERATION_LOCK:
            state = state_snapshot()
            rows = [line for line in canonical_package_lines() if line["strref"] not in excluded_strrefs(state)]
            readiness = package_readiness(state)
            if not readiness["ready"]:
                raise RuntimeError("Paczka nie jest gotowa: " + "; ".join(blocker["message"] for blocker in readiness["blockers"]))
            work_dir.mkdir(parents=True, exist_ok=False)
            write_package_sources(work_dir, rows, state, job_id)
            if not package_text_state_matches(state):
                raise RuntimeError("Teksty lub wykluczenia zmieniły się podczas kompilacji. Uruchom ją ponownie.")
            archive = archive_package(work_dir)
        with JOB_LOCK:
            PACKAGE_JOBS[job_id] = {**PACKAGE_JOBS[job_id], "state": "completed", "completed": len(rows), "archive": archive.name, "download_url": "/api/package/download/" + archive.name}
    except Exception as error:
        LOGGER.exception("Błąd budowania pakietu %s", job_id)
        with JOB_LOCK:
            PACKAGE_JOBS[job_id] = {**PACKAGE_JOBS[job_id], "state": "failed", "error": str(error)}
    finally:
        cleanup_package_workdir(work_dir, job_id)


app = FastAPI(
    title="Planescape: Torment — Polish Voice Studio",
    docs_url=None,
    redoc_url=None,
    default_response_class=UnicodeJsonResponse,
)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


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


@app.get("/api/summary")
def summary() -> dict[str, Any]:
    state = state_snapshot()
    generated = sum(current_generated_audio(line, state) for line in LINES)
    approved = sum(line["id"] in state["approved_ids"] for line in LINES)
    to_review = sum(current_generated_audio(line, state) and line["id"] not in state["approved_ids"] for line in LINES)
    completed = sum(current_generated_audio(line, state) or is_silent_strref(line, state) for line in LINES)
    queued = sum(status in {"queued", "generating"} for status in LINE_JOB_STATUS.values())
    group_stats = []
    for group_id, group_name in (("companions", "Towarzysze"), ("key_npcs", "Ważni NPC"), ("side_npcs", "NPC poboczni"), ("minor_npcs", "NPC pomniejsi")):
        group_lines = [line for line in LINES if line["group_id"] == group_id]
        group_stats.append({"id": group_id, "name": group_name, **counts_for_lines(group_lines)})
    excluded = excluded_strrefs(state)
    missing_strrefs = {
        line["strref"]
        for line in canonical_package_lines()
        if line["strref"] not in excluded and not has_polish_text(effective_polish_text(line, state)) and not is_silent_strref(line, state)
    }
    long_resref_count = sum(len(str(line.get("resref") or "")) > 8 for line in canonical_package_lines())
    return {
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
        "long_resref_count": long_resref_count,
    }


@app.get("/api/report")
def report() -> dict[str, Any]:
    report_path = MANIFEST_PATH.with_name("dialogues-report.json")
    if not report_path.is_file():
        return {"summary": MANIFEST["summary"], "conflicts": []}
    return json.loads(report_path.read_text(encoding="utf-8"))


@app.get("/api/package/readiness")
def get_package_readiness() -> dict[str, Any]:
    return package_readiness()


@app.post("/api/package/build")
def start_package_build() -> dict[str, Any]:
    readiness = package_readiness()
    if not readiness["ready"]:
        raise HTTPException(status_code=409, detail={"message": "Paczka nie jest jeszcze gotowa.", "readiness": readiness})
    with JOB_LOCK:
        if any(job["state"] in {"queued", "running"} for job in PACKAGE_JOBS.values()):
            raise HTTPException(status_code=409, detail="Kompilowanie paczki już trwa.")
        job_id = uuid.uuid4().hex
        PACKAGE_JOBS[job_id] = {"id": job_id, "state": "queued", "total": readiness["included"], "completed": 0}
        threading.Thread(target=build_package_archive, args=(job_id,), daemon=True).start()
    return {"job_id": job_id, "total": readiness["included"]}


@app.get("/api/package/build/{job_id}")
def package_build_status(job_id: str) -> dict[str, Any]:
    with JOB_LOCK:
        job = PACKAGE_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania kompilacji.")
        return copy.deepcopy(job)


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
    result = []
    state = state_snapshot()
    for character in MANIFEST["characters"]:
        speaker_id = character["speaker_id"]
        lines = LINES_BY_CHARACTER[speaker_id]
        package_lines = canonical_character_lines(speaker_id)
        profile, profile_path, _ = profile_reference(speaker_id)
        result.append(
            {
                **character,
                **counts_for_lines(lines),
                "package_total": len(package_lines),
                "package_selectable": sum(line_is_selectable_for_package(line, state) for line in package_lines),
                "package_selected": sum(line["id"] in state["selected_ids"] for line in package_lines),
                "character_selected": sum(line["id"] in state["selected_ids"] for line in lines),
                "voice_reference": profile,
                "voice_reference_url": f"/api/media/voice/{speaker_id}" if profile_path else None,
                "profile_is_custom": speaker_id in state["voice_profiles"],
                "voice_samples": samples_for_character(speaker_id),
                "suggested_sample_text": next((line["polish_text"] for line in lines if line["polish_text"].strip()), ""),
            }
        )
    return result


@app.get("/api/dialogues")
def dialogues(
    speaker_id: str | None = None,
    group_id: str | None = None,
    q: str = "",
    missing_only: bool = False,
    long_resref_only: bool = False,
    audio_status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(35, ge=1, le=100),
) -> dict[str, Any]:
    normalized_query = q.strip().casefold()
    state = state_snapshot()
    excluded = excluded_strrefs(state)
    if audio_status not in {None, "review", "approved"}:
        raise HTTPException(status_code=400, detail="Nieznany filtr statusu audio.")
    filtered = [line for line in LINES if (not speaker_id or line["speaker_id"] == speaker_id) and (not group_id or line["group_id"] == group_id)]
    if audio_status == "review":
        filtered = [line for line in filtered if line["id"] not in state["approved_ids"] and current_generated_audio(line, state)]
    elif audio_status == "approved":
        filtered = [line for line in filtered if line["id"] in state["approved_ids"]]
    if long_resref_only:
        filtered = [line for line in filtered if len(str(line.get("resref") or "")) > 8]
    if missing_only:
        filtered = [line for line in filtered if not has_polish_text(effective_polish_text(line, state)) and not is_silent_strref(line, state) and line["strref"] not in excluded]
    if normalized_query:
        filtered = [
            line for line in filtered
            if normalized_query in line["english_text"].casefold()
            or normalized_query in effective_polish_text(line, state).casefold()
            or normalized_query in str(line["strref"])
            or normalized_query in line["speaker_name"].casefold()
        ]
    total = len(filtered)
    start = (page - 1) * page_size
    return {
        "items": [line_view(line, state) for line in filtered[start : start + page_size]],
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": max(1, (total + page_size - 1) // page_size),
    }


@app.put("/api/dialogues/{line_id}/translation")
def update_translation(line_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    line = LINE_BY_ID.get(line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    strref_key = str(line["strref"])
    if isinstance(payload.get("text"), str):
        text = payload["text"].strip()
        if len(text) > 4000 or not has_polish_text(text):
            raise HTTPException(status_code=400, detail="Wpisz poprawny polski tekst (maksymalnie 4000 znaków).")
        def transform(current: dict[str, Any]) -> dict[str, Any]:
            affected = {item["id"] for item in LINES if item["strref"] == line["strref"]}
            approved = [item_id for item_id in current["approved_ids"] if item_id not in affected]
            included = {int(value) for value in current.get("included_strrefs", [])}
            if line["strref"] in PROJECT_EXCLUDED_STRREFS:
                included.add(line["strref"])
            return {
                **current,
                "polish_text_overrides": {**current["polish_text_overrides"], strref_key: text},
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


@app.delete("/api/selection")
def clear_selection() -> dict[str, int]:
    updated = update_state(lambda state: {**state, "selected_ids": []})
    return {"selected": len(updated["selected_ids"])}


@app.put("/api/voices/{speaker_id}/reference")
def set_voice_reference(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if speaker_id not in CHARACTER_BY_ID:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    line_id = payload.get("line_id")
    if line_id:
        line = LINE_BY_ID.get(line_id)
        if not line or line["speaker_id"] != speaker_id or not line["original_audio"]:
            raise HTTPException(status_code=400, detail="Próbka musi należeć do tej postaci i mieć oryginalne audio.")
        transcript = str(payload.get("transcript", line["english_text"])).strip()
        if len(transcript) > 4000:
            raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
        profile = {"kind": "mod", "line_id": line_id, "transcript": transcript}
    else:
        filename = Path(str(payload.get("filename", ""))).name
        uploaded_path = (VOICE_DIR / filename).resolve()
        if uploaded_path.parent != VOICE_DIR.resolve() or not uploaded_path.is_file():
            raise HTTPException(status_code=400, detail="Nie znaleziono wgranego pliku próbki.")
        transcript = str(payload.get("transcript", "")).strip()
        if len(transcript) > 4000:
            raise HTTPException(status_code=400, detail="Transkrypcja próbki może mieć maksymalnie 4000 znaków.")
        profile = {"kind": "upload", "filename": filename, "transcript": transcript}
    current_profile = state_snapshot()["voice_profiles"].get(speaker_id) or default_reference(speaker_id) or {}
    profile["controls"] = normalized_voice_controls(payload, current_profile.get("controls"))

    def transform(state: dict[str, Any]) -> dict[str, Any]:
        return {**state, "voice_profiles": {**state["voice_profiles"], speaker_id: profile}}

    update_state(transform)
    return voice_profile_view(speaker_id)


@app.post("/api/voices/{speaker_id}/upload")
async def upload_voice_reference(
    speaker_id: str,
    file: UploadFile = File(...),
    transcript: str = Form(""),
    mode: str = Form("controlled"),
    accent: str = Form("polish"),
    pitch: str = Form("natural"),
    timbre: str = Form(""),
    style: str = Form(""),
) -> dict[str, Any]:
    if speaker_id not in CHARACTER_BY_ID:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    controls = normalized_voice_controls({"mode": mode, "accent": accent, "pitch": pitch, "timbre": timbre, "style": style})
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
        if metadata.frames <= 0 or metadata.samplerate < 8000:
            raise ValueError("Nieprawidłowa długość albo częstotliwość próbki.")
    except Exception as error:
        raise HTTPException(status_code=400, detail="Plik nie jest poprawnym audio WAV, OGG ani FLAC.") from error

    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{speaker_id}-{uuid.uuid4().hex[:10]}{suffix}"
    destination = VOICE_DIR / filename
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(destination)

    def transform(state: dict[str, Any]) -> dict[str, Any]:
        profile = {"kind": "upload", "filename": filename, "transcript": transcript.strip(), "controls": controls}
        return {**state, "voice_profiles": {**state["voice_profiles"], speaker_id: profile}}

    update_state(transform)
    return voice_profile_view(speaker_id)


def voice_profile_view(speaker_id: str) -> dict[str, Any]:
    profile, path, transcript = profile_reference(speaker_id)
    return {
        "speaker_id": speaker_id,
        "voice_reference": profile,
        "transcript": transcript or "",
        "audio_url": f"/api/media/voice/{speaker_id}" if path else None,
        "voice_samples": samples_for_character(speaker_id),
    }


@app.put("/api/voices/{speaker_id}/settings")
def set_voice_settings(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if speaker_id not in CHARACTER_BY_ID:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    profile = state_snapshot()["voice_profiles"].get(speaker_id) or default_reference(speaker_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Postać nie ma próbki referencyjnej.")
    controls = normalized_voice_controls(payload, profile.get("controls"))

    def update_controls(state: dict[str, Any]) -> dict[str, Any]:
        latest_profile = state["voice_profiles"].get(speaker_id) or default_reference(speaker_id)
        if not latest_profile:
            raise HTTPException(status_code=404, detail="Postać nie ma próbki referencyjnej.")
        return {
            **state,
            "voice_profiles": {
                **state["voice_profiles"],
                speaker_id: {**latest_profile, "controls": controls},
            },
        }

    update_state(update_controls)
    return voice_profile_view(speaker_id)


@app.post("/api/voices/{speaker_id}/samples")
def generate_voice_sample(speaker_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if speaker_id not in CHARACTER_BY_ID:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    text = str(payload.get("text", "")).strip()
    if not text or len(text) > MAX_SAMPLE_TEXT:
        raise HTTPException(status_code=400, detail=f"Wpisz tekst próbki o długości do {MAX_SAMPLE_TEXT} znaków.")
    profile, reference_path, _ = profile_reference(speaker_id)
    if not profile or not reference_path:
        raise HTTPException(status_code=400, detail="Wybierz prawidłowe audio referencyjne tej postaci.")
    controls = normalized_voice_controls(payload, profile.get("controls"))
    with GENERATION_LOCK:
        try:
            model = load_voxcpm()
            current_profile = {**profile, "controls": controls}
            audio = model.generate(**generation_options(text, current_profile, reference_path))
        except Exception as error:
            raise HTTPException(status_code=500, detail=f"Nie udało się wygenerować próbki VoxCPM2: {error}") from error

    sample_id = uuid.uuid4().hex
    destination = VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav"
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.stem + ".tmp.wav")
    sf.write(temporary, audio, model.tts_model.sample_rate, subtype="PCM_16", format="WAV")
    temporary.replace(destination)
    sample = {"id": sample_id, "text": text, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"), "controls": controls}
    removed_sample_ids: list[str] = []

    def append_sample(state: dict[str, Any]) -> dict[str, Any]:
        candidates = [*state["voice_samples"].get(speaker_id, []), sample]
        removed_sample_ids.extend(item["id"] for item in candidates[:-5])
        return {
            **state,
            "voice_samples": {**state["voice_samples"], speaker_id: candidates[-5:]},
        }

    update_state(append_sample)
    for removed_id in removed_sample_ids:
        obsolete_audio = VOICE_SAMPLE_DIR / speaker_id / f"{removed_id}.wav"
        try:
            obsolete_audio.unlink(missing_ok=True)
        except OSError as error:
            LOGGER.warning("Nie udało się usunąć starej próbki %s: %s", obsolete_audio, error)
    return {**sample, "audio_url": f"/api/voices/{speaker_id}/samples/{sample_id}/audio"}


@app.post("/api/voices/{speaker_id}/samples/{sample_id}/activate")
def activate_voice_sample(speaker_id: str, sample_id: str) -> dict[str, Any]:
    if speaker_id not in CHARACTER_BY_ID:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    sample = next((item for item in state_snapshot()["voice_samples"].get(speaker_id, []) if item["id"] == sample_id), None)
    source = (VOICE_SAMPLE_DIR / speaker_id / f"{sample_id}.wav").resolve()
    if not sample or source.parent != (VOICE_SAMPLE_DIR / speaker_id).resolve() or not source.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono wygenerowanej próbki.")
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{speaker_id}-{uuid.uuid4().hex[:10]}.wav"
    destination = VOICE_DIR / filename
    try:
        destination.write_bytes(source.read_bytes())
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail="Próbka została już usunięta.") from error
    current = state_snapshot()["voice_profiles"].get(speaker_id) or default_reference(speaker_id) or {}
    profile = {"kind": "upload", "filename": filename, "transcript": sample["text"], "controls": sample.get("controls", current.get("controls", DEFAULT_VOICE_CONTROLS))}
    update_state(lambda state: {**state, "voice_profiles": {**state["voice_profiles"], speaker_id: profile}})
    return voice_profile_view(speaker_id)


@app.delete("/api/voices/{speaker_id}/samples/{sample_id}")
def delete_voice_sample(speaker_id: str, sample_id: str) -> dict[str, Any]:
    if speaker_id not in CHARACTER_BY_ID:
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
        remaining = [item for item in current_samples if item["id"] != sample_id]
        return {**current, "voice_samples": {**current["voice_samples"], speaker_id: remaining}}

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
    if speaker_id not in CHARACTER_BY_ID:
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
    state = state_snapshot()
    if payload["approved"] and not generated_audio_is_current(line, effective_polish_text(line, state)):
        raise HTTPException(status_code=409, detail="Najpierw wygeneruj audio dla aktualnego tekstu polskiego.")

    def transform(state: dict[str, Any]) -> dict[str, Any]:
        approved_ids = set(state["approved_ids"])
        approved_ids.add(line_id) if payload["approved"] else approved_ids.discard(line_id)
        return {**state, "approved_ids": sorted(approved_ids)}

    updated = update_state(transform)
    return {"approved": line_id in updated["approved_ids"]}


@app.post("/api/generation")
def start_generation(payload: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    with JOB_LOCK:
        if any(job["state"] in {"queued", "running"} for job in JOBS.values()):
            raise HTTPException(status_code=409, detail="Generowanie już trwa.")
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
            raise HTTPException(status_code=400, detail="Wybrane kwestie nie mają polskiego tekstu.")

        eligible_ids = {line["id"] for line in eligible}
        update_state(lambda current: {
            **current,
            "approved_ids": [line_id for line_id in current["approved_ids"] if line_id not in eligible_ids],
        })

        job_id = uuid.uuid4().hex
        JOBS[job_id] = {"id": job_id, "state": "queued", "total": len(eligible), "completed": 0, "failed": 0, "current": None, "errors": []}
        for line in eligible:
            LINE_JOB_STATUS[line["id"]] = "queued"
        threading.Thread(target=run_generation, args=(job_id, eligible), daemon=True).start()
    return {"job_id": job_id, "total": len(eligible)}


@app.get("/api/generation/{job_id}")
def generation_status(job_id: str) -> dict[str, Any]:
    with JOB_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Nie znaleziono zadania.")
        return copy.deepcopy(job)


def load_voxcpm():
    global TTS_MODEL
    with MODEL_LOCK:
        if TTS_MODEL is not None:
            return TTS_MODEL
        os.environ.setdefault("HF_HOME", str(ROOT / ".tools" / "huggingface"))
        import torch
        from voxcpm import VoxCPM

        if not torch.cuda.is_available():
            raise RuntimeError("VoxCPM2 wymaga dostępnego CUDA; nie uruchamiam generowania na CPU.")
        TTS_MODEL = VoxCPM.from_pretrained(
            "openbmb/VoxCPM2",
            load_denoiser=False,
            optimize=False,
            device="cuda",
            local_files_only=True,
        )
        return TTS_MODEL


def run_generation(job_id: str, lines: list[dict[str, Any]]) -> None:
    with JOB_LOCK:
        JOBS[job_id] = {**JOBS[job_id], "state": "running"}
    try:
        with GENERATION_LOCK:
            model = load_voxcpm()
            import soundfile as soundfile

            for index, line in enumerate(lines, start=1):
                with JOB_LOCK:
                    JOBS[job_id] = {**JOBS[job_id], "current": line["id"]}
                    LINE_JOB_STATUS[line["id"]] = "generating"
                try:
                    profile, reference_path, _ = profile_reference(line["speaker_id"])
                    if not reference_path:
                        raise RuntimeError("Brak próbki głosu dla tej postaci.")
                    audio = model.generate(**generation_options(line["polish_text"], profile or {}, reference_path))
                    destination = generated_path(line)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    temporary = destination.with_name(destination.stem + ".tmp.wav")
                    soundfile.write(temporary, audio, model.tts_model.sample_rate, subtype="PCM_16", format="WAV")
                    temporary.replace(destination)
                    marker = audio_text_marker_path(line)
                    marker_temporary = marker.with_suffix(".tmp.json")
                    marker_temporary.write_text(json.dumps({"text_sha256": text_hash(line["polish_text"])}), encoding="utf-8")
                    marker_temporary.replace(marker)
                    LINE_JOB_STATUS[line["id"]] = "generated"
                    with JOB_LOCK:
                        JOBS[job_id] = {**JOBS[job_id], "completed": index}
                except Exception as error:
                    LINE_JOB_STATUS[line["id"]] = "error"
                    with JOB_LOCK:
                        errors = [*JOBS[job_id]["errors"], {"line_id": line["id"], "message": str(error)}]
                        JOBS[job_id] = {**JOBS[job_id], "failed": JOBS[job_id]["failed"] + 1, "completed": index, "errors": errors[-50:]}
        with JOB_LOCK:
            state = "completed_with_errors" if JOBS[job_id]["failed"] else "completed"
            JOBS[job_id] = {**JOBS[job_id], "state": state, "current": None}
    except Exception as error:
        with JOB_LOCK:
            for line in lines:
                LINE_JOB_STATUS[line["id"]] = "error"
            JOBS[job_id] = {**JOBS[job_id], "state": "failed", "current": None, "errors": [{"message": str(error)}]}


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


@app.get("/api/media/generated/{line_id}")
def generated_audio(line_id: str, request: Request) -> StreamingResponse:
    line = LINE_BY_ID.get(line_id)
    if not line:
        raise HTTPException(status_code=404, detail="Nie znaleziono kwestii.")
    path = active_audio(line, state_snapshot())
    if not path:
        raise HTTPException(status_code=404, detail="Polskie nagranie nie zostało jeszcze wygenerowane.")
    return audio_response(path, "audio/wav", request)


@app.get("/api/media/voice/{speaker_id}")
def voice_audio(speaker_id: str, request: Request) -> StreamingResponse:
    if speaker_id not in CHARACTER_BY_ID:
        raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
    _, path, _ = profile_reference(speaker_id)
    if not path:
        raise HTTPException(status_code=404, detail="Postać nie ma próbki referencyjnej.")
    if path.suffix.lower() == ".wav":
        with path.open("rb") as handle:
            signature = handle.read(4)
    else:
        signature = b""
    media_type = "audio/ogg" if path.suffix.lower() == ".ogg" or signature == b"OggS" else "audio/wav"
    if path.suffix.lower() == ".flac":
        media_type = "audio/flac"
    return audio_response(path, media_type, request)
