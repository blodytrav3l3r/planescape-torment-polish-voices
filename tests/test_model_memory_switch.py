from app import server
from app.asr_runtime import AsrModelRuntime


def test_generation_releases_asr_before_loading_tts(monkeypatch, tmp_path):
    events = []
    runtime = AsrModelRuntime(tmp_path / "whisper", operation_lock=server.GENERATION_LOCK)

    class Transcriber:
        def close(self):
            events.append("asr released")

    runtime._transcriber = Transcriber()
    runtime._state = "loaded"
    monkeypatch.setattr(server, "ASR_MODEL_RUNTIMES", {"whisper": runtime})
    monkeypatch.setattr(server, "TTS_MODEL", None)
    monkeypatch.setattr(server, "state_snapshot", lambda: {"tts_engine": "voxcpm2"})
    monkeypatch.setattr(server, "load_voxcpm", lambda: events.append("tts loaded") or "model")
    with server.GENERATION_LOCK:
        assert server.load_selected_engine() == "model"
    assert events == ["asr released", "tts loaded"]
