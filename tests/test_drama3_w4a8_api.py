import time
import threading
from pathlib import Path

import numpy
from fastapi.testclient import TestClient

from app import server
from app.drama3_w4a8_runtime import (
    Drama3W4A8Adapter,
    _comfy_process_environment,
    _ignored_custom_node_code_clean,
    _path_chain_is_safe,
)


def _wait_for_move_job(client, job_id):
    for _ in range(250):
        job = client.get(f"/api/local-models/drama3-w4a8/move/{job_id}").json()
        if job["state"] in {"completed", "failed"}:
            return job
        time.sleep(0.02)
    raise AssertionError(f"Timed out waiting for model move job: {job_id}")


def test_w4a8_can_be_selected_as_a_model(monkeypatch):
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "tts_engine": "voxcpm2", "approved_ids": []})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.put("/api/model/engine", json={"engine_id": "drama3-w4a8"})

    assert response.status_code == 200
    assert response.json() == {"engine_id": "drama3-w4a8", "engine_name": "Drama 3 · W4A8 · PyTorch"}
    assert server.state_snapshot()["tts_engine"] == "drama3-w4a8"


def test_w4a8_generates_selected_lines_in_one_runtime_call_and_archives_by_engine(monkeypatch, tmp_path):
    line_ids = ["dakkon-audio", "circlez-audio"]
    lines = [server.LINE_BY_ID[line_id] for line_id in line_ids]
    reference = tmp_path / "reference.wav"
    reference.write_bytes(b"reference")
    profile = {"kind": "upload", "transcript": "Potwierdzona próbka głosu."}
    batch_calls = []

    class Model:
        engine_id = "drama3-w4a8"
        sample_rate = 44100

        def count_tokens(self, text):
            return max(1, len(text) // 4)

        def generate_batch(self, requests, cancel_event=None, progress_callback=None):
            batch_calls.append(tuple(request["line_id"] for request in requests))
            return {request["line_id"]: numpy.full(4410, 0.1, dtype=numpy.float32) for request in requests}

    monkeypatch.setattr(server, "MODEL_ROOT", tmp_path / "models")
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "generated")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "LINES", lines)
    monkeypatch.setattr(server, "LINE_BY_ID", {line["id"]: line for line in lines})
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "tts_engine": "drama3-w4a8", "approved_ids": [], "selected_ids": line_ids})
    monkeypatch.setattr(server, "profile_reference", lambda *_args: (profile, reference, profile["transcript"]))
    monkeypatch.setattr(server, "drama3_reference", lambda *_args: (None, None))
    monkeypatch.setattr(server, "hifi_prompt_reference", lambda *_args: (None, None))
    monkeypatch.setattr(server, "load_selected_engine", lambda: Model())
    monkeypatch.setattr(server, "synthesis_reference", lambda *_args: _yield_reference(reference))

    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})
    started = client.post("/api/generation", json={"ids": line_ids})

    assert started.status_code == 200, started.text
    job_id = started.json()["job_id"]
    for _ in range(250):
        job = client.get(f"/api/generation/{job_id}").json()
        if job["state"] in server.TERMINAL_GENERATION_STATES:
            break
        time.sleep(0.02)

    assert job["state"] == "completed", job
    assert batch_calls == [tuple(line_ids)]
    for line_id in line_ids:
        recordings = client.get(f"/api/dialogues/{line_id}/model-audio").json()["recordings"]
        assert [record["engine"] for record in recordings] == ["drama3-w4a8"]


class _yield_reference:
    def __init__(self, path):
        self.path = path

    def __enter__(self):
        return self.path

    def __exit__(self, *_args):
        return False


def test_w4a8_status_is_visible_in_the_local_model_catalog(monkeypatch):
    status = {"path": "models/w4a8.safetensors", "codec_path": "models/codec.safetensors",
              "state": "ready", "size_bytes": 100, "runtime_ready": True}
    monkeypatch.setattr(server, "inspect_w4a8", lambda *_args, **_kwargs: status)
    monkeypatch.setattr(server, "MODEL_STATUS", {**server.MODEL_STATUS, "engine_id": "voxcpm2", "status": "unloaded"})
    monkeypatch.setattr(server, "inspect_hub_model", lambda *_args, **_kwargs: {"ready": False, "state": "missing", "size_bytes": 0, "revisions": []})
    monkeypatch.setattr(server, "huggingface_cache_directory", lambda *_args: server.ROOT / ".test-hf-cache")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.get("/api/local-models")

    assert response.status_code == 200
    w4a8 = next(model for model in response.json()["models"] if model["id"] == "drama3-w4a8")
    assert w4a8["state"] == "ready"
    assert w4a8["runtime_ready"] is True


def test_w4a8_prompt_shares_loader_codec_and_reference_between_lines(tmp_path, monkeypatch):
    comfy = tmp_path / "ComfyUI"
    (comfy / "input").mkdir(parents=True)
    reference = tmp_path / "voice.wav"
    reference.write_bytes(b"mock wav")
    adapter = Drama3W4A8Adapter(tmp_path)
    monkeypatch.setattr(adapter, "paths", {"comfy": comfy})
    segment = {"speaker_id": "deion", "text": "Tekst testowy.", "reference_audio": str(reference),
               "reference_text": "Próbka testowa."}

    prompt, save_nodes = adapter._build_prompt([
        {"line_id": "line-1", "segments": [segment]},
        {"line_id": "line-2", "segments": [segment]},
    ])

    assert sum(node["class_type"] == "Drama3Loader" for node in prompt.values()) == 1
    assert sum(node["class_type"] == "Drama3CodecLoader" for node in prompt.values()) == 1
    assert sum(node["class_type"] == "Drama3EncodeVoice" for node in prompt.values()) == 1
    assert sum(node["class_type"] == "Drama3Generate" for node in prompt.values()) == 2
    assert sum(node["class_type"] == "SaveAudio" for node in prompt.values()) == 2
    assert set(save_nodes) == {"line-1", "line-2"}


def test_w4a8_runtime_rejects_redirected_parent_directories(tmp_path, monkeypatch):
    root = tmp_path / "project"
    target = root / ".tools" / "ComfyUI" / "main.py"
    root.mkdir()
    redirected_parent = root / ".tools"
    redirected_parent.mkdir()
    monkeypatch.setattr("app.drama3_w4a8_runtime._has_redirect", lambda path: path == redirected_parent)

    assert not _path_chain_is_safe(root, target)


def test_w4a8_runtime_rejects_ignored_python_code_in_custom_node(monkeypatch, tmp_path):
    class Result:
        returncode = 0
        stdout = "__pycache__/ignored.pyc\nbackdoor.py\n"

    monkeypatch.setattr("app.drama3_w4a8_runtime.subprocess.run", lambda *_args, **_kwargs: Result())

    assert not _ignored_custom_node_code_clean(tmp_path)


def test_w4a8_runtime_uses_a_sanitized_python_environment(monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "untrusted-path")
    monkeypatch.setenv("PYTHONHOME", "untrusted-home")
    monkeypatch.setenv("PYTHONUSERBASE", "untrusted-userbase")
    comfy = Path("trusted-comfy")

    environment = _comfy_process_environment(comfy)

    assert environment["PYTHONPATH"] == str(comfy.resolve())
    assert "PYTHONHOME" not in environment
    assert "PYTHONUSERBASE" not in environment
    assert environment["PYTHONNOUSERSITE"] == "1"
    assert environment["PYTHONSAFEPATH"] == "1"


def test_w4a8_move_endpoint_moves_model_and_codec_and_reports_new_paths(monkeypatch, tmp_path):
    import app.drama3_w4a8_runtime as w4a8_runtime

    monkeypatch.setattr(server, "ROOT", tmp_path / "project")
    monkeypatch.setattr(server, "MODEL_STATUS", {**server.MODEL_STATUS, "engine_id": "drama3-w4a8", "status": "unloaded"})
    monkeypatch.setattr(w4a8_runtime, "W4A8_MODEL_SIZE", 4)
    monkeypatch.setattr(w4a8_runtime, "W4A8_CODEC_SIZE", 3)
    paths = w4a8_runtime.w4a8_paths(server.ROOT)
    paths["model"].parent.mkdir(parents=True)
    paths["codec"].parent.mkdir(parents=True)
    paths["model"].write_bytes(b"modl")
    paths["codec"].write_bytes(b"cod")
    destination = tmp_path / "other-drive"
    destination.mkdir()
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.post("/api/local-models/drama3-w4a8/move", json={"destination_root": str(destination)})

    expected_model = destination / "models" / "diffusion_models" / w4a8_runtime.W4A8_MODEL_NAME
    expected_codec = destination / "models" / "vae" / w4a8_runtime.W4A8_CODEC_NAME
    assert response.status_code == 202, response.text
    completed = _wait_for_move_job(client, response.json()["job"]["id"])
    assert completed["state"] == "completed", completed
    assert completed["result"]["path"] == str(expected_model)
    assert completed["result"]["codec_path"] == str(expected_codec)
    assert completed["result"]["model_root"] == str(destination.resolve())
    assert w4a8_runtime.w4a8_paths(server.ROOT)["model"] == expected_model
    assert expected_model.read_bytes() == b"modl"
    assert expected_codec.read_bytes() == b"cod"
    assert not paths["model"].exists()
    assert not paths["codec"].exists()


def test_w4a8_move_endpoint_rejects_existing_destination_files_without_overwriting(monkeypatch, tmp_path):
    import app.drama3_w4a8_runtime as w4a8_runtime

    monkeypatch.setattr(server, "ROOT", tmp_path / "project")
    monkeypatch.setattr(server, "MODEL_STATUS", {**server.MODEL_STATUS, "engine_id": "voxcpm2", "status": "unloaded"})
    monkeypatch.setattr(w4a8_runtime, "W4A8_MODEL_SIZE", 4)
    monkeypatch.setattr(w4a8_runtime, "W4A8_CODEC_SIZE", 3)
    paths = w4a8_runtime.w4a8_paths(server.ROOT)
    paths["model"].parent.mkdir(parents=True)
    paths["codec"].parent.mkdir(parents=True)
    paths["model"].write_bytes(b"modl")
    paths["codec"].write_bytes(b"cod")
    destination = tmp_path / "other-drive"
    expected_model = destination / "models" / "diffusion_models" / w4a8_runtime.W4A8_MODEL_NAME
    expected_model.parent.mkdir(parents=True)
    expected_model.write_bytes(b"keep")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.post("/api/local-models/drama3-w4a8/move", json={"destination_root": str(destination)})

    assert response.status_code == 202, response.text
    failed = _wait_for_move_job(client, response.json()["job"]["id"])
    assert failed["state"] == "failed"
    assert "istnieje" in failed["error"]
    assert expected_model.read_bytes() == b"keep"
    assert paths["model"].read_bytes() == b"modl"
    assert paths["codec"].read_bytes() == b"cod"


def test_w4a8_move_endpoint_does_not_overwrite_a_file_created_during_the_copy(monkeypatch, tmp_path):
    import app.drama3_w4a8_runtime as w4a8_runtime

    monkeypatch.setattr(server, "ROOT", tmp_path / "project")
    monkeypatch.setattr(server, "MODEL_STATUS", {**server.MODEL_STATUS, "engine_id": "voxcpm2", "status": "unloaded"})
    monkeypatch.setattr(w4a8_runtime, "W4A8_MODEL_SIZE", 4)
    monkeypatch.setattr(w4a8_runtime, "W4A8_CODEC_SIZE", 3)
    paths = w4a8_runtime.w4a8_paths(server.ROOT)
    paths["model"].parent.mkdir(parents=True)
    paths["codec"].parent.mkdir(parents=True)
    paths["model"].write_bytes(b"modl")
    paths["codec"].write_bytes(b"cod")
    destination = tmp_path / "other-drive"
    destination.mkdir()
    target = destination / "models" / "diffusion_models" / w4a8_runtime.W4A8_MODEL_NAME
    original_digest = w4a8_runtime._sha256_file
    collision_created = False

    def create_collision(source, **options):
        nonlocal collision_created
        if not collision_created:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"keep")
            collision_created = True
        return original_digest(source, **options)

    monkeypatch.setattr(w4a8_runtime, "_sha256_file", create_collision)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.post("/api/local-models/drama3-w4a8/move", json={"destination_root": str(destination)})

    assert response.status_code == 202
    failed = _wait_for_move_job(client, response.json()["job"]["id"])
    assert failed["state"] == "failed"
    assert target.read_bytes() == b"keep"
    assert paths["model"].read_bytes() == b"modl"
    assert paths["codec"].read_bytes() == b"cod"


def test_w4a8_move_endpoint_rejects_loaded_model_and_invalid_destination(monkeypatch, tmp_path):
    import app.drama3_w4a8_runtime as w4a8_runtime

    monkeypatch.setattr(server, "ROOT", tmp_path / "project")
    monkeypatch.setattr(server, "MODEL_STATUS", {**server.MODEL_STATUS, "engine_id": "voxcpm2", "status": "unloaded"})
    paths = w4a8_runtime.w4a8_paths(server.ROOT)
    paths["model"].parent.mkdir(parents=True)
    paths["codec"].parent.mkdir(parents=True)
    paths["model"].write_bytes(b"model")
    paths["codec"].write_bytes(b"codec")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})
    absent = client.post("/api/local-models/drama3-w4a8/move", json={"destination_root": str(tmp_path / "absent")})
    monkeypatch.setattr(server, "MODEL_STATUS", {**server.MODEL_STATUS, "engine_id": "drama3-w4a8", "status": "loaded"})
    destination = tmp_path / "destination"
    destination.mkdir()

    loaded = client.post("/api/local-models/drama3-w4a8/move", json={"destination_root": str(destination)})

    assert absent.status_code == 202
    invalid = _wait_for_move_job(client, absent.json()["job"]["id"])
    assert invalid["state"] == "failed"
    assert "istniejący folder" in invalid["error"]
    assert loaded.status_code == 409
    assert paths["model"].exists()
    assert paths["codec"].exists()


def test_w4a8_validation_reports_a_corrupt_saved_location_without_breaking_api(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "ROOT", tmp_path / "project")
    config = server.ROOT / ".tools" / "drama3-pytorch-bench" / "w4a8-location.json"
    config.parent.mkdir(parents=True)
    config.write_text("{broken", encoding="utf-8")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.post("/api/local-models/drama3-w4a8/validate")

    assert response.status_code == 200
    assert response.json()["state"] == "unsafe"
    assert response.json()["files_ready"] is False
    assert "Nie można odczytać" in response.json()["error"]


def test_w4a8_move_api_reports_progress_and_completion(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "ROOT", tmp_path / "project")
    monkeypatch.setattr(server, "MODEL_STATUS", {**server.MODEL_STATUS, "engine_id": "voxcpm2", "status": "unloaded"})
    started = threading.Event()
    continue_copy = threading.Event()

    def move(_root, destination, progress):
        progress("copying", 25, 100, "model.safetensors")
        started.set()
        assert continue_copy.wait(3)
        progress("copying", 100, 100, "codec.safetensors")
        return {"status": "moved", "path": str(destination / "model.safetensors"), "codec_path": str(destination / "codec.safetensors"), "model_root": str(destination), "size_bytes": 100, "source_cleanup_errors": []}

    monkeypatch.setattr(server, "move_w4a8_models", move)
    monkeypatch.setattr(server, "inspect_w4a8", lambda *_args, **_kwargs: {"state": "ready", "files_ready": True})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    started_response = client.post("/api/local-models/drama3-w4a8/move", json={"destination_root": str(tmp_path)})

    assert started_response.status_code == 202
    job_id = started_response.json()["job"]["id"]
    try:
        assert started.wait(2)
        progress = client.get(f"/api/local-models/drama3-w4a8/move/{job_id}").json()
        assert progress["state"] == "copying"
        assert progress["current_file"] == "model.safetensors"
        assert progress["processed_bytes"] == 25
        assert progress["total_bytes"] == 100
        continue_copy.set()
        for _ in range(100):
            finished = client.get(f"/api/local-models/drama3-w4a8/move/{job_id}").json()
            if finished["state"] in {"completed", "failed"}:
                break
            time.sleep(0.02)
        assert finished["state"] == "completed", finished
        assert finished["progress"] == 100
        assert finished["result"]["path"] == str(tmp_path / "model.safetensors")
    finally:
        continue_copy.set()


def test_w4a8_move_api_exposes_background_copy_errors(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "ROOT", tmp_path / "project")
    monkeypatch.setattr(server, "MODEL_STATUS", {**server.MODEL_STATUS, "engine_id": "voxcpm2", "status": "unloaded"})
    monkeypatch.setattr(server, "move_w4a8_models", lambda *_args, **_kwargs: (_ for _ in ()).throw(ValueError("Copy failed")))
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    started_response = client.post("/api/local-models/drama3-w4a8/move", json={"destination_root": str(tmp_path)})

    assert started_response.status_code == 202
    job_id = started_response.json()["job"]["id"]
    for _ in range(100):
        failed = client.get(f"/api/local-models/drama3-w4a8/move/{job_id}").json()
        if failed["state"] in {"completed", "failed"}:
            break
        time.sleep(0.02)
    assert failed["state"] == "failed"
    assert failed["error"] == "Copy failed"
