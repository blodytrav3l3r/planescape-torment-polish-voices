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
