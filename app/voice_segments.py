"""Text segmentation for narrator and character speech routing."""

from __future__ import annotations

import re
from typing import Any


QUOTE_PAIRS = {'"': '"', "„": "”", "“": "”", "«": "»"}
SYNTHESIS_CHUNK_CHAR_LIMIT = 360
SENTENCE_ABBREVIATIONS = re.compile(r"(?:\b(?:np|dr|prof|ul|itd|itp|tzn|św|ks|nr|r|godz)|\b[A-ZĄĆĘŁŃÓŚŹŻ])\.$", re.IGNORECASE)
ITALIC_VOICE_MARKUP = re.compile(r"(?P<marker>\*{1,2})(?P<text>[^*\n]+?)(?P=marker)")
VHAILOR_SPEECH_CUE = re.compile(
    r"\b(?:mówi\w*|powiedział\w*|powiedziała\w*|rzekł\w*|odparł\w*|odpowiada\w*|"
    r"zapytał\w*|pyta\w*|szepcze|szepnął\w*|krzyczy|krzyknął\w*|woła\w*|zawołał\w*|"
    r"mamrocze|mruknął\w*|warknął\w*|syczy|oznajmił\w*)\s*[:,—-]?\s*$",
    re.IGNORECASE,
)


def split_text_for_synthesis(text: str, max_chars: int = SYNTHESIS_CHUNK_CHAR_LIMIT) -> list[str]:
    """Split long text at sentence/clause boundaries without fragmenting short lines."""
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []
    if len(normalized) <= max_chars:
        return [normalized]

    raw_sentences = re.split(r"(?<=[.!?])\s+", normalized)
    sentences: list[str] = []
    for sentence in raw_sentences:
        if sentences and SENTENCE_ABBREVIATIONS.search(sentences[-1]):
            sentences[-1] = f"{sentences[-1]} {sentence}"
        else:
            sentences.append(sentence)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        for piece in _split_oversized_sentence(sentence, max_chars):
            candidate = f"{current} {piece}".strip()
            if current and len(candidate) > max_chars:
                chunks.append(current)
                current = piece
            else:
                current = candidate
    if current:
        chunks.append(current)
    if len(chunks) > 1 and len(chunks[-1]) < 80 and len(chunks[-2]) + len(chunks[-1]) + 1 <= max_chars:
        chunks[-2:] = [f"{chunks[-2]} {chunks[-1]}"]
    return chunks


def _split_oversized_sentence(sentence: str, max_chars: int) -> list[str]:
    if len(sentence) <= max_chars:
        return [sentence]
    clauses = re.split(r"(?<=[,;:])\s+", sentence)
    pieces: list[str] = []
    current = ""
    for clause in clauses:
        words = _split_oversized_clause(clause, max_chars)
        for word_chunk in words:
            candidate = f"{current} {word_chunk}".strip()
            if current and len(candidate) > max_chars:
                pieces.append(current)
                current = word_chunk
            else:
                current = candidate
    if current:
        pieces.append(current)
    return pieces


def _split_oversized_clause(clause: str, max_chars: int) -> list[str]:
    if len(clause) <= max_chars:
        return [clause]
    words = clause.split()
    chunks: list[str] = []
    current = ""
    for word in words:
        if len(word) > max_chars and not current:
            # Keep an indivisible token intact instead of creating artificial speech fragments.
            chunks.append(word)
            continue
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > max_chars:
            chunks.append(current)
            current = word
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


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


def prepareVhailorSpeechText(text: str, speakerId: str) -> str:
    """Treat sentence-sized Vhailor italics as speech delimiters for TTS routing."""
    if speakerId != "vhail" or "*" not in text:
        return text

    outerMarkup = ITALIC_VOICE_MARKUP.fullmatch(text)
    if outerMarkup:
        markedText = outerMarkup.group("text")
        if isTitleCasePhrase(markedText):
            return text
        return f'"{markedText}"'

    if text.startswith("*") and text.endswith("*"):
        firstClosingMark = text.find("*", 1)
        if (
            firstClosingMark > 0
            and not looksLikeVhailorSpeech(text[1:firstClosingMark])
            and text[firstClosingMark - 1] not in ".!?"
        ):
            return f'"{text[1:-1]}"'

    def replaceVoiceMarkup(match: re.Match[str]) -> str:
        markedText = match.group("text")
        precedingText = text[:match.start()].rstrip()
        hasSpeechCue = VHAILOR_SPEECH_CUE.search(precedingText) is not None
        if not (looksLikeVhailorSpeech(markedText) or hasSpeechCue or not precedingText):
            return match.group(0)
        if not isFramedVhailorSpeech(text, match.start(), match.end()):
            return match.group(0)
        return f'"{markedText}"'

    return ITALIC_VOICE_MARKUP.sub(replaceVoiceMarkup, text)


def isFramedVhailorSpeech(text: str, start: int, end: int) -> bool:
    precedingText = text[:start].rstrip()
    followingText = text[end:].lstrip()
    if VHAILOR_SPEECH_CUE.search(precedingText):
        return True
    if not precedingText or precedingText[-1] in ":.!?—":
        return not followingText or followingText[0] in ".!?—”»" or followingText[0].isupper()
    return False


def looksLikeVhailorSpeech(text: str, allowPhrase: bool = False) -> bool:
    normalized = text.strip()
    if not normalized:
        return False
    words = normalized.split()
    if any(mark in normalized for mark in ".!?"):
        if len(words) == 1:
            return words[0].strip(".,!?;:").isupper()
        if isTitleCasePhrase(normalized):
            return False
        return True
    return allowPhrase and len(words) >= 2 and normalized[:1].isupper()


def isTitleCasePhrase(text: str) -> bool:
    words = [word.strip(".,!?;:") for word in text.split()]
    return len(words) >= 2 and all(
        word[:1].isupper() and word[1:].islower()
        for word in words
    )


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
