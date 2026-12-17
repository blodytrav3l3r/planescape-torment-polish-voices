from fastapi.testclient import TestClient

from app import server


def _client():
    return TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})


def _version(version_id, approved=False):
    return {"id": version_id, "engine": "voxcpm2", "approved": approved, "text": "Witaj."}


def _seed(monkeypatch, tmp_path, records):
    state = {"nameless_responses": records}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "update_state", lambda transform: state.update(transform(state)) or state)
    for ref, versions in records.items():
        for version in versions:
            path = server.nameless_record_path(int(ref), version["id"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"audio")
    return state


def test_delete_single_nameless_audio_removes_file_and_approval(monkeypatch, tmp_path):
    version_id, keep_id = "a" * 32, "b" * 32
    state = _seed(monkeypatch, tmp_path, {"42": [_version(version_id, approved=True), _version(keep_id)]})

    response = _client().request("DELETE", "/api/nameless/audio", json={"items": [{"strref": 42, "version": version_id}]})

    assert response.status_code == 200
    assert response.json() == {"deleted": 1}
    assert not server.nameless_record_path(42, version_id).exists()
    assert server.nameless_record_path(42, keep_id).is_file()
    assert state["nameless_responses"] == {"42": [_version(keep_id)]}


def test_bulk_delete_only_removes_requested_generated_versions(monkeypatch, tmp_path):
    first, second, keep = "a" * 32, "b" * 32, "c" * 32
    state = _seed(monkeypatch, tmp_path, {"42": [_version(first), _version(second)], "43": [_version(keep)]})

    response = _client().request("DELETE", "/api/nameless/audio", json={"items": [
        {"strref": 42, "version": first}, {"strref": 42, "version": second}
    ]})

    assert response.status_code == 200
    assert response.json() == {"deleted": 2}
    assert state["nameless_responses"] == {"43": [_version(keep)]}
    assert server.nameless_record_path(43, keep).is_file()


def test_bulk_delete_rejects_missing_or_invalid_versions_without_partial_delete(monkeypatch, tmp_path):
    version_id = "a" * 32
    _seed(monkeypatch, tmp_path, {"42": [_version(version_id)]})

    response = _client().request("DELETE", "/api/nameless/audio", json={"items": [
        {"strref": 42, "version": version_id}, {"strref": 42, "version": "../source"}
    ]})

    assert response.status_code == 400
    assert server.nameless_record_path(42, version_id).is_file()


def test_delete_is_blocked_while_project_job_is_active(monkeypatch, tmp_path):
    version_id = "a" * 32
    _seed(monkeypatch, tmp_path, {"42": [_version(version_id)]})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    monkeypatch.setitem(server.JOBS, "active-test", {"state": "running", "kind": "nameless"})

    response = _client().request("DELETE", "/api/nameless/audio", json={"items": [{"strref": 42, "version": version_id}]})

    assert response.status_code == 409
    assert server.nameless_record_path(42, version_id).is_file()


def test_delete_cleans_stale_record_when_audio_file_is_missing(monkeypatch, tmp_path):
    version_id = "d" * 32
    state = {"nameless_responses": {"42": [_version(version_id)]}}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "update_state", lambda transform: state.update(transform(state)) or state)

    response = _client().request("DELETE", "/api/nameless/audio", json={"items": [{"strref": 42, "version": version_id}]})

    assert response.status_code == 200
    assert response.json() == {"deleted": 1}
    assert state["nameless_responses"] == {}
