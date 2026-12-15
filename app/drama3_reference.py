"""Non-destructive reference processing shared by preview and Drama 3 synthesis."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
from scipy import signal

TUNING_LIMITS = {
    "pitch": (-4, 4), "warmth": (-6, 6), "brightness": (-6, 6),
    "presence": (-6, 6), "volume": (-12, 6), "denoise": (0, 100),
}


def normalize_reference_tuning(values: dict[str, Any]) -> dict[str, float]:
    if not isinstance(values, dict) or set(values) - set(TUNING_LIMITS):
        raise ValueError("Nieznane ustawienie próbki Drama 3.")
    result = {}
    for key, (low, high) in TUNING_LIMITS.items():
        value = values.get(key, 0)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{key} musi mieścić się w zakresie {low}–{high}.")
        result[key] = float(value)
    return result


def _stretch(samples: np.ndarray, rate: float) -> np.ndarray:
    size, hop = 2048, 512
    _, _, spectrum = signal.stft(samples, nperseg=size, noverlap=size-hop)
    steps = np.arange(0, spectrum.shape[1] - 1, rate)
    phase = np.angle(spectrum[:, 0])
    advance = 2 * np.pi * hop * np.arange(spectrum.shape[0]) / size
    result = np.empty((spectrum.shape[0], len(steps)), dtype=np.complex64)
    for column, step in enumerate(steps):
        index = int(step)
        fraction = step - index
        left, right = spectrum[:, index], spectrum[:, index + 1]
        magnitude = (1 - fraction) * abs(left) + fraction * abs(right)
        result[:, column] = magnitude * np.exp(1j * phase)
        delta = np.angle(right) - np.angle(left) - advance
        phase = phase + advance + delta - 2 * np.pi * np.round(delta / (2 * np.pi))
    return signal.istft(result, nperseg=size, noverlap=size-hop)[1]


def _equalize(samples: np.ndarray, rate: int, gain: float, band: tuple[float, float]) -> np.ndarray:
    if not gain or rate < 8000:
        return samples
    low, high = band[0], min(band[1], rate * 0.45)
    filtered = signal.sosfilt(signal.butter(2, (low, high), btype="bandpass", fs=rate, output="sos"), samples)
    return samples + (10 ** (gain / 20) - 1) * filtered


def tune_reference(samples: np.ndarray, rate: int, values: dict[str, Any]) -> np.ndarray:
    settings = normalize_reference_tuning(values)
    audio = np.asarray(samples, dtype=np.float32).copy()
    if audio.ndim != 1 or rate < 8000 or not np.isfinite(audio).all():
        raise ValueError("Nieprawidłowe audio referencyjne.")
    if not len(audio):
        raise ValueError("Pusta próbka referencyjna.")
    if not any(settings.values()):
        return audio
    # Bound spectral working memory for long references and crossfade boundaries.
    block, overlap = rate * 10, round(rate * 0.1)
    if len(audio) > block:
        result = np.zeros_like(audio)
        weight = np.zeros_like(audio)
        for start in range(0, len(audio), block - overlap):
            end = min(start + block, len(audio))
            chunk = tune_reference(audio[start:end], rate, settings)
            envelope = np.ones(end - start, dtype=np.float32)
            fade = min(overlap, len(envelope))
            if start:
                envelope[:fade] *= np.linspace(0, 1, fade)
            if end < len(audio):
                envelope[-fade:] *= np.linspace(1, 0, fade)
            result[start:end] += chunk * envelope
            weight[start:end] += envelope
            if end == len(audio):
                break
        return result / np.maximum(weight, 1e-8)
    if settings["pitch"]:
        factor = 2 ** (settings["pitch"] / 12)
        padded = np.pad(audio, (0, max(0, 2048 - len(audio))))
        stretched = _stretch(padded, 1 / factor)
        audio = signal.resample(stretched, round(len(padded))).astype(np.float32)[:len(audio)]
    if settings["denoise"] and len(audio) >= 2048:
        _, _, spectrum = signal.stft(audio, nperseg=1024, noverlap=768)
        magnitude = abs(spectrum)
        floor = np.quantile(magnitude, 0.15, axis=1, keepdims=True)
        mask = np.maximum(0.1, 1 - (settings["denoise"] / 100) * floor / np.maximum(magnitude, 1e-8))
        audio = signal.istft(spectrum * mask, nperseg=1024, noverlap=768)[1][:len(audio)]
    for key, band in (("warmth", (90, 350)), ("presence", (1200, 3500)), ("brightness", (3500, 10000))):
        audio = _equalize(audio, rate, settings[key], band)
    audio = audio * 10 ** (settings["volume"] / 20)
    # Prevent clipping when several boosts are combined.
    peak = float(np.max(abs(audio)))
    if peak > 0.999:
        audio = audio * (0.999 / peak)
    return np.asarray(audio, dtype=np.float32)


def read_tuned_reference(path: Path, values: dict[str, Any]) -> tuple[np.ndarray, int]:
    with sf.SoundFile(path) as source:
        if source.frames > source.samplerate * 120:
            raise ValueError("Próbka przekracza 120 s. Najpierw wytnij krótszy fragment.")
        samples = source.read(dtype="float32", always_2d=True).mean(axis=1)
        rate = source.samplerate
    return tune_reference(samples, rate, values), rate
