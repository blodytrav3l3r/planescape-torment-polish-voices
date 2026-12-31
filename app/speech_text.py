"""Text cleanup and voice direction helpers shared by TTS engines."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.voice_markup import GAME_NOTE_PATTERN

OMNIVOICE_NONVERBAL_TAGS = {
    "laughter", "sigh", "confirmation-en", "question-en", "question-ah", "question-oh",
    "question-ei", "question-yi", "surprise-ah", "surprise-oh", "surprise-wa", "surprise-yo",
    "dissatisfaction-hnn",
}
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
    return f"({voice_instruction(controls)}){text}"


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
