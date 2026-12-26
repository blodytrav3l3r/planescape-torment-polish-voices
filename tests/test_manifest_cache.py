import os
import json
from struct import pack

import pytest

from scripts import build_dialogue_manifest


@pytest.fixture
def manifest_sources(tmp_path):
    config_directory = tmp_path / "config"
    game_root = tmp_path / "game"
    mod_parent = tmp_path / "english-mod"
    mod_root = mod_parent / "PST_AI_Voices"
    (game_root / "lang" / "pl_PL").mkdir(parents=True)
    (mod_root / "tra" / "en_US").mkdir(parents=True)
    (game_root / "lang" / "pl_PL" / "dialog.tlk").write_bytes(pack("<8sHII", b"TLK V1  ", 0, 0, 18))
    (game_root / "chitin.key").write_bytes(pack("<8sIIII", b"KEY V1  ", 0, 0, 24, 24))
    (mod_parent / "setup-PST_AI_Voices.tp2").write_text("", encoding="utf-8")
    config_directory.mkdir()
    config_path = config_directory / "local.toml"
    config_path.write_text(
        f'[game]\nroot = "{game_root.as_posix()}"\nlanguage = "pl_PL"\n'
        f'[source_mod]\nenglish_root = "{mod_parent.as_posix()}"\n'
        '[paths]\nmanifest = "../generated/dialogues.json"\n',
        encoding="utf-8",
    )
    return config_path, game_root, mod_parent, mod_root


def test_manifest_cache_reuses_valid_outputs_without_rebuilding(manifest_sources, monkeypatch):
    config_path, _, _, _ = manifest_sources
    output_path = config_path.parent.parent / "generated" / "dialogues.json"

    first = build_dialogue_manifest.build_manifest_if_needed(config_path)
    manifest_mtime = output_path.stat().st_mtime_ns

    monkeypatch.setattr(
        build_dialogue_manifest,
        "build_manifest",
        lambda *_args, **_kwargs: pytest.fail("valid cache should skip manifest parsing"),
    )
    second = build_dialogue_manifest.build_manifest_if_needed(config_path)

    assert first["cached"] is False
    assert second["cached"] is True
    assert output_path.stat().st_mtime_ns == manifest_mtime
    assert json.loads(output_path.read_text(encoding="utf-8"))["dialogue_reference_index"] == {}


def test_manifest_cache_invalidates_for_source_changes_and_corrupt_outputs(manifest_sources):
    config_path, _, mod_parent, _ = manifest_sources
    output_path = config_path.parent.parent / "generated" / "dialogues.json"
    report_path = output_path.with_name("dialogues-report.json")

    build_dialogue_manifest.build_manifest_if_needed(config_path)
    (mod_parent / "setup-PST_AI_Voices.tp2").write_text("// changed source\n", encoding="utf-8")
    changed_source = build_dialogue_manifest.build_manifest_if_needed(config_path)

    assert changed_source["cached"] is False
    report_path.write_text("corrupt", encoding="utf-8")
    changed_output = build_dialogue_manifest.build_manifest_if_needed(config_path)
    assert changed_output["cached"] is False


def test_manifest_cache_invalidates_when_referenced_audio_appears(manifest_sources):
    config_path, _, mod_parent, mod_root = manifest_sources
    tp2_path = mod_parent / "setup-PST_AI_Voices.tp2"
    tra_path = mod_root / "tra" / "en_US" / "able_voices.tra"
    audio_path = mod_root / "audio" / "able" / "ABLE001.WAV"
    tp2_path.write_text(
        "BEGIN 1\nCOPY ~PST_AI_Voices/audio/able~ ~override~\n"
        "LOAD_TRA ~PST_AI_Voices/tra/en_US/able_voices.tra~\n",
        encoding="cp1252",
    )
    tra_path.write_text("@1 = ~Hello.~ [ABLE001]\n", encoding="cp1252")

    build_dialogue_manifest.build_manifest_if_needed(config_path)
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"wav")
    changed_audio = build_dialogue_manifest.build_manifest_if_needed(config_path)

    assert changed_audio["cached"] is False
    assert changed_audio["summary"]["with_original_audio"] == 1
    audio_path.unlink()
    removed_audio = build_dialogue_manifest.build_manifest_if_needed(config_path)
    assert removed_audio["cached"] is False
    assert removed_audio["summary"]["with_original_audio"] == 0


def test_manifest_cache_hashes_sources_and_supports_forced_rebuild(manifest_sources):
    config_path, _, mod_parent, _ = manifest_sources
    tp2_path = mod_parent / "setup-PST_AI_Voices.tp2"
    build_dialogue_manifest.build_manifest_if_needed(config_path)
    tp2_path.write_text("// content A\n", encoding="utf-8")
    build_dialogue_manifest.build_manifest_if_needed(config_path)
    original_stat = tp2_path.stat()

    tp2_path.write_text("// content B\n", encoding="utf-8")
    tp2_path.touch()
    os.utime(tp2_path, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
    same_metadata_change = build_dialogue_manifest.build_manifest_if_needed(config_path)
    forced = build_dialogue_manifest.build_manifest_if_needed(config_path, force=True)

    assert same_metadata_change["cached"] is False
    assert forced["cached"] is False


def test_tra_parser_preserves_escaped_tildes_multiline_text_and_optional_resrefs(tmp_path):
    tra_path = tmp_path / "sample.tra"
    tra_path.write_text(
        "@1 = ~Text with ~~escaped tildes~~ and café.~ [VOICE001]\n"
        "@2 = ~Wielowierszowy\ntekst bez resref.~\n"
        "@broken = brak tekstu\n"
        "@3 = ~Pojedynczy tekst.~ [VOICE003]\n",
        encoding="cp1252",
    )

    assert build_dialogue_manifest.parse_tra(tra_path) == [
        {
            "strref": 1,
            "english_text": "Text with ~escaped tildes~ and café.",
            "resref": "VOICE001",
            "ordinal": 0,
        },
        {
            "strref": 2,
            "english_text": "Wielowierszowy\ntekst bez resref.",
            "resref": None,
            "ordinal": 1,
        },
        {
            "strref": 3,
            "english_text": "Pojedynczy tekst.",
            "resref": "VOICE003",
            "ordinal": 2,
        },
    ]
    tra_path.write_text("@4 = ~unterminated ~~ escaped tilde", encoding="cp1252")
    with pytest.raises(ValueError, match="Niedomknięty tekst WeiDU"):
        build_dialogue_manifest.parse_tra(tra_path)


def test_atomic_manifest_write_preserves_previous_file_on_replace_error(tmp_path, monkeypatch):
    destination = tmp_path / "dialogues.json"
    destination.write_text("previous valid output", encoding="utf-8")

    def fail_replace(_source, _destination):
        raise OSError("simulated interrupted replacement")

    monkeypatch.setattr(build_dialogue_manifest.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated interrupted"):
        build_dialogue_manifest.write_text_atomically(destination, "new output")

    assert destination.read_text(encoding="utf-8") == "previous valid output"
    assert list(tmp_path.glob("*.tmp")) == []
