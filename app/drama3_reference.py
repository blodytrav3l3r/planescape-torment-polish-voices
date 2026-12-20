"""Non-destructive reference processing shared by preview and Drama 3 synthesis."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

TUNING_LIMITS = {
    "pitch": (-4, 4), "warmth": (-6, 6), "brightness": (-6, 6),
    "presence": (-6, 6), "volume": (-12, 6), "denoise": (0, 100),
    "formant": (-3, 3), "sibilance": (0, 100), "compression": (0, 100),
    "reverb": (0, 30), "gate": (0, 100),
}
REFERENCE_GENDERS = {"unknown", "male", "female"}
TARGET_GENDERS = {"preserve", "male", "female"}


def normalize_reference_gender(values: dict[str, Any] | None) -> dict[str, str]:
    settings = values or {}
    if not isinstance(settings, dict) or set(settings) - {"source", "target"}:
        raise ValueError("Nieznane ustawienie płci próbki Drama 3.")
    source, target = settings.get("source", "unknown"), settings.get("target", "preserve")
    if not isinstance(source, str) or not isinstance(target, str) or source not in REFERENCE_GENDERS or target not in TARGET_GENDERS:
        raise ValueError("Wybierz prawidłową płeć próbki i docelową barwę głosu.")
    return {"source": source, "target": target}


def effective_reference_tuning(values: dict[str, Any] | None,
                               gender_values: dict[str, Any] | None = None) -> dict[str, float]:
    tuning = normalize_reference_tuning(values or {})
    gender = normalize_reference_gender(gender_values)
    offsets = {("female", "male"): (-2.0, -1.5), ("male", "female"): (2.0, 1.5)}
    offset = offsets.get((gender["source"], gender["target"])) if gender["target"] != "preserve" else None
    if offset is None:
        return tuning
    return {
        **tuning,
        "pitch": min(TUNING_LIMITS["pitch"][1], max(TUNING_LIMITS["pitch"][0], tuning["pitch"] + offset[0])),
        "formant": min(TUNING_LIMITS["formant"][1], max(TUNING_LIMITS["formant"][0], tuning["formant"] + offset[1])),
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
    from scipy import signal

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
    from scipy import signal

    low, high = band[0], min(band[1], rate * 0.45)
    filtered = signal.sosfilt(signal.butter(2, (low, high), btype="bandpass", fs=rate, output="sos"), samples)
    return samples + (10 ** (gain / 20) - 1) * filtered


def _shift_formants(samples: np.ndarray, semitones: float) -> np.ndarray:
    if not semitones:
        return samples
    from scipy import signal

    _, _, spectrum = signal.stft(samples, nperseg=2048, noverlap=1536)
    log_magnitude = np.log(np.maximum(abs(spectrum), 1e-7))
    cepstrum = np.fft.irfft(log_magnitude, axis=0)
    cepstrum[32:-32] = 0
    envelope = np.exp(np.fft.rfft(cepstrum, axis=0).real)
    bins = np.arange(envelope.shape[0])
    factor = 2 ** (semitones / 12)
    shifted = np.stack([
        np.interp(np.clip(bins / factor, 0, bins[-1]), bins, frame)
        for frame in envelope.T
    ], axis=1)
    ratio = np.clip(shifted / np.maximum(envelope, 1e-6), 0.25, 4)
    return signal.istft(spectrum * ratio, nperseg=2048, noverlap=1536)[1][:len(samples)]


def _reduce_sibilance(samples: np.ndarray, rate: int, amount: float) -> np.ndarray:
    if not amount or rate < 14000 or len(samples) < 1024:
        return samples
    from scipy import signal

    frequencies, _, spectrum = signal.stft(samples, fs=rate, nperseg=1024, noverlap=768)
    magnitude = abs(spectrum)
    high = frequencies >= min(5200, rate * 0.3)
    high_energy = np.sqrt(np.mean(magnitude[high] ** 2, axis=0))
    threshold = np.quantile(high_energy, 0.65)
    reduction = np.clip((high_energy - threshold) / np.maximum(threshold, 1e-5), 0, 1)
    mask = np.ones_like(magnitude)
    mask[high] = 1 - amount / 100 * reduction[None, :] * 0.8
    return signal.istft(spectrum * mask, nperseg=1024, noverlap=768)[1][:len(samples)]


def _compress(samples: np.ndarray, rate: int, amount: float) -> np.ndarray:
    if not amount:
        return samples
    from scipy import signal

    window = max(1, round(rate * 0.01))
    rms = np.sqrt(signal.convolve(samples ** 2, np.ones(window) / window, mode="same") + 1e-9)
    threshold = 0.18
    ratio = 1 + amount / 100 * 5
    target = np.minimum(1, (threshold / np.maximum(rms, threshold)) ** (1 - 1 / ratio))
    smooth = signal.sosfilt(signal.butter(1, min(12, rate * 0.1), fs=rate, output="sos"), target)
    smooth = np.maximum(smooth, 0.08)
    return samples * smooth


def _apply_gate(samples: np.ndarray, rate: int, amount: float) -> np.ndarray:
    if not amount:
        return samples
    from scipy import signal

    window = max(1, round(rate * 0.015))
    rms = np.sqrt(signal.convolve(samples ** 2, np.ones(window) / window, mode="same") + 1e-9)
    threshold = np.quantile(rms, 0.25) * 0.8
    openness = np.clip(rms / max(threshold, 1e-5), 0, 1)
    gain = 1 - amount / 100 * (1 - openness) * 0.9
    return samples * np.maximum(gain, 0.1)


def _add_reverb(samples: np.ndarray, amount: float, rate: int) -> np.ndarray:
    if not amount:
        return samples
    from scipy import signal

    wet = samples.copy()
    for delay_ms, decay in ((29, 0.55), (37, 0.42), (47, 0.3)):
        delay = max(1, round(delay_ms * rate / 1000))
        impulse = np.zeros(delay * 6 + 1)
        impulse[::delay] = decay ** np.arange(7)
        wet += signal.fftconvolve(samples, impulse, mode="full")[:len(samples)] / 3
    mix = amount / 100 * 0.5
    return samples * (1 - mix) + wet * mix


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
        from scipy import signal

        factor = 2 ** (settings["pitch"] / 12)
        padded = np.pad(audio, (0, max(0, 2048 - len(audio))))
        stretched = _stretch(padded, 1 / factor)
        audio = signal.resample(stretched, round(len(padded))).astype(np.float32)[:len(audio)]
    if settings["denoise"] and len(audio) >= 2048:
        from scipy import signal

        _, _, spectrum = signal.stft(audio, nperseg=1024, noverlap=768)
        magnitude = abs(spectrum)
        floor = np.quantile(magnitude, 0.15, axis=1, keepdims=True)
        mask = np.maximum(0.1, 1 - (settings["denoise"] / 100) * floor / np.maximum(magnitude, 1e-8))
        audio = signal.istft(spectrum * mask, nperseg=1024, noverlap=768)[1][:len(audio)]
    audio = _shift_formants(audio, settings["formant"])
    audio = _reduce_sibilance(audio, rate, settings["sibilance"])
    audio = _apply_gate(audio, rate, settings["gate"])
    audio = _compress(audio, rate, settings["compression"])
    for key, band in (("warmth", (90, 350)), ("presence", (1200, 3500)), ("brightness", (3500, 10000))):
        audio = _equalize(audio, rate, settings[key], band)
    audio = _add_reverb(audio, settings["reverb"], rate)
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
