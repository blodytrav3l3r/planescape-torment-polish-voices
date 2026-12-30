import numpy as np
import pytest
import soundfile as sf

from app.game_audio_diagnostics import detect_audio_segments
from scripts.analyze_game_audio_capture import analyze_capture
from scripts.capture_game_audio import record_loopback


class FakeStream:
    def __init__(self):
        self.closed = False

    def read(self, frame_count, exception_on_overflow):
        return bytes(frame_count * 2)

    def stop_stream(self):
        pass

    def close(self):
        self.closed = True


class FakePyAudio:
    paInt16 = 8

    def __init__(self):
        self.stream = FakeStream()
        self.terminated = False

    def PyAudio(self):
        return self

    def get_default_wasapi_loopback(self):
        return {"index": 2, "name": "Test loopback", "defaultSampleRate": 44100, "maxInputChannels": 1}

    def open(self, **kwargs):
        assert kwargs["input_device_index"] == 2
        return self.stream

    def get_sample_size(self, sample_format):
        assert sample_format == self.paInt16
        return 2

    def terminate(self):
        self.terminated = True


def test_detect_audio_segments_merges_only_short_silent_gaps():
    sample_rate = 1000
    samples = np.zeros(1000, dtype=np.float32)
    samples[100:300] = 0.2
    samples[350:500] = 0.3
    samples[700:900] = 0.25

    segments = detect_audio_segments(
        samples,
        sample_rate,
        threshold_dbfs=-40,
        window_ms=50,
        merge_gap_ms=100,
        minimum_duration_ms=100,
    )

    assert len(segments) == 2
    assert segments[0]["start_seconds"] == 0.1
    assert segments[0]["end_seconds"] == 0.5
    assert segments[1]["start_seconds"] == 0.7
    assert segments[1]["end_seconds"] == 0.9
    assert segments[0]["peak_window_rms_dbfs"] > -15


def test_detect_audio_segments_handles_stereo_without_phase_cancellation():
    channel = np.full(1000, 0.2, dtype=np.float32)
    stereo = np.column_stack((channel, -channel))

    segments = detect_audio_segments(
        stereo,
        1000,
        threshold_dbfs=-40,
        window_ms=100,
        merge_gap_ms=0,
        minimum_duration_ms=100,
    )

    assert len(segments) == 1
    assert segments[0]["peak_window_rms_dbfs"] > -15


def test_detect_audio_segments_rejects_invalid_input():
    segments = detect_audio_segments(np.array([], dtype=np.float32), 1000)

    assert segments == []


def test_detect_audio_segments_rejects_invalid_sample_rate_and_non_finite_samples():
    with pytest.raises(ValueError, match="sample_rate"):
        detect_audio_segments(np.ones(100, dtype=np.float32), 0)
    with pytest.raises(ValueError, match="finite"):
        detect_audio_segments(np.array([np.nan], dtype=np.float32), 1000)


def test_record_loopback_writes_wav_and_metadata(tmp_path, monkeypatch):
    fake_audio = FakePyAudio()
    clock_values = iter((0.0, 0.0, 0.1))
    monkeypatch.setattr("scripts.capture_game_audio.time.monotonic", lambda: next(clock_values))
    output = tmp_path / "capture.wav"

    metadata = record_loopback(
        output,
        0.05,
        False,
        fake_audio,
        start_delay=0,
        label="Nameless response",
        strref=59168,
    )

    assert output.exists()
    assert output.with_suffix(".json").exists()
    assert metadata["strref"] == 59168
    assert metadata["label"] == "Nameless response"
    assert fake_audio.stream.closed
    assert fake_audio.terminated


def test_analyze_capture_reads_wav_and_reports_signal_regions(tmp_path):
    sample_rate = 1000
    samples = np.zeros(1000, dtype=np.float32)
    samples[200:600] = 0.2
    source = tmp_path / "capture.wav"
    sf.write(source, samples, sample_rate, subtype="PCM_16")

    report = analyze_capture(
        source,
        threshold_dbfs=-40,
        window_ms=50,
        merge_gap_ms=0,
        minimum_duration_ms=100,
    )

    assert report["duration_seconds"] == 1.0
    assert report["sample_rate"] == sample_rate
    assert len(report["segments"]) == 1
    assert report["segments"][0]["start_seconds"] == 0.2
    assert report["segments"][0]["end_seconds"] == 0.6
