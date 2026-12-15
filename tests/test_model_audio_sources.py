from fastapi.testclient import TestClient
import pytest

from app import server


def test_legacy_library_is_counted_and_packaged_for_its_assigned_engine(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    monkeypatch.setattr(server, "STATE", {
        **server.state_snapshot(), "tts_engine": "drama3-q3",
        "legacy_audio_engine": "voxcpm2", "approved_ids": [],
        "legacy_approved_ids": [line["id"]],
    })
    path = server.generated_path(line)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"legacy audio")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    models = client.get("/api/audio/model-versions").json()["models"]
    assert models["voxcpm2"]["saved"] == 1
    assert models["voxcpm2"]["approved"] == 1
    assert models["drama3-q3"]["saved"] == 0
    playback = client.get(f"/api/dialogues/{line['id']}/model-audio/voxcpm2")
    assert playback.content == b"legacy audio"
    assert client.get(f"/api/dialogues/{line['id']}/model-audio/drama3-q3").status_code == 404
    readiness = client.get("/api/package/readiness", params={"audio_source": "voxcpm2"}).json()
    assert readiness["missing_audio"] == 0
    other = client.get("/api/package/readiness", params={"audio_source": "drama3-q3"}).json()
    assert other["missing_audio"] == 1


def test_package_rejects_unknown_audio_source():
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.get("/api/package/readiness", params={"audio_source": "../other"})
    assert response.status_code == 400
    response = client.post("/api/package/build", json={"audio_source": "../other"}, headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 400


def test_package_requires_audio_from_selected_model(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    path = server.generated_path(line)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"legacy audio")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.get("/api/package/readiness", params={"audio_source": "omnivoice"})
    assert response.status_code == 200
    assert response.json()["missing_audio"] == 1
    assert response.json()["ready"] is False

@pytest.mark.parametrize("use_version", [False, True])
def test_selected_model_archive_survives_other_model_and_exports(monkeypatch, tmp_path, use_version):
    import json
    import threading
    import time
    import zipfile

    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "VOICE_CANDIDATE_DIR", tmp_path / "candidates")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "approved_ids": []})
    state = server.state_snapshot()
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    origin = {"Origin": "http://127.0.0.1:8765"}
    versions = {}
    for engine, content in (("voxcpm2", b"vox audio"), ("omnivoice", b"omni audio")):
        engine_state = {**state, "tts_engine": engine}
        monkeypatch.setattr(server, "STATE", engine_state)
        candidate = server.save_audio_candidate(line, content, {"engine_id": engine}, engine_state)
        versions[engine] = candidate["id"]
        response = client.post(f"/api/dialogues/{line['id']}/audio-candidates/{candidate['id']}/promote", headers=origin)
        assert response.status_code == 200, response.text

    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    weidu = tmp_path / "weidu.exe"
    weidu.write_bytes(b"test")
    monkeypatch.setattr(server, "WEIDU_EXE", weidu)
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    monkeypatch.setattr(server, "PACKAGE_JOBS", {})
    monkeypatch.setattr(server, "convert_game_audio", lambda source, destination: destination.write_bytes(source.read_bytes()))
    monkeypatch.setattr(server, "start_package_worker", lambda job: threading.Thread(target=server.build_package_archive, args=(job,), daemon=True).start())
    if use_version:
        newer = tmp_path / "newer.wav"
        newer.write_bytes(b"new vox audio")
        server.archive_model_audio(line, "voxcpm2", newer, "signature", line["polish_text"], "c" * 32)
    source = f"voxcpm2:{versions['voxcpm2']}" if use_version else "voxcpm2"
    response = client.post("/api/package/build", json={"version": "0.9.9", "audio_source": source}, headers=origin)
    assert response.status_code == 200, response.text
    for _ in range(200):
        result = server.package_build_status(response.json()["job_id"])
        if result["state"] in {"completed", "failed"}:
            break
        time.sleep(0.02)
    assert result["state"] == "completed", result
    archive = tmp_path / "packages" / result["download_url"].rsplit("/", 1)[-1]
    with zipfile.ZipFile(archive) as package:
        audio_name = next(name for name in package.namelist() if name.endswith(".WAV"))
        assert package.read(audio_name) == b"vox audio"
        manifest = json.loads(package.read("PST_PL_Voices/release-manifest.json"))
        assert manifest["audio_source"] == source

def test_model_audio_list_and_playback_are_separate(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    source = tmp_path / "source.wav"
    source.write_bytes(b"voice bytes")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"])
    response = client.get(f"/api/dialogues/{line['id']}/model-audio")
    assert response.status_code == 200
    assert [item["engine"] for item in response.json()["recordings"]] == ["voxcpm2"]
    playback = client.get(f"/api/dialogues/{line['id']}/model-audio/voxcpm2")
    assert playback.content == b"voice bytes"
    assert client.get(f"/api/dialogues/{line['id']}/model-audio/omnivoice").status_code == 404

def test_approved_model_audio_cannot_ship_changed_text(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    source = tmp_path / "source.wav"
    source.write_bytes(b"old speech")
    server.archive_model_audio(line, "voxcpm2", source, "old-signature", line["polish_text"])
    record_path = server.model_audio_record_path(line, "voxcpm2")
    import json
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record_path.write_text(json.dumps({**record, "approved": True}), encoding="utf-8")
    state = {**server.state_snapshot(), "package_audio_source": "voxcpm2",
             "polish_text_overrides": {str(line["strref"]): "Nowy tekst."}}
    assert not server.audio_ready_for_package(line, state)

def test_generation_keeps_each_engine_recording(monkeypatch, tmp_path):
    import time
    import numpy as np

    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "approved_ids": []})
    profile = {"transcript": "Hello.", "controls": {"mode": "controlled"}}
    reference = tmp_path / "reference.wav"
    reference.write_bytes(b"reference")
    monkeypatch.setattr(server, "profile_reference", lambda *args: (profile, reference, "Hello."))
    monkeypatch.setattr(server, "hifi_prompt_reference", lambda *args: (None, None))
    monkeypatch.setattr(server, "engine_generation_options", lambda *args, **kwargs: {})
    monkeypatch.setattr(server, "segment_token_text", lambda *args: "test")

    class Model:
        sample_rate = 24000

        def __init__(self, engine):
            self.engine_id = engine

        def count_tokens(self, text):
            return 1

    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    for engine, value in (("voxcpm2", 0.1), ("omnivoice", 0.2), ("drama3-q4", 0.3)):
        monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "tts_engine": engine})
        monkeypatch.setattr(server, "load_selected_engine", lambda: Model(engine))
        monkeypatch.setattr(server, "tracked_generate", lambda *args, **kwargs: np.full(2400, value, dtype=np.float32))
        result = client.post("/api/generation", json={"ids": [line["id"]]}, headers={"Origin": "http://127.0.0.1:8765"})
        assert result.status_code == 200, result.text
        for _ in range(200):
            job = server.generation_status(result.json()["job_id"])
            if job["state"] in server.TERMINAL_GENERATION_STATES:
                break
            time.sleep(0.02)
        assert job["state"] == "completed", job
    recordings = client.get(f"/api/dialogues/{line['id']}/model-audio").json()["recordings"]
    assert {item["engine"] for item in recordings} == {"voxcpm2", "omnivoice", "drama3-q4"}
    assert client.get(recordings[0]["audio_url"]).content != client.get(recordings[1]["audio_url"]).content

def test_summary_counts_follow_selected_engine_and_keep_approvals(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    source = tmp_path / "source.wav"
    source.write_bytes(b"vox")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"])
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    counts = client.get("/api/summary?engine=voxcpm2").json()
    assert counts["model_audio_counts"]["voxcpm2"]["saved"] == 1
    assert counts["model_audio_counts"]["omnivoice"]["saved"] == 0

def test_versioned_exports_keep_earlier_run_and_approval(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", [line])
    source = tmp_path / "source.wav"
    source.write_bytes(b"first")
    first = "a" * 32
    second = "b" * 32
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"], first)
    source.write_bytes(b"second")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"], second)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    versions = client.get("/api/audio/model-versions").json()["models"]["voxcpm2"]["versions"]
    assert {item["id"] for item in versions} == {first, second}
    response = client.get("/api/dialogues/dakkon-audio/model-audio/voxcpm2", params={"version": first})
    assert response.content == b"first"
    readiness = client.get("/api/package/readiness", params={"audio_source": "voxcpm2:" + first})
    assert readiness.status_code == 200
    assert client.get("/api/package/readiness", params={"audio_source": "voxcpm2:../bad"}).status_code == 400

def test_switching_engine_restores_its_own_approval_and_preview(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "tts_engine": "voxcpm2", "approved_ids": []})
    source = tmp_path / "source.wav"
    source.write_bytes(b"vox")
    version = "a" * 32
    server.archive_model_audio(line, "voxcpm2", source, "sig", line["polish_text"], version)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    origin = {"Origin": "http://127.0.0.1:8765"}
    assert client.put(f"/api/dialogues/{line['id']}/model-audio/voxcpm2/review",
                      json={"version": version, "approved": True}, headers=origin).status_code == 200
    assert client.put("/api/model/engine", json={"engine_id": "omnivoice"}, headers=origin).status_code == 200
    assert client.get("/api/summary").json()["approved"] == 0
    assert client.put("/api/model/engine", json={"engine_id": "voxcpm2"}, headers=origin).status_code == 200
    assert client.get("/api/summary").json()["approved"] == 1
    assert client.get(f"/api/media/generated/{line['id']}").content == b"vox"
