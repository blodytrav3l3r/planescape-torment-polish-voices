"""Conservative, default-approved acting cues inferred from nearby EN narration."""

from __future__ import annotations

import re
from typing import Any

from app.voice_segments import split_voice_segments


_CUE_RULES = (
    ("whisper", re.compile(r"\b(?:whispers?|whispered|whispering|murmurs?|murmured|murmuring|mutters?|muttered|muttering)\b", re.I)),
    ("raised", re.compile(r"\b(?:shouts?|shouted|shouting|yells?|yelled|yelling|screams?|screamed|screaming)\b", re.I)),
    ("hiss", re.compile(r"\b(?:hisses?|hissed|hissing)\b", re.I)),
)
_CUE_DETAILS = {
    "whisper": {
        "label": "Szept w narracji EN",
        "intent": "neutral",
        "delivery": "whisper",
        "custom_instruction": "",
    },
    "raised": {
        "label": "Podniesiony głos w narracji EN",
        "intent": "neutral",
        "delivery": "raised",
        "custom_instruction": "",
    },
    "hiss": {
        "label": "Syczący głos w narracji EN",
        "intent": "neutral",
        "delivery": "neutral",
        "custom_instruction": "Use a restrained, breathy hissing delivery while keeping every Polish word clear.",
    },
}


def acting_cues_for_segments(
    english_text: str,
    polish_segments: list[dict[str, Any]],
    speaker_id: str,
) -> list[dict[str, str] | None]:
    english_segments = split_voice_segments(english_text, speaker_id)
    if len(english_segments) != len(polish_segments):
        return [None for _ in polish_segments]
    if any(source["role"] != target["role"] for source, target in zip(english_segments, polish_segments)):
        return [None for _ in polish_segments]
    cues = []
    for index, segment in enumerate(english_segments):
        if segment["role"] != "character":
            cues.append(None)
            continue
        nearby_context = " ".join(filter(None, (
            _nearest_clause(english_segments[index - 1]["text"], from_end=True)
            if index > 0 and english_segments[index - 1]["role"] == "narrator" else "",
            _nearest_clause(english_segments[index + 1]["text"], from_end=False)
            if index + 1 < len(english_segments) and english_segments[index + 1]["role"] == "narrator" else "",
        )))
        cues.append(_cue_for_context(nearby_context))
    return cues


def _nearest_clause(text: str, *, from_end: bool) -> str:
    clauses = [clause.strip() for clause in re.split(r"[.!?;:]", text) if clause.strip()]
    if not clauses:
        return ""
    return clauses[-1] if from_end else clauses[0]


def _cue_for_context(text: str) -> dict[str, str] | None:
    for cue_name, pattern in _CUE_RULES:
        match = pattern.search(text)
        if not match:
            continue
        prefix = text[max(0, match.start() - 20) : match.start()]
        if re.search(
            r"\b(?:not|never|without|(?:is|are|was|were|does|did)n['’]t|does not|did not|no longer)\s*$",
            prefix,
            re.I,
        ):
            continue
        return dict(_CUE_DETAILS[cue_name])
    return None
