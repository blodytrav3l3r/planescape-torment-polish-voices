"""Helpers for inspecting local game-audio loopback captures."""

from __future__ import annotations

import math
from typing import TypedDict

import numpy as np


class AudioSegment(TypedDict):
    start_seconds: float
    end_seconds: float
    peak_window_rms_dbfs: float


def detect_audio_segments(
    samples: np.ndarray,
    sample_rate: int,
    *,
    threshold_dbfs: float = -48.0,
    window_ms: int = 50,
    merge_gap_ms: int = 100,
    minimum_duration_ms: int = 100,
) -> list[AudioSegment]:
    """Return time ranges whose per-window RMS exceeds the given dBFS threshold."""
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive")
    if not -120 <= threshold_dbfs <= 0:
        raise ValueError("threshold_dbfs must be between -120 and 0")
    if window_ms <= 0 or merge_gap_ms < 0 or minimum_duration_ms < 0:
        raise ValueError("window and duration values must be non-negative; window_ms must be positive")

    audio = np.asarray(samples, dtype=np.float32)
    if audio.size == 0:
        return []
    if audio.ndim not in (1, 2):
        raise ValueError("audio samples must have one or two dimensions")
    if not np.isfinite(audio).all():
        raise ValueError("audio samples must be finite")

    if audio.ndim == 1:
        audio = audio[:, np.newaxis]

    frame_size = max(1, round(sample_rate * window_ms / 1000))
    gap_samples = round(sample_rate * merge_gap_ms / 1000)
    minimum_samples = round(sample_rate * minimum_duration_ms / 1000)
    threshold = 10 ** (threshold_dbfs / 20)
    window_starts = np.arange(0, len(audio), frame_size)
    window_ends = np.minimum(window_starts + frame_size, len(audio))
    rms_values = np.array(
        [
            np.sqrt(np.mean(np.square(audio[start:end], dtype=np.float64)))
            for start, end in zip(window_starts, window_ends)
        ]
    )
    active_windows = np.flatnonzero(rms_values >= threshold)
    if active_windows.size == 0:
        return []

    previous_ends = np.minimum(window_starts[active_windows[:-1]] + frame_size, len(audio))
    gaps = window_starts[active_windows[1:]] - previous_ends
    split_points = np.flatnonzero(gaps > gap_samples) + 1
    groups = np.split(active_windows, split_points)

    return [
        {
            "start_seconds": round(int(group[0]) * frame_size / sample_rate, 3),
            "end_seconds": round(min((int(group[-1]) + 1) * frame_size, len(audio)) / sample_rate, 3),
            "peak_window_rms_dbfs": round(
                20 * math.log10(max(float(np.max(rms_values[group])), 1e-12)),
                2,
            ),
        }
        for group in groups
        if min((int(group[-1]) + 1) * frame_size, len(audio)) - int(group[0]) * frame_size
        >= minimum_samples
    ]
