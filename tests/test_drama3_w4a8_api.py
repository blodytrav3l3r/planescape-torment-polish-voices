import time
import threading
from pathlib import Path

import numpy
import pytest
from fastapi.testclient import TestClient

from app import server
from app import drama3_w4a8_runtime as w4a8_runtime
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


def _startW4a8Job(monkeypatch, tmp_path, model, line_ids):
    lines = [server.LINE_BY_ID[line_id] for line_id in line_ids]
    reference = tmp_path / "reference.wav"
    reference.write_bytes(b"reference")
    profile = {"kind": "upload", "transcript": "Potwierdzona próbka głosu."}
    for name, value in {
        "MODEL_ROOT": tmp_path / "models",
        "GENERATED_DIR": tmp_path / "generated",
        "STATE_PATH": tmp_path / "state.json",
        "LINES": lines,
        "LINE_BY_ID": {line["id"]: line for line in lines},
        "STATE": {**server.state_snapshot(), "tts_engine": "drama3-w4a8",
                  "approved_ids": [], "selected_ids": line_ids},
        "profile_reference": lambda *_args: (profile, reference, profile["transcript"]),
        "drama3_reference": lambda *_args: (None, None),
        "hifi_prompt_reference": lambda *_args: (None, None),
        "load_selected_engine": lambda: model,
        "synthesis_reference": lambda *_args: _yield_reference(reference),
    }.items():
        monkeypatch.setattr(server, name, value)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})
    response = client.post("/api/generation", json={"ids": line_ids})
    assert response.status_code == 200, response.text
    return client, response.json()["job_id"]


def _partialW4a8Model(outcome, first_saved, continue_generation):
    class Model:
        engine_id = "drama3-w4a8"
        sample_rate = 44100

        def count_tokens(self, text):
            return max(1, len(text) // 4)

        def generate_batch(self, requests, cancel_event=None, progress_callback=None,
                           lineStartedCallback=None, resultCallback=None, errorCallback=None):
            first = requests[0]
            if lineStartedCallback:
                lineStartedCallback(first["line_id"], 0, len(requests))
            samples = numpy.full(4410, 0.1, dtype=numpy.float32)
            resultCallback(first["line_id"], samples)
            progress_callback(1, len(requests))
            first_saved.set()
            assert continue_generation.wait(3)
            if outcome == "cancel":
                raise server.GenerationCancelled()
            second = requests[1]
            if lineStartedCallback:
                lineStartedCallback(second["line_id"], 1, len(requests))
            errorCallback(second["line_id"], RuntimeError("Awaria drugiej kwestii"))
            progress_callback(2, len(requests))
            return {first["line_id"]: samples}

    return Model()


def test_w4a8_can_be_selected_as_a_model(monkeypatch):
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "tts_engine": "voxcpm2", "approved_ids": []})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.put("/api/model/engine", json={"engine_id": "drama3-w4a8"})

    assert response.status_code == 200
    assert response.json() == {"engine_id": "drama3-w4a8", "engine_name": "Drama 3 · W4A8 · PyTorch"}
    assert server.state_snapshot()["tts_engine"] == "drama3-w4a8"


def test_w4a8_resource_budget_settings_are_persisted_and_explain_ram_limit(monkeypatch, tmp_path):
    state = {**server.state_snapshot(), "w4a8_resource_settings": {
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "pageable_ram",
    }}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    initial = client.get("/api/drama3/w4a8/resources")
    updated = client.put("/api/drama3/w4a8/resources", json={
        "vram_cache_gb": 18, "ram_budget_gb": 34, "storage_mode": "pageable_ram",
    })

    assert initial.status_code == 200
    assert initial.json()["vram_cache_gb"] == 18
    assert initial.json()["ram_budget_gb"] == 32
    assert initial.json()["storage_mode"] == "pageable_ram"
    assert initial.json()["parallel_lines"] == 1
    assert initial.json()["ram_budget_enforced"] is False
    assert updated.status_code == 200
    assert updated.json()["ram_budget_gb"] == 34
    assert updated.json()["parallel_lines"] == 1
    assert server.state_snapshot()["w4a8_resource_settings"] == {
        "vram_cache_gb": 18, "ram_budget_gb": 34, "storage_mode": "pageable_ram", "disk_cache_gb": 16,
        "parallel_lines": 1,
    }
    assert '"ram_budget_gb": 34' in (tmp_path / "state.json").read_text(encoding="utf-8")


def test_w4a8_parallel_line_setting_is_saved_by_resource_api(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "install_w4a8_disk_patch", lambda _root: None)
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "w4a8_resource_settings": {
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "pinned_ram", "disk_cache_gb": 4,
    }})
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.put("/api/drama3/w4a8/resources", json={
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "pinned_ram", "disk_cache_gb": 4,
        "parallel_lines": 4,
    })

    assert response.status_code == 200
    assert response.json()["parallel_lines"] == 4
    assert server.state_snapshot()["w4a8_resource_settings"]["parallel_lines"] == 4


def test_w4a8_resource_api_uses_benchmarked_defaults_when_no_settings_are_saved(monkeypatch):
    state = {key: value for key, value in server.state_snapshot().items() if key != "w4a8_resource_settings"}
    monkeypatch.setattr(server, "STATE", state)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.get("/api/drama3/w4a8/resources")

    assert response.status_code == 200
    settings = response.json()
    assert {key: settings[key] for key in (
        "vram_cache_gb", "ram_budget_gb", "storage_mode", "disk_cache_gb", "parallel_lines",
    )} == {
        "vram_cache_gb": 18,
        "ram_budget_gb": 35,
        "storage_mode": "pinned_ram",
        "disk_cache_gb": 16,
        "parallel_lines": 8,
    }
    assert settings["ram_budget_enforced"] is False
    assert settings["disk_cache_enforced"] is False


def test_w4a8_disk_cache_mode_persists_bounded_ram_cache_budget(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "install_w4a8_disk_patch", lambda _root: None)
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "w4a8_resource_settings": {
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "pinned_ram", "disk_cache_gb": 4,
    }})
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.put("/api/drama3/w4a8/resources", json={
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "disk_cache", "disk_cache_gb": 3,
    })

    assert response.status_code == 200
    assert response.json()["storage_mode"] == "disk_cache"
    assert response.json()["disk_cache_gb"] == 3
    assert response.json()["disk_cache_enforced"] is True
    assert server.state_snapshot()["w4a8_resource_settings"]["disk_cache_gb"] == 3


def test_w4a8_disk_mode_rejects_unknown_runtime_patch_without_saving_settings(monkeypatch):
    original = {"vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "pinned_ram", "disk_cache_gb": 4}
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "w4a8_resource_settings": original})

    def reject_patch(_root):
        raise ValueError("Nieznane zmiany w przypiętym runtime.")

    monkeypatch.setattr(server, "install_w4a8_disk_patch", reject_patch)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.put("/api/drama3/w4a8/resources", json={
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "disk_cache", "disk_cache_gb": 3,
    })

    assert response.status_code == 409
    assert "Nieznane zmiany" in response.json()["detail"]
    assert server.state_snapshot()["w4a8_resource_settings"] == original


def test_w4a8_resource_settings_reject_out_of_range_budgets(monkeypatch):
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "w4a8_resource_settings": {"vram_cache_gb": 18, "ram_budget_gb": 32}})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    vram = client.put("/api/drama3/w4a8/resources", json={"vram_cache_gb": 24, "ram_budget_gb": 32})
    ram = client.put("/api/drama3/w4a8/resources", json={"vram_cache_gb": 18, "ram_budget_gb": 0})
    disk = client.put("/api/drama3/w4a8/resources", json={
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "disk_cache", "disk_cache_gb": 0,
    })

    assert vram.status_code == 400
    assert ram.status_code == 400
    assert disk.status_code == 400


def test_w4a8_resource_settings_reject_unsupported_storage_mode(monkeypatch):
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "w4a8_resource_settings": {
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "pageable_ram",
    }})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.put("/api/drama3/w4a8/resources", json={
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "magic_disk",
    })

    assert response.status_code == 400


def test_w4a8_resource_settings_migrate_legacy_disk_mmap_state():
    settings = w4a8_runtime.normalize_w4a8_resource_settings({
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "disk_mmap",
    })

    assert settings == {"vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "pageable_ram", "disk_cache_gb": 16,
                        "parallel_lines": 1}


@pytest.mark.parametrize("parallel_lines", [1, 2, 4, 8])
def test_w4a8_parallel_line_setting_accepts_supported_widths(parallel_lines):
    settings = w4a8_runtime.normalize_w4a8_resource_settings({"parallel_lines": parallel_lines})

    assert settings["parallel_lines"] == parallel_lines


@pytest.mark.parametrize("parallel_lines", [0, 3, 9, True, "4"])
def test_w4a8_parallel_line_setting_rejects_unsupported_widths(parallel_lines):
    with pytest.raises(ValueError):
        w4a8_runtime.normalize_w4a8_resource_settings({"parallel_lines": parallel_lines})


def test_w4a8_parallel_decoding_requires_pinned_ram():
    with pytest.raises(ValueError, match="przypiętych ekspertów"):
        w4a8_runtime.normalize_w4a8_resource_settings({"storage_mode": "pageable_ram", "parallel_lines": 2})


def test_w4a8_resource_settings_are_passed_to_runtime_loader(monkeypatch):
    settings = {"vram_cache_gb": 16, "ram_budget_gb": 34}
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "w4a8_resource_settings": settings})
    monkeypatch.setattr(server, "TTS_MODEL", None)
    captured = {}

    class Adapter:
        engine_id = "drama3-w4a8"

        def __init__(self, _root, *, on_idle_unload, resource_settings):
            captured["settings"] = resource_settings

        def start(self, progress=None):
            pass

        def schedule_idle_unload(self):
            pass

    monkeypatch.setattr(server, "Drama3W4A8Adapter", Adapter)

    server.load_drama3_w4a8()

    assert captured["settings"] == settings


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

        def generate_batch(self, requests, cancel_event=None, progress_callback=None,
                           lineStartedCallback=None, resultCallback=None, errorCallback=None):
            batch_calls.append(tuple(request["line_id"] for request in requests))
            audio = {}
            for index, request in enumerate(requests, start=1):
                samples = numpy.full(4410, 0.1, dtype=numpy.float32)
                if lineStartedCallback:
                    lineStartedCallback(request["line_id"], index - 1, len(requests))
                audio[request["line_id"]] = samples
                if resultCallback:
                    resultCallback(request["line_id"], samples)
                if progress_callback:
                    progress_callback(index, len(requests))
            return audio

    client, job_id = _startW4a8Job(monkeypatch, tmp_path, Model(), line_ids)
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


@pytest.mark.parametrize("outcome", ["error", "cancel"])
def test_w4a8_saves_and_counts_each_result_before_the_next_line_finishes(monkeypatch, tmp_path, outcome):
    line_ids = ["dakkon-audio", "circlez-audio"]
    first_saved = threading.Event()
    continue_generation = threading.Event()
    model = _partialW4a8Model(outcome, first_saved, continue_generation)
    client, job_id = _startW4a8Job(monkeypatch, tmp_path, model, line_ids)
    try:
        assert first_saved.wait(3)
        running = client.get(f"/api/generation/{job_id}").json()
        first_recordings = client.get(f"/api/dialogues/{line_ids[0]}/model-audio").json()["recordings"]
        second_recordings = client.get(f"/api/dialogues/{line_ids[1]}/model-audio").json()["recordings"]

        assert running["state"] == "running"
        assert running["completed"] == 1
        assert running["runtime_completed"] == 1
        assert [record["engine"] for record in first_recordings] == ["drama3-w4a8"]
        assert second_recordings == []
        if outcome == "cancel":
            cancelled = client.post(f"/api/generation/{job_id}/cancel")
            assert cancelled.status_code == 200
    finally:
        continue_generation.set()

    for _ in range(250):
        finished = client.get(f"/api/generation/{job_id}").json()
        if finished["state"] in server.TERMINAL_GENERATION_STATES:
            break
        time.sleep(0.02)

    assert finished["state"] == ("cancelled" if outcome == "cancel" else "completed_with_errors"), finished
    assert finished["completed"] == (1 if outcome == "cancel" else 2)
    assert finished["failed"] == (0 if outcome == "cancel" else 1)
    assert [record["engine"] for record in client.get(
        f"/api/dialogues/{line_ids[0]}/model-audio").json()["recordings"]] == ["drama3-w4a8"]
    assert client.get(f"/api/dialogues/{line_ids[1]}/model-audio").json()["recordings"] == []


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
    adapter = Drama3W4A8Adapter(tmp_path, resource_settings={
        "vram_cache_gb": 16, "ram_budget_gb": 34, "storage_mode": "pageable_ram",
    })
    monkeypatch.setattr(adapter, "paths", {"comfy": comfy})
    segment = {"speaker_id": "deion", "text": "Tekst testowy.", "reference_audio": str(reference),
               "reference_text": "Próbka testowa."}

    prompt, save_nodes, output_prefixes = adapter._build_prompt([
        {"line_id": "line-1", "segments": [segment]},
        {"line_id": "line-2", "segments": [segment]},
    ])

    assert sum(node["class_type"] == "Drama3Loader" for node in prompt.values()) == 1
    loader = next(node for node in prompt.values() if node["class_type"] == "Drama3Loader")
    assert loader["inputs"]["expert_cache_gb"] == 16.0
    assert loader["inputs"]["pin_experts"] is False
    assert sum(node["class_type"] == "Drama3CodecLoader" for node in prompt.values()) == 1
    assert sum(node["class_type"] == "Drama3EncodeVoice" for node in prompt.values()) == 1
    assert sum(node["class_type"] == "Drama3Generate" for node in prompt.values()) == 2
    assert sum(node["class_type"] == "SaveAudio" for node in prompt.values()) == 2
    assert set(save_nodes) == {"line-1", "line-2"}
    assert set(output_prefixes) == {"line-1", "line-2"}


def test_w4a8_parallel_prompt_decodes_lines_together_and_saves_separate_outputs(tmp_path, monkeypatch):
    comfy = tmp_path / "ComfyUI"
    (comfy / "input").mkdir(parents=True)
    reference = tmp_path / "voice.wav"
    reference.write_bytes(b"mock wav")
    adapter = Drama3W4A8Adapter(tmp_path, resource_settings={"parallel_lines": 2})
    monkeypatch.setattr(adapter, "paths", {"comfy": comfy})
    requests = [
        {"line_id": f"STRREF-{index}", "seed": index + 10, "segments": [{
            "speaker_id": f"speaker-{index}", "text": f"Kwestia {index}.", "reference_audio": str(reference),
            "reference_text": "Próbka testowa.",
        }]} for index in range(2)
    ]

    prompt, save_nodes, output_prefixes = adapter._build_prompt(requests)

    speed_id, speed = next((node_id, node) for node_id, node in prompt.items()
                           if node["class_type"] == "Drama3SpeedOptions")
    generate = next(node for node in prompt.values() if node["class_type"] == "Drama3Generate")
    assert speed["inputs"]["lines_at_once"] == 2
    assert generate["inputs"]["model"] == [speed_id, 0]
    assert generate["inputs"]["seed"] == 10
    assert sum(node["class_type"] == "Drama3Generate" for node in prompt.values()) == 1
    assert sum(node["class_type"] == "Drama3SelectTakeGroup" for node in prompt.values()) == 1
    assert sum(node["class_type"] == "SaveAudio" for node in prompt.values()) == 2
    decode_outputs = {node["inputs"]["codes"][1] for node in prompt.values()
                      if node["class_type"] == "Drama3Decode"}
    assert decode_outputs == {0, 1}
    assert set(save_nodes) == {"STRREF-0", "STRREF-1"}
    assert set(output_prefixes) == {"STRREF-0", "STRREF-1"}


def test_w4a8_retries_once_when_comfyui_does_not_return_saved_audio(tmp_path, monkeypatch):
    adapter = Drama3W4A8Adapter(tmp_path)
    prompt_attempts = []
    output_attempts = []
    expected_audio = numpy.ones(16, dtype=numpy.float32)

    def submit(endpoint, payload=None, timeout=30):
        if endpoint == "/prompt":
            prompt_attempts.append(payload["prompt"])
            return {"prompt_id": f"prompt-{len(prompt_attempts)}"}
        return {}

    def read_outputs(_record, save_nodes):
        output_attempts.append(save_nodes)
        if len(output_attempts) == 1:
            raise RuntimeError("ComfyUI nie zapisał audio dla kwestii line-1.")
        return {"line-1": expected_audio}

    monkeypatch.setattr(adapter, "_ensure_running", lambda *_args: None)
    monkeypatch.setattr(adapter, "_build_prompt", lambda *_args: ({"1": {}}, {"line-1": "2"}, {}))
    monkeypatch.setattr(adapter, "_request", submit)
    monkeypatch.setattr(adapter, "_wait_for_prompt", lambda *_args: {"outputs": {}})
    monkeypatch.setattr(adapter, "_read_outputs", read_outputs)

    audio, error, retryable = adapter._execute_prompt_batch([
        {"line_id": "line-1", "segments": []},
    ], None)

    assert error is None
    assert retryable is True
    assert numpy.array_equal(audio["line-1"], expected_audio)
    assert len(prompt_attempts) == 2
    assert len(output_attempts) == 2


def test_w4a8_stops_after_second_missing_saved_audio_result(tmp_path, monkeypatch):
    adapter = Drama3W4A8Adapter(tmp_path)
    prompt_attempts = []

    def submit(endpoint, payload=None, timeout=30):
        if endpoint == "/prompt":
            prompt_attempts.append(payload["prompt"])
            return {"prompt_id": f"prompt-{len(prompt_attempts)}"}
        return {}

    monkeypatch.setattr(adapter, "_ensure_running", lambda *_args: None)
    monkeypatch.setattr(adapter, "_build_prompt", lambda *_args: ({"1": {}}, {"line-1": "2"}, {}))
    monkeypatch.setattr(adapter, "_request", submit)
    monkeypatch.setattr(adapter, "_wait_for_prompt", lambda *_args: {"outputs": {}})
    monkeypatch.setattr(adapter, "_read_outputs", lambda *_args: (_ for _ in ()).throw(
        RuntimeError("ComfyUI nie zapisał audio dla kwestii line-1."),
    ))

    audio, error, _retryable = adapter._execute_prompt_batch([
        {"line_id": "line-1", "segments": []},
    ], None)

    assert audio is None
    assert isinstance(error, RuntimeError)
    assert "ComfyUI nie zapisał audio dla kwestii line-1." in str(error)
    assert len(prompt_attempts) == 2


def test_w4a8_parallel_prompt_falls_back_for_multispeaker_lines(tmp_path, monkeypatch):
    comfy = tmp_path / "ComfyUI"
    (comfy / "input").mkdir(parents=True)
    reference = tmp_path / "voice.wav"
    reference.write_bytes(b"mock wav")
    adapter = Drama3W4A8Adapter(tmp_path, resource_settings={"parallel_lines": 2})
    monkeypatch.setattr(adapter, "paths", {"comfy": comfy})
    segment = {"speaker_id": "speaker", "text": "Tekst.", "reference_audio": str(reference),
               "reference_text": "Próbka testowa."}
    requests = [{"line_id": f"STRREF-{index}", "segments": [segment, {**segment, "speaker_id": "other"}]}
                for index in range(2)]

    prompt, _save_nodes, _output_prefixes = adapter._build_prompt(requests)

    assert not any(node["class_type"] == "Drama3SpeedOptions" for node in prompt.values())
    assert sum(node["class_type"] == "Drama3Generate" for node in prompt.values()) == 2


def test_w4a8_disk_mode_passes_disk_cache_settings_to_loader(tmp_path):
    adapter = Drama3W4A8Adapter(tmp_path, resource_settings={
        "vram_cache_gb": 18, "ram_budget_gb": 32, "storage_mode": "disk_cache", "disk_cache_gb": 3,
    })
    prompt, _save_nodes, _output_prefixes = adapter._build_prompt([])

    loader = next(node for node in prompt.values() if node["class_type"] == "Drama3Loader")
    assert loader["inputs"]["experts"] == "in RAM"
    assert loader["inputs"]["disk_experts"] is True
    assert loader["inputs"]["disk_cache_gb"] == 3.0
    assert loader["inputs"]["pin_experts"] is False


def test_w4a8_batches_four_real_lines_in_one_workflow_and_maps_each_output(monkeypatch, tmp_path):
    assert w4a8_runtime.MAX_PROMPT_LINES == 4
    adapter = Drama3W4A8Adapter(tmp_path, resource_settings={"parallel_lines": 1})
    requests = [{"line_id": f"STRREF-{index}", "segments": []} for index in range(4)]
    submitted = []
    started = []
    progress = []

    def build_prompt(batch, _pin=True):
        return ({"workflow_size": len(batch)}, {item["line_id"]: f"save-{item['line_id']}" for item in batch}, {})

    def submit(endpoint, payload=None, timeout=30):
        if endpoint == "/prompt":
            submitted.append(payload["prompt"]["workflow_size"])
            return {"prompt_id": "prompt-batch"}
        return {}

    def read_outputs(_record, save_nodes):
        return {line_id: numpy.full(16, 0.1, dtype=numpy.float32) for line_id in save_nodes}

    monkeypatch.setattr(adapter, "_ensure_running", lambda *_args: None)
    monkeypatch.setattr(adapter, "_build_prompt", build_prompt)
    monkeypatch.setattr(adapter, "_request", submit)
    monkeypatch.setattr(adapter, "_wait_for_prompt", lambda *_args: {})
    monkeypatch.setattr(adapter, "_read_outputs", read_outputs)
    monkeypatch.setattr(adapter, "schedule_idle_unload", lambda: None)

    outputs = adapter.generate_batch(
        requests,
        progress_callback=lambda completed, total: progress.append((completed, total)),
        lineStartedCallback=lambda line_id, completed, total, _batch_size, _batch_start: started.append(line_id),
    )

    assert submitted == [4]
    assert set(outputs) == {item["line_id"] for item in requests}
    assert started == [item["line_id"] for item in requests]
    assert progress == [(4, 4)]


def test_w4a8_retries_a_failed_multi_line_workflow_as_individual_lines(monkeypatch, tmp_path):
    adapter = Drama3W4A8Adapter(tmp_path)
    requests = [{"line_id": f"STRREF-{index}", "segments": []} for index in range(4)]
    submitted = []
    errors = []
    progress = []

    def build_prompt(batch, _pin=True):
        return ({"workflow_size": len(batch)}, {item["line_id"]: f"save-{item['line_id']}" for item in batch}, {})

    def submit(endpoint, payload=None, timeout=30):
        if endpoint == "/prompt":
            submitted.append(payload["prompt"]["workflow_size"])
            return {"prompt_id": f"prompt-{len(submitted)}"}
        return {}

    def wait(prompt_id, _cancel_event):
        if prompt_id in {"prompt-1", "prompt-3"}:
            raise w4a8_runtime._ComfyPromptFailed(f"workflow failed: {prompt_id}")
        return {}

    monkeypatch.setattr(adapter, "_ensure_running", lambda *_args: None)
    monkeypatch.setattr(adapter, "_build_prompt", build_prompt)
    monkeypatch.setattr(adapter, "_request", submit)
    monkeypatch.setattr(adapter, "_wait_for_prompt", wait)
    monkeypatch.setattr(adapter, "_read_outputs", lambda _record, nodes: {
        line_id: numpy.ones(16, dtype=numpy.float32) for line_id in nodes
    })
    monkeypatch.setattr(adapter, "cleanupOutputs", lambda *_args: None)
    monkeypatch.setattr(adapter, "schedule_idle_unload", lambda: None)

    outputs = adapter.generate_batch(
        requests,
        progress_callback=lambda completed, total: progress.append((completed, total)),
        errorCallback=lambda line_id, error: errors.append((line_id, str(error))),
    )

    assert submitted == [4, 1, 1, 1, 1]
    assert set(outputs) == {"STRREF-0", "STRREF-2", "STRREF-3"}
    assert errors == [("STRREF-1", "workflow failed: prompt-3")]
    assert progress == [(1, 4), (2, 4), (3, 4), (4, 4)]


def test_w4a8_does_not_duplicate_a_batch_after_ambiguous_transport_failure(monkeypatch, tmp_path):
    adapter = Drama3W4A8Adapter(tmp_path)
    requests = [{"line_id": f"STRREF-{index}", "segments": []} for index in range(4)]
    submitted = []
    errors = []
    progress = []

    def build_prompt(batch, _pin=True):
        return ({"workflow_size": len(batch)}, {item["line_id"]: f"save-{item['line_id']}" for item in batch}, {})

    def submit(endpoint, payload=None, timeout=30):
        if endpoint == "/prompt":
            submitted.append(payload["prompt"]["workflow_size"])
            return {"prompt_id": "prompt-unknown-status"}
        return {}

    monkeypatch.setattr(adapter, "_ensure_running", lambda *_args: None)
    monkeypatch.setattr(adapter, "_build_prompt", build_prompt)
    monkeypatch.setattr(adapter, "_request", submit)
    monkeypatch.setattr(adapter, "_wait_for_prompt", lambda *_args: (_ for _ in ()).throw(TimeoutError("history timeout")))
    monkeypatch.setattr(adapter, "cleanupOutputs", lambda *_args: None)
    monkeypatch.setattr(adapter, "schedule_idle_unload", lambda: None)

    outputs = adapter.generate_batch(
        requests,
        progress_callback=lambda completed, total: progress.append((completed, total)),
        errorCallback=lambda line_id, error: errors.append((line_id, str(error))),
    )

    assert outputs == {}
    assert submitted == [4]
    assert [line_id for line_id, _ in errors] == [item["line_id"] for item in requests]
    assert all("history timeout" in message for _, message in errors)
    assert progress == [(4, 4)]


def test_w4a8_restarts_once_after_confirmed_comfyui_crash(monkeypatch, tmp_path):
    adapter = Drama3W4A8Adapter(tmp_path)
    requests = [{"line_id": "STRREF-1", "segments": []}]
    submitted = []
    unloads = []
    starts = []

    class Process:
        def __init__(self, return_code):
            self.return_code = return_code

        def poll(self):
            return self.return_code

    adapter._process = Process(1)

    def ensure_running(*_args):
        starts.append(True)
        if adapter._process is None:
            adapter._process = Process(None)

    def unload():
        unloads.append(True)
        adapter._process = None
        adapter._base_url = None

    def build_prompt(batch, _pin=True):
        return ({}, {item["line_id"]: "save" for item in batch}, {item["line_id"]: "prefix" for item in batch})

    def submit(endpoint, payload=None, timeout=30):
        if endpoint == "/prompt":
            submitted.append(True)
            return {"prompt_id": f"prompt-{len(submitted)}"}
        return {}

    def wait(prompt_id, _cancel_event):
        if prompt_id == "prompt-1":
            raise TimeoutError("ComfyUI exited while generating")
        return {"outputs": {}}

    monkeypatch.setattr(adapter, "_ensure_running", ensure_running)
    monkeypatch.setattr(adapter, "unload", unload)
    monkeypatch.setattr(adapter, "_build_prompt", build_prompt)
    monkeypatch.setattr(adapter, "_request", submit)
    monkeypatch.setattr(adapter, "_wait_for_prompt", wait)
    monkeypatch.setattr(adapter, "_read_outputs", lambda *_args: {"STRREF-1": numpy.ones(10, dtype=numpy.float32)})
    monkeypatch.setattr(adapter, "cleanupOutputs", lambda *_args: None)
    monkeypatch.setattr(adapter, "schedule_idle_unload", lambda: None)

    result = adapter.generate_batch(requests)

    assert result["STRREF-1"].shape == (10,)
    assert len(submitted) == 2
    assert len(unloads) == 1
    assert len(starts) == 2


def test_w4a8_does_not_restart_comfyui_on_timeout_while_process_is_alive(monkeypatch, tmp_path):
    adapter = Drama3W4A8Adapter(tmp_path)
    requests = [{"line_id": "STRREF-1", "segments": []}]
    submitted = []
    unloads = []
    errors = []

    class Process:
        def poll(self):
            return None

    adapter._process = Process()
    monkeypatch.setattr(adapter, "_ensure_running", lambda *_args: None)
    monkeypatch.setattr(adapter, "_build_prompt", lambda batch, _pin=True: (
        {}, {item["line_id"]: "save" for item in batch}, {item["line_id"]: "prefix" for item in batch}
    ))
    monkeypatch.setattr(adapter, "_request", lambda endpoint, *_args, **_kwargs: (
        submitted.append(True) or {"prompt_id": "prompt-live"} if endpoint == "/prompt" else {}
    ))
    monkeypatch.setattr(adapter, "_wait_for_prompt", lambda *_args: (_ for _ in ()).throw(TimeoutError("history timeout")))
    monkeypatch.setattr(adapter, "cleanupOutputs", lambda *_args: None)
    monkeypatch.setattr(adapter, "unload", lambda: unloads.append(True))
    monkeypatch.setattr(adapter, "schedule_idle_unload", lambda: None)

    result = adapter.generate_batch(requests, errorCallback=lambda line_id, error: errors.append((line_id, str(error))))

    assert result == {}
    assert submitted == [True]
    assert unloads == []
    assert errors == [("STRREF-1", "history timeout")]


def testW4a8RetriesPinnedCudaMappingFailureWithUnpinnedExperts(tmp_path, monkeypatch):
    adapter = Drama3W4A8Adapter(tmp_path)
    reference = tmp_path / "voice.wav"
    reference.write_bytes(b"mock wav")
    request = {"line_id": "line-1", "segments": [{
        "speaker_id": "deion", "text": "Tekst testowy.", "reference_audio": str(reference),
        "reference_text": "Próbka testowa.",
    }]}
    pins = []
    queued = []
    restarts = []

    def build_prompt(requests, pinExperts=True):
        pins.append(pinExperts)
        return {"1": {"inputs": {"pin_experts": pinExperts}}}, {"line-1": "save"}, {"line-1": "prefix"}

    def submit(endpoint, payload=None, timeout=30):
        if endpoint == "/prompt":
            queued.append(payload["prompt"]["1"]["inputs"]["pin_experts"])
            return {"prompt_id": f"prompt-{len(queued)}"}
        return {}

    def wait(prompt_id, _cancel_event):
        if prompt_id == "prompt-1":
            raise RuntimeError("ComfyUI: CUDA error: resource already mapped; Failed to allocate physical memory")
        return {"outputs": {}}

    monkeypatch.setattr(adapter, "_ensure_running", lambda *_args: None)
    monkeypatch.setattr(adapter, "_build_prompt", build_prompt)
    monkeypatch.setattr(adapter, "_request", submit)
    monkeypatch.setattr(adapter, "_wait_for_prompt", wait)
    monkeypatch.setattr(adapter, "_read_outputs", lambda *_args: {"line-1": numpy.ones(10, dtype=numpy.float32)})
    monkeypatch.setattr(adapter, "cleanupOutputs", lambda *_args: None)
    monkeypatch.setattr(adapter, "unload", lambda: restarts.append(True))

    result = adapter.generate_batch([request])

    assert pins == [True, False]
    assert queued == [True, False]
    assert adapter._pinExperts is True
    assert restarts == [True]
    assert result["line-1"].shape == (10,)


def test_w4a8_rejects_drive_relative_output_subfolders(tmp_path, monkeypatch):
    comfy = tmp_path / "ComfyUI"
    (comfy / "output").mkdir(parents=True)
    adapter = Drama3W4A8Adapter(tmp_path)
    monkeypatch.setattr(adapter, "paths", {"comfy": comfy})

    try:
        adapter._managed_output_path({"type": "output", "filename": "clip.wav", "subfolder": "D:relative"})
    except RuntimeError as error:
        assert "niebezpieczny katalog" in str(error)
    else:
        raise AssertionError("Drive-relative output subfolder must be rejected")


def test_w4a8_inspection_reports_incremental_loading_stages(tmp_path):
    progress = []

    w4a8_runtime.inspect_w4a8(tmp_path, progress=lambda percent, stage: progress.append((percent, stage)))

    assert [entry[0] for entry in progress] == sorted(entry[0] for entry in progress)
    assert len(progress) >= 5
    assert any("rewiz" in entry[1].casefold() for entry in progress)
    assert any("wag" in entry[1].casefold() or "kodek" in entry[1].casefold() for entry in progress)


def test_w4a8_startup_emits_heartbeat_while_process_waits_for_api(tmp_path, monkeypatch):
    adapter = Drama3W4A8Adapter(tmp_path, resource_settings={"parallel_lines": 1})
    events = []

    class Process:
        def poll(self):
            return None

    monkeypatch.setattr(w4a8_runtime, "inspect_w4a8", lambda *_args, **_kwargs: {
        "files_ready": True, "runtime_ready": True,
    })
    monkeypatch.setattr(w4a8_runtime, "_available_loopback_port", lambda: 34567)
    monkeypatch.setattr(w4a8_runtime, "_write_extra_model_paths_config", lambda *_args: None)
    monkeypatch.setattr("app.drama3_w4a8_runtime.subprocess.Popen", lambda *_args, **_kwargs: Process())
    monkeypatch.setattr(adapter, "_request", lambda *_args, **_kwargs: (_ for _ in ()).throw(TimeoutError()))
    monkeypatch.setattr("app.drama3_w4a8_runtime.time.sleep", lambda _delay: None)
    monkeypatch.setattr(adapter, "unload", lambda: None)
    ticks = iter(range(100))
    monkeypatch.setattr("app.drama3_w4a8_runtime.time.monotonic", lambda: float(next(ticks)))
    adapter.startup_timeout_seconds = 20

    with pytest.raises(RuntimeError, match="nie uruchomił się"):
        adapter._ensure_running(lambda percent, stage: events.append((percent, stage)), None)

    assert any("ComfyUI" in stage and "API" in stage for _, stage in events), events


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
