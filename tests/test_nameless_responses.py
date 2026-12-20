import io
import struct
import threading
import zipfile
from types import SimpleNamespace

import numpy as np

from fastapi.testclient import TestClient

from app import server
from app.player_responses import dialogue_choices


def test_nameless_summary_counts_active_engine_versions(monkeypatch):
    state = {
        "tts_engine": "drama3-q3",
        "nameless_responses": {
            "42": [
                {"engine": "drama3-q3", "approved": True},
                {"engine": "voxcpm2", "approved": False},
            ],
            "43": [{"engine": "drama3-q4", "approved": False}],
        },
    }
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "nameless_rows", lambda: {42: {}, 43: {}, 44: {}})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/nameless/summary")

    assert response.status_code == 200
    assert response.json() == {
        "total": 3,
        "models": {
            "voxcpm2": {"generated": 1, "approved": 0},
            "reverb": {"generated": 0, "approved": 0},
            "omnivoice": {"generated": 0, "approved": 0},
            "drama3-q3": {"generated": 1, "approved": 1},
            "drama3-q4": {"generated": 1, "approved": 0},
            "drama3-w4a8": {"generated": 0, "approved": 0},
        },
        "active_engine": "drama3-q3",
    }


def test_nameless_review_and_export_only_approved_selected_engine(monkeypatch, tmp_path):
    ref = 123
    version = "a" * 32
    row = {"strref": ref, "polish": "Witaj.", "english": "Hello.", "contexts": [],
           "shared_with_npc": False, "has_tokens": False}
    state = {"voice_profiles": {}, "nameless_responses": {str(ref): [{"id": version, "engine": "voxcpm2", "approved": False, "text": "Witaj."}]}}
    monkeypatch.setattr(server, "STATE", state)
    state["nameless_responses"][str(ref)][0]["reference_signature"] = server.nameless_voice_signature(state)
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
        assert b"@123" in archive.read("PST_Nameless/tra/choices.tra")
        assert b"STRING_SET 123 @123" in archive.read("setup-PST_Nameless.tp2")


def test_nameless_has_audio_filter_includes_review_and_approved(monkeypatch):
    monkeypatch.setattr(server, "STATE", {"tts_engine": "voxcpm2", "nameless_responses": {
        "1": [{"id": "a" * 32, "engine": "voxcpm2", "approved": False}],
        "2": [{"id": "b" * 32, "engine": "voxcpm2", "approved": True}],
        "3": [{"id": "c" * 32, "engine": "drama3-q4", "approved": True}],
    }})
    monkeypatch.setattr(server, "nameless_rows", lambda: {
        ref: {"strref": ref, "polish": "PL", "english": "EN", "contexts": [],
              "shared_with_npc": False, "has_tokens": False}
        for ref in (1, 2, 3, 4)
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    response = client.get("/api/nameless/responses?status=has_audio")

    assert response.status_code == 200
    assert [row["strref"] for row in response.json()["items"]] == [1, 2]
    selectable = client.get("/api/nameless/selectable-refs?status=has_audio")
    assert selectable.status_code == 200
    assert selectable.json()["refs"] == [1, 2]


def test_nameless_bulk_review_approves_latest_active_engine_audio(monkeypatch, tmp_path):
    older, latest, other = "a" * 32, "b" * 32, "c" * 32
    state = {"tts_engine": "voxcpm2", "nameless_responses": {"42": [
        {"id": older, "engine": "voxcpm2", "approved": True},
        {"id": latest, "engine": "voxcpm2", "approved": False},
        {"id": other, "engine": "drama3-q4", "approved": False},
    ]}}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "nameless_rows", lambda: {42: {
        "shared_with_npc": False, "has_tokens": False, "uncertain_context": False,
    }})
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
    row = {"strref": 42, "polish": "Witaj.", "shared_with_npc": False, "has_tokens": False}
    profile = {"kind": "upload", "transcript": "Próbka.", "reference_language": "pl"}
    state = {"voice_profiles": {"nameless": profile}, "tts_engine": "voxcpm2"}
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
    row = {"polish": "Witaj.", "shared_with_npc": False, "has_tokens": False}
    state = {"voice_profiles": {}}
    signature = server.nameless_voice_signature(state)
    state["nameless_responses"] = {"42": [{"id": "a" * 32, "run_id": "b" * 32, "engine": "voxcpm2",
                                           "approved": True, "text": "Witaj.", "reference_signature": signature}]}
    path = server.nameless_record_path(42, "a" * 32)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"audio")
    assert server.selected_nameless_audio({42: row}, state, "voxcpm2", "b" * 32) == [(42, path)]
    assert server.selected_nameless_audio({42: row}, state, "voxcpm2", "c" * 32) == []
