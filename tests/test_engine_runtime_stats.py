from app import server


def test_runtime_reports_selected_engine_statistics_separately(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "RUNTIME_STATS_PATH", tmp_path / "runtime.json")
    monkeypatch.setattr(server, "ENGINE_STATS_PATH", tmp_path / "engines.json")
    monkeypatch.setattr(server, "ENGINE_STATS", {})
    monkeypatch.setattr(server, "ENGINE_SESSION_STATS", {})
    monkeypatch.setattr(server, "RUNTIME_STATS", {**server.RUNTIME_STATS})
    monkeypatch.setattr(server, "SESSION_STATS", {**server.SESSION_STATS})
    server.record_runtime_stats("dialogue", {"files": 2, "seconds": 8, "audio_seconds": 4}, "voxcpm2")
    server.record_runtime_stats("sample", {"files": 1, "seconds": 3, "audio_seconds": 6}, "omnivoice")
    monkeypatch.setattr(server, "STATE", {**server.STATE, "tts_engine": "voxcpm2"})
    stats = server.get_runtime_status()["engine_synthesis"]
    assert stats["dialogue_files"] == 2
    assert stats["sample_files"] == 0
    assert stats["real_time_factor"] == 2
    monkeypatch.setattr(server, "STATE", {**server.STATE, "tts_engine": "omnivoice"})
    stats = server.get_runtime_status()["engine_synthesis"]
    assert stats["dialogue_files"] == 0
    assert stats["sample_files"] == 1
    assert stats["real_time_factor"] == 0.5
