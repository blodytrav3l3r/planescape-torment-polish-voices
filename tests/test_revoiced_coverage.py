from fastapi.testclient import TestClient

from app import revoiced_coverage, server


def test_build_coverage_report_keeps_english_compatibility_separate_from_strref():
    report = revoiced_coverage.build_coverage_report(
        revoiced_rows=[
            {"strref": 1, "english_text": "Hello, cutter!", "resref": "VV1"},
            {"strref": 2, "english_text": "New read aloud text.", "resref": "VV2"},
            {"strref": 4, "english_text": "Revoiced text", "resref": "VV4"},
        ],
        project_lines=[
            {"id": "same", "strref": 1, "english_text": "hello cutter", "polish_text": "Cześć."},
            {"id": "project-only", "strref": 3, "english_text": "Only in project", "polish_text": "Tylko u nas."},
            {"id": "changed-only", "strref": 4, "english_text": "Project text", "polish_text": "Tekst projektu."},
        ],
        english_strings=["", "Hello, cutter!", "", "", "Game text"],
        polish_strings=["", "Cześć.", "Nowy tekst.", "Tylko u nas.", "Tekst gry."],
        dialogue_resources={1: ["DTEST"]},
    )

    assert report["summary"] == {
        "revoiced_lines": 3,
        "project_lines": 3,
        "shared_strrefs": 2,
        "revoiced_only_strrefs": 1,
        "project_only_strrefs": 1,
        "english_text_matches": 1,
        "english_text_differs": 1,
        "english_text_mixed": 0,
        "source_matches_game_tlk": 1,
        "source_differs_from_game_tlk": 1,
        "source_only_dialogue_strrefs": 0,
        "source_only_dialogue_with_polish_text": 0,
        "source_only_read_aloud_candidates": 1,
        "source_only_read_aloud_with_polish_text": 1,
        "source_only_with_polish_text": 1,
    }
    matched, additional, project_only, changed = report["items"]
    assert (matched["project_coverage"], matched["english_compatibility"], matched["scope"]) == (
        "matched", "matches_game_and_project", "dialogue"
    )
    assert matched["project_line_ids"] == ["same"]
    assert (additional["project_coverage"], additional["polish_text_status"], additional["scope"]) == (
        "missing", "available", "read_aloud_candidate"
    )
    assert project_only["source"] == "project_only"
    assert project_only["game_english_text"] == ""
    assert project_only["matches_game_tlk"] is None
    assert (changed["project_coverage"], changed["english_compatibility"]) == ("text_differs", "game_and_source_differ")


def test_project_coverage_marks_mixed_variants_without_claiming_full_match():
    report = revoiced_coverage.build_coverage_report(
        revoiced_rows=[{"strref": 5, "english_text": "Hello."}],
        project_lines=[
            {"id": "same", "strref": 5, "english_text": "Hello", "polish_text": "Cześć"},
            {"id": "different", "strref": 5, "english_text": "Goodbye", "polish_text": "Do widzenia"},
        ],
        english_strings=["", "", "", "", "", "Hello."],
        polish_strings=["", "", "", "", "", "Cześć"],
        dialogue_resources={5: ["DTEST"]},
    )

    item = report["items"][0]
    assert item["project_coverage"] == "mixed"
    assert item["english_compatibility"] == "matches_game_mixed_project_variants"
    assert item["project_line_ids"] == ["same", "different"]


def test_revoiced_coverage_endpoint_filters_and_paginates(monkeypatch):
    fake_report = {
        "summary": {"revoiced_lines": 2, "revoiced_only_strrefs": 1},
        "items": [
            {"strref": 1, "scope": "dialogue", "english_compatibility": "matches_game_and_project"},
            {"strref": 2, "scope": "read_aloud_candidate", "english_compatibility": "missing_project_entry"},
        ],
    }
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: fake_report)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/revoiced/coverage?scope=read_aloud_candidate&page=1&page_size=1")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["strref"] == 2
    assert response.json()["summary"] == fake_report["summary"]


def test_revoiced_coverage_endpoint_filters_by_group(monkeypatch):
    monkeypatch.setattr(server, "state_snapshot", lambda: {})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [
            {"strref": 1, "source": "revoiced", "scope": "dialogue", "category": "dialogue"},
            {"strref": 2, "source": "revoiced", "scope": "read_aloud_candidate", "category": "examine"},
        ],
        "summary": {},
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/revoiced/coverage?group=examine")

    assert response.status_code == 200
    assert [item["strref"] for item in response.json()["items"]] == [2]


def test_revoiced_english_audio_is_served_from_catalog_resref(monkeypatch, tmp_path):
    audio_root = tmp_path / "audio"
    audio_root.mkdir()
    (audio_root / "VV42.WAV").write_bytes(b"wav bytes")
    monkeypatch.setattr(server, "REVOICED_ROOT", tmp_path)
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [{"source": "revoiced", "strref": 42, "resref": "VV42"}],
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/revoiced/42/audio")

    assert response.status_code == 200
    assert response.content == b"wav bytes"


def test_revoiced_category_assignment_persists_for_unlinked_strref(monkeypatch):
    state = {}
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [{"source": "revoiced", "strref": 42, "dialog_resources": []}],
    })
    monkeypatch.setattr(server, "update_state", lambda transform: state.update(transform(state)))
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.post("/api/revoiced/42/category", headers={"Origin": "http://127.0.0.1:8765"}, json={"category": "journal"})

    assert response.status_code == 200
    assert state["revoiced_categories"] == {"42": "journal"}


def test_revoiced_polish_generation_reuses_voice_sample_flow(monkeypatch):
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [{"source": "revoiced", "strref": 42}],
    })
    monkeypatch.setattr(server, "generate_voice_sample", lambda speaker_id, payload: {
        "speaker_id": speaker_id, **payload,
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.post("/api/revoiced/42/polish-audio", headers={"Origin": "http://127.0.0.1:8765"}, json={
        "speaker_id": "dakkon", "text": "Witaj, bezimienny.",
    })

    assert response.status_code == 200
    assert response.json()["revoiced_strref"] == 42
    assert response.json()["text"] == "Witaj, bezimienny."
