import os
from pathlib import Path

from scripts import build_dialogue_manifest


def test_referenced_audio_presence_matches_each_resref_to_its_group_file(monkeypatch, tmp_path):
    tra_root = tmp_path / "tra"
    audio_root = tmp_path / "audio"
    tra_root.mkdir()
    (audio_root / "companions").mkdir(parents=True)
    (audio_root / "unknown").mkdir()
    (audio_root / "companions" / "HELLO.WAV").write_bytes(b"audio")
    (tra_root / "dakkon_voices.tra").write_text(
        "@1 = ~A greeting.~ [HELLO]\n"
        "@2 = ~The same recording is reused.~ [HELLO]\n"
        "@3 = ~No recording exists.~ [ABSENT]\n",
        encoding="cp1252",
    )
    (tra_root / "unmapped_voices.tra").write_text(
        "@4 = ~Unknown speaker.~ [UNKNOWN]\n",
        encoding="cp1252",
    )
    monkeypatch.setattr(
        build_dialogue_manifest,
        "load_speaker_groups",
        lambda _: {"dakkon_voices.tra": "companions"},
    )
    original_scandir = os.scandir
    scanned_directories = []

    def tracked_scandir(path):
        scanned_directories.append(path)
        return original_scandir(path)

    monkeypatch.setattr(build_dialogue_manifest.os, "scandir", tracked_scandir)

    result = build_dialogue_manifest._referenced_audio_presence(
        tmp_path / "mod.tp2", tra_root, audio_root
    )

    expected = [
        ("companions", "ABSENT", (audio_root / "companions" / "ABSENT.WAV").is_file()),
        ("companions", "HELLO", (audio_root / "companions" / "HELLO.WAV").is_file()),
        ("companions", "HELLO", (audio_root / "companions" / "HELLO.WAV").is_file()),
        ("unknown", "UNKNOWN", (audio_root / "unknown" / "UNKNOWN.WAV").is_file()),
    ]

    assert result == expected
    audio_directories = [path for path in scanned_directories if Path(path).parent == audio_root]
    assert audio_directories == [audio_root / "companions", audio_root / "unknown"]


def test_referenced_audio_presence_preserves_filesystem_case_rules(monkeypatch, tmp_path):
    tra_root = tmp_path / "tra"
    audio_root = tmp_path / "audio"
    tra_root.mkdir()
    directory = audio_root / "companions"
    directory.mkdir(parents=True)
    (directory / "hello.wav").write_bytes(b"audio")
    (tra_root / "dakkon_voices.tra").write_text("@1 = ~A greeting.~ [HELLO]\n", encoding="cp1252")
    monkeypatch.setattr(
        build_dialogue_manifest,
        "load_speaker_groups",
        lambda _: {"dakkon_voices.tra": "companions"},
    )

    result = build_dialogue_manifest._referenced_audio_presence(
        tmp_path / "mod.tp2", tra_root, audio_root
    )

    assert result == [("companions", "HELLO", (directory / "HELLO.WAV").is_file())]


def test_referenced_audio_presence_falls_back_when_directory_cannot_be_listed(monkeypatch, tmp_path):
    tra_root = tmp_path / "tra"
    audio_root = tmp_path / "audio"
    tra_root.mkdir()
    directory = audio_root / "companions"
    directory.mkdir(parents=True)
    (directory / "HELLO.WAV").write_bytes(b"audio")
    (tra_root / "dakkon_voices.tra").write_text("@1 = ~A greeting.~ [HELLO]\n", encoding="cp1252")
    monkeypatch.setattr(
        build_dialogue_manifest,
        "load_speaker_groups",
        lambda _: {"dakkon_voices.tra": "companions"},
    )
    original_scandir = os.scandir

    def deny_audio_directory(path):
        if Path(path) == directory:
            raise PermissionError("directory listing denied")
        return original_scandir(path)

    monkeypatch.setattr(build_dialogue_manifest.os, "scandir", deny_audio_directory)

    result = build_dialogue_manifest._referenced_audio_presence(
        tmp_path / "mod.tp2", tra_root, audio_root
    )

    assert result == [("companions", "HELLO", (directory / "HELLO.WAV").is_file())]
