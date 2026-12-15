from fastapi.testclient import TestClient

from app import server


def test_hifi_assignment_preserves_active_voice(monkeypatch, tmp_path):
    speaker = "dakkon"
    sample_id = "a" * 32
    sample_dir = tmp_path / "samples" / speaker
    sample_dir.mkdir(parents=True)
    (sample_dir / f"{sample_id}.wav").write_bytes(b"test")
    profile = {"kind": "missing", "transcript": "", "controls": {}}
    state = {**server.STATE, "voice_profiles": {speaker: profile}, "voice_samples": {speaker: [
        {"id": sample_id, "origin": "external", "language": "pl", "transcript_verified": True, "transcript": "Witaj."}
    ]}}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "samples")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.put(f"/api/voices/{speaker}/hifi-prompt", json={"sample_id": sample_id}, headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 200
    assert response.json()["hifi_prompt_sample_id"] == sample_id
    assert server.state_snapshot()["voice_profiles"][speaker]["kind"] == "missing"


def test_hifi_assignment_rejects_unverified_samples(monkeypatch, tmp_path):
    speaker = "dakkon"
    sample_id = "b" * 32
    monkeypatch.setattr(server, "STATE", {**server.STATE, "voice_samples": {speaker: [
        {"id": sample_id, "language": "pl", "text": "Witaj."}
    ]}})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.put(f"/api/voices/{speaker}/hifi-prompt", json={"sample_id": sample_id}, headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 400
