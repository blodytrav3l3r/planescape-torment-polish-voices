from fastapi.testclient import TestClient

from app import server


def test_polish_lexicon_lookup_returns_ipa_and_source():
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.get("/api/polish-lexicon", params={"term": "CÓŻ"})
    assert response.status_code == 200
    result = response.json()
    assert "t͡suʂ" in result["pronunciations"]
    assert result["license"] == "CC BY-SA 3.0"


def test_polish_lexicon_unknown_and_invalid_terms():
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    assert client.get("/api/polish-lexicon", params={"term": "zzzznieznaneword"}).json()["pronunciations"] == []
    assert client.get("/api/polish-lexicon", params={"term": "x" * 121}).status_code == 422


def test_project_pronunciation_rule_is_used_in_preview_for_multiple_characters(monkeypatch):
    monkeypatch.setattr(server, "STATE", {**server.read_state(), "pronunciation_rules": [
        {"id": "project-test", "term": "Cóż", "spoken_as": "Kóż", "speaker_id": None, "enabled": True}
    ]})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    for speaker in ("circlez", "dakkon"):
        response = client.post("/api/pronunciation-preview", json={"text": "Cóż?", "speaker_id": speaker}, headers={"Origin": "http://127.0.0.1:8765"})
        assert response.status_code == 200, (speaker, response.text)
        assert response.json()["speech_text"] == "Kóż?"
