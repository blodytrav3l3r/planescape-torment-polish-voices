import json
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf

from app.audio_storage import convert_audio_file, normalize_audio_output_profile, write_audio_file
from app.server import audio_artifact_path, active_generated_path, update_audio_storage_marker


def test_server_import_defers_scipy_until_audio_processing():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import app.server; print('scipy' in sys.modules)",
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout.strip() == "False"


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


def test_generated_path_reuses_immutable_path_components(tmp_path, monkeypatch):
    from app import server

    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    server._generated_path_cached.cache_clear()
    line = {"id": "dakkon-audio", "group_id": "companions", "speaker_id": "dakkon"}

    first = server.generated_path(line)
    second = server.generated_path(line)

    assert first == tmp_path / "companions" / "dakkon" / "dakkon-audio.wav"
    assert second is first
    assert server._generated_path_cached.cache_info().hits == 1

    other_root = tmp_path / "other-project"
    monkeypatch.setattr(server, "GENERATED_DIR", other_root)
    third = server.generated_path(line)

    assert third == other_root / "companions" / "dakkon" / "dakkon-audio.wav"
    assert third is not first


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


def test_audio_library_uses_one_file_inventory_instead_of_scanning_each_missing_line(tmp_path, monkeypatch):
    from app import server

    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    lines = [
        {"id": "dakkon-audio", "group_id": "companions", "speaker_id": "dakkon", "speaker_name": "Dakkon", "group_name": "Towarzysze", "strref": 4001, "english_text": "Hello", "polish_text": "Cześć"},
        {"id": "dakkon-missing", "group_id": "companions", "speaker_id": "dakkon", "speaker_name": "Dakkon", "group_name": "Towarzysze", "strref": 4002, "english_text": "Missing", "polish_text": "Brak"},
    ]
    audio = server.generated_path(lines[0])
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"audio")
    monkeypatch.setattr(server, "LINES", lines)
    monkeypatch.setattr(server, "state_snapshot", lambda: {"approved_ids": set()})
    monkeypatch.setattr(server, "effective_polish_text", lambda line, state: line["polish_text"])
    monkeypatch.setattr(server, "is_silent_strref", lambda line, state: False)
    monkeypatch.setattr(server, "active_generated_path", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("per-line audio scan")))

    result = server.audio_library(
        page=1, page_size=50, speaker_id=None, group_id=None, q="", file_format=None,
        sort_by="default", scan_id=None, refresh_audio_status=False,
    )

    assert result["total"] == 1
    assert result["items"][0]["id"] == "dakkon-audio"
    assert result["items"][0]["active_file"] == audio.name

    second_audio = server.generated_path(lines[1])
    second_audio.write_bytes(b"new audio")
    cached = server.audio_library(
        page=1, page_size=50, speaker_id=None, group_id=None, q="", file_format=None,
        sort_by="default", scan_id=None, refresh_audio_status=False,
    )
    refreshed = server.audio_library(
        page=1, page_size=50, speaker_id=None, group_id=None, q="", file_format=None,
        sort_by="default", scan_id=None, refresh_audio_status=True,
    )

    assert cached["total"] == 1
    assert refreshed["total"] == 2

    short_scan = "c" * 32

    def cancel_during_filter(line, state):
        server.AUDIO_LIBRARY_PROGRESS[short_scan] = {"state": "cancelled"}
        return line["polish_text"]

    monkeypatch.setattr(server, "effective_polish_text", cancel_during_filter)
    with pytest.raises(server.HTTPException) as cancelled_error:
        server.audio_library(
            page=1, page_size=50, speaker_id=None, group_id=None, q="cze", file_format=None,
            sort_by="default", scan_id=short_scan, refresh_audio_status=False,
        )
    assert cancelled_error.value.status_code == 409
    assert server.AUDIO_LIBRARY_PROGRESS[short_scan]["state"] == "cancelled"

    terminal_scan = "d" * 32

    def cancel_during_entry(line, state, marker=None, audio_path=None):
        server.AUDIO_LIBRARY_PROGRESS[terminal_scan] = {"state": "cancelled"}
        return {"id": line["id"]}

    monkeypatch.setattr(server, "audio_library_entry", cancel_during_entry)
    with pytest.raises(server.HTTPException) as terminal_error:
        server.audio_library(
            page=1, page_size=50, speaker_id=None, group_id=None, q="", file_format=None,
            sort_by="default", scan_id=terminal_scan, refresh_audio_status=False,
        )
    assert terminal_error.value.status_code == 409
    assert server.AUDIO_LIBRARY_PROGRESS[terminal_scan]["state"] == "cancelled"

    server.invalidate_project_audio_status_cache()
    cancelled_scan = "b" * 32
    server.AUDIO_LIBRARY_PROGRESS[cancelled_scan] = {"state": "cancelled"}
    with pytest.raises(server.HTTPException) as error:
        server.audio_library_audio_index(cancelled_scan)
    assert error.value.status_code == 409
    monkeypatch.setattr(server, "generated_audio_marker_inventory", lambda *args: (_ for _ in ()).throw(AssertionError("marker inventory rebuilt")))
    monkeypatch.setattr(server, "generated_audio_file_inventory", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("audio inventory rebuilt")))
    assert len(server.audio_library_audio_index()) == 2


def test_audio_library_selection_reuses_audio_index(tmp_path, monkeypatch):
    from app import server

    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    line = {"id": "circlez-selection", "group_id": "companions", "speaker_id": "circlez", "speaker_name": "Circlez", "group_name": "Towarzysze", "strref": 4101, "english_text": "Unique selection text", "polish_text": "Unikalny tekst"}
    audio = server.generated_path(line)
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"audio")
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "state_snapshot", lambda: {})
    monkeypatch.setattr(server, "effective_polish_text", lambda current, state: current["polish_text"])
    monkeypatch.setattr(server, "active_generated_path", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("per-line audio scan")))
    server.invalidate_project_audio_status_cache()

    result = server.audio_library_selection(
        speaker_id=None, group_id=None, q="unique", file_format=None, exclude_format=None,
    )

    assert result == {"ids": [line["id"]], "total": 1}


def test_audio_library_index_reads_markers_only_for_lines_with_multiple_files(tmp_path, monkeypatch):
    from app import server

    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    single = {"id": "single-audio", "group_id": "companions", "speaker_id": "dakkon"}
    multiple = {"id": "multiple-audio", "group_id": "companions", "speaker_id": "dakkon"}
    single_audio = server.generated_path(single)
    active_variant = server.generated_path(multiple).with_name("multiple-audio.variant-0123456789ab.ogg")
    single_audio.parent.mkdir(parents=True)
    single_audio.write_bytes(b"single")
    server.generated_path(multiple).write_bytes(b"canonical")
    active_variant.write_bytes(b"variant")
    server.audio_text_marker_path(multiple).write_text(json.dumps({
        "audio_storage": {"active_file": active_variant.name, "variants": [{"filename": active_variant.name}]},
    }), encoding="utf-8")
    monkeypatch.setattr(server, "LINES", [single, multiple])
    server.invalidate_project_audio_status_cache()
    markers_read = []
    original_read_marker = server.read_audio_marker_from_inventory

    def track_marker(line, inventory, *, copy_result=True):
        markers_read.append(line["id"])
        return original_read_marker(line, inventory, copy_result=copy_result)

    monkeypatch.setattr(server, "read_audio_marker_from_inventory", track_marker)

    indexed = server.audio_library_audio_index()

    assert markers_read == ["multiple-audio"]
    assert indexed[0][1] is None
    assert indexed[1][2] == active_variant


def test_active_audio_path_uses_validated_inventory_without_restat(tmp_path, monkeypatch):
    from app import server

    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    line = {"id": "inventory-audio", "group_id": "companions", "speaker_id": "dakkon"}
    audio = server.generated_path(line)
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"audio")

    class NoStatPath:
        def stat(self, *_args, **_kwargs):
            raise AssertionError("validated inventory entry should not be stat'ed again")

    indexed_path = NoStatPath()
    inventory = {audio.parent: {audio.name: (indexed_path, audio.stat().st_mtime)}}

    assert server.active_generated_path_from_inventory(
        line, {}, inventory, verify_current_files=False,
    ) is indexed_path


def test_audio_library_entry_falls_back_when_indexed_active_file_disappears(tmp_path, monkeypatch):
    from app import server

    line = dict(server.LINE_BY_ID["dakkon-audio"])
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    active = server.generated_path(line)
    fallback = active.with_name("dakkon-audio.variant-0123456789ab.ogg")
    active.parent.mkdir(parents=True)
    active.write_bytes(b"active")
    fallback.write_bytes(b"fallback")
    marker = {"audio_storage": {"active_file": active.name, "variants": [{"filename": fallback.name}]}}
    active.unlink()

    entry = server.audio_library_entry(line, {"approved_ids": set()}, marker, active)

    assert entry is not None
    assert entry["active_file"] == fallback.name


def test_audio_library_entry_rejects_replaced_external_symlink(tmp_path, monkeypatch):
    from app import server

    line = dict(server.LINE_BY_ID["dakkon-audio"])
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "generated")
    audio = server.generated_path(line)
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"inside")
    outside = tmp_path / "outside.wav"
    outside.write_bytes(b"outside file with private size")
    inventory = server.generated_audio_file_inventory([line], allow_internal_symlinks=True)
    audio.unlink()
    try:
        audio.symlink_to(outside)
    except OSError as error:
        pytest.skip(f"Symlinks are unavailable: {error}")

    entry = server.audio_library_entry(
        line, {"approved_ids": set()}, {}, inventory[audio.parent][audio.name][0],
    )

    assert entry is None


def test_generated_audio_inventory_rejects_external_symlinked_directory(tmp_path, monkeypatch):
    from app import server

    line = dict(server.LINE_BY_ID["dakkon-audio"])
    generated_root = tmp_path / "generated"
    monkeypatch.setattr(server, "GENERATED_DIR", generated_root)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "dakkon-audio.wav").write_bytes(b"outside")
    directory = server.generated_path(line).parent
    directory.parent.mkdir(parents=True)
    try:
        directory.symlink_to(outside, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"Directory symlinks are unavailable: {error}")

    inventory = server.generated_audio_file_inventory([line], allow_internal_symlinks=True)

    assert directory not in inventory


def test_generated_audio_inventory_rejects_directory_resolving_outside_root(tmp_path, monkeypatch):
    from app import server

    line = dict(server.LINE_BY_ID["dakkon-audio"])
    generated_root = tmp_path / "generated"
    outside = tmp_path / "outside"
    monkeypatch.setattr(server, "GENERATED_DIR", generated_root)
    directory = server.generated_path(line).parent
    original_resolve = server.Path.resolve

    def resolve_with_external_directory(path, *args, **kwargs):
        if path == directory:
            return outside
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(server.Path, "resolve", resolve_with_external_directory)

    inventory = server.generated_audio_file_inventory([line], allow_internal_symlinks=True)

    assert directory not in inventory


def test_audio_inventory_and_metadata_skip_symlink_resolution_errors(tmp_path, monkeypatch):
    from app import server

    line = dict(server.LINE_BY_ID["dakkon-audio"])
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "generated")
    audio = server.generated_path(line)
    directory = audio.parent
    original_resolve = server.Path.resolve

    def resolve_with_loop(path, *args, **kwargs):
        if path in {directory, audio}:
            raise RuntimeError("Symlink loop")
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(server.Path, "resolve", resolve_with_loop)

    assert server.generated_audio_file_inventory([line], allow_internal_symlinks=True) == {}
    assert server.safe_generated_audio_stat(audio, tmp_path / "generated", directory) is None


def test_safe_audio_stat_rejects_audio_resolving_to_another_line_directory(tmp_path, monkeypatch):
    from app import server

    line = dict(server.LINE_BY_ID["dakkon-audio"])
    generated_root = tmp_path / "generated"
    monkeypatch.setattr(server, "GENERATED_DIR", generated_root)
    audio = server.generated_path(line)
    other_audio = generated_root / "companions" / "other" / audio.name
    other_audio.parent.mkdir(parents=True)
    other_audio.write_bytes(b"other line audio")
    expected_parent = audio.parent
    original_resolve = server.Path.resolve

    def resolve_to_other_line(path, *args, **kwargs):
        if path == audio:
            return other_audio
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(server.Path, "resolve", resolve_to_other_line)

    assert server.safe_generated_audio_stat(audio, generated_root, expected_parent) is None


def test_audio_storage_variants_skip_paths_rejected_by_safe_stat(tmp_path, monkeypatch):
    from app import server

    line = dict(server.LINE_BY_ID["dakkon-audio"])
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    active = server.generated_path(line)
    variant = active.with_name("dakkon-audio.variant-0123456789ab.ogg")
    active.parent.mkdir(parents=True)
    active.write_bytes(b"active")
    variant.write_bytes(b"variant")
    original_safe_stat = server.safe_generated_audio_stat

    def reject_variant(path, root, expected_parent=None):
        return None if path.name == variant.name else original_safe_stat(path, root, expected_parent)

    monkeypatch.setattr(server, "safe_generated_audio_stat", reject_variant)

    result = server.audio_storage_variants(
        line,
        {"audio_storage": {"active_file": active.name, "variants": [{"filename": variant.name}]}},
        active,
    )

    assert [item["filename"] for item in result] == [active.name]


def test_legacy_audio_variants_keep_newest_first_order(tmp_path, monkeypatch):
    import os

    from app import server

    line = dict(server.LINE_BY_ID["dakkon-audio"])
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    active = server.generated_path(line)
    older = active.with_name("dakkon-audio.variant-0123456789ab.ogg")
    newer = active.with_name("dakkon-audio.variant-abcdef123456.flac")
    active.parent.mkdir(parents=True)
    active.write_bytes(b"active")
    older.write_bytes(b"older")
    newer.write_bytes(b"newer")
    os.utime(older, (100, 100))
    os.utime(newer, (200, 200))

    variants = server.audio_storage_variants(line, {})

    assert [item["filename"] for item in variants] == [active.name, newer.name, older.name]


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
