import pytest

from scripts import build_dialogue_manifest


def test_load_config_requires_user_config_instead_of_example(monkeypatch, tmp_path):
    local_config = tmp_path / "config" / "local.toml"
    example_config = tmp_path / "config" / "project.example.toml"
    example_config.parent.mkdir()
    example_config.write_text('[game]\nroot = "L:/path/to/game"\n', encoding="utf-8")
    monkeypatch.setattr(build_dialogue_manifest, "CONFIG_PATHS", (local_config, example_config))
    monkeypatch.delenv("PST_TEST_CONFIG_PATH", raising=False)

    with pytest.raises(FileNotFoundError, match="config/local.toml"):
        build_dialogue_manifest.load_config()


def test_load_config_requires_game_path(monkeypatch, tmp_path):
    local_config = tmp_path / "local.toml"
    local_config.write_text('[game]\nroot = ""\n', encoding="utf-8")
    monkeypatch.setattr(build_dialogue_manifest, "CONFIG_PATHS", (local_config,))
    monkeypatch.delenv("PST_TEST_CONFIG_PATH", raising=False)

    with pytest.raises(ValueError, match=r"game\]\.root"):
        build_dialogue_manifest.load_config()


def test_missing_english_mod_error_explains_required_local_paths(tmp_path):
    game_root = tmp_path / "game"
    dialog_tlk = game_root / "lang" / "pl_PL" / "dialog.tlk"
    dialog_tlk.parent.mkdir(parents=True)
    dialog_tlk.write_bytes(b"placeholder")
    config_path = tmp_path / "config" / "local.toml"
    config_path.parent.mkdir()
    config_path.write_text(
        f'[game]\nroot = "{game_root.as_posix()}"\n'
        f'[source_mod]\nenglish_root = "{(tmp_path / "missing-mod").as_posix()}"\n',
        encoding="utf-8",
    )

    with pytest.raises(FileNotFoundError, match="setup-PST_AI_Voices.tp2"):
        build_dialogue_manifest.build_manifest(config_path)


def test_manifest_writes_complete_dialogue_reference_index(monkeypatch, tmp_path):
    project_root = tmp_path / "project"
    config_directory = project_root / "config"
    game_root = project_root / "game"
    mod_parent = project_root / "english-mod"
    (config_directory).mkdir(parents=True)
    (game_root / "lang" / "pl_PL").mkdir(parents=True)
    (game_root / "lang" / "pl_PL" / "dialog.tlk").write_bytes(
        b"TLK V1  " + b"\x00\x00" + b"\x00\x00\x00\x00" + b"\x12\x00\x00\x00"
    )
    (game_root / "chitin.key").write_bytes(b"KEY V1  " + b"\x00" * 16)
    (mod_parent / "PST_AI_Voices" / "tra" / "en_US").mkdir(parents=True)
    (mod_parent / "PST_AI_Voices" / "tra" / "en_US" / "hero_voices.tra").write_text(
        "@42 = ~A test line.~ [TEST001]\n", encoding="utf-8",
    )
    (mod_parent / "setup-PST_AI_Voices.tp2").write_text("", encoding="utf-8")
    local_config = config_directory / "local.toml"
    local_config.write_text(
        f'[game]\nroot = "{game_root.as_posix()}"\nlanguage = "pl_PL"\n'
        f'[source_mod]\nenglish_root = "{mod_parent.as_posix()}"\n'
        '[paths]\nmanifest = "../manifests/generated/dialogues.json"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(build_dialogue_manifest, "CONFIG_PATHS", (local_config,))
    monkeypatch.setattr(build_dialogue_manifest, "load_dialog_resources", lambda _root: {42: ["DTEST"]})
    monkeypatch.delenv("PST_TEST_CONFIG_PATH", raising=False)

    manifest, _ = build_dialogue_manifest.build_manifest()

    assert (project_root / "manifests" / "generated" / "dialogues.json").is_file()
    assert manifest["schema_version"] == 2
    assert manifest["dialogue_reference_index"] == {"42": ["DTEST"]}
