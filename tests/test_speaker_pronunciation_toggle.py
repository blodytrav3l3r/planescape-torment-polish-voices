from fastapi.testclient import TestClient

from app import server


def test_speaker_can_disable_dictionary_without_affecting_other_speakers(monkeypatch, tmp_path):
    state = {
        **server.STATE,
        "voice_profiles": {"dakkon": {"kind": "missing", "controls": {}}},
        "pronunciation_rules": [
            {"id": "test", "term": "Cóż", "spoken_as": "Kóż", "speaker_id": None, "enabled": True}
        ],
    }
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    headers = {"Origin": "http://127.0.0.1:8765"}
    response = client.put("/api/voices/dakkon/settings", json={"pronunciation_enabled": False}, headers=headers)
    assert response.status_code == 200
    assert response.json()["pronunciation_enabled"] is False
    assert server.speech_text_for_speaker("Cóż?", "dakkon", server.state_snapshot()) == "Cóż?"
    assert server.speech_text_for_speaker("Cóż?", "circlez", server.state_snapshot()) == "Kóż?"


def test_pronunciation_toggle_rejects_non_boolean(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.put("/api/voices/dakkon/settings", json={"pronunciation_enabled": "false"},
                          headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 400
