from fastapi.testclient import TestClient

from app import server


def test_missing_reference_is_transcribed_and_saved_before_preview(tmp_path, monkeypatch):
    audio = tmp_path / "reference.wav"
    audio.write_bytes(b"reference audio")
    profile = {"kind": "upload", "filename": audio.name, "reference_language": "pl", "transcript": ""}
    monkeypatch.setattr(server, "VOICE_DIR", tmp_path)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "STATE", {**server.STATE, "voice_profiles": {"dakkon": profile}})
    calls = []

    class Whisper:
        def status(self):
            return {"ready": True}

        def transcribe(self, data, language):
            calls.append((data, language))
            return {"text": "Witaj, podróżniku."}

    monkeypatch.setattr(server, "_asr_runtime", lambda: Whisper())
    # Stop before loading the TTS engine, after the reference preparation step.
    monkeypatch.setattr(server, "load_selected_engine", lambda: (_ for _ in ()).throw(RuntimeError("test stop")))
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", raise_server_exceptions=False)
    response = client.post("/api/voices/dakkon/samples", headers={"Origin": "http://127.0.0.1:8765"}, json={"text": "Witaj", "preview": True})
    assert response.status_code == 500
    assert calls == [(b"reference audio", "pl")]
    saved = client.get("/api/voices/dakkon").json()["voice_reference"]
    assert saved["transcript"] == "Witaj, podróżniku."


def test_missing_transcript_blocks_preview_when_whisper_is_unavailable(tmp_path, monkeypatch):
    audio = tmp_path / "reference.wav"
    audio.write_bytes(b"reference audio")
    profile = {"kind": "upload", "filename": audio.name, "reference_language": "pl", "transcript": ""}
    monkeypatch.setattr(server, "VOICE_DIR", tmp_path)
    monkeypatch.setattr(server, "STATE", {**server.STATE, "voice_profiles": {"dakkon": profile}})

    class Whisper:
        def status(self):
            return {"ready": False}

    monkeypatch.setattr(server, "_asr_runtime", lambda: Whisper())
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.post("/api/voices/dakkon/samples", headers={"Origin": "http://127.0.0.1:8765"}, json={"text": "Witaj"})
    assert response.status_code == 409
    assert "Whisper" in response.json()["detail"]
    assert client.get("/api/voices/dakkon").json()["voice_reference"]["transcript"] == ""
