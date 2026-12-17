from fastapi.testclient import TestClient

from app import server


def test_character_roster_exposes_only_unambiguous_polish_names(monkeypatch, tmp_path):
    characters = {
        "deion": {"speaker_id": "deion", "speaker_name": "Deion"},
        "trans": {"speaker_id": "trans", "speaker_name": "Trans"},
        "dakkon": {"speaker_id": "dakkon", "speaker_name": "Dak'kon"},
    }
    assignments = {
        "DEI001": {"speaker_id": "deion", "speaker_name": "Deionarra"},
        "TRA001": {"speaker_id": "trans", "speaker_name": "Istota Wiekuista"},
        "DAK001": {"speaker_id": "dakkon", "speaker_name": "Dak'kon"},
        "DEI002": {"speaker_id": "deion", "speaker_name": "Inna Postać"},
    }
    monkeypatch.setattr(server, "CHARACTER_BY_ID", characters)
    monkeypatch.setattr(server, "GAME_ROOT_AT_START", tmp_path)
    monkeypatch.setattr(server.game_voice_mapping, "assignments", lambda _root, _characters: assignments)

    response = TestClient(server.app).get("/api/characters/localized-names")

    assert response.status_code == 200
    assert response.json() == {"names": {"trans": "Istota Wiekuista"}}
