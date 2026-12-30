"""Capture the default Windows speaker output through WASAPI loopback."""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def load_pyaudio() -> Any:
    try:
        import pyaudiowpatch as pyaudio
    except ImportError as error:
        raise RuntimeError(
            "WASAPI capture needs PyAudioWPatch. Install it with "
            "`.venv-tests\\Scripts\\python.exe -m pip install -r requirements-test.txt`."
        ) from error
    return pyaudio


def list_loopback_devices(pyaudio: Any) -> int:
    audio = pyaudio.PyAudio()
    try:
        devices = list(audio.get_loopback_device_info_generator())
        if not devices:
            print("No WASAPI loopback devices are available.", file=sys.stderr)
            return 1
        for device in devices:
            print(f"{device['index']}: {device['name']} ({device['maxInputChannels']} ch)")
        return 0
    finally:
        audio.terminate()


def record_loopback(
    output: Path,
    seconds: float,
    overwrite: bool,
    pyaudio: Any,
    *,
    start_delay: float = 3,
    label: str = "",
    strref: int | None = None,
) -> dict[str, Any]:
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("seconds must be finite and greater than zero")
    if not math.isfinite(start_delay) or start_delay < 0:
        raise ValueError("start_delay must be finite and non-negative")
    if output.suffix.lower() != ".wav":
        raise ValueError("output must have a .wav extension")
    metadata_path = output.with_suffix(".json")
    if (output.exists() or metadata_path.exists()) and not overwrite:
        raise FileExistsError(f"Output already exists: {output}; pass --overwrite to replace it")

    output.parent.mkdir(parents=True, exist_ok=True)
    audio = pyaudio.PyAudio()
    try:
        device = audio.get_default_wasapi_loopback()
        channels = int(device["maxInputChannels"])
        sample_rate = int(device["defaultSampleRate"])
        if channels <= 0 or sample_rate <= 0:
            raise RuntimeError("The default WASAPI loopback device has invalid audio parameters")

        if start_delay:
            print(f"Capture starts in {start_delay:g}s. Switch to the game and prepare the test.", flush=True)
            time.sleep(start_delay)
        stream = audio.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=sample_rate,
            input=True,
            input_device_index=int(device["index"]),
            frames_per_buffer=1024,
        )
        started_utc = datetime.now(timezone.utc)
        started = time.monotonic()
        frames_written = 0
        interrupted = False
        try:
            with wave.open(str(output), "wb") as wav_file:
                wav_file.setnchannels(channels)
                wav_file.setsampwidth(pyaudio.get_sample_size(pyaudio.paInt16))
                wav_file.setframerate(sample_rate)
                print(f"Recording {device['name']} for up to {seconds:g}s. Press Ctrl+C to stop.", flush=True)
                try:
                    while time.monotonic() - started < seconds:
                        frame = stream.read(1024, exception_on_overflow=False)
                        wav_file.writeframesraw(frame)
                        frames_written += len(frame) // (2 * channels)
                except KeyboardInterrupt:
                    interrupted = True
        finally:
            stream.stop_stream()
            stream.close()

        duration = frames_written / sample_rate
        metadata = {
            "captured_at_utc": started_utc.isoformat(),
            "duration_seconds": round(duration, 3),
            "sample_rate": sample_rate,
            "channels": channels,
            "device_name": str(device["name"]),
            "device_index": int(device["index"]),
            "interrupted_early": interrupted,
            "label": label,
            "strref": strref,
        }
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Saved {duration:.2f}s to {output}")
        print(f"Metadata: {metadata_path}")
        return metadata
    finally:
        audio.terminate()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="destination WAV path")
    parser.add_argument("--seconds", type=float, default=30, help="capture length (default: 30 seconds)")
    parser.add_argument("--start-delay", type=float, default=3, help="seconds to switch to the game before capture")
    parser.add_argument("--label", default="", help="short description saved with the capture")
    parser.add_argument("--strref", type=int, help="dialogue STRREF being tested")
    parser.add_argument("--overwrite", action="store_true", help="replace an existing WAV and metadata file")
    parser.add_argument("--list-devices", action="store_true", help="list available WASAPI loopback devices")
    args = parser.parse_args(argv)

    try:
        pyaudio = load_pyaudio()
        if args.list_devices:
            return list_loopback_devices(pyaudio)
        if args.output is None:
            parser.error("--output is required unless --list-devices is used")
        record_loopback(
            args.output,
            args.seconds,
            args.overwrite,
            pyaudio,
            start_delay=args.start_delay,
            label=args.label,
            strref=args.strref,
        )
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Audio capture failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
