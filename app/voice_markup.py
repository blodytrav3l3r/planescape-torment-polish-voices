"""Small, validated inline performance markers for synthesized dialogue."""

from __future__ import annotations

import re
from typing import Any


INLINE_VOICE_STYLES = {
    "szept": "Speak this span in a quiet whisper, keeping every Polish word clear.",
    "krzyk": "Speak this span with strong projection, without distorting the words.",
    "spokojnie": "Speak this span calmly, with a measured and even delivery.",
    "radośnie": "Speak this span with warm, restrained happiness.",
    "smutno": "Speak this span with restrained sadness and clear pronunciation.",
    "gniewnie": "Speak this span with controlled anger and firm emphasis.",
    "przestraszenie": "Speak this span with apprehension and slight tension.",
    "ironicznie": "Speak this span with subtle, dry irony.",
}
INLINE_TAG_PATTERN = re.compile(r"<(\/?)((?:" + "|".join(map(re.escape, INLINE_VOICE_STYLES)) + r"))>", re.IGNORECASE)


def parse_inline_voice_styles(text: str) -> list[dict[str, Any]]:
    """Split text by paired style tags. Nested and malformed tags are rejected."""
    spans: list[dict[str, Any]] = []
    cursor = 0
    active_style: str | None = None
    for match in INLINE_TAG_PATTERN.finditer(text):
        is_closing, raw_style = match.groups()
        style = raw_style.casefold()
        if is_closing:
            if active_style != style:
                raise ValueError(f"Nieprawidłowe zamknięcie znacznika <{style}>.")
            styled_text = text[cursor : match.start()]
            if not styled_text.strip():
                raise ValueError(f"Fragment w znaczniku <{style}> nie może być pusty.")
            _append_span(spans, styled_text, active_style)
            active_style = None
        else:
            if active_style is not None:
                raise ValueError("Nie można zagnieżdżać znaczników wykonania.")
            _append_span(spans, text[cursor : match.start()], None)
            active_style = style
        cursor = match.end()
    if active_style is not None:
        raise ValueError(f"Brakuje zamknięcia znacznika </{active_style}>.")
    _append_span(spans, text[cursor:], None)
    return spans or [{"text": text, "style": None}]


def _append_span(spans: list[dict[str, Any]], text: str, style: str | None) -> None:
    if not text:
        return
    if not any(character.isalnum() for character in text) and spans:
        previous = spans[-1]
        spans[-1] = {**previous, "text": previous["text"] + text}
        return
    spans.append({"text": text, "style": style})


def strip_inline_voice_styles(text: str) -> str:
    return "".join(span["text"] for span in parse_inline_voice_styles(text))


def has_inline_voice_styles(text: str) -> bool:
    return any(match.group(1) == "" for match in INLINE_TAG_PATTERN.finditer(text))
