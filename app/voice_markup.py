"""Small, validated inline performance markers for synthesized dialogue."""

from __future__ import annotations

import re
from typing import Any


INLINE_VOICE_STYLES = {
    "szept": "Speak this span in a quiet whisper, keeping every Polish word clear.",
    "syk": "Use a restrained, breathy hissing delivery while keeping every Polish word clear.",
    "krzyk": "Speak this span with strong projection, without distorting the words.",
    "spokojnie": "Speak this span calmly, with a measured and even delivery.",
    "stanowczo": "Speak this span with firm, deliberate emphasis, without shouting.",
    "radośnie": "Speak this span with warm, restrained happiness.",
    "smutno": "Speak this span with restrained sadness and clear pronunciation.",
    "gniewnie": "Speak this span with controlled anger and firm emphasis.",
    "przestraszenie": "Speak this span with apprehension and slight tension.",
    "ironicznie": "Speak this span with subtle, dry irony.",
    "czule": "Speak this span with gentle, affectionate warmth.",
    "ciekawie": "Speak this span with natural curiosity and a light upward inflection.",
    "niechętnie": "Speak this span with reluctance, without contempt or unclear diction.",
    "obrzydliwie": "Speak this span with restrained disgust, keeping the words clear.",
    "drżąco": "Speak this span with a slight vocal tremble, without caricature.",
    "płaczliwie": "Speak this span with restrained tears in the voice, without adding sobs.",
    "rozbawienie": "Speak this span with a light smile or chuckle in the voice, without adding words.",
    "wolno": "Speak this span at a slightly slower, deliberate pace.",
    "szybko": "Speak this span at a brisk but clearly intelligible pace.",
}
INLINE_TAG_PATTERN = re.compile(r"<(\/?)((?:" + "|".join(map(re.escape, INLINE_VOICE_STYLES)) + r"))>", re.IGNORECASE)
UNKNOWN_TAG_PATTERN = re.compile(r"</?[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż_][^<>]*>")
# Game action tags inside these non-spoken notes are not voice markup.
GAME_NOTE_PATTERN = re.compile(r"\s*\^NNOTE:.*?(?:\^-|$)", re.IGNORECASE | re.DOTALL)


def parse_inline_voice_styles(text: str) -> list[dict[str, Any]]:
    """Split text by paired style tags. Nested and malformed tags are rejected."""
    game_notes = tuple(GAME_NOTE_PATTERN.finditer(text))
    for candidate in UNKNOWN_TAG_PATTERN.finditer(text):
        if _is_inside_game_note(candidate.start(), game_notes):
            continue
        if not INLINE_TAG_PATTERN.fullmatch(candidate.group()):
            raise ValueError(f"Nieznany znacznik wykonania: {candidate.group()}.")
    spans: list[dict[str, Any]] = []
    cursor = 0
    active_style: str | None = None
    for match in INLINE_TAG_PATTERN.finditer(text):
        if _is_inside_game_note(match.start(), game_notes):
            continue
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


def _is_inside_game_note(position: int, game_notes: tuple[re.Match[str], ...]) -> bool:
    return any(note.start() <= position < note.end() for note in game_notes)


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
