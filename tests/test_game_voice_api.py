import pytest
from fastapi.testclient import TestClient
from app import server


def test_game_reference_transcript_persists_without_resetting_voice_settings(tmp_path, monkeypatch):
    speaker = "dakkon"
    profile = {"kind": "game_pl", "game_resref": "DEN001", "transcript": "",
               "hifi_prompt_sample_id": "sample-1", "pronunciation_enabled": False}
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "STATE", {**server.STATE, "voice_profiles": {speaker: profile}})
    monkeypatch.setattr(server.game_voices, "catalog", lambda root: [{"id": "DEN001"}])
    monkeypatch.setattr(server.game_voices, "wav", lambda root, key: b"RIFFtest")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.post(f"/api/voices/{speaker}/game-reference", headers={"Origin": "http://127.0.0.1:8765"}, json={"id": "DEN001", "transcript": "Ty, cóż cię tutaj sprowadza?"})
    assert response.status_code == 200, response.text
    saved = client.get(f"/api/voices/{speaker}").json()
    assert saved["voice_reference"]["transcript"] == "Ty, cóż cię tutaj sprowadza?"
    assert saved["hifi_prompt_sample_id"] == "sample-1"
    assert saved["pronunciation_enabled"] is False


def test_game_voice_only_materializes_during_synthesis(tmp_path, monkeypatch):
    speaker = next(iter(server.CHARACTER_BY_ID))
    archive = tmp_path / "lang/pl_PL/data/voice.bif"
    archive.parent.mkdir(parents=True)
    archive.write_bytes(b"archive")
    monkeypatch.setattr(server, "GAME_ROOT_AT_START", tmp_path)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "STATE", {**server.STATE, "voice_profiles": {}})
    monkeypatch.setattr(server.game_voices, "catalog", lambda root: [{"id": "DAK205", "text": "Wola"}])
    monkeypatch.setattr(server.game_voices, "wav", lambda root, key: b"RIFFtest")

    monkeypatch.setattr(server.game_voice_mapping, "assignments", lambda root, characters: {})
    monkeypatch.setattr(server.game_voice_library, "durations", lambda root: {"DAK205": 4.2})
    assert server.list_game_voices("wola")["total"] == 1
    with pytest.raises(server.HTTPException):
        server.activate_game_voice(speaker, {"id": "../fake"})
    server.activate_game_voice(speaker, {"id": "DAK205"})
    profile, path, _ = server.profile_reference(speaker)
    assert server.valid_persisted_state_shape(server.state_snapshot())
    assert profile["reference_language"] == "pl"
    assert server.voice_audio(speaker, None).body == b"RIFFtest"
    with pytest.raises(RuntimeError):
        with server.synthesis_reference(profile, path) as audio:
            assert audio.read_bytes() == b"RIFFtest"
            assert not audio.is_relative_to(server.ROOT)
            raise RuntimeError("interrupted")
    assert not audio.exists()
    with pytest.raises(server.HTTPException, match="gry"):
        server.save_active_voice_sample(speaker)
    with pytest.raises(server.HTTPException, match="gry"):
        server.trim_voice_reference(speaker, {"start_seconds": 0, "end_seconds": 3})
    archive.unlink()
    assert server.profile_reference(speaker)[1] is None
