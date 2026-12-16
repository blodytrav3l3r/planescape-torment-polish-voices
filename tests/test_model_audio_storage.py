import json
from pathlib import Path

import pytest

from app import model_audio_storage


ENGINES = {"voxcpm2", "reverb"}
LINE = {"id": "line-1", "group_id": "companions", "speaker_id": "dakkon"}


def test_record_path_is_deterministic_and_scoped_to_model(tmp_path):
    first = model_audio_storage.record_path(LINE, "voxcpm2", tmp_path, ENGINES)
    second = model_audio_storage.record_path(LINE, "voxcpm2", tmp_path, ENGINES)

    assert first == second
    assert first == tmp_path / "voxcpm2" / "companions" / "dakkon" / "line-1.json"


def test_record_path_rejects_unsafe_line_identifiers(tmp_path):
    with pytest.raises(ValueError, match="identyfikator"):
        model_audio_storage.record_path({**LINE, "id": "../escape"}, "voxcpm2", tmp_path, ENGINES)


def test_archive_round_trip_keeps_version_and_audio(tmp_path):
    source = tmp_path / "source.wav"
    source.write_bytes(b"audio")
    record_root = tmp_path / "records"
    writes = []

    revision = model_audio_storage.archive_audio(
        LINE, "voxcpm2", source, "signature", "spoken text", "a" * 32,
        record_root, ENGINES, lambda value: f"hash:{value}",
        lambda path, record: (writes.append(path), model_audio_storage.write_record(path, record)),
        revision_factory=lambda: "b" * 32,
        clock=lambda: 123.0,
    )

    assert revision == "b" * 32
    assert len(writes) == 2
    latest, latest_audio = model_audio_storage.read_audio(LINE, "voxcpm2", None, record_root, ENGINES)
    version, version_audio = model_audio_storage.read_audio(LINE, "voxcpm2", "a" * 32, record_root, ENGINES)
    assert latest == version
    assert latest["revision"] == revision
    assert latest["version"] == "a" * 32
    assert latest["text_sha256"] == "hash:spoken text"
    assert latest["created_at"] == 123.0
    assert latest_audio == version_audio
    assert latest_audio is not None and latest_audio.read_bytes() == b"audio"


def test_archive_rejects_invalid_generated_revision(tmp_path):
    source = tmp_path / "source.wav"
    source.write_bytes(b"audio")

    with pytest.raises(ValueError, match="wersja nagrania"):
        model_audio_storage.archive_audio(
            LINE, "voxcpm2", source, "signature", "text", None,
            tmp_path / "records", ENGINES, lambda value: value,
            model_audio_storage.write_record, revision_factory=lambda: "../escape",
        )


def test_read_audio_rejects_invalid_record_filename(tmp_path):
    record_path = model_audio_storage.record_path(LINE, "voxcpm2", tmp_path, ENGINES)
    record_path.parent.mkdir(parents=True)
    record_path.write_text(json.dumps({"filename": "../escape.wav"}), encoding="utf-8")

    record, audio = model_audio_storage.read_audio(LINE, "voxcpm2", None, tmp_path, ENGINES)

    assert record == {}
    assert audio is None


def test_read_audio_rejects_record_and_audio_symlinks(tmp_path):
    model_root = tmp_path / "model-root"
    record_path = model_audio_storage.record_path(LINE, "voxcpm2", model_root, ENGINES)
    record_path.parent.mkdir(parents=True)
    external_audio = tmp_path / "outside.wav"
    external_audio.write_bytes(b"valid audio")
    audio_name = f"{LINE['id']}.{'a' * 32}.wav"
    outside_record = tmp_path / "outside.json"
    outside_record.write_text(json.dumps({"filename": audio_name}), encoding="utf-8")
    try:
        record_path.symlink_to(outside_record)
    except OSError as error:
        pytest.skip(f"Symlinks are unavailable: {error}")

    assert model_audio_storage.read_audio(LINE, "voxcpm2", None, model_root, ENGINES) == ({}, None)
    record_path.unlink()
    audio_path = record_path.parent / audio_name
    audio_path.symlink_to(external_audio)
    record_path.write_text(json.dumps({"filename": audio_name}), encoding="utf-8")

    record, audio = model_audio_storage.read_audio(LINE, "voxcpm2", None, model_root, ENGINES)

    assert record == {"filename": audio_name}
    assert audio is None
