import numpy as np
import pytest
import soundfile as sf

from app.audio_storage import convert_audio_file, normalize_audio_output_profile, write_audio_file
from app.server import audio_artifact_path, active_generated_path, update_audio_storage_marker


def test_audio_output_profile_rejects_unsupported_or_out_of_range_values():
    with pytest.raises(ValueError):
        normalize_audio_output_profile({"format": "mp3", "quality": "balanced", "sample_rate": "source"})
    with pytest.raises(ValueError):
        normalize_audio_output_profile({"format": "ogg", "quality": "extreme", "sample_rate": "source"})
    with pytest.raises(ValueError):
        normalize_audio_output_profile({"format": "ogg", "quality": "balanced", "sample_rate": "11025"})


@pytest.mark.parametrize("audio_format,suffix", [("wav", ".wav"), ("flac", ".flac"), ("ogg", ".ogg")])
def test_audio_writer_encodes_valid_mono_audio_in_selected_format(tmp_path, audio_format, suffix):
    destination = tmp_path / f"voice{suffix}"
    profile = normalize_audio_output_profile({"format": audio_format, "quality": "balanced", "sample_rate": "source"})
    samples = np.sin(np.linspace(0, 100, 48000, dtype=np.float32))

    info = write_audio_file(samples, 48000, destination, profile)

    assert info["format"] == audio_format
    assert destination.is_file()
    assert sf.info(destination).samplerate == 48000
    assert sf.info(destination).channels == 1
    assert sf.info(destination).frames == 48000
    decoded, _ = sf.read(destination, dtype="float32")
    assert np.isfinite(decoded).all()


def test_batch_conversion_preserves_duration_and_reports_size(tmp_path):
    source = tmp_path / "source.wav"
    destination = tmp_path / "compact.ogg"
    samples = np.sin(np.linspace(0, 50, 24000, dtype=np.float32))
    sf.write(source, samples, 24000, subtype="PCM_16")
    profile = normalize_audio_output_profile({"format": "ogg", "quality": "compact", "sample_rate": "22050"})

    result = convert_audio_file(source, destination, profile)

    assert result["source_bytes"] == source.stat().st_size
    assert result["output_bytes"] == destination.stat().st_size
    assert result["duration_seconds"] == pytest.approx(1.0, abs=0.01)
    assert sf.info(destination).samplerate == 22050


def test_audio_artifact_resolver_keeps_legacy_wav_and_rejects_traversal(tmp_path, monkeypatch):
    from app import server

    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    line = {"id": "dakkon-audio", "group_id": "companions", "speaker_id": "dakkon"}
    legacy = server.generated_path(line)
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b"old wav")

    assert active_generated_path(line) == legacy
    assert audio_artifact_path(line, "..\\outside.wav") is None
    assert audio_artifact_path(line, "dakkon-audio.variant-0123456789ab.ogg") == legacy.parent / "dakkon-audio.variant-0123456789ab.ogg"


def test_audio_artifact_resolver_rejects_symlink_escape_with_pre_resolved_parent(tmp_path, monkeypatch):
    from app import server

    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "generated")
    line = {"id": "dakkon-audio", "group_id": "companions", "speaker_id": "dakkon"}
    parent = server.generated_path(line).parent
    parent.mkdir(parents=True)
    outside_audio = tmp_path / "outside.wav"
    outside_audio.write_bytes(b"outside audio")
    escaped_audio = parent / "dakkon-audio.wav"
    try:
        escaped_audio.symlink_to(outside_audio)
    except OSError as error:
        pytest.skip(f"Symlinks are unavailable: {error}")

    assert audio_artifact_path(line, escaped_audio.name, resolved_parent=parent.resolve()) is None


def test_storage_marker_preserves_prior_active_variant(tmp_path, monkeypatch):
    from app import server

    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    line = {"id": "dakkon-audio", "group_id": "companions", "speaker_id": "dakkon"}
    legacy = server.generated_path(line)
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b"legacy")

    marker = update_audio_storage_marker(
        line,
        "dakkon-audio.ogg",
        {"format": "ogg", "quality": "balanced", "sample_rate": "22050"},
    )

    assert marker["audio_storage"]["active_file"] == "dakkon-audio.ogg"
    assert marker["audio_storage"]["variants"][0]["filename"] == legacy.name


def test_audio_library_recovers_variant_left_by_interrupted_replace(tmp_path, monkeypatch):
    from app import server

    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    line = {"id": "dakkon-audio", "group_id": "companions", "speaker_id": "dakkon"}
    recovered = server.generated_path(line).with_name("dakkon-audio.variant-0123456789ab.wav")
    recovered.parent.mkdir(parents=True)
    recovered.write_bytes(b"recoverable audio")

    assert server.active_generated_path(line) == recovered
    variants = server.audio_storage_variants(line)
    assert variants[0]["filename"] == recovered.name
    assert variants[0]["active"] is True
    assert variants[0]["recovered"] is True


def test_converter_rejects_oversized_input_before_decoding(tmp_path, monkeypatch):
    import app.audio_storage as audio_storage

    source = tmp_path / "oversized.wav"
    source.write_bytes(b"audio data")
    monkeypatch.setattr(audio_storage, "MAX_CONVERSION_SOURCE_BYTES", 4)

    with pytest.raises(ValueError, match="32 MB"):
        convert_audio_file(source, tmp_path / "output.ogg", {"format": "ogg", "quality": "balanced", "sample_rate": "source"})


def test_converter_rejects_expanded_audio_that_exceeds_memory_budget(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import app.audio_storage as audio_storage

    source = tmp_path / "compressed.wav"
    sf.write(source, np.zeros(8000, dtype=np.float32), 8000, subtype="PCM_16")
    monkeypatch.setattr(audio_storage.sf, "info", lambda path: SimpleNamespace(frames=10_000_000, samplerate=96_000, channels=2, duration=104.16))

    with pytest.raises(ValueError, match="bezpieczny limit pamięci"):
        convert_audio_file(source, tmp_path / "output.ogg", {"format": "ogg", "quality": "balanced", "sample_rate": "source"})
