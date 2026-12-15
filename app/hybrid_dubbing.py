"""Local transcription and editable segment proposals for hybrid game dubbing."""

from __future__ import annotations

import difflib
import hashlib
import io
import json
import math
import os
import re
import unicodedata
import uuid
from pathlib import Path
from typing import Any, Callable

ASR_SAMPLE_RATE = 16_000
MAX_SOURCE_AUDIO_BYTES = 16 * 1024 * 1024
MAX_CANDIDATE_DURATION_SECONDS = 120
MAX_SEGMENTS_PER_LINE = 40
MAX_AI_SEGMENTS_PER_LINE = 20
MAX_QUEUE_FILE_BYTES = 8 * 1024 * 1024
MAX_QUEUE_JOBS = 30
MAX_QUEUE_ITEMS = 250
MODEL_REQUIRED_FILES = ("config.json", "generation_config.json", "preprocessor_config.json")
WORD_PATTERN = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
QUOTE_PAIRS = {'"': '"', "„": "”", "“": "”", "«": "»"}


class LocalModelUnavailable(RuntimeError):
    """The configured local ASR model is not installed completely."""


def source_fingerprint(audio_bytes: bytes, target_text: str, model_id: str) -> str:
    digest = hashlib.sha256()
    for value in (audio_bytes, target_text.encode("utf-8"), model_id.encode("utf-8")):
        digest.update(len(value).to_bytes(8, "big"))
        digest.update(value)
    return digest.hexdigest()


def read_transcriptions(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema_version": 2, "items": {}}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError("Nie można bezpiecznie wczytać lokalnych danych dubbingu: " + str(path)) from error
    if not isinstance(value, dict) or value.get("schema_version") not in {1, 2} or not isinstance(value.get("items"), dict):
        raise RuntimeError("Nieprawidłowy format lokalnych danych dubbingu: " + str(path))
    return {**value, "schema_version": 2}


def write_transcriptions(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        payload = {**data, "schema_version": 2}
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read_queue(path: Path, valid_line_ids: set[str]) -> dict[str, Any]:
    if not path.exists():
        return {"schema_version": 1, "jobs": {}}
    try:
        if path.stat().st_size > MAX_QUEUE_FILE_BYTES:
            raise RuntimeError("Lokalna kolejka dubbingu hybrydowego przekracza dozwolony rozmiar.")
        value = json.loads(path.read_text(encoding="utf-8"))
    except RuntimeError:
        raise
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError("Nie można bezpiecznie wczytać kolejki dubbingu hybrydowego: " + str(path)) from error
    jobs = value.get("jobs") if isinstance(value, dict) else None
    if not isinstance(value, dict) or value.get("schema_version") != 1 or not isinstance(jobs, dict):
        raise RuntimeError("Nieprawidłowy format kolejki dubbingu hybrydowego: " + str(path))
    safe_jobs = {}
    ordered_jobs = sorted(
        jobs.items(),
        key=lambda pair: pair[1].get("state") in ("queued", "running", "cancelling")
        if isinstance(pair[1], dict) else False,
        reverse=True,
    )
    for job_id, job in ordered_jobs[:MAX_QUEUE_JOBS]:
        if not re.fullmatch(r"[0-9a-f]{32}", str(job_id)) or not isinstance(job, dict):
            continue
        items = job.get("items")
        if job.get("operation") not in {"transcribe", "compose"} or not isinstance(items, list) or not 1 <= len(items) <= MAX_QUEUE_ITEMS:
            continue
        safe_items = []
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("line_id"), str) or item["line_id"] not in valid_line_ids:
                continue
            item_state = item.get("state")
            if item_state not in ("queued", "running", "completed", "failed", "skipped", "cancelled", "interrupted"):
                item_state = "queued"
            item_percent = item.get("percent", 0)
            item_percent = min(100, max(0, int(item_percent))) if _is_finite_number(item_percent) else 0
            safe_items.append({
                "line_id": item["line_id"],
                "strref": int(item["strref"]) if isinstance(item.get("strref"), int) else 0,
                "state": item_state,
                "stage": str(item.get("stage", ""))[:80],
                "message": str(item.get("message", ""))[:500],
                "error": str(item.get("error", ""))[:1000],
                "percent": item_percent,
            })
        if safe_items:
            job_state = job.get("state")
            if job_state not in ("queued", "running", "cancelling", "completed", "partial", "failed", "cancelled", "interrupted"):
                job_state = "interrupted"
            percent = job.get("percent", 0)
            percent = min(100, max(0, int(percent))) if _is_finite_number(percent) else 0
            created_at = job.get("created_at", 0)
            updated_at = job.get("updated_at", 0)
            created_at = _finite_float(created_at)
            updated_at = _finite_float(updated_at)
            safe_jobs[job_id] = {
                "id": job_id, "operation": job["operation"], "state": job_state,
                "stage": str(job.get("stage", ""))[:80], "message": str(job.get("message", ""))[:500],
                "items": safe_items, "total": len(safe_items),
                "completed": sum(item["state"] == "completed" for item in safe_items),
                "failed": sum(item["state"] == "failed" for item in safe_items),
                "skipped": sum(item["state"] == "skipped" for item in safe_items),
                "percent": percent, "created_at": created_at, "updated_at": updated_at,
                "current_line_id": job.get("current_line_id") if isinstance(job.get("current_line_id"), str) else None,
                "current_item": job.get("current_item") if isinstance(job.get("current_item"), int) else None,
                "cancel_requested": bool(job.get("cancel_requested", False)),
                "cancel_current_requested": bool(job.get("cancel_current_requested", False)),
            }
    return {"schema_version": 1, "jobs": safe_jobs}


def _is_finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _finite_float(value: Any) -> float:
    if not _is_finite_number(value):
        return 0.0
    try:
        return float(value)
    except OverflowError:
        return 0.0


def write_queue(path: Path, data: dict[str, Any]) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        persisted = {**data, "schema_version": 1, "jobs": dict(data.get("jobs", {}))}
        payload = json.dumps(persisted, ensure_ascii=False, indent=2).encode("utf-8")
        terminal_states = {"completed", "partial", "failed", "cancelled", "interrupted"}
        terminal_jobs = sorted(
            (
                (job_id, job) for job_id, job in persisted["jobs"].items()
                if isinstance(job, dict) and job.get("state") in terminal_states
            ),
            key=lambda entry: _finite_float(entry[1].get("updated_at", 0)),
        )
        while len(payload) > MAX_QUEUE_FILE_BYTES and terminal_jobs:
            job_id, _ = terminal_jobs.pop(0)
            persisted = {**persisted, "jobs": {key: value for key, value in persisted["jobs"].items() if key != job_id}}
            payload = json.dumps(persisted, ensure_ascii=False, indent=2).encode("utf-8")
        if len(payload) > MAX_QUEUE_FILE_BYTES:
            raise RuntimeError("Lokalna kolejka dubbingu hybrydowego przekracza dozwolony rozmiar i nie została zmieniona.")
        with temporary.open("wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        return persisted
    finally:
        temporary.unlink(missing_ok=True)


def compose_candidate_wav(
    source_wav: bytes,
    segments: list[dict[str, Any]],
    generated_audio: dict[int, tuple[np.ndarray, int]],
) -> bytes:
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly

    source, sample_rate = sf.read(io.BytesIO(source_wav), dtype="float32", always_2d=True)
    if source.shape[1] > 1:
        source = source.mean(axis=1, keepdims=True)
    source_mono = source[:, 0]
    output_parts = []
    pause = np.zeros(round(sample_rate * 0.08), dtype=np.float32)
    total_samples = 0
    for index, segment in enumerate(segments):
        if segment["source"] == "game":
            start = max(0, round(segment["start"] * sample_rate))
            end = min(len(source_mono), round(segment["end"] * sample_rate))
            part = source_mono[start:end]
        else:
            audio, generated_rate = generated_audio[index]
            part = np.asarray(audio, dtype=np.float32).reshape(-1)
            if generated_rate != sample_rate:
                divisor = math.gcd(int(generated_rate), int(sample_rate))
                part = resample_poly(part, sample_rate // divisor, generated_rate // divisor).astype(np.float32)
        if part.size == 0 or not np.isfinite(part).all():
            raise ValueError("Nie udało się przygotować jednego z fragmentów hybrydowego audio.")
        total_samples += part.size + (len(pause) if index < len(segments) - 1 else 0)
        if total_samples > sample_rate * MAX_CANDIDATE_DURATION_SECONDS:
            raise ValueError("Złożone audio przekracza limit 120 sekund.")
        output_parts.append(np.clip(part, -1.0, 1.0))
        if index < len(segments) - 1:
            output_parts.append(pause)
    if not output_parts:
        raise ValueError("Nie ma fragmentów do złożenia.")
    output = np.concatenate(output_parts).astype(np.float32)
    buffer = io.BytesIO()
    sf.write(buffer, output, sample_rate, format="WAV", subtype="PCM_16")
    return buffer.getvalue()


def model_directory_status(model_path: Path) -> dict[str, Any]:
    path = model_path.expanduser().resolve()
    if not path.is_dir():
        return {"ready": False, "reason": "missing", "path": str(path)}
    files = {item.name for item in path.iterdir() if item.is_file()}
    tokenizer_present = bool({"tokenizer.json", "vocab.json", "tokenizer_config.json"} & files)
    weight_files = {name for name in files if name.endswith(".safetensors")}
    index_name = "model.safetensors.index.json"
    index_present = index_name in files
    index_valid = False
    if index_present:
        try:
            index_data = json.loads((path / index_name).read_text(encoding="utf-8"))
            shards = set(index_data.get("weight_map", {}).values()) if isinstance(index_data, dict) else set()
            index_valid = bool(shards) and all(
                isinstance(shard, str) and Path(shard).name == shard and shard in weight_files
                for shard in shards
            )
        except (OSError, json.JSONDecodeError, AttributeError):
            index_valid = False
    weights_present = bool(weight_files) and (not index_present or index_valid)
    missing = [name for name in MODEL_REQUIRED_FILES if name not in files]
    if not tokenizer_present:
        missing.append("tokenizer files")
    if not weights_present:
        missing.append("valid safetensors model weights")
    return {"ready": not missing, "reason": "missing_files" if missing else None, "path": str(path), "missing": missing}


def _normalize_word(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return "".join(character for character in normalized if character.isalnum())


def _quoted_roles(text: str, speaker_id: str) -> list[tuple[int, int, str, str | None]]:
    spans: list[tuple[int, int, str, str | None]] = []
    cursor = 0
    while cursor < len(text):
        openings = [(text.find(mark, cursor), mark) for mark in QUOTE_PAIRS if text.find(mark, cursor) >= 0]
        if not openings:
            if cursor < len(text):
                spans.append((cursor, len(text), "narrator", None))
            break
        opening_index, opening_mark = min(openings, key=lambda item: item[0])
        if opening_index > cursor:
            spans.append((cursor, opening_index, "narrator", None))
        content_start = opening_index + len(opening_mark)
        closing_index = text.find(QUOTE_PAIRS[opening_mark], content_start)
        if closing_index < 0:
            spans.append((content_start, len(text), "character", speaker_id))
            break
        spans.append((content_start, closing_index, "character", speaker_id))
        cursor = closing_index + len(QUOTE_PAIRS[opening_mark])
    return spans or [(0, len(text), "character", speaker_id)]


def _target_words(text: str, speaker_id: str) -> list[dict[str, Any]]:
    role_spans = _quoted_roles(text, speaker_id)
    words = []
    for match in WORD_PATTERN.finditer(text):
        role, owner = next(
            ((role, owner) for start, end, role, owner in role_spans if start <= match.start() < end),
            ("character", speaker_id),
        )
        words.append({"text": match.group(), "start": match.start(), "end": match.end(), "normalized": _normalize_word(match.group()), "role": role, "speaker_id": owner or "narrator"})
    return words


def segments_match_target(segments: list[dict[str, Any]], target_text: str) -> bool:
    expected = [_normalize_word(match.group()) for match in WORD_PATTERN.finditer(target_text)]
    supplied = [_normalize_word(match.group()) for segment in segments for match in WORD_PATTERN.finditer(segment["text"])]
    return expected == supplied


def _segment_text(text: str, words: list[dict[str, Any]], start: int, end: int) -> str:
    end_offset = words[end]["start"] if end < len(words) else len(text)
    return text[words[start]["start"]:end_offset].strip().rstrip("”»\"").rstrip()


def propose_hybrid_segments(
    target_text: str,
    asr_words: list[dict[str, Any]],
    *,
    speaker_id: str,
) -> dict[str, Any]:
    """Propose exact word matches; all unmatched target words remain AI candidates."""
    target_words = _target_words(target_text, speaker_id)
    recognized = [
        {**word, "normalized": _normalize_word(str(word.get("text", "")))}
        for word in asr_words
        if _normalize_word(str(word.get("text", "")))
    ]
    matcher = difflib.SequenceMatcher(
        None,
        [word["normalized"] for word in target_words],
        [word["normalized"] for word in recognized],
        autojunk=False,
    )
    matches = {target_index: recognized_index for block in matcher.get_matching_blocks() for target_index, recognized_index in zip(range(block.a, block.a + block.size), range(block.b, block.b + block.size))}
    unmatched_source_words = [
        {key: word.get(key) for key in ("text", "start", "end")}
        for operation, _, _, source_start, source_end in matcher.get_opcodes()
        if operation in {"insert", "replace"}
        for word in recognized[source_start:source_end]
    ]
    segments: list[dict[str, Any]] = []
    cursor = 0
    while cursor < len(target_words):
        target_word = target_words[cursor]
        source_index = matches.get(cursor)
        source = "game" if source_index is not None else "ai"
        last = cursor + 1
        while last < len(target_words):
            next_source_index = matches.get(last)
            same_source = ("game" if next_source_index is not None else "ai") == source
            same_owner = target_words[last]["role"] == target_word["role"] and target_words[last]["speaker_id"] == target_word["speaker_id"]
            consecutive = source != "game" or next_source_index == matches[last - 1] + 1
            if not (same_source and same_owner and consecutive):
                break
            last += 1
        segment: dict[str, Any] = {
            "source": source,
            "text": _segment_text(target_text, target_words, cursor, last),
            "start": recognized[source_index].get("start") if source_index is not None else None,
            "end": recognized[matches[last - 1]].get("end") if source_index is not None else None,
            "speaker_id": target_word["speaker_id"],
            "role": target_word["role"],
        }
        segments.append(segment)
        cursor = last
    matched_count = len(matches)
    return {
        "segments": segments,
        "match_ratio": matched_count / len(target_words) if target_words else 0.0,
        "matched_words": matched_count,
        "target_words": len(target_words),
        "unmatched_source_words": unmatched_source_words,
        "unmatched_source_words_acknowledged": False,
    }


def validate_hybrid_segments(segments: Any, *, duration: float) -> list[dict[str, Any]] | None:
    if not isinstance(segments, list) or not segments or len(segments) > MAX_SEGMENTS_PER_LINE:
        return None
    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0 or duration > 60:
        return None
    validated = []
    last_game_end = 0.0
    for segment in segments:
        if not isinstance(segment, dict) or segment.get("source") not in {"game", "ai"}:
            return None
        text = segment.get("text")
        speaker = segment.get("speaker_id")
        role = segment.get("role")
        if not isinstance(text, str) or not text.strip() or len(text) > 1200:
            return None
        if not isinstance(speaker, str) or len(speaker) > 100 or role not in {"narrator", "character"}:
            return None
        if segment["source"] == "game":
            start, end = segment.get("start"), segment.get("end")
            if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in (start, end)):
                return None
            if start < last_game_end or start < 0 or end <= start or end > duration:
                return None
            last_game_end = float(end)
            validated.append({"source": "game", "text": text.strip(), "start": float(start), "end": float(end), "speaker_id": speaker, "role": role})
            continue
        if segment.get("start") is not None or segment.get("end") is not None:
            return None
        validated.append({"source": "ai", "text": text.strip(), "start": None, "end": None, "speaker_id": speaker, "role": role})
    if sum(segment["source"] == "ai" for segment in validated) > MAX_AI_SEGMENTS_PER_LINE:
        return None
    return validated


class LocalWhisperTranscriber:
    """Run Transformers Whisper only from a complete, explicitly local model folder."""

    def __init__(self, model_path: Path, pipeline_factory: Callable[..., Any] | None = None):
        self.model_path = model_path.expanduser().resolve()
        self.pipeline_factory = pipeline_factory
        self._torch_module = None
        self._pipeline: Callable[..., Any] | None = None

    def transcribe(
        self,
        wav_bytes: bytes,
        progress_callback: Callable[[str], None] | None = None,
        language: str = "pl",
    ) -> dict[str, Any]:
        import numpy as np
        import soundfile as sf

        status = model_directory_status(self.model_path)
        if not status["ready"]:
            raise LocalModelUnavailable("Brakuje lokalnego modelu ASR. Umieść kompletne wagi Whisper w: " + str(self.model_path))
        if not wav_bytes or len(wav_bytes) > MAX_SOURCE_AUDIO_BYTES:
            raise ValueError("Nieprawidłowy rozmiar nagrania do transkrypcji.")
        samples, sample_rate = sf.read(io.BytesIO(wav_bytes), dtype="float32", always_2d=True)
        mono = np.asarray(samples.mean(axis=1), dtype=np.float32)
        if mono.size == 0 or not np.isfinite(mono).all():
            raise ValueError("Nagranie nie zawiera poprawnego audio.")
        if sample_rate != ASR_SAMPLE_RATE:
            from scipy.signal import resample_poly

            divisor = math.gcd(int(sample_rate), ASR_SAMPLE_RATE)
            mono = resample_poly(mono, ASR_SAMPLE_RATE // divisor, int(sample_rate) // divisor).astype(np.float32)
        if progress_callback and self._pipeline is None:
            progress_callback("loading_model")
        asr_pipeline = self._pipeline or self._load_pipeline()
        self._pipeline = asr_pipeline
        if progress_callback:
            progress_callback("recognizing")
        try:
            result = asr_pipeline(
                {"raw": mono, "sampling_rate": ASR_SAMPLE_RATE},
                return_timestamps="word",
                generate_kwargs={"language": "polish" if language == "pl" else language, "task": "transcribe"},
            )
        finally:
            asr_pipeline = None
        chunks = result.get("chunks", []) if isinstance(result, dict) else []
        words = []
        for chunk in chunks:
            timestamp = chunk.get("timestamp")
            if not isinstance(timestamp, (tuple, list)) or len(timestamp) != 2 or timestamp[0] is None or timestamp[1] is None:
                continue
            word_text = str(chunk.get("text", "")).strip()
            if word_text:
                words.append({"text": word_text, "start": float(timestamp[0]), "end": float(timestamp[1]), "confidence": None})
        return {"text": str(result.get("text", "")).strip(), "words": words, "language": language, "timestamp_method": "whisper-dtw"}

    def close(self) -> None:
        """Release the cached local model after a transcription batch."""
        self._pipeline = None
        import gc

        gc.collect()
        if self._torch_module is not None and self._torch_module.cuda.is_available():
            self._torch_module.cuda.empty_cache()

    def load(self) -> None:
        """Load the local pipeline once so the runtime can retain it between lines."""
        if self._pipeline is None:
            if not model_directory_status(self.model_path)["ready"]:
                raise LocalModelUnavailable("Brakuje wymaganych plików lokalnego modelu Whisper.")
            self._pipeline = self._load_pipeline()

    def _load_pipeline(self) -> Callable[..., Any]:
        if self.pipeline_factory:
            return self.pipeline_factory(self.model_path)
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        import torch
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor, pipeline

        self._torch_module = torch
        use_cuda = torch.cuda.is_available()
        dtype = torch.float16 if use_cuda else torch.float32
        model = AutoModelForSpeechSeq2Seq.from_pretrained(
            str(self.model_path), local_files_only=True, torch_dtype=dtype, low_cpu_mem_usage=True,
            use_safetensors=True,
        )
        processor = AutoProcessor.from_pretrained(str(self.model_path), local_files_only=True)
        return pipeline(
            "automatic-speech-recognition", model=model, tokenizer=processor.tokenizer,
            feature_extractor=processor.feature_extractor, device=0 if use_cuda else -1, torch_dtype=dtype,
        )
