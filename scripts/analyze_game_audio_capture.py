"""Summarize audible regions in a WAV captured from the game."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path = [str(ROOT), *sys.path]

from app.game_audio_diagnostics import detect_audio_segments


def analyze_capture(
    source: Path,
    *,
    threshold_dbfs: float,
    window_ms: int,
    merge_gap_ms: int,
    minimum_duration_ms: int,
) -> dict[str, object]:
    samples, sample_rate = sf.read(source, dtype="float32", always_2d=True)
    segments = detect_audio_segments(
        samples,
        int(sample_rate),
        threshold_dbfs=threshold_dbfs,
        window_ms=window_ms,
        merge_gap_ms=merge_gap_ms,
        minimum_duration_ms=minimum_duration_ms,
    )
    return {
        "source": str(source.resolve()),
        "duration_seconds": round(len(samples) / sample_rate, 3),
        "sample_rate": int(sample_rate),
        "channels": int(samples.shape[1]),
        "threshold_dbfs": threshold_dbfs,
        "segments": segments,
        "note": "Segments mark audible signal only; they do not identify the speaker or verify the dialogue text.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path, help="loopback capture produced by capture_game_audio.py")
    parser.add_argument("--threshold-dbfs", type=float, default=-48, help="RMS threshold (default: -48 dBFS)")
    parser.add_argument("--window-ms", type=int, default=50, help="analysis window in milliseconds")
    parser.add_argument("--merge-gap-ms", type=int, default=100, help="merge segments across gaps up to this length")
    parser.add_argument("--minimum-duration-ms", type=int, default=100, help="omit shorter segments")
    parser.add_argument("--json-out", type=Path, help="also save the report as JSON")
    args = parser.parse_args(argv)

    try:
        report = analyze_capture(
            args.wav,
            threshold_dbfs=args.threshold_dbfs,
            window_ms=args.window_ms,
            merge_gap_ms=args.merge_gap_ms,
            minimum_duration_ms=args.minimum_duration_ms,
        )
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(f"cannot analyze {args.wav}: {error}")

    print(f"Duration: {report['duration_seconds']:.2f}s; {report['sample_rate']} Hz; {report['channels']} channel(s)")
    print(f"Audible segments: {len(report['segments'])} (threshold {args.threshold_dbfs:g} dBFS)")
    for index, segment in enumerate(report["segments"], start=1):
        print(
            f"{index:02}: {segment['start_seconds']:.2f}s–{segment['end_seconds']:.2f}s "
            f"peak window RMS {segment['peak_window_rms_dbfs']:.1f} dBFS"
        )
    print(report["note"])

    if args.json_out:
        if args.json_out.resolve() == args.wav.resolve():
            parser.error("--json-out must not overwrite the source WAV")
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Report: {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
