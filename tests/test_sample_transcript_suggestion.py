from fastapi.testclient import TestClient
import io
import soundfile as sf
import numpy as np

from app import server


def test_sample_suggestion_uses_selected_audio_without_saving(tmp_path, monkeypatch):
    folder = tmp_path / "narrator"
    folder.mkdir()
    sf.write(folder / "sample.wav", np.zeros(16000, dtype=np.float32), 16000)
    samples = {"narrator": [{"id": "sample", "origin": "external", "language": "pl", "text": ""}]}
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    monkeypatch.setattr(server, "STATE", {**server.STATE, "voice_samples": samples})

    class Whisper:
        def status(self):
            return {"ready": True}

        def transcribe(self, data, language):
            assert sf.info(io.BytesIO(data)).frames == 16000
            assert language == "pl"
            return {"text": "Witaj, podróżniku."}

    monkeypatch.setattr(server, "_asr_runtime", lambda: Whisper())
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.post("/api/voices/narrator/samples/sample/transcript/suggest", headers={"Origin": "http://127.0.0.1:8765"}, json={"language": "pl"})
    assert response.status_code == 200
    assert response.json()["text"] == "Witaj, podróżniku."
    assert response.json()["confirmed"] is False
    assert server.STATE["voice_samples"] == samples


def test_sample_suggestion_rejects_missing_whisper(tmp_path, monkeypatch):
    folder = tmp_path / "narrator"
    folder.mkdir()
    sf.write(folder / "sample.wav", np.zeros(16000, dtype=np.float32), 16000)
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    monkeypatch.setattr(server, "STATE", {**server.STATE, "voice_samples": {"narrator": [{"id": "sample"}]}})

    class Whisper:
        def status(self):
            return {"ready": False}

    monkeypatch.setattr(server, "_asr_runtime", lambda: Whisper())
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.post("/api/voices/narrator/samples/sample/transcript/suggest", headers={"Origin": "http://127.0.0.1:8765"}, json={"language": "en"})
    assert response.status_code == 409
    assert "Whisper" in response.json()["detail"]


def test_active_reference_suggestion_accepts_large_polish_audio(tmp_path, monkeypatch):
    audio = tmp_path / "reference.wav"
    sf.write(audio, np.zeros(420 * 48000, dtype=np.int16), 48000, subtype="PCM_16")
    assert audio.stat().st_size > server.hybrid_dubbing.MAX_SOURCE_AUDIO_BYTES
    profile = {"kind": "upload", "reference_language": "pl"}
    monkeypatch.setattr(server, "profile_reference", lambda *args: (profile, audio, ""))

    class Whisper:
        def status(self):
            return {"ready": True}

        def transcribe(self, data, language):
            assert sf.info(io.BytesIO(data)).samplerate == 16000
            assert language == "pl"
            return {"text": "Witaj, podróżniku."}

    monkeypatch.setattr(server, "_asr_runtime", lambda: Whisper())
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.post("/api/voices/narrator/transcript/suggest", headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 200
    assert response.json()["confirmed"] is False
