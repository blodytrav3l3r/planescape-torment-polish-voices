"""Text segmentation for narrator and character speech routing."""

from __future__ import annotations

from typing import Any


QUOTE_PAIRS = {'"': '"', "„": "”", "“": "”", "«": "»"}


def split_voice_segments(text: str, speaker_id: str) -> list[dict[str, Any]]:
    """Route quoted spans to the mapped character and all remaining prose to narration."""
    if not text.strip():
        return []
    if not any(mark in text for mark in QUOTE_PAIRS):
        return [{"role": "narrator", "text": text.strip()}]

    segments: list[dict[str, Any]] = []
    cursor = 0
    while cursor < len(text):
        opening_index, opening_mark = _next_opening_quote(text, cursor)
        if opening_index < 0:
            _append_segment(segments, "narrator", text[cursor:])
            break
        _append_segment(segments, "narrator", text[cursor:opening_index])
        content_start = opening_index + len(opening_mark)
        closing_mark = QUOTE_PAIRS[opening_mark]
        closing_index = text.find(closing_mark, content_start)
        if closing_index < 0:
            _append_segment(segments, "character", text[content_start:], speaker_id)
            break
        _append_segment(segments, "character", text[content_start:closing_index], speaker_id)
        cursor = closing_index + len(closing_mark)
    return segments


def _next_opening_quote(text: str, start: int) -> tuple[int, str]:
    matches = ((index, mark) for mark in QUOTE_PAIRS for index in [text.find(mark, start)] if index >= 0)
    return min(matches, default=(-1, ""), key=lambda item: item[0])


def _append_segment(segments: list[dict[str, Any]], role: str, text: str, speaker_id: str | None = None) -> None:
    cleaned = text.strip()
    if not cleaned:
        return
    if not any(character.isalnum() for character in cleaned):
        if segments:
            segments[-1] = {**segments[-1], "text": segments[-1]["text"] + cleaned}
        return
    last_segment = segments[-1] if segments else None
    if last_segment and last_segment["role"] == role and last_segment.get("speaker_id") == speaker_id:
        segments[-1] = {**last_segment, "text": f"{last_segment['text']} {cleaned}".strip()}
        return
    segment: dict[str, Any] = {"role": role, "text": cleaned}
    if speaker_id is not None:
        segment["speaker_id"] = speaker_id
    segments.append(segment)
