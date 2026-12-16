"""Conservative, default-approved acting cues inferred from nearby EN narration."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from app.voice_segments import split_voice_segments


_INTENT_RULES = (
    ("afraid", re.compile(r"\b(?:afraid|frightened|terrified|fearful|anxiously|nervously)\b", re.I)),
    ("sad", re.compile(r"\b(?:sad|sadly|sorrowful|heartbroken|mournful|grief[- ]stricken)\b", re.I)),
    ("angry", re.compile(r"\b(?:angry|angrily|furious|enraged|irritated|wrathful)\b", re.I)),
    ("ironic", re.compile(r"\b(?:sarcastic(?:ally)?|mocking(?:ly)?|ironically|dryly ironic)\b", re.I)),
    ("tender", re.compile(r"\b(?:tenderly|lovingly|affectionately|fondly)\b", re.I)),
    ("reluctant", re.compile(r"\b(?:reluctantly|unwillingly|hesitantly)\b", re.I)),
    ("disgusted", re.compile(r"\b(?:disgusted|disgustedly|repulsed|with revulsion)\b", re.I)),
    ("curious", re.compile(r"\b(?:curiously|inquisitively)\b", re.I)),
    ("determined", re.compile(r"\b(?:resolutely|defiantly|with determination)\b", re.I)),
    ("happy", re.compile(r"\b(?:happily|delighted|joyfully|cheerfully|excitedly)\b", re.I)),
)
_DELIVERY_RULES = (
    ("hiss", re.compile(r"\b(?:hisses?|hissed|hissing)\b", re.I)),
    ("whisper", re.compile(r"\b(?:whispers?|whispered|whispering|murmurs?|murmured|murmuring|mutters?|muttered|muttering)\b", re.I)),
    ("raised", re.compile(r"\b(?:shouts?|shouted|shouting|yells?|yelled|yelling|screams?|screamed|screaming|roars?|roared|roaring)\b", re.I)),
    ("crying", re.compile(r"\b(?:sobs?|sobbed|sobbing|voice breaks|voice breaking)\b", re.I)),
    ("laughing", re.compile(r"\b(?:laughs? through|chuckles? through|laughing as .* speaks?)\b", re.I)),
    ("trembling", re.compile(r"\b(?:trembling voice|voice trembles?|voice is shaking|voice shakes)\b", re.I)),
    ("breathy", re.compile(r"\b(?:breathlessly|breathless voice|voice is breathless)\b", re.I)),
    ("slow", re.compile(r"\b(?:speaks? slowly|slowly says|drawls?)\b", re.I)),
    ("quick", re.compile(r"\b(?:speaks? quickly|quickly says|rapidly says)\b", re.I)),
    ("calm", re.compile(r"\b(?:calmly|serenely|even[- ]voiced)\b", re.I)),
    ("firm", re.compile(r"\b(?:firmly|with emphasis|emphatically)\b", re.I)),
)
_ACTING_CUE_CANDIDATE_PATTERN = re.compile(
    "|".join(f"(?:{pattern.pattern})" for _, pattern in (*_INTENT_RULES, *_DELIVERY_RULES)),
    re.I,
)
_NEGATION_PATTERN = re.compile(
    r"\b(?:not|never|without|isn['’]t|wasn['’]t|weren['’]t|doesn['’]t|didn['’]t|cannot|can['’]t)\b(?:\s+\w+){0,2}\s*$",
    re.I,
)
_PROPER_NAME_PATTERN = re.compile(r"\b[A-Z][A-Za-z’'-]*\b")


def acting_cues_for_segments(
    english_text: str,
    polish_segments: list[dict[str, Any]],
    speaker_id: str,
    speaker_name: str | None = None,
) -> list[dict[str, str] | None]:
    """Infer only clear cues in narration tied by name to the current speaker."""
    polish_roles = {segment.get("role") for segment in polish_segments}
    if len(polish_roles) < 2:
        return [None for _ in polish_segments]
    target_name = speaker_name or speaker_id.replace("_", " ")
    english_text = english_text or ""
    name_pattern = _speaker_name_pattern(target_name)
    if (
        not _ACTING_CUE_CANDIDATE_PATTERN.search(english_text)
        or name_pattern is None
        or not name_pattern.search(english_text)
    ):
        return [None for _ in polish_segments]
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
        contexts = _nearby_narration(english_segments, index)
        cues.append(_cue_for_contexts(contexts, target_name))
    return cues


def _nearby_narration(segments: list[dict[str, Any]], index: int) -> list[str]:
    previous = segments[index - 1] if index > 0 else None
    following = segments[index + 1] if index + 1 < len(segments) else None
    return [
        context
        for context in (
            _nearest_clause(previous["text"], from_end=True) if previous and previous["role"] == "narrator" else "",
            _nearest_clause(following["text"], from_end=False) if following and following["role"] == "narrator" else "",
        )
        if context
    ]


def _nearest_clause(text: str, *, from_end: bool) -> str:
    clauses = [clause.strip() for clause in re.split(r"[.!?;:]", text) if clause.strip()]
    if not clauses:
        return ""
    return clauses[-1] if from_end else clauses[0]


def _cue_for_contexts(contexts: list[str], speaker_name: str) -> dict[str, str] | None:
    intent = _matching_cue(contexts, _INTENT_RULES, speaker_name)
    delivery = _matching_cue(contexts, _DELIVERY_RULES, speaker_name)
    if not intent and not delivery:
        return None
    return {
        "label": "Automatyczna wskazówka z narracji EN",
        "intent": intent or "neutral",
        "delivery": delivery or "neutral",
        "custom_instruction": "",
    }


def _matching_cue(
    contexts: list[str],
    rules: tuple[tuple[str, re.Pattern[str]], ...],
    speaker_name: str,
) -> str | None:
    for value, pattern in rules:
        if any(_is_attributed_match(context, pattern, speaker_name) for context in contexts):
            return value
    return None


def _is_attributed_match(context: str, pattern: re.Pattern[str], speaker_name: str) -> bool:
    name_pattern = _speaker_name_pattern(speaker_name)
    if name_pattern is None:
        return False
    for match in pattern.finditer(context):
        prefix = context[:match.start()]
        if _NEGATION_PATTERN.search(prefix):
            continue
        speaker_matches = list(name_pattern.finditer(prefix))
        if not speaker_matches:
            continue
        after_speaker = prefix[speaker_matches[-1].end():]
        other_names = [
            name for name in _PROPER_NAME_PATTERN.findall(after_speaker)
            if name.casefold() not in {"i", "he", "she", "they", "you", "the"}
        ]
        if not other_names:
            return True
    return False


@lru_cache(maxsize=256)
def _speaker_name_pattern(speaker_name: str) -> re.Pattern[str] | None:
    name_tokens = [token for token in re.split(r"[\s-]+", speaker_name.strip()) if token]
    if not name_tokens:
        return None
    pattern = r"\b" + r"[\s-]+".join(re.escape(token) for token in name_tokens) + r"\b"
    return re.compile(pattern, re.I)
