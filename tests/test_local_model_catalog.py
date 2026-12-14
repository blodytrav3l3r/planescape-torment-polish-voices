import json
import struct

from app.local_models import build_model_catalog, remove_hub_model_revisions, remove_managed_model_directory
from app.asr_runtime import AsrModelRuntime
from app import server
from fastapi.testclient import TestClient


def test_model_catalog_lists_all_local_models_without_loading_them():
    catalog = build_model_catalog(
        runtime={"selected_engine": "voxcpm2", "model": {"status": "unloaded", "engine_id": "voxcpm2"}},
        omnivoice={"state": "missing", "path": "models/tts/omnivoice", "size_bytes": 0},
        whisper={"state": "downloaded", "ready": True, "loaded": False, "path": "models/asr/whisper-large-v3-turbo"},
        cached_models={"openbmb/VoxCPM2": {"path": ".tools/huggingface/hub/models--openbmb--VoxCPM2", "size_bytes": 42, "ready": True}},
    )

    assert [model["id"] for model in catalog] == ["voxcpm2", "reverb", "omnivoice", "whisper"]
    assert catalog[0]["state"] == "ready"
    assert catalog[1]["state"] == "missing"
    assert catalog[2]["state"] == "missing"
    assert catalog[3]["state"] == "ready"
    assert catalog[0]["loaded"] is False
    assert catalog[0]["path"].endswith("models--openbmb--VoxCPM2")


def test_model_catalog_marks_only_current_tts_engine_as_loaded():
    catalog = build_model_catalog(
        runtime={"selected_engine": "reverb", "model": {"status": "loaded", "engine_id": "reverb"}},
        omnivoice={"state": "ready", "path": "models/tts/omnivoice", "size_bytes": 10, "loaded": False},
        whisper={"state": "loaded", "ready": True, "loaded": True, "path": "models/asr/whisper-large-v3-turbo"},
        cached_models={"software-mansion/Reverb-TTS": {"path": "cache/reverb", "size_bytes": 20}},
    )

    assert {model["id"] for model in catalog if model["loaded"]} == {"reverb", "whisper"}


def test_hub_cache_does_not_mark_a_partial_snapshot_ready(tmp_path):
    from app.local_models import inspect_hub_model

    snapshot = tmp_path / "models--openbmb--VoxCPM2" / "snapshots" / "partial"
    snapshot.mkdir(parents=True)
    (snapshot / "config.json").write_text("{}", encoding="utf-8")

    result = inspect_hub_model(tmp_path, "openbmb/VoxCPM2")

    assert result["ready"] is False
    assert result["state"] == "incomplete"


def test_local_models_endpoint_reads_existing_status_without_loading_models(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "MODEL_ROOT", tmp_path / "models")
    class Whisper:
        def status(self):
            return {"state": "downloaded", "ready": True, "loaded": False, "path": str(tmp_path / "whisper"), "approximate_bytes": 100}

    monkeypatch.setattr(server, "runtime_snapshot", lambda: {"selected_engine": "voxcpm2", "model": {"status": "unloaded", "engine_id": "voxcpm2"}})
    monkeypatch.setattr(server, "omnivoice_model_snapshot", lambda: {"state": "missing", "path": str(tmp_path / "omnivoice"), "size_bytes": 0})
    monkeypatch.setattr(server, "_asr_runtime", lambda: Whisper())
    monkeypatch.setattr(server, "inspect_hub_model", lambda _root, repository: {"ready": repository.endswith("VoxCPM2"), "path": str(tmp_path / repository), "size_bytes": 1, "revisions": []})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.get("/api/local-models")

    assert response.status_code == 200
    assert [model["id"] for model in response.json()["models"]] == ["voxcpm2", "reverb", "omnivoice", "whisper"]
    assert all(not model["loaded"] for model in response.json()["models"])
    assert response.json()["models_root"] == str((tmp_path / "models").resolve())


def test_local_models_tab_exposes_four_model_cards_and_one_detail_panel():
    html = (server.WEB_DIR / "index.html").read_text(encoding="utf-8")

    assert 'data-studio-tab="local-models"' in html
    assert 'id="localModelsView"' in html
    assert 'id="localModelCards"' in html
    assert 'id="localModelDetail"' in html
    assert 'id="omnivoiceManagerMount"' in html
    assert 'id="whisperModelMount"' in html


def test_omnivoice_adapter_selection_is_global_persistent_and_requires_unloaded_model(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(server, "MODEL_ROOT", tmp_path / "models")
    monkeypatch.setattr(server, "OMNIVOICE_ADAPTERS_DIR", tmp_path / "models" / "tts" / "omnivoice-adapters")
    monkeypatch.setattr(server, "OMNIVOICE_ADAPTER_SELECTION_PATH", tmp_path / "models" / "tts" / "omnivoice-adapters" / "selection.json")
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "unloaded", "engine_id": "omnivoice"})
    adapter_dir = server.OMNIVOICE_ADAPTERS_DIR / "calm"
    adapter_dir.mkdir(parents=True)
    (adapter_dir / "adapter_config.json").write_text('{"base_model_name_or_path":"k2-fsa/OmniVoice"}', encoding="utf-8")
    header = json.dumps({"adapter.weight": {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}}).encode("utf-8")
    (adapter_dir / "adapter_model.safetensors").write_bytes(struct.pack("<Q", len(header)) + header + b"data")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.put("/api/omnivoice/adapters/active", json={"adapter_id": "calm"})

    assert response.status_code == 200
    assert response.json()["active_id"] == "calm"
    assert server.omnivoice_adapter_selection() == "calm"


def test_omnivoice_adapter_selection_is_blocked_while_model_loaded(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(server, "MODEL_ROOT", tmp_path / "models")
    monkeypatch.setattr(server, "OMNIVOICE_ADAPTERS_DIR", tmp_path / "models" / "tts" / "omnivoice-adapters")
    monkeypatch.setattr(server, "OMNIVOICE_ADAPTER_SELECTION_PATH", tmp_path / "models" / "tts" / "omnivoice-adapters" / "selection.json")
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "loaded", "engine_id": "omnivoice"})
    monkeypatch.setattr(server, "GENERATION_LOCK", server.threading.Lock())
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.put("/api/omnivoice/adapters/active", json={"adapter_id": None})

    assert response.status_code == 409
    assert not server.OMNIVOICE_ADAPTER_SELECTION_PATH.exists()


def test_local_model_deletion_is_blocked_for_loaded_engine(monkeypatch, tmp_path):
    cache_root = tmp_path / "hub"
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "loaded", "engine_id": "reverb"})
    repository = "software-mansion/Reverb-TTS"
    model_path = (cache_root / "models--software-mansion--Reverb-TTS").resolve()
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.request("DELETE", "/api/local-models/reverb", json={"confirm_path": str(model_path), "confirm_repository": repository})

    assert response.status_code == 409


def test_hub_model_delete_uses_confirmed_repository_revision_api(monkeypatch, tmp_path):
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(server, "MODEL_ROOT", tmp_path / "models")
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "unloaded", "engine_id": "voxcpm2"})
    deleted = []
    monkeypatch.setattr(server, "remove_hub_model_revisions", lambda cache, repo: (deleted.append((cache, repo)) or {"removed_bytes": 4, "repository": repo, "removed_revisions": ["rev"]}))
    repository = "openbmb/VoxCPM2"
    model_path = (tmp_path / "hub" / "models--openbmb--VoxCPM2").resolve()
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.request("DELETE", "/api/local-models/voxcpm2", json={"confirm_path": str(model_path), "confirm_repository": repository})

    assert response.status_code == 200
    assert response.json()["removed_revisions"] == ["rev"]
    assert deleted == [(tmp_path / "hub", repository)]


def test_whisper_delete_is_restricted_to_the_managed_runtime_path(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(server, "MODEL_ROOT", tmp_path / "models")
    model_path = tmp_path / "models" / "asr" / "whisper-large-v3-turbo"

    class Whisper:
        def status(self):
            return {"state": "downloaded", "loaded": False, "path": str(model_path)}

        def delete_managed_model(self, expected):
            assert expected == model_path
            return 5

    monkeypatch.setattr(server, "_asr_runtime", lambda: Whisper())
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.request("DELETE", "/api/local-models/whisper", json={"confirm_path": str(model_path.resolve()), "confirm_repository": "openai/whisper-large-v3-turbo"})

    assert response.status_code == 200
    assert response.json()["removed_bytes"] == 5


def test_hub_cache_deletion_targets_only_the_requested_repository(tmp_path):
    class Revision:
        commit_hash = "revision-one"

    class Repository:
        repo_id = "openbmb/VoxCPM2"
        revisions = [Revision()]

    class Strategy:
        expected_freed_size = 512

        def execute(self):
            return self

    class Cache:
        repos = [Repository(), type("OtherRepository", (), {"repo_id": "software-mansion/Reverb-TTS", "revisions": [Revision()]})()]

        def delete_revisions(self, *revisions):
            self.deleted = revisions
            return Strategy()

    cache = Cache()
    result = remove_hub_model_revisions(tmp_path, "openbmb/VoxCPM2", scanner=lambda _path: cache)

    assert result["repository"] == "openbmb/VoxCPM2"
    assert result["removed_revisions"] == ["revision-one"]
    assert result["removed_bytes"] == 512
    assert cache.deleted == ("revision-one",)


def test_managed_model_deletion_requires_exact_path_and_preserves_neighbors(tmp_path):
    managed = tmp_path / "models" / "asr" / "whisper-large-v3-turbo"
    neighbor = tmp_path / "models" / "asr" / "other-model"
    (managed / "nested").mkdir(parents=True)
    neighbor.mkdir()
    (managed / "nested" / "weights.bin").write_bytes(b"abc")

    try:
        remove_managed_model_directory(managed, neighbor)
    except ValueError:
        pass
    else:
        raise AssertionError("Expected a path validation error")
    removed = remove_managed_model_directory(managed, managed)

    assert removed == 3
    assert not managed.exists()
    assert neighbor.exists()


def test_whisper_runtime_deletes_only_when_unloaded_and_resets_status(tmp_path):
    model_path = tmp_path / "models" / "asr" / "whisper-large-v3-turbo"
    model_path.mkdir(parents=True)
    (model_path / "weights.bin").write_bytes(b"abc")
    runtime = AsrModelRuntime(model_path)

    removed = runtime.delete_managed_model(model_path)

    assert removed == 3
    assert not model_path.exists()
    assert runtime.status()["state"] == "missing"
