from fastapi.testclient import TestClient

from app import server


def test_game_voice_transcription_is_a_proposal(monkeypatch):
    class Whisper:
        def status(self):
            return {"ready": True}

        def transcribe(self, audio):
            assert audio == b"wav"
            return {"text": "Witaj!"}

    monkeypatch.setattr(server.game_voices, "wav", lambda root, key: b"wav")
    monkeypatch.setattr(server, "_asr_runtime", lambda: Whisper())
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.post("/api/game-voices/DEN031/transcript/suggest", headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 200
    assert response.json()["text"] == "Witaj!"
    assert response.json()["confirmed"] is False


def test_game_voice_transcription_requires_local_model(monkeypatch):
    class Whisper:
        def status(self):
            return {"ready": False}

    monkeypatch.setattr(server.game_voices, "wav", lambda root, key: b"wav")
    monkeypatch.setattr(server, "_asr_runtime", lambda: Whisper())
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    assert client.post("/api/game-voices/DEN031/transcript/suggest", headers={"Origin": "http://127.0.0.1:8765"}).status_code == 409
