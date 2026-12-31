"""Rank local Polish recordings without decoding or copying the audio."""
from functools import lru_cache
from pathlib import Path
import math
import re
import struct
from typing import Any

from app.game_resources import run_native
from app import game_voices

REACTION = re.compile(
    r"\b(krzyk|krzycz|jęk|jęcz|śmier|umier|ran[nay]|obraże|atak|walka|bojow|bitew|"
    r"rzuca czar|rzucanie czar|śmiech|kaszel|kaszl|westchn|stęk|warcz|ból|okrzyk|płacz|wrzask)", re.I)
QUALITY_ORDER = {"good": 0, "unknown": 1, "short": 2, "reaction": 3}
EVIDENCE_ORDER = {"cre": 0, "dlg": 0, "prefix": 1, "unknown": 2}


def durations(root: Path) -> dict[str, float]:
    root = root.resolve()

    def stamp(path: Path) -> tuple[int, int]:
        info = path.stat()
        return info.st_size, info.st_mtime_ns

    return dict(_durations(root, stamp(root / game_voices.ARCHIVE), stamp(root / "chitin.key")))


@lru_cache(maxsize=2)
def _durations(root: Path, archive_stamp: tuple, key_stamp: tuple) -> dict[str, float]:
    native = run_native("voice-durations", root)
    if native is not None:
        if not isinstance(native, dict) or any(
            not isinstance(name, str)
            or isinstance(seconds, bool)
            or not isinstance(seconds, (int, float))
            or not math.isfinite(seconds)
            or seconds < 0
            for name, seconds in native.items()
        ):
            raise RuntimeError("Parser Rust zwrócił nieprawidłowe długości nagrań.")
        return {name: round(float(seconds), 2) for name, seconds in native.items()}

    resources = game_voices._resources(root)
    with (root / game_voices.ARCHIVE).open("rb") as stream:
        header = stream.read(20)
        if len(header) != 20 or header[:8] != b"BIFFV1  ":
            raise ValueError("Nieprawidłowe archiwum głosów.")
        count, _, table = struct.unpack_from("<III", header, 8)

        def duration(index: int) -> float:
            stream.seek(table + index * 16)
            entry = stream.read(16)
            if index >= count or len(entry) != 16:
                raise ValueError("Brak nagrania w archiwum.")
            _, start, size, kind, _ = struct.unpack("<IIIHH", entry)
            stream.seek(start)
            clip = stream.read(28)
            if kind != 4 or size < 28 or len(clip) != 28 or clip[:8] != b"WAVCV1.0":
                return 0
            pcm, channels, bits, rate = struct.unpack_from("<I8xHHH", clip, 8)
            return round(pcm / 44100, 2) if (channels, bits, rate) == (1, 16, 22050) else 0

        return {key: duration(index) for key, index in resources.items()}


def quality(text: str, seconds: float) -> str:
    if REACTION.search(text):
        return "reaction"
    if 0 < seconds < 2:
        return "short"
    if not any(char.isalpha() for char in text) or not 2 <= seconds <= 15:
        return "unknown"
    return "good"


def rank(item: dict[str, Any]) -> tuple:
    quoted = item["text"].strip().startswith(('"', '„', '“')) and item["text"].strip().endswith(('"', '”', '“'))
    return (QUALITY_ORDER[item["quality"]], not quoted, abs(item["duration_seconds"] - 6), item["id"])


def source_order(item: dict) -> tuple:
    return (EVIDENCE_ORDER[item["evidence"] or "unknown"],
            (item["speaker_name"] or "").casefold(), item["id"])


def page(items: list[dict], owners: dict, lengths: dict, speaker: str, scope: str,
         query: str, offset: int, limit: int, owner_name: str = "", source: str = "",
         rating: str = "") -> dict:
    def describe(item: dict) -> dict:
        owner = owners.get(item["id"], {})
        seconds = lengths.get(item["id"], 0)
        return {**item, "speaker_id": owner.get("speaker_id"),
                "speaker_name": owner.get("speaker_name"), "evidence": owner.get("evidence"),
                "duration_seconds": seconds, "quality": quality(item["text"], seconds)}

    def belongs(item: dict, evidence: tuple) -> bool:
        return bool(speaker and item["evidence"] in evidence and item["speaker_id"] == speaker)

    rows = [describe(item) for item in items]
    names = sorted({row["speaker_name"] for row in rows if row["speaker_name"]}, key=str.casefold)
    confirmed = sorted((row for row in rows if belongs(row, ("cre", "dlg"))), key=rank)
    probable = sorted((row for row in rows if belongs(row, ("prefix",))), key=rank)
    best = confirmed[0] if confirmed and confirmed[0]["quality"] == "good" else None
    term = query.strip().casefold()

    def matches(row: dict) -> bool:
        if owner_name and (row["speaker_name"] or "__unknown__") != owner_name:
            return False
        if source and (row["evidence"] or "unknown") != source:
            return False
        if rating and row["quality"] != rating:
            return False
        return any(term in (row[field] or "").casefold() for field in ("id", "text", "speaker_name"))

    groups = {"all": rows, "confirmed": confirmed, "probable": probable}
    filtered = {key: [row for row in group if matches(row)] for key, group in groups.items()}
    result = sorted(filtered[scope], key=source_order) if scope == "all" else filtered[scope]
    return {"total": len(result), "owners": names, "counts": {key: len(group) for key, group in filtered.items()},
            "items": [{**row, "recommended": row is best} for row in result[offset:offset + limit]]}
