from fastapi.testclient import TestClient

from app import server


def test_runtime_reports_loading_stages_and_clears_on_failure(monkeypatch):
    monkeypatch.setattr(server, "MODEL_STATUS", {
        "status": "unloaded", "engine_id": "voxcpm2", "loaded_at": None,
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    server.set_model_status("loading")
    server.model_loading_stage(45, "Wczytywanie wag")
    model = client.get("/api/runtime").json()["model"]
    assert model["load_progress"] == 45
    assert model["load_stage"] == "Wczytywanie wag"
    server.set_model_status("error", last_error="test")
    model = client.get("/api/runtime").json()["model"]
    assert model["load_progress"] is None
    server.set_model_status("loaded", loaded_at=1)
    model = client.get("/api/runtime").json()["model"]
    assert model["load_progress"] == 100
