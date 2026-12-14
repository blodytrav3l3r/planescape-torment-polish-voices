"""Local, conservative diagnostics for generated Polish speech."""

from __future__ import annotations

import io
import math
import re
from array import array
from typing import Any
import unicodedata

import numpy as np
import soundfile as sf

MAX_AUDIO_BYTES = 16 * 1024 * 1024
MAX_AUDIO_SECONDS = 60
MAX_SAMPLE_RATE = 48000
SILENCE_AMPLITUDE_THRESHOLD = 0.001
CLIPPING_AMPLITUDE_THRESHOLD = 0.999


def _tokens(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFC", text)
    return re.findall(r"[^\W_]+", normalized.casefold(), flags=re.UNICODE)


def _edit_distance(left: list[str] | str, right: list[str] | str) -> tuple[int, list[tuple[str, str | None, str | None]]]:
    rows = len(left) + 1
    columns = len(right) + 1
    costs = [array("H", [0]) * columns for _ in range(rows)]
    moves = [bytearray(columns) for _ in range(rows)]
    for row in range(1, rows):
        costs[row][0] = row
        moves[row][0] = 2
    for column in range(1, columns):
        costs[0][column] = column
        moves[0][column] = 3
    for row in range(1, rows):
        for column in range(1, columns):
            substitution_cost = costs[row - 1][column - 1] + (left[row - 1] != right[column - 1])
            options = (
                (substitution_cost, 0 if left[row - 1] == right[column - 1] else 1),
                (costs[row - 1][column] + 1, 2),
                (costs[row][column - 1] + 1, 3),
            )
            costs[row][column], moves[row][column] = min(options, key=lambda item: item[0])
    operations: list[tuple[str, str | None, str | None]] = []
    row, column = len(left), len(right)
    while row or column:
        move = moves[row][column]
        if move in {0, 1}:
            operations.append(("equal" if move == 0 else "substitute", str(left[row - 1]), str(right[column - 1])))
            row -= 1
            column -= 1
        elif move == 2:
            operations.append(("delete", str(left[row - 1]), None))
            row -= 1
        else:
            operations.append((move, None, str(right[column - 1])))
            column -= 1
    operations.reverse()
    return costs[-1][-1], operations


def compare_transcripts(expected_text: str, recognized_text: str) -> dict[str, Any]:
    """Compare transcripts while ignoring case and punctuation, retaining diacritics."""
    if len(expected_text) > 4000 or len(recognized_text) > 4000:
        raise ValueError("Transkrypcja przekracza limit 4000 znaków.")
    expected = _tokens(expected_text)
    recognized = _tokens(recognized_text)
    word_errors, operations = _edit_distance(expected, recognized)
    expected_chars = " ".join(expected)
    recognized_chars = " ".join(recognized)
    char_errors, _ = _edit_distance(expected_chars, recognized_chars)
    missing = [expected_word for operation, expected_word, _ in operations if operation in {"delete", "substitute"}]
    extra = [recognized_word for operation, _, recognized_word in operations if operation in {"insert", "substitute"}]
    substitutions = [
        {"expected": expected_word, "recognized": recognized_word}
        for operation, expected_word, recognized_word in operations
        if operation == "substitute"
    ]
    return {
        "expected_words": len(expected),
        "recognized_words": len(recognized),
        "word_errors": word_errors,
        "wer": word_errors / max(len(expected), 1),
        "cer": char_errors / max(len(expected_chars), 1),
        "missing_words": missing,
        "extra_words": extra,
        "substitutions": substitutions,
        "repeated_words": [word for index, word in enumerate(recognized[1:], 1) if word == recognized[index - 1]],
    }


def analyze_audio(audio_bytes: bytes) -> dict[str, Any]:
    """Inspect basic waveform integrity without attempting to judge performance."""
    if not audio_bytes or len(audio_bytes) > MAX_AUDIO_BYTES:
        raise ValueError("Nieprawidłowy rozmiar audio do kontroli jakości.")
    try:
        source = io.BytesIO(audio_bytes)
        info = sf.info(source)
        if (
            info.frames <= 0
            or not 8000 <= info.samplerate <= MAX_SAMPLE_RATE
            or not 1 <= info.channels <= 2
            or info.frames / info.samplerate > MAX_AUDIO_SECONDS
        ):
            raise ValueError("Audio ma nieobsługiwane parametry lub zbyt długi czas trwania.")
        source.seek(0)
        audio, sample_rate = sf.read(source, dtype="float32", always_2d=True)
    except (RuntimeError, sf.SoundFileRuntimeError, OSError) as error:
        raise ValueError("Nie można odczytać pliku audio.") from error
    if audio.size == 0 or not np.isfinite(audio).all():
        raise ValueError("Plik audio nie zawiera poprawnych próbek.")
    peak = float(np.max(np.abs(audio)))
    clipped = float(np.mean(np.abs(audio) >= CLIPPING_AMPLITUDE_THRESHOLD))
    frame_size = max(1, round(sample_rate * 0.01))
    frame_count = math.ceil(audio.shape[0] / frame_size)
    frame_levels = np.empty(frame_count, dtype=np.float32)
    for index in range(frame_count):
        frame = audio[index * frame_size:(index + 1) * frame_size]
        frame_levels[index] = float(np.sqrt(np.mean(np.square(frame)))) if frame.size else 0.0
    voiced = np.flatnonzero(frame_levels >= SILENCE_AMPLITUDE_THRESHOLD)
    if voiced.size:
        leading_silence = int(voiced[0]) * frame_size / sample_rate
        trailing_silence = (frame_count - int(voiced[-1]) - 1) * frame_size / sample_rate
    else:
        leading_silence = frame_count * frame_size / sample_rate
        trailing_silence = leading_silence
    duration = audio.shape[0] / sample_rate
    return {
        "duration_seconds": duration,
        "sample_rate": int(sample_rate),
        "channels": int(audio.shape[1]),
        "peak_amplitude": peak,
        "clipped_sample_ratio": clipped,
        "leading_silence_seconds": min(leading_silence, duration),
        "trailing_silence_seconds": min(trailing_silence, duration),
        "warnings": [
            warning
            for warning, condition in (
                ("sygnał jest bardzo cichy", peak < SILENCE_AMPLITUDE_THRESHOLD),
                ("możliwe przesterowanie", clipped > 0.001),
                ("długa cisza na początku", leading_silence >= 1.5),
                ("długa cisza na końcu", trailing_silence >= 1.5),
            )
            if condition
        ],
    }
