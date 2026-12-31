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


def test_revoiced_coverage_filters_by_voice_use(monkeypatch):
    monkeypatch.setattr(server, "state_snapshot", lambda: {"revoiced_categories": {"2": "examine", "3": "other"}})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [
            {"strref": 1, "source": "revoiced", "scope": "dialogue", "dialog_resources": ["DTEST"]},
            {"strref": 2, "source": "revoiced", "scope": "read_aloud_candidate"},
            {"strref": 3, "source": "revoiced", "scope": "read_aloud_candidate"},
            {"strref": 4, "source": "revoiced", "scope": "read_aloud_candidate"},
        ],
        "summary": {},
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/revoiced/coverage?voice_use=read_aloud")

    assert response.status_code == 200
    assert [item["strref"] for item in response.json()["items"]] == [2]


def test_revoiced_selectable_filters_by_voice_use(monkeypatch):
    monkeypatch.setattr(server, "state_snapshot", lambda: {"revoiced_categories": {"2": "examine", "3": "other"}})
    monkeypatch.setattr(server, "audio_library_audio_index", lambda: [])
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [
            {"strref": 1, "source": "revoiced", "scope": "dialogue", "dialog_resources": ["DTEST"], "polish_text": "Cześć", "game_english_text": "Hello"},
            {"strref": 2, "source": "revoiced", "scope": "read_aloud_candidate", "polish_text": "Opis", "game_english_text": "Description"},
            {"strref": 3, "source": "revoiced", "scope": "read_aloud_candidate", "polish_text": "Inny", "game_english_text": "Other"},
        ],
        "summary": {},
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/revoiced/coverage/selectable?voice_use=read_aloud")

    assert response.status_code == 200
    assert [item["strref"] for item in response.json()["items"]] == [2]


def test_revoiced_coverage_filters_by_quote_structure(monkeypatch):
    monkeypatch.setattr(server, "state_snapshot", lambda: {})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [
            {"strref": 1, "source": "revoiced", "scope": "dialogue", "dialog_resources": ["DTEST"], "polish_text": "Powiedział: „Idziemy.”"},
            {"strref": 2, "source": "revoiced", "scope": "dialogue", "dialog_resources": ["DTEST"], "polish_text": "„Idziemy.”"},
            {"strref": 3, "source": "revoiced", "scope": "dialogue", "dialog_resources": ["DTEST"], "polish_text": "Idziemy."},
        ],
        "summary": {},
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/revoiced/coverage?quote_structure=mixed")

    assert response.status_code == 200
    assert [item["strref"] for item in response.json()["items"]] == [1]


def test_revoiced_selectable_filters_by_quote_structure(monkeypatch):
    monkeypatch.setattr(server, "state_snapshot", lambda: {})
    monkeypatch.setattr(server, "audio_library_audio_index", lambda: [])
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [
            {"strref": 1, "source": "revoiced", "scope": "dialogue", "dialog_resources": ["DTEST"], "polish_text": "Powiedział: „Idziemy.”", "game_english_text": "He said walk."},
            {"strref": 2, "source": "revoiced", "scope": "dialogue", "dialog_resources": ["DTEST"], "polish_text": "„Idziemy.”", "game_english_text": "Walk."},
        ],
        "summary": {},
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/revoiced/coverage/selectable?quote_structure=mixed")

    assert response.status_code == 200
    assert [item["strref"] for item in response.json()["items"]] == [1]


def test_revoiced_coverage_filters_by_dlg_resource(monkeypatch):
    monkeypatch.setattr(server, "state_snapshot", lambda: {})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [
            {"strref": 1, "source": "revoiced", "scope": "dialogue", "dialog_resources": ["GFSUPE"]},
            {"strref": 2, "source": "revoiced", "scope": "dialogue", "dialog_resources": ["DMARKET"]},
        ],
        "summary": {},
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/revoiced/coverage?dialog_resource=GFSUPE")

    assert response.status_code == 200
    assert [item["strref"] for item in response.json()["items"]] == [1]
    assert response.json()["dialog_groups"] == [{"resource": "DMARKET", "count": 1}, {"resource": "GFSUPE", "count": 1}]


def test_revoiced_voice_route_persists_selected_profile(monkeypatch):
    state = {"voice_profiles": {}, "voice_samples": {}}
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": []})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {"items": [{"source": "revoiced", "strref": 2844}]})
    monkeypatch.setattr(server, "state_snapshot", lambda: state)
    monkeypatch.setattr(server, "update_state", lambda update: state.update(update(state)))
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.post("/api/revoiced/2844/voice-route", headers={"Origin": "http://127.0.0.1:8765"}, json={"speaker_id": "dakkon"})

    assert response.status_code == 200
    assert state["revoiced_voice_routes"]["2844"] == "dakkon"


def test_revoiced_speech_segments_route_only_quoted_text_to_selected_voice():
    segments = server.revoiced_speech_segments('Narrator mówi: „Witaj, przyjacielu.” I odchodzi.', "morte")

    assert segments == [
        {"speaker_id": "narrator", "text": "Narrator mówi:"},
        {"speaker_id": "morte", "text": "Witaj, przyjacielu."},
        {"speaker_id": "narrator", "text": "I odchodzi."},
    ]


def test_trim_accepts_a_generated_library_audio_as_voice_sample(monkeypatch, tmp_path):
    import soundfile as sf
    import numpy as np

    generated_root = tmp_path / "generated"
    source_path = generated_root / "voices" / "sample.wav"
    source_path.parent.mkdir(parents=True)
    sf.write(source_path, np.zeros(24000, dtype=np.float32), 24000)
    state = {
        "voice_profiles": {"dakkon": {"kind": "upload", "filename": "reference.wav", "controls": {}}},
        "voice_samples": {},
    }
    line = {"id": "library-line", "speaker_id": "dakkon", "speaker_name": "Dak'kon", "original_audio": "audio/companions/DA00001V.WAV"}
    monkeypatch.setattr(server, "GENERATED_DIR", generated_root)
    monkeypatch.setattr(server, "VOICE_DIR", tmp_path / "voice-references")
    monkeypatch.setattr(server, "state_snapshot", lambda: state)
    monkeypatch.setattr(server, "update_state", lambda update: state.update(update(state)))
    monkeypatch.setattr(server, "profile_reference", lambda _speaker_id, _state: (state["voice_profiles"]["dakkon"], None, ""))
    monkeypatch.setattr(server, "audio_library_audio_index", lambda: [(line, None, source_path)])
    monkeypatch.setattr(server, "voice_profile_view", lambda _speaker_id: {"speaker_id": "dakkon", "voice_reference": state["voice_profiles"]["dakkon"]})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.post("/api/voices/dakkon/trim", headers={"Origin": "http://127.0.0.1:8765"}, json={
        "source_audio_id": "library-line", "start_seconds": 0, "end_seconds": 1,
        "transcript": "Krótka próbka.",
    })

    assert response.status_code == 200
    assert state["voice_profiles"]["dakkon"]["trim_accepted_by_user"] is True
    assert state["voice_profiles"]["dakkon"]["source_line_id"] == "library-line"


def test_revoiced_coverage_finds_audio_by_matching_english_and_polish_text(monkeypatch):
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [{
            "source": "revoiced",
            "strref": 427,
            "scope": "dialogue",
            "category": "dialogue",
            "source_english_text": "Dhall is in the receiving room in the northwest corner.",
            "game_english_text": "Dhall is in the receiving room in the northwest corner.",
            "polish_text": "Znajdziesz Dhalla w sali odbiorczej.",
        }],
        "summary": {},
    })
    monkeypatch.setattr(server, "state_snapshot", lambda: {
        "voice_samples": {"morte": [{
            "id": "stale-sample", "revoiced_strref": 427,
            "purpose": "revoiced-polish", "text": "Different Polish line.",
        }]},
        "approved_ids": [], "polish_text_overrides": {},
    })
    monkeypatch.setattr(server, "audio_library_audio_index", lambda: [
        ({
            "id": "matching-audio", "strref": 900, "resref": "MO900V",
            "speaker_id": "morte", "speaker_name": "Morte", "engine_id": "drama3-w4a8",
            "english_text": "Dhall is in the receiving room in the northwest corner.",
            "polish_text": "Znajdziesz Dhalla w sali odbiorczej.",
        }, {}, server.ROOT / "matching.wav"),
        ({
            "id": "wrong-same-strref", "strref": 427, "resref": "PN0001AB",
            "speaker_id": "narrator", "speaker_name": "Narrator", "engine_id": "drama3-w4a8",
            "english_text": "Different English line.",
            "polish_text": "Znajdziesz Dhalla w sali odbiorczej.",
        }, {}, server.ROOT / "wrong.wav"),
    ])
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/revoiced/coverage?scope=dialogue")

    assert response.status_code == 200
    audio = response.json()["items"][0]["polish_audio"]
    assert [sample["id"] for sample in audio] == ["matching-audio"]
    assert audio[0]["source_strref"] == 900
    assert audio[0]["source_resref"] == "MO900V"

    without_audio = client.get("/api/revoiced/coverage?scope=dialogue&audio_status=missing")
    with_audio = client.get("/api/revoiced/coverage?scope=dialogue&audio_status=has_audio")

    assert without_audio.json()["total"] == 0
    assert [item["strref"] for item in with_audio.json()["items"]] == [427]


def test_polish_audio_index_counts_samples_for_shared_en_and_en2_strrefs(monkeypatch, tmp_path):
    sample_root = tmp_path / "voice-samples"
    speaker_root = sample_root / "narrator"
    speaker_root.mkdir(parents=True)
    shared_id = "a" * 32
    en2_only_id = "b" * 32
    (speaker_root / f"{shared_id}.wav").write_bytes(b"shared")
    (speaker_root / f"{en2_only_id}.wav").write_bytes(b"en2-only")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", sample_root)
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [
        {"strref": 427, "sources": {"en": [{"resref": "EN427"}], "en2": [{"resref": "EN2427"}]}},
        {"strref": 428, "sources": {"en": [], "en2": [{"resref": "EN2428"}]}},
    ]})

    audio = server.revoiced_voice_audio_index({"voice_samples": {"narrator": [
        {"id": shared_id, "purpose": "revoiced-polish", "revoiced_strref": 427},
        {"id": en2_only_id, "purpose": "revoiced-polish", "revoiced_strref": 428},
    ]}})

    assert set(audio) == {427, 428}
    assert audio[427][0]["id"] == shared_id
    assert audio[428][0]["id"] == en2_only_id


def test_shared_en_strref_rejects_en2_audio_and_generation(monkeypatch):
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [
        {"strref": 427, "sources": {"en": [{"resref": "EN427"}], "en2": [{"resref": "EN2427"}] }},
    ]})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [{"source": "revoiced", "strref": 427, "resref": "VV427"}],
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    audio = client.get("/api/revoiced/427/audio")
    generation = client.post("/api/revoiced/427/polish-audio", headers={"Origin": "http://127.0.0.1:8765"}, json={
        "speaker_id": "narrator", "text": "Test.",
    })

    assert audio.status_code == 409
    assert generation.status_code == 409


def test_revoiced_selectable_filter_uses_project_audio_text_matches(monkeypatch):
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [
        {"strref": 427, "sources": {"en": [], "en2": [{"resref": "VV427"}]}}
    ]})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [{
            "source": "revoiced", "strref": 427, "scope": "dialogue",
            "dialog_resources": ["DTEST"], "category": "dialogue",
            "game_english_text": "Dhall is in the receiving room.",
            "polish_text": "Znajdziesz Dhalla w sali odbiorczej.",
        }],
        "summary": {},
    })
    monkeypatch.setattr(server, "state_snapshot", lambda: {
        "voice_samples": {}, "approved_ids": [], "polish_text_overrides": {},
    })
    monkeypatch.setattr(server, "audio_library_audio_index", lambda: [
        ({
            "id": "matching-audio", "strref": 900, "speaker_id": "morte",
            "english_text": "Dhall is in the receiving room.",
            "polish_text": "Znajdziesz Dhalla w sali odbiorczej.",
        }, {}, server.ROOT / "matching.wav"),
    ])
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    missing = client.get("/api/revoiced/coverage/selectable?audio_status=missing")
    with_audio = client.get("/api/revoiced/coverage/selectable?audio_status=has_audio")

    assert missing.json()["items"] == []
    assert [item["strref"] for item in with_audio.json()["items"]] == [427]


def test_shared_en_project_audio_is_visible_but_not_selectable_for_en2(monkeypatch):
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [
        {"strref": 427, "sources": {"en": [{"resref": "EN427"}], "en2": [{"resref": "VV427"}]}}
    ]})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [{
            "source": "revoiced", "strref": 427, "scope": "dialogue",
            "dialog_resources": ["DTEST"], "category": "dialogue",
            "game_english_text": "Dhall is in the receiving room.",
            "polish_text": "Znajdziesz Dhalla w sali odbiorczej.",
        }],
        "summary": {},
    })
    monkeypatch.setattr(server, "state_snapshot", lambda: {
        "voice_samples": {}, "approved_ids": [], "polish_text_overrides": {},
    })
    monkeypatch.setattr(server, "audio_library_audio_index", lambda: [
        ({
            "id": "matching-audio", "strref": 900, "speaker_id": "morte",
            "english_text": "Dhall is in the receiving room.",
            "polish_text": "Znajdziesz Dhalla w sali odbiorczej.",
        }, {}, server.ROOT / "matching.wav"),
    ])
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    coverage = client.get("/api/revoiced/coverage?scope=dialogue")
    selectable = client.get("/api/revoiced/coverage/selectable?audio_status=has_audio")

    assert coverage.json()["items"][0]["polish_audio"][0]["id"] == "matching-audio"
    assert coverage.json()["items"][0]["en2_audio_ignored"] is True
    assert selectable.json()["items"] == []


def test_revoiced_selectable_filter_ignores_missing_voice_sample_file(monkeypatch, tmp_path):
    sample_id = "a" * 32
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [
        {"strref": 427, "sources": {"en": [], "en2": [{"resref": "VV427"}]}}
    ]})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {
        "items": [{
            "source": "revoiced", "strref": 427, "scope": "dialogue",
            "dialog_resources": ["DTEST"], "category": "dialogue",
            "game_english_text": "Dhall is in the receiving room.",
            "polish_text": "Znajdziesz Dhalla w sali odbiorczej.",
        }],
        "summary": {},
    })
    monkeypatch.setattr(server, "state_snapshot", lambda: {
        "voice_samples": {"morte": [{
            "id": sample_id, "revoiced_strref": 427,
            "purpose": "revoiced-polish", "text": "Znajdziesz Dhalla w sali odbiorczej.",
        }]},
        "approved_ids": [], "polish_text_overrides": {},
    })
    monkeypatch.setattr(server, "audio_library_audio_index", lambda: [])
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    missing = client.get("/api/revoiced/coverage/selectable?audio_status=missing")
    coverage = client.get("/api/revoiced/coverage?audio_status=missing")

    assert [item["strref"] for item in missing.json()["items"]] == [427]
    assert coverage.json()["total"] == 1
    assert coverage.json()["items"][0]["polish_audio"] == []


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
