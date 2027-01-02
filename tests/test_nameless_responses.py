import io
import struct
import threading
import zipfile
from types import SimpleNamespace

import numpy as np

from fastapi.testclient import TestClient

from app import server
from app.player_responses import dialogue_choices


def test_nameless_summary_counts_current_active_engine_versions(monkeypatch):
    state = {
        "tts_engine": "drama3-q3",
        "nameless_responses": {
            "42": [
                {"id": "a" * 32, "engine": "drama3-q3", "approved": True, "text": "42"},
                {"engine": "voxcpm2", "approved": False},
            ],
            "43": [{"id": "c" * 32, "engine": "drama3-q4", "approved": False, "text": "43"}],
        },
    }
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"summary": {"player_response_strrefs": 3}})
    monkeypatch.setattr(server, "nameless_current_project_texts", lambda: {42: "42", 43: "43"})
    monkeypatch.setattr(server, "nameless_rows", lambda: {42: {"polish": "42"}, 43: {"polish": "43"}})
    monkeypatch.setattr(server, "nameless_audio_file_inventory", lambda: {(42, "a" * 32), (43, "c" * 32)})
    monkeypatch.setattr(server, "nameless_version_is_current", lambda row, version, current_state, signatures=None: version.get("approved") is True or version.get("id") == "c" * 32)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/nameless/summary")

    assert response.status_code == 200
    assert response.json() == {
        "total": 3,
        "models": {
            "voxcpm2": {"generated": 0, "approved": 0, "active_audio_files": 0, "approved_audio_files": 0,
                        "missing_audio": 3, "missing_audio_text_ready": 2, "missing_audio_text_blocked": 0},
            "reverb": {"generated": 0, "approved": 0, "active_audio_files": 0, "approved_audio_files": 0,
                       "missing_audio": 3, "missing_audio_text_ready": 2, "missing_audio_text_blocked": 0},
            "omnivoice": {"generated": 0, "approved": 0, "active_audio_files": 0, "approved_audio_files": 0,
                          "missing_audio": 3, "missing_audio_text_ready": 2, "missing_audio_text_blocked": 0},
            "drama3-q3": {"generated": 1, "approved": 1, "active_audio_files": 1, "approved_audio_files": 1,
                          "missing_audio": 2, "missing_audio_text_ready": 1, "missing_audio_text_blocked": 0},
            "drama3-q4": {"generated": 1, "approved": 0, "active_audio_files": 1, "approved_audio_files": 0,
                          "missing_audio": 2, "missing_audio_text_ready": 1, "missing_audio_text_blocked": 0},
            "drama3-w4a8": {"generated": 0, "approved": 0, "active_audio_files": 0, "approved_audio_files": 0,
                            "missing_audio": 3, "missing_audio_text_ready": 2, "missing_audio_text_blocked": 0},
        },
        "active_engine": "drama3-q3",
    }


def test_nameless_text_must_contain_spoken_content():
    assert server.nameless_text_is_speakable("To jest kwestia.")
    assert server.nameless_text_is_speakable("Go! 42")
    assert not server.nameless_text_is_speakable(".")
    assert not server.nameless_text_is_speakable(" … ")
    assert not server.nameless_text_is_speakable("[no text]")


def test_nameless_generation_rejects_placeholder_text_before_queueing(monkeypatch):
    monkeypatch.setattr(server, "STATE", {"voice_profiles": {}})
    monkeypatch.setattr(server, "nameless_rows", lambda: {42: {
        "strref": 42, "polish": ".", "shared_with_npc": False,
        "uncertain_context": False, "has_tokens": False,
    }})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.post("/api/nameless/generate", json={"strrefs": [42]},
                           headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 409
    assert "tekst" in response.json()["detail"].casefold()


def test_nameless_text_correction_is_used_by_response_view_and_can_reset_to_game_text(monkeypatch, tmp_path):
    ref = 42
    source_row = {"strref": ref, "polish": "Tekst z TLK.", "english": "Original text.", "contexts": [],
                  "shared_with_npc": False, "uncertain_context": False, "has_tokens": False}
    state = {"tts_engine": "voxcpm2", "voice_profiles": {}, "nameless_responses": {}}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server.player_responses, "catalog_for_root", lambda root: {ref: source_row})
    monkeypatch.setattr(server, "NAMELESS_CATALOG_CACHE", None)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    headers = {"Origin": "http://127.0.0.1:8765"}
    saved = client.put(f"/api/nameless/text/{ref}", json={"text": "Poprawiona odpowiedź."}, headers=headers)
    viewed = client.get(f"/api/nameless/responses/{ref}")

    assert saved.status_code == 200
    assert viewed.status_code == 200
    assert viewed.json()["polish"] == "Poprawiona odpowiedź."
    assert server.STATE["nameless_text_overrides"] == {str(ref): "Poprawiona odpowiedź."}

    reset = client.put(f"/api/nameless/text/{ref}", json={"text": "Tekst z TLK."}, headers=headers)

    assert reset.status_code == 200
    assert server.STATE["nameless_text_overrides"] == {}
    assert client.get(f"/api/nameless/responses/{ref}").json()["polish"] == "Tekst z TLK."


def test_nameless_text_correction_rejects_empty_or_unknown_response(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "STATE", {})
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    assert client.put("/api/nameless/text/42", json={"text": ""},
                      headers={"Origin": "http://127.0.0.1:8765"}).status_code == 404


def test_nameless_review_and_export_only_approved_selected_engine(monkeypatch, tmp_path):
    ref = 123
    version = "a" * 32
    row = {"strref": ref, "polish": "Witaj.", "english": "Hello.", "contexts": [],
           "shared_with_npc": False, "has_tokens": False}
    state = {"voice_profiles": {}, "nameless_responses": {str(ref): [{"id": version, "engine": "voxcpm2", "approved": False, "text": "Witaj."}]}}
    monkeypatch.setattr(server, "STATE", state)
    state["nameless_responses"][str(ref)][0]["reference_signature"] = server.nameless_voice_signature(state)
    state["nameless_responses"][str(ref)][0]["speech_plan_signature"] = server.nameless_speech_plan_signature(
        {**row, "strref": ref}, state,
    )
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "nameless_rows", lambda: {ref: row})
    monkeypatch.setattr(server, "update_state", lambda fn: state.update(fn(state)) or state)
    path = server.nameless_record_path(ref, version)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"audio")
    monkeypatch.setattr(server, "convert_game_audio", lambda source, destination: destination.write_bytes(source.read_bytes()))
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "missing.exe")
    (tmp_path / "chitin.key").write_bytes(struct.pack("<8sIIII", b"KEY V1  ", 0, 0, 24, 24))
    monkeypatch.setattr(server, "GAME_ROOT_AT_START", tmp_path)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    headers = {"Origin": "http://127.0.0.1:8765"}
    assert client.get("/api/nameless/export").status_code == 409
    assert client.put(f"/api/nameless/review/{ref}/{version}", json={"approved": True}, headers=headers).status_code == 200
    assert client.get(f"/api/nameless/audio/{ref}/{version}").content == b"audio"
    assert client.get("/api/nameless/export?audio_source=omnivoice").status_code == 409
    response = client.get("/api/nameless/export")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert "PST_Nameless/audio/PN00007B.wav" in archive.namelist()
        assert "PST_Nameless/M_PNCLK.lua" in archive.namelist()
        tra = archive.read("PST_Nameless/tra/choices.tra")
        assert b"@123" in tra
        assert b"[PN00007B]" not in tra
        tp2 = archive.read("setup-PST_Nameless.tp2")
        assert b"STRING_SET 123 @123" in tp2
        assert b"pstNamelessReplyClick" in tp2


def test_nameless_has_audio_filter_includes_review_and_approved(monkeypatch):
    state = {"tts_engine": "voxcpm2", "voice_profiles": {}, "nameless_responses": {
        "1": [{"id": "a" * 32, "engine": "voxcpm2", "approved": False}],
        "2": [{"id": "b" * 32, "engine": "voxcpm2", "approved": True}],
        "3": [{"id": "c" * 32, "engine": "drama3-q4", "approved": True}],
        "4": [{"id": "d" * 32, "engine": "voxcpm2", "approved": True, "text": "older text"}],
    }}
    rows = {
        ref: {"strref": ref, "polish": "PL", "english": "EN", "contexts": [],
              "shared_with_npc": False, "has_tokens": False}
        for ref in (1, 2, 3, 4, 5)
    }
    for ref, versions in ((1, state["nameless_responses"]["1"]), (2, state["nameless_responses"]["2"])):
        for version in versions:
            version["text"] = rows[ref]["polish"]
            version["speech_plan_signature"] = server.nameless_speech_plan_signature(rows[ref], state)
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "nameless_rows", lambda: rows)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/nameless/responses?status=has_audio")

    assert response.status_code == 200
    assert [row["strref"] for row in response.json()["items"]] == [1, 2, 4]
    assert response.json()["items"][0]["resref"] == "PN000001"
    assert response.json()["items"][0]["text_ready"] is True
    assert [row["strref"] for row in client.get("/api/nameless/responses?status=missing").json()["items"]] == [3, 5]
    assert [row["strref"] for row in client.get("/api/nameless/responses?status=outdated").json()["items"]] == [4]
    assert [row["strref"] for row in client.get("/api/nameless/responses?status=has_audio").json()["items"]] == [1, 2, 4]
    missing_rows = client.get("/api/nameless/responses?status=missing").json()["items"]
    assert [row["strref"] for row in missing_rows] == [3, 5]
    assert all(row["text_ready"] is True for row in missing_rows)
    selectable = client.get("/api/nameless/selectable-refs?status=has_audio")
    assert selectable.status_code == 200
    assert selectable.json()["refs"] == [1, 2, 4]
    outdated_selectable = client.get("/api/nameless/selectable-refs?status=outdated")
    assert outdated_selectable.json()["refs"] == [4]


def test_nameless_audio_file_selection_returns_every_version_for_filtered_responses(monkeypatch):
    versions = [{"id": "a" * 32}, {"id": "b" * 32}]
    rows = [
        {"strref": 42, "versions": versions},
        {"strref": 43, "versions": [{"id": "c" * 32}]},
    ]
    monkeypatch.setattr(server, "filtered_nameless_responses", lambda query, speaker, dialogue, status, structure, assignment: rows if structure == "quoted" and status == "has_audio" else [])
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/nameless/audio-files?status=has_audio&structure=quoted")

    assert response.status_code == 200
    assert response.json()["total"] == 3
    assert [(item["strref"], item["version"]) for item in response.json()["items"]] == [
        (42, "a" * 32), (42, "b" * 32), (43, "c" * 32),
    ]


def test_nameless_bulk_review_approves_latest_active_engine_audio(monkeypatch, tmp_path):
    older, latest, other = "a" * 32, "b" * 32, "c" * 32
    state = {"tts_engine": "voxcpm2", "voice_profiles": {}, "nameless_responses": {"42": [
        {"id": older, "engine": "voxcpm2", "approved": True},
        {"id": latest, "engine": "voxcpm2", "approved": False},
        {"id": other, "engine": "drama3-q4", "approved": False},
    ]}}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "nameless_rows", lambda: {42: {
        "strref": 42, "polish": "PL", "english": "EN", "contexts": [],
        "shared_with_npc": False, "has_tokens": False, "uncertain_context": False,
    }})
    row = server.nameless_rows()[42]
    for version in state["nameless_responses"]["42"]:
        version["text"] = row["polish"]
        version["speech_plan_signature"] = server.nameless_speech_plan_signature(row, state)
    monkeypatch.setattr(server, "update_state", lambda fn: state.update(fn(state)) or state)
    for version in (older, latest):
        path = server.nameless_record_path(42, version)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"audio")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.put("/api/nameless/review", json={"strrefs": [42], "approved": True},
                          headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 200
    assert response.json() == {"updated": 1, "skipped": 0, "engine": "voxcpm2"}
    versions = state["nameless_responses"]["42"]
    assert [(row["id"], row["approved"]) for row in versions] == [
        (older, False), (latest, True), (other, False)
    ]


def test_nameless_shared_or_variable_text_cannot_generate(monkeypatch):
    monkeypatch.setattr(server, "nameless_rows", lambda: {42: {"shared_with_npc": True, "has_tokens": False}})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    assert client.post("/api/nameless/generate/42", headers={"Origin": "http://127.0.0.1:8765"}).status_code == 409


def test_reviewable_response_requires_explicit_attribution_before_selection(monkeypatch, tmp_path):
    state = {"voice_profiles": {}, "nameless_response_overrides": {}}
    rows = {
        42: {"strref": 42, "polish": "Wypowiedz odpowiedź.", "shared_with_npc": False, "has_tokens": False, "uncertain_context": True,
             "dialogue_context_speakers": ["Athug"]},
        43: {"strref": 43, "polish": "Wspólna odpowiedź.", "shared_with_npc": True, "has_tokens": False, "uncertain_context": False,
             "dialogue_context_speakers": ["Athug"]},
        44: {"strref": 44, "polish": "<GENDER> odpowiedź.", "shared_with_npc": False, "has_tokens": True, "uncertain_context": True,
             "dialogue_context_speakers": ["Athug"]},
    }
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "nameless_rows", lambda: rows)
    monkeypatch.setattr(server, "update_state", lambda fn: state.update(fn(state)) or state)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    headers = {"Origin": "http://127.0.0.1:8765"}

    assert client.get("/api/nameless/selectable-refs").json()["refs"] == []
    response = client.put("/api/nameless/attribution/42", json={"include": True}, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"strref": 42, "included": True, "context_speakers": ["Athug"]}
    assert client.get("/api/nameless/selectable-refs").json()["refs"] == [42]
    shared = client.put("/api/nameless/attribution/43", json={"include": True}, headers=headers)
    assert shared.status_code == 200
    assert client.get("/api/nameless/selectable-refs").json()["refs"] == [42, 43]
    assert client.put("/api/nameless/attribution/44", json={"include": True}, headers=headers).status_code == 409


def test_nameless_reviewable_refs_and_bulk_attribution_respect_current_filters(monkeypatch):
    refs = [
        {"strref": 42, "uncertain_context": True, "shared_with_npc": False, "has_tokens": False},
        {"strref": 43, "uncertain_context": False, "shared_with_npc": True, "has_tokens": False},
        {"strref": 44, "uncertain_context": True, "shared_with_npc": False, "has_tokens": True},
    ]
    state = {"nameless_response_overrides": {}}
    monkeypatch.setattr(server, "filtered_nameless_responses", lambda query, speaker, dialogue, status, structure, assignment: refs if status == "uncertain" else [])
    monkeypatch.setattr(server, "nameless_rows", lambda: {row["strref"]: row for row in refs})
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "update_state", lambda fn: state.update(fn(state)) or state)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    selected = client.get("/api/nameless/reviewable-refs?status=uncertain")
    updated = client.put("/api/nameless/attribution", json={"strrefs": [42, 43, 44], "include": True},
                         headers={"Origin": "http://127.0.0.1:8765"})

    assert selected.status_code == 200
    assert selected.json() == {"total": 2, "refs": [42, 43]}
    assert updated.status_code == 200
    assert updated.json() == {"updated": 2, "skipped": 1, "included": True}
    assert state["nameless_response_overrides"] == {"42": True, "43": True}


def test_nameless_dialogue_context_mapping_uses_voice_manifest_resources(monkeypatch):
    catalog = {42: {"strref": 42, "contexts": [{"dialogue": "ATHUG", "speakers": []}],
                    "shared_with_npc": False, "has_tokens": False, "uncertain_context": True}}
    monkeypatch.setattr(server.player_responses, "catalog_for_root", lambda _: catalog)
    monkeypatch.setattr(server, "NAMELESS_DIALOGUE_RESOURCE_SPEAKERS", {"DATHUG": {"Athug"}})

    row = server.nameless_rows()[42]

    assert row["dialogue_context_speakers"] == ["Athug"]
    assert row["contexts"][0]["mapped_speakers"] == ["Athug"]
    assert row["uncertain_context"] is True


def test_dialogue_choices_preserve_condition_and_target():
    condition = b'Global("x","GLOBAL",1)'
    data = bytearray(56 + 16 + 32 + 8 + len(condition))
    data[:8] = b"DLG V1.0"
    struct.pack_into("<IIII", data, 8, 1, 56, 1, 72)
    struct.pack_into("<II", data, 32, 104, 1)
    struct.pack_into("<IIII", data, 56, 10, 0, 1, 0)
    struct.pack_into("<IIIII8sI", data, 72, 3, 42, 0, 0, 0, b"NEXT", 7)
    struct.pack_into("<II", data, 104, 112, len(condition))
    data[112:] = condition
    assert dialogue_choices(bytes(data)) == [(0, 0, 42, 10, condition.decode(), "NEXT", 7)]


def test_nameless_cancelled_batch_never_generates(monkeypatch):
    event = threading.Event()
    event.set()
    job = "test-nameless"
    monkeypatch.setitem(server.JOBS, job, {"state": "queued", "completed": 0, "failed": 0})
    monkeypatch.setattr(server, "generate_nameless_version", lambda *args: (_ for _ in ()).throw(AssertionError()))
    server.run_nameless_generation(job, [42], event)
    assert server.JOBS[job]["state"] == "cancelled"
    assert server.JOBS[job]["completed"] == 0


def test_nameless_export_omits_changed_voice_and_text(monkeypatch, tmp_path):
    row = {"polish": "Nowy tekst.", "shared_with_npc": False, "has_tokens": False}
    state = {"voice_profiles": {}, "nameless_responses": {"42": [
        {"id": "b" * 32, "engine": "voxcpm2", "approved": True, "text": "Stary tekst."}
    ]}}
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    assert server.selected_nameless_audio({42: row}, state, "voxcpm2") == []


def test_nameless_generation_saves_separate_unapproved_version(monkeypatch, tmp_path):
    row = {"strref": 42, "polish": "Witaj.", "shared_with_npc": False, "has_tokens": False,
           "uncertain_context": True, "dialogue_context_speakers": ["Athug"]}
    profile = {"kind": "upload", "transcript": "Próbka.", "reference_language": "pl"}
    state = {"voice_profiles": {"nameless": profile}, "tts_engine": "voxcpm2", "nameless_response_overrides": {"42": True}}
    reference = tmp_path / "reference.wav"
    reference.write_bytes(b"reference")
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "nameless_rows", lambda: {42: row})
    monkeypatch.setattr(server, "ensure_voice_transcript", lambda speaker, snapshot: snapshot)
    monkeypatch.setattr(server, "profile_reference", lambda speaker, snapshot: (profile, reference, "Próbka."))
    monkeypatch.setattr(server, "load_selected_engine", lambda: SimpleNamespace(sample_rate=22050))
    monkeypatch.setattr(server, "engine_generation_options", lambda *args, **kwargs: {})
    monkeypatch.setattr(server, "tracked_generate", lambda *args, **kwargs: np.zeros(22050, dtype=np.float32))
    monkeypatch.setattr(server, "record_runtime_stats", lambda *args: None)
    result = server.generate_nameless_version(42, threading.Event(), "c" * 32)
    assert result["approved"] is False
    assert result["run_id"] == "c" * 32
    assert server.nameless_record_path(42, result["id"]).is_file()
    assert server.state_snapshot()["nameless_responses"]["42"][0]["id"] == result["id"]


def test_nameless_direction_is_validated_and_persisted(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "STATE", {"voice_profiles": {}})
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "nameless_rows", lambda: {42: {}})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    headers = {"Origin": "http://127.0.0.1:8765"}
    assert client.put("/api/nameless/direction/42", json={"intent": "unknown"}, headers=headers).status_code == 400
    response = client.put("/api/nameless/direction/42", json={"intent": "sad", "delivery": "whisper"}, headers=headers)
    assert response.status_code == 200
    assert server.read_state()["nameless_directions"]["42"]["intent"] == "sad"


def test_nameless_export_respects_selected_run(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    row = {"polish": "Witaj.", "shared_with_npc": False, "has_tokens": False,
           "uncertain_context": True, "dialogue_context_speakers": ["Athug"]}
    state = {"voice_profiles": {}, "nameless_response_overrides": {"42": True}}
    signature = server.nameless_voice_signature(state)
    state["nameless_responses"] = {"42": [{"id": "a" * 32, "run_id": "b" * 32, "engine": "voxcpm2",
                                           "approved": True, "text": "Witaj.", "reference_signature": signature}]}
    path = server.nameless_record_path(42, "a" * 32)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"audio")
    monkeypatch.setattr(server, "nameless_audio_file_inventory", lambda refresh=False: {(42, "a" * 32)} if refresh else set())
    def reject_per_file_validation(*_args, **_kwargs):
        raise AssertionError("Selection must use the no-follow audio inventory.")
    monkeypatch.setattr(server, "safe_nameless_record_path", reject_per_file_validation)
    assert server.selected_nameless_audio({42: row}, state, "voxcpm2", "b" * 32) == [(42, path)]
    assert server.selected_nameless_audio({42: row}, state, "voxcpm2", "c" * 32) == []


def test_nameless_export_leaves_npc_owned_strref_2894_to_npc_component(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    row = {"strref": 2894, "polish": "Grzmiący głos odbija się echem.",
           "shared_with_npc": True, "has_tokens": False, "uncertain_context": False}
    state = {"voice_profiles": {}, "nameless_response_overrides": {"2894": True}}
    signature = server.nameless_voice_signature(state)
    state["nameless_responses"] = {"2894": [{"id": "a" * 32, "engine": "voxcpm2", "approved": True,
                                              "text": row["polish"], "reference_signature": signature}]}
    path = server.nameless_record_path(2894, "a" * 32)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"audio")
    assert server.selected_nameless_audio({2894: row}, state, "voxcpm2") == []


def test_npc_owned_strref_2894_cannot_be_attributed_to_nameless(monkeypatch, tmp_path):
    state = {"nameless_response_overrides": {}}
    row = {"strref": 2894, "shared_with_npc": True, "has_tokens": False,
           "uncertain_context": False, "dialogue_context_speakers": ["Hbdygrd"]}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "nameless_rows", lambda: {2894: row})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    headers = {"Origin": "http://127.0.0.1:8765"}

    response = client.put("/api/nameless/attribution/2894", json={"include": True}, headers=headers)

    assert response.status_code == 409
    assert state["nameless_response_overrides"] == {}
