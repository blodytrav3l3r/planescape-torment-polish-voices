from fastapi.testclient import TestClient

from app import server


def _client():
    return TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})


def test_model_location_reports_active_root_and_restart_state(monkeypatch, tmp_path):
    active_root = tmp_path / "active-models"
    pending_root = tmp_path / "pending-models"
    monkeypatch.setattr(server, "MODEL_ROOT", active_root)
    monkeypatch.setattr(server, "PENDING_MODELS_ROOT", pending_root)
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)

    response = _client().get("/api/config/models")

    assert response.status_code == 200
    assert response.json() == {
        "active_root": str(active_root),
        "models_root": str(pending_root),
        "restart_required": True,
        "tasks_active": False,
    }


def test_game_location_reports_pending_path_without_changing_active_path(monkeypatch, tmp_path):
    active_root = tmp_path / "active-game"
    pending_root = tmp_path / "pending-game"
    monkeypatch.setattr(server, "GAME_ROOT_AT_START", active_root)
    monkeypatch.setattr(server, "PENDING_GAME_ROOT", pending_root)
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)

    response = _client().get("/api/config/game")

    assert response.status_code == 200
    assert response.json() == {
        "game_root": str(pending_root),
        "active_root": str(active_root),
        "restart_required": True,
        "tasks_active": False,
        "language": server.CONFIG.get("game", {}).get("language", "pl_PL"),
    }


def test_game_location_rechecks_jobs_before_saving_and_keeps_pending_value(monkeypatch, tmp_path):
    config_path = tmp_path / "config" / "local.toml"
    config_path.parent.mkdir()
    original_config = '[game]\nroot = "old-game"\n'
    config_path.write_text(original_config, encoding="utf-8")
    pending_root = tmp_path / "old-game"
    validated_root = tmp_path / "new-game"
    checks = iter((False, True))
    monkeypatch.setattr(server, "CONFIG_PATH", config_path)
    monkeypatch.setattr(server, "PENDING_GAME_ROOT", pending_root)
    monkeypatch.setattr(server, "validated_game_root", lambda _raw: validated_root)
    monkeypatch.setattr(server, "project_jobs_active", lambda: next(checks))

    response = _client().put("/api/config/game", json={"game_root": str(validated_root)})

    assert response.status_code == 409
    assert server.PENDING_GAME_ROOT == pending_root
    assert config_path.read_text(encoding="utf-8") == original_config


def test_model_location_can_validate_and_save_a_writable_directory(monkeypatch, tmp_path):
    config_path = tmp_path / "config" / "local.toml"
    config_path.parent.mkdir()
    config_path.write_text('[game]\nroot = "D:/Game"\n\n[paths]\nmodels = "../models"\nmanifest = "../manifest.json"\n', encoding="utf-8")
    active_root = tmp_path / "project-models"
    target_root = tmp_path / "data-drive" / "PST Models"
    target_root.mkdir(parents=True)
    monkeypatch.setattr(server, "CONFIG_PATH", config_path)
    monkeypatch.setattr(server, "MODEL_ROOT", active_root)
    monkeypatch.setattr(server, "PENDING_MODELS_ROOT", active_root)
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)

    client = _client()
    validated = client.post("/api/config/models/validate", json={"models_root": str(target_root)})
    saved = client.put("/api/config/models", json={"models_root": str(target_root)})

    assert validated.status_code == 200
    assert validated.json() == {"models_root": str(target_root.resolve()), "writable": True}
    assert saved.status_code == 200
    assert saved.json() == {
        "active_root": str(active_root),
        "models_root": str(target_root.resolve()),
        "restart_required": True,
    }
    config_text = config_path.read_text(encoding="utf-8")
    assert f'models = "{target_root.as_posix()}"' in config_text
    assert 'root = "D:/Game"' in config_text
    assert 'manifest = "../manifest.json"' in config_text


def test_model_location_rejects_non_directory_and_running_jobs(monkeypatch, tmp_path):
    non_directory = tmp_path / "model-file"
    non_directory.write_text("x", encoding="utf-8")
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    client = _client()

    rejected_path = client.post("/api/config/models/validate", json={"models_root": str(non_directory)})
    monkeypatch.setattr(server, "project_jobs_active", lambda: True)
    blocked_save = client.put("/api/config/models", json={"models_root": str(tmp_path)})

    assert rejected_path.status_code == 400
    assert blocked_save.status_code == 409


def test_model_location_does_not_replace_invalid_toml(monkeypatch, tmp_path):
    config_path = tmp_path / "config" / "local.toml"
    config_path.parent.mkdir()
    original_config = '[paths]\nmodels = "../models"\ninvalid = [\n'
    config_path.write_text(original_config, encoding="utf-8")
    target_root = tmp_path / "external-models"
    target_root.mkdir()
    monkeypatch.setattr(server, "CONFIG_PATH", config_path)
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)

    response = _client().put("/api/config/models", json={"models_root": str(target_root)})

    assert response.status_code == 409
    assert "nieprawidłowym TOML" in response.json()["detail"]
    assert config_path.read_text(encoding="utf-8") == original_config
