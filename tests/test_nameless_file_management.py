from fastapi.testclient import TestClient
import os
import time
import soundfile as sf
import pytest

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


def test_delete_nameless_version_removes_ogg_sidecar_too(monkeypatch, tmp_path):
    version_id = "a" * 32
    _seed(monkeypatch, tmp_path, {"42": [_version(version_id)]})
    ogg = server.nameless_record_path(42, version_id).with_suffix(".ogg")
    ogg.write_bytes(b"converted ogg")

    response = _client().request("DELETE", "/api/nameless/audio", json={"items": [{"strref": 42, "version": version_id}]})

    assert response.status_code == 200
    assert not server.nameless_record_path(42, version_id).exists()
    assert not ogg.exists()


def test_selected_nameless_version_can_be_converted_to_ogg(monkeypatch, tmp_path):
    version_id = "a" * 32
    _seed(monkeypatch, tmp_path, {"42": [_version(version_id)]})

    def convert(source, destination, profile):
        destination.write_bytes(b"valid ogg output")
        return {"source_bytes": source.stat().st_size, "output_bytes": destination.stat().st_size}

    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    monkeypatch.setattr(server, "convert_audio_file", convert)
    response = _client().post("/api/audio/conversions", json={
        "scope": "nameless_selected",
        "nameless_items": [{"strref": 42, "version": version_id}],
        "profile": {"format": "ogg", "quality": "balanced", "sample_rate": "source"},
        "mode": "variant",
    })

    assert response.status_code == 200
    job_id = response.json()["job_id"]
    deadline = time.time() + 5
    while time.time() < deadline:
        job = _client().get(f"/api/audio/conversions/{job_id}").json()
        if job["state"] not in {"queued", "running", "cancelling"}:
            break
        time.sleep(0.01)

    assert job["state"] == "completed"
    assert server.nameless_record_path(42, version_id).with_suffix(".ogg").read_bytes() == b"valid ogg output"


def test_audio_preview_can_choose_wav_or_ogg_for_nameless_version(monkeypatch, tmp_path):
    version_id = "a" * 32
    _seed(monkeypatch, tmp_path, {"42": [_version(version_id)]})
    wav = server.nameless_record_path(42, version_id)
    ogg = wav.with_suffix(".ogg")
    ogg.write_bytes(b"ogg bytes")

    wav_response = _client().get(f"/api/nameless/audio/42/{version_id}?format=wav")
    ogg_response = _client().get(f"/api/nameless/audio/42/{version_id}?format=ogg")

    assert wav_response.status_code == 200
    assert wav_response.content == b"audio"
    assert wav_response.headers["content-type"].startswith("audio/wav")
    assert ogg_response.status_code == 200
    assert ogg_response.content == b"ogg bytes"
    assert ogg_response.headers["content-type"].startswith("audio/ogg")


def test_mod_audio_source_prefers_valid_ogg_and_falls_back_to_wav(tmp_path):
    wav = tmp_path / "answer.wav"
    ogg = wav.with_suffix(".ogg")
    wav.write_bytes(b"wav source")
    sf.write(ogg, [0.0, 0.1, -0.1], 22050, format="OGG", subtype="VORBIS")

    assert server.nameless_package_audio_path(wav) == ogg

    wav.write_bytes(b"newer wav source")
    os.utime(wav, ns=(ogg.stat().st_mtime_ns + 1_000_000_000, ogg.stat().st_mtime_ns + 1_000_000_000))
    assert server.nameless_package_audio_path(wav) == wav
    ogg.write_bytes(b"not an ogg")
    assert server.nameless_package_audio_path(wav) == wav


def test_safe_nameless_path_rejects_symlinked_strref_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    root = tmp_path / "nameless-audio"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    try:
        (root / "42").symlink_to(outside, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"Directory symlink unavailable: {error}")

    with pytest.raises(server.HTTPException, match="Ścieżka pliku odpowiedzi"):
        server.safe_nameless_record_path(42, "a" * 32)


def test_nameless_audio_file_filter_returns_ogg_presence_and_active_engine(monkeypatch, tmp_path):
    rows = [{"strref": 42, "versions": [
        {"id": "a" * 32, "engine": "voxcpm2", "current": True, "approved": True,
         "files": [{"format": "wav", "size_bytes": 100}, {"format": "ogg", "size_bytes": 20}]},
        {"id": "b" * 32, "engine": "voxcpm2", "current": False, "approved": False,
         "files": [{"format": "wav", "size_bytes": 90}]},
    ]}]
    monkeypatch.setattr(server, "filtered_nameless_responses", lambda *args: rows)
    monkeypatch.setattr(server, "state_snapshot", lambda: {"tts_engine": "voxcpm2"})
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "nameless_ogg_is_current", lambda source: source.stem == "a" * 32)

    response = _client().get("/api/nameless/audio-files?format=missing_ogg")

    assert response.status_code == 200
    assert response.json() == {"total": 1, "active_engine": "voxcpm2", "items": [
        {"strref": 42, "version": "b" * 32, "engine": "voxcpm2", "current": False, "approved": False, "has_ogg": False}
    ]}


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


def test_delete_is_blocked_during_audio_conversion(monkeypatch, tmp_path):
    version_id = "a" * 32
    _seed(monkeypatch, tmp_path, {"42": [_version(version_id)]})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    monkeypatch.setitem(server.AUDIO_CONVERSION_JOBS, "active-test", {"state": "running"})

    response = _client().request("DELETE", "/api/nameless/audio", json={"items": [{"strref": 42, "version": version_id}]})

    assert response.status_code == 409
    assert server.nameless_record_path(42, version_id).is_file()


def test_delete_succeeds_when_staging_cleanup_fails(monkeypatch, tmp_path):
    version_id = "a" * 32
    state = _seed(monkeypatch, tmp_path, {"42": [_version(version_id)]})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    monkeypatch.setattr(server.shutil, "rmtree", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("busy")))

    response = _client().request("DELETE", "/api/nameless/audio", json={"items": [{"strref": 42, "version": version_id}]})

    assert response.status_code == 200
    assert response.json()["deleted"] == 1
    assert response.json()["cleanup_warning"]
    assert state["nameless_responses"] == {}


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
