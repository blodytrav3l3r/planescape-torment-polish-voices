"""Encode generated audio files without changing the TTS synthesis pipeline."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf


AUDIO_FORMATS = {"wav", "flac", "ogg"}
AUDIO_QUALITIES = {"compact", "balanced", "high"}
AUDIO_SAMPLE_RATES = {"source", "22050", "24000", "32000", "48000"}
DEFAULT_AUDIO_OUTPUT_PROFILE = {"format": "wav", "quality": "high", "sample_rate": "source"}
VORBIS_QUALITY = {"compact": 0.35, "balanced": 0.55, "high": 0.8}
FLAC_COMPRESSION_LEVEL = {"compact": 1.0, "balanced": 0.55, "high": 0.0}
SFC_SET_VBR_ENCODING_QUALITY = 0x1300
MAX_CONVERSION_SOURCE_BYTES = 32 * 1024 * 1024
MAX_CONVERSION_DURATION_SECONDS = 300
MAX_DECODED_AUDIO_BYTES = 48 * 1024 * 1024
AUDIO_WRITE_BLOCK_FRAMES = 65_536


def normalize_audio_output_profile(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError("Nieprawidłowe ustawienia zapisu audio.")
    audio_format = value.get("format", DEFAULT_AUDIO_OUTPUT_PROFILE["format"])
    quality = value.get("quality", DEFAULT_AUDIO_OUTPUT_PROFILE["quality"])
    sample_rate = str(value.get("sample_rate", DEFAULT_AUDIO_OUTPUT_PROFILE["sample_rate"]))
    if not isinstance(audio_format, str) or audio_format not in AUDIO_FORMATS:
        raise ValueError("Nieobsługiwany format zapisu audio.")
    if not isinstance(quality, str) or quality not in AUDIO_QUALITIES:
        raise ValueError("Nieobsługiwany poziom jakości audio.")
    if sample_rate not in AUDIO_SAMPLE_RATES:
        raise ValueError("Nieobsługiwana częstotliwość próbkowania audio.")
    return {"format": audio_format, "quality": quality, "sample_rate": sample_rate}


def _target_sample_rate(source_rate: int, profile: dict[str, str]) -> int:
    requested = profile["sample_rate"]
    return source_rate if requested == "source" else int(requested)


def _resample_audio(audio: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    if source_rate == target_rate:
        return np.asarray(audio, dtype=np.float32)
    from scipy.signal import resample_poly

    divisor = math.gcd(source_rate, target_rate)
    return np.asarray(
        resample_poly(audio, target_rate // divisor, source_rate // divisor, axis=0),
        dtype=np.float32,
    )


def _write_audio_blocks(output: sf.SoundFile, audio: np.ndarray) -> None:
    for offset in range(0, audio.shape[0], AUDIO_WRITE_BLOCK_FRAMES):
        output.write(audio[offset : offset + AUDIO_WRITE_BLOCK_FRAMES])


def _write_vorbis(destination: Path, audio: np.ndarray, sample_rate: int, quality: float) -> None:
    channels = 1 if audio.ndim == 1 else audio.shape[1]
    with sf.SoundFile(destination, mode="w", samplerate=sample_rate, channels=channels, format="OGG", subtype="VORBIS") as output:
        quality_value = sf._ffi.new("double[1]")
        quality_value[0] = quality
        result = sf._snd.sf_command(output._file, SFC_SET_VBR_ENCODING_QUALITY, quality_value, sf._ffi.sizeof(quality_value))
        if result != sf._snd.SF_TRUE:
            raise RuntimeError("Biblioteka libsndfile nie przyjęła ustawienia jakości Ogg Vorbis.")
        _write_audio_blocks(output, audio)


def write_audio_file(audio: np.ndarray, sample_rate: int, destination: Path, profile: dict[str, str]) -> dict[str, Any]:
    settings = normalize_audio_output_profile(profile)
    if sample_rate < 1:
        raise ValueError("Nieprawidłowa częstotliwość źródłowa audio.")
    samples = np.asarray(audio, dtype=np.float32)
    if samples.ndim not in {1, 2} or samples.size == 0:
        raise ValueError("Audio musi zawierać co najmniej jeden kanał i próbkę.")
    if not np.isfinite(samples).all():
        raise ValueError("Audio zawiera nieprawidłowe wartości.")
    target_rate = _target_sample_rate(sample_rate, settings)
    converted = np.clip(_resample_audio(samples, sample_rate, target_rate), -1.0, 1.0)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if settings["format"] == "ogg":
        _write_vorbis(destination, converted, target_rate, VORBIS_QUALITY[settings["quality"]])
    else:
        audio_format = "FLAC" if settings["format"] == "flac" else "WAV"
        options = {"compression_level": FLAC_COMPRESSION_LEVEL[settings["quality"]]} if audio_format == "FLAC" else {}
        with sf.SoundFile(
            destination,
            mode="w",
            samplerate=target_rate,
            channels=1 if converted.ndim == 1 else converted.shape[1],
            format=audio_format,
            subtype="PCM_16",
            **options,
        ) as output:
            _write_audio_blocks(output, converted)
    return validate_audio_file(destination)


def convert_audio_file(source: Path, destination: Path, profile: dict[str, str]) -> dict[str, Any]:
    if not source.is_file():
        raise FileNotFoundError("Nie znaleziono źródłowego pliku audio.")
    source_bytes = source.stat().st_size
    if source_bytes > MAX_CONVERSION_SOURCE_BYTES:
        raise ValueError("Plik źródłowy przekracza limit konwersji 32 MB.")
    source_info = sf.info(source)
    if source_info.frames <= 0 or source_info.samplerate < 8000 or source_info.samplerate > 96_000 or source_info.channels not in {1, 2} or not math.isfinite(source_info.duration):
        raise ValueError("Metadane źródłowego pliku audio są nieprawidłowe.")
    if source_info.duration > MAX_CONVERSION_DURATION_SECONDS:
        raise ValueError("Plik źródłowy jest dłuższy niż limit konwersji 5 minut.")
    source_decoded_bytes = source_info.frames * source_info.channels * np.dtype(np.float32).itemsize
    target_rate = _target_sample_rate(source_info.samplerate, normalize_audio_output_profile(profile))
    target_decoded_bytes = math.ceil(source_info.duration * target_rate) * source_info.channels * np.dtype(np.float32).itemsize
    if max(source_decoded_bytes, target_decoded_bytes) > MAX_DECODED_AUDIO_BYTES:
        raise ValueError("Audio po dekodowaniu przekracza bezpieczny limit pamięci konwersji.")
    audio, sample_rate = sf.read(source, dtype="float32", always_2d=True)
    result = write_audio_file(audio, sample_rate, destination, profile)
    return {
        **result,
        "source_bytes": source_bytes,
        "output_bytes": destination.stat().st_size,
        "duration_seconds": result["frames"] / result["sample_rate"],
    }


def validate_audio_file(path: Path) -> dict[str, Any]:
    info = sf.info(path)
    if info.frames <= 0 or info.samplerate < 8000 or info.channels not in {1, 2}:
        raise ValueError("Wynikowy plik audio ma nieprawidłowe parametry.")
    decoded_frames = 0
    with sf.SoundFile(path, mode="r") as audio:
        for samples in audio.blocks(blocksize=262_144, dtype="float32", always_2d=True):
            decoded_frames += samples.shape[0]
            if not np.isfinite(samples).all():
                raise ValueError("Wynikowy plik audio zawiera nieprawidłowe próbki.")
    if decoded_frames != info.frames:
        raise ValueError("Nie można poprawnie odczytać całego wynikowego pliku audio.")
    return {
        "format": info.format.lower(),
        "subtype": info.subtype,
        "sample_rate": info.samplerate,
        "channels": info.channels,
        "frames": info.frames,
        "duration_seconds": info.duration,
    }
