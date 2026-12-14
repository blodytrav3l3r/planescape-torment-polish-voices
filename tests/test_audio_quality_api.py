import io

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from app import server


class StubAsrRuntime:
    def status(self):
        return {"ready": True}

    def transcribe(self, audio_bytes):
        return {"text": "Nie można być tego pewnym."}


def _wav_bytes():
    buffer = io.BytesIO()
    sf.write(buffer, np.full(8000, 0.1, dtype=np.float32), 8000, format="WAV", subtype="PCM_16")
    return buffer.getvalue()


def _state():
    return {
        "selected_ids": [], "approved_ids": [], "voice_profiles": {}, "voice_samples": {},
        "local_voice_names": {}, "acting_directions": {}, "polish_text_overrides": {},
        "excluded_strrefs": [], "included_strrefs": [], "replace_original_strrefs": [],
        "tts_engine": "voxcpm2", "global_inference_steps": 30, "voice_quality_version": 7,
        "audio_output_profile": server.DEFAULT_AUDIO_OUTPUT_PROFILE,
    }


def test_quality_check_uses_only_saved_generated_audio_and_returns_local_diagnostics(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "STATE", _state())
    monkeypatch.setattr(server, "LINE_JOB_STATUS", {})
    monkeypatch.setattr(server, "_asr_runtime", lambda: StubAsrRuntime())
    destination = server.generated_path(line)
    destination.parent.mkdir(parents=True)
    destination.write_bytes(_wav_bytes())

    response = TestClient(server.app, base_url="http://127.0.0.1:8765").post(
        f"/api/audio/{line['id']}/quality-check",
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["line_id"] == line["id"]
    assert result["recognized_text"] == "Nie można być tego pewnym."
    assert 0 <= result["comparison"]["wer"] <= 1
    assert result["waveform"]["sample_rate"] == 8000
    assert result["informational_only"] is True


def test_quality_check_requires_generated_audio_and_local_asr_model(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "STATE", _state())
    monkeypatch.setattr(server, "LINE_JOB_STATUS", {})

    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    missing_audio = client.post(f"/api/audio/{line['id']}/quality-check", headers={"Origin": "http://127.0.0.1:8765"})
    assert missing_audio.status_code == 409

    destination = server.generated_path(line)
    destination.parent.mkdir(parents=True)
    destination.write_bytes(_wav_bytes())

    class MissingAsrRuntime:
        def status(self):
            return {"ready": False}

    monkeypatch.setattr(server, "_asr_runtime", lambda: MissingAsrRuntime())
    missing_model = client.post(f"/api/audio/{line['id']}/quality-check", headers={"Origin": "http://127.0.0.1:8765"})

    assert missing_model.status_code == 409
    assert "Whisper" in missing_model.json()["detail"]


def test_quality_check_rejects_audio_replaced_during_transcription(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "STATE", _state())
    monkeypatch.setattr(server, "LINE_JOB_STATUS", {})
    destination = server.generated_path(line)
    destination.parent.mkdir(parents=True)
    destination.write_bytes(_wav_bytes())

    class ReplacingAsrRuntime(StubAsrRuntime):
        def transcribe(self, audio_bytes):
            destination.write_bytes(_wav_bytes() + b"changed")
            return super().transcribe(audio_bytes)

    monkeypatch.setattr(server, "_asr_runtime", lambda: ReplacingAsrRuntime())
    response = TestClient(server.app, base_url="http://127.0.0.1:8765").post(
        f"/api/audio/{line['id']}/quality-check",
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 409
    assert "zmieniło się" in response.json()["detail"]


def test_quality_check_rejects_line_while_it_is_generating(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "STATE", _state())
    monkeypatch.setattr(server, "LINE_JOB_STATUS", {line["id"]: "generating"})

    response = TestClient(server.app, base_url="http://127.0.0.1:8765").post(
        f"/api/audio/{line['id']}/quality-check",
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 409


def test_quality_check_rejects_oversized_audio_before_loading_asr(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "STATE", _state())
    monkeypatch.setattr(server, "LINE_JOB_STATUS", {})
    monkeypatch.setattr(server.hybrid_dubbing, "MAX_SOURCE_AUDIO_BYTES", 16)
    destination = server.generated_path(line)
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"x" * 17)

    response = TestClient(server.app, base_url="http://127.0.0.1:8765").post(
        f"/api/audio/{line['id']}/quality-check",
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 413


def test_quality_check_strips_supported_nonverbal_omnivoice_tags(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    state = _state()
    state["tts_engine"] = "omnivoice"
    state["polish_text_overrides"] = {str(line["strref"]): "Witaj [laughter] świecie."}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "LINE_JOB_STATUS", {})
    monkeypatch.setattr(server, "_asr_runtime", lambda: StubAsrRuntime())
    destination = server.generated_path(line)
    destination.parent.mkdir(parents=True)
    destination.write_bytes(_wav_bytes())

    response = TestClient(server.app, base_url="http://127.0.0.1:8765").post(
        f"/api/audio/{line['id']}/quality-check",
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 200, response.json()
    assert response.json()["expected_text"] == "Witaj świecie."


def test_quality_check_rejects_parallel_audio_analysis(monkeypatch):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "LINE_JOB_STATUS", {})
    server.AUDIO_QUALITY_LOCK.acquire()
    try:
        response = TestClient(server.app, base_url="http://127.0.0.1:8765").post(
            f"/api/audio/{line['id']}/quality-check",
            headers={"Origin": "http://127.0.0.1:8765"},
        )
    finally:
        server.AUDIO_QUALITY_LOCK.release()

    assert response.status_code == 409
