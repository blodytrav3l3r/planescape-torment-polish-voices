from fastapi.testclient import TestClient

from app import server


def test_delete_unapproved_model_version(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path)
    line = {"id": "testline", "group_id": "companions", "speaker_id": "narrator"}
    monkeypatch.setitem(server.LINE_BY_ID, "testline", line)
    source = tmp_path / "source.wav"
    source.write_bytes(b"audio")
    version = "a" * 32
    server.archive_model_audio(line, "voxcpm2", source, "signature", "text", version)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.delete(f"/api/dialogues/testline/model-audio/voxcpm2/versions/{version}", headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 200
    assert server.read_model_audio(line, "voxcpm2", version) == ({}, None)
