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


def test_runtime_reports_load_heartbeat_age_and_stalled_state(monkeypatch):
    monkeypatch.setattr(server, "MODEL_STATUS", {
        "status": "unloaded", "engine_id": "drama3-w4a8", "loaded_at": None,
    })
    monkeypatch.setattr(server, "time", lambda: 200.0)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    server.set_model_status("loading")
    server.model_loading_stage(10, "Sprawdzam środowisko", process_state="checking")
    monkeypatch.setattr(server, "time", lambda: 244.0)
    fresh = client.get("/api/runtime").json()["model"]
    assert fresh["load_progress_age_seconds"] == 44
    assert fresh["load_stalled"] is False
    assert fresh["load_process_state"] == "checking"

    monkeypatch.setattr(server, "time", lambda: 246.0)
    stalled = client.get("/api/runtime").json()["model"]
    assert stalled["load_progress_age_seconds"] == 46
    assert stalled["load_elapsed_seconds"] == 46
    assert stalled["load_stalled"] is True


def test_runtime_load_stage_refreshes_heartbeat(monkeypatch):
    monkeypatch.setattr(server, "MODEL_STATUS", {
        "status": "unloaded", "engine_id": "drama3-w4a8", "loaded_at": None,
    })
    clock = iter([100.0, 120.0, 130.0])
    monkeypatch.setattr(server, "time", lambda: next(clock))

    server.set_model_status("loading")
    server.model_loading_stage(25, "Weryfikuję pliki", process_state="checking")

    assert server.MODEL_STATUS["load_started_at"] == 100.0
    assert server.MODEL_STATUS["load_progress_updated_at"] == 120.0
    assert server.MODEL_STATUS["load_process_state"] == "checking"


def test_runtime_infers_comfyui_wait_state_from_existing_two_argument_progress_callback(monkeypatch):
    monkeypatch.setattr(server, "MODEL_STATUS", {
        "status": "unloaded", "engine_id": "drama3-w4a8", "loaded_at": None,
    })

    server.set_model_status("loading")
    server.model_loading_stage(70, "Proces ComfyUI działa, oczekuję na API (/system_stats)")

    assert server.MODEL_STATUS["load_process_state"] == "waiting_api"


def test_runtime_flags_comfyui_api_wait_after_one_minute_even_when_heartbeats_continue(monkeypatch):
    monkeypatch.setattr(server, "MODEL_STATUS", {
        "status": "unloaded", "engine_id": "drama3-w4a8", "loaded_at": None,
    })
    clock = [100.0]
    monkeypatch.setattr(server, "time", lambda: clock[0])
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    server.set_model_status("loading")
    server.model_loading_stage(70, "Proces ComfyUI działa, oczekuję na API (/system_stats)")
    clock[0] = 155.0
    server.model_loading_stage(70, "Proces ComfyUI działa, oczekuję na API · 55 s")
    fresh = client.get("/api/runtime").json()["model"]
    assert fresh["load_progress_age_seconds"] == 0
    assert fresh["load_waiting_api_too_long"] is False

    clock[0] = 161.0
    waiting = client.get("/api/runtime").json()["model"]
    assert waiting["load_progress_age_seconds"] == 6
    assert waiting["load_process_state_age_seconds"] == 61
    assert waiting["load_waiting_api_too_long"] is True


def test_runtime_does_not_call_slow_non_monitored_model_load_a_stall(monkeypatch):
    monkeypatch.setattr(server, "MODEL_STATUS", {
        "status": "unloaded", "engine_id": "voxcpm2", "loaded_at": None,
    })
    clock = [100.0]
    monkeypatch.setattr(server, "time", lambda: clock[0])
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    server.set_model_status("loading", engine_id="voxcpm2")
    server.model_loading_stage(45, "Wczytywanie wag")
    clock[0] = 1000.0
    model = client.get("/api/runtime").json()["model"]

    assert model["load_progress_age_seconds"] == 900
    assert model["load_stalled"] is False
