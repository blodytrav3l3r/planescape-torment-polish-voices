import pytest
from fastapi.testclient import TestClient
from app import server


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "STATE", server.read_state())
    monkeypatch.setattr(server, "ORIGINAL_SOUNDS", {4001: "DAK205"})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    return TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})


EDIT = "/api/dialogues/dakkon-audio/translation"


def test_original_protected_even_with_explicit_ids_and_edited_text(api):
    row = api.get("/api/dialogues?dubbing=original").json()["items"][0]
    assert row["original_dubbing"] == "DAK205"
    assert row["dubbing_protected"] and row["excluded"] and not row["manually_excluded"]
    assert api.put(EDIT, json={"text": "Poprawiony tekst"}).json()["dubbing_protected"]
    assert api.put(EDIT, json={"excluded": False}).json()["excluded"]
    assert api.put("/api/selection", json={"ids": ["dakkon-audio"], "selected": True}).json()["selected"] == 0
    assert api.put("/api/selection/without-audio", json={"dubbing": "original"}).json()["matched"] == 0
    result = server.package_readiness()
    assert result["protected_originals"] == 1
    with pytest.raises(server.HTTPException, match="dubbing"):
        server.start_generation({"ids": ["dakkon-audio"]})


def test_override_is_local_persistent_and_reversible(api):
    row = api.put(EDIT, json={"replace_original": True}).json()
    assert row["replace_original"] and not row["excluded"]
    assert api.get("/api/dialogues?dubbing=override").json()["total"] == 1
    assert api.get("/api/dialogues?dubbing=protected").json()["total"] == 0
    assert api.put("/api/selection/without-audio", json={"dubbing": "override"}).json()["matched"] == 1
    assert server.read_state()["selected_ids"] == ["dakkon-audio"]
    assert server.package_readiness()["protected_originals"] == 0
    assert api.put(EDIT, json={"replace_original": False}).json()["excluded"]
    assert not server.read_state()["selected_ids"]
    assert server.package_readiness()["protected_originals"] == 1
    assert api.get("/api/dialogues?dubbing=none").json()["total"] == len(server.LINES) - 1


def test_reject_invalid_or_busy_override(api, monkeypatch):
    assert api.put(EDIT, json={"replace_original": "false"}).status_code == 400
    assert api.put(EDIT.replace("dakkon", "circlez"), json={"replace_original": True}).status_code == 400
    assert api.get("/api/dialogues?dubbing=bad").status_code == 400
    assert api.put("/api/selection/without-audio", json={"dubbing": "bad"}).status_code == 400
    monkeypatch.setattr(server, "project_jobs_active", lambda: True)
    assert api.put(EDIT, json={"replace_original": True}).status_code == 409


def test_bulk_override_updates_all_matching_original_dialogue_and_clears_review_state(api):
    server.save_state({**server.STATE, "selected_ids": ["dakkon-audio"], "approved_ids": ["dakkon-audio"]})

    response = api.put("/api/dialogues/dubbing-protection", json={
        "replace_original": True,
        "speaker_id": "dakkon",
        "group_id": "companions",
        "q": "clearly",
        "dubbing": "protected",
    })

    assert response.status_code == 200
    assert response.json() == {"updated": 1, "matched": 1, "replace_original": True, "selected": 0}
    assert server.read_state()["replace_original_strrefs"] == [4001]
    assert server.read_state()["selected_ids"] == []
    assert server.read_state()["approved_ids"] == []
    assert api.get("/api/dialogues?dubbing=override").json()["total"] == 1


def test_bulk_override_can_reverse_current_filtered_matches_and_reject_bad_requests(api, monkeypatch):
    api.put(EDIT, json={"replace_original": True})

    response = api.put("/api/dialogues/dubbing-protection", json={
        "replace_original": False,
        "dubbing": "override",
    })

    assert response.status_code == 200
    assert response.json() == {"updated": 1, "matched": 1, "replace_original": False, "selected": 0}
    assert server.read_state()["replace_original_strrefs"] == []
    assert api.put("/api/dialogues/dubbing-protection", json={"replace_original": "false"}).status_code == 400
    assert api.put("/api/dialogues/dubbing-protection", json={"replace_original": True, "dubbing": {}}).status_code == 400
    monkeypatch.setattr(server, "project_jobs_active", lambda: True)
    assert api.put("/api/dialogues/dubbing-protection", json={"replace_original": True}).status_code == 409


def test_sigil_bulk_override_uses_selected_strrefs_and_clears_review_state(api, monkeypatch):
    server.save_state({**server.STATE, "selected_ids": ["dakkon-audio"], "approved_ids": ["dakkon-audio"]})

    response = api.put("/api/sigil/catalog/dubbing-protection", json={
        "strrefs": [4001], "replace_original": True,
    })

    assert response.status_code == 200
    assert response.json() == {"updated": 1, "matched": 1, "replace_original": True, "selected": 0}
    assert server.read_state()["replace_original_strrefs"] == [4001]
    assert server.read_state()["selected_ids"] == []
    assert server.read_state()["approved_ids"] == []


def test_sigil_bulk_override_rejects_bad_requests_and_active_jobs(api, monkeypatch):
    assert api.put("/api/sigil/catalog/dubbing-protection", json={"strrefs": [True], "replace_original": True}).status_code == 400
    assert api.put("/api/sigil/catalog/dubbing-protection", json={"strrefs": [4001], "replace_original": "true"}).status_code == 400
    monkeypatch.setattr(server, "project_jobs_active", lambda: True)
    assert api.put("/api/sigil/catalog/dubbing-protection", json={"strrefs": [4001], "replace_original": True}).status_code == 409


def test_bulk_override_preserves_review_and_selection_when_matching_dialogue_is_unchanged(api):
    api.put(EDIT, json={"replace_original": True})
    server.save_state({**server.STATE, "selected_ids": ["dakkon-audio"], "approved_ids": ["dakkon-audio"]})

    response = api.put("/api/dialogues/dubbing-protection", json={
        "replace_original": True,
        "dubbing": "override",
    })

    assert response.status_code == 200
    assert response.json()["updated"] == 0
    assert server.read_state()["selected_ids"] == ["dakkon-audio"]
    assert server.read_state()["approved_ids"] == ["dakkon-audio"]


def test_old_selection_and_manual_exclusion(api):
    server.save_state({**server.STATE, "selected_ids": ["dakkon-audio"], "included_strrefs": [4001]})
    assert server.read_state()["selected_ids"] == []
    api.put(EDIT, json={"excluded": True})
    row = api.put(EDIT, json={"replace_original": True}).json()
    assert row["excluded"] and row["manually_excluded"]
