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


def test_all_models_expose_the_shared_install_workflow():
    catalog = build_model_catalog(
        runtime={"selected_engine": "voxcpm2", "model": {"status": "unloaded", "engine_id": "voxcpm2"}},
        omnivoice={"state": "missing", "path": "models/tts/omnivoice"},
        whisper={"state": "missing", "path": "models/asr/whisper-large-v3-turbo"},
        cached_models={},
    )

    assert all("install" in model["capabilities"] for model in catalog)
    assert all("validate" in model["capabilities"] for model in catalog)


def test_local_model_installer_reports_download_bytes_and_cancels(tmp_path):
    import threading
    import time

    from app.local_model_installation import LocalModelInstallManager

    first_chunk = threading.Event()
    def install(_model_id, progress, cancelled):
        progress({"stage": "downloading", "downloaded_bytes": 25, "total_bytes": 100, "current_file": "weights.bin"})
        first_chunk.set()
        cancelled.wait(2)
        if cancelled.is_set():
            raise RuntimeError("Pobieranie modelu anulowano.")
        progress({"stage": "complete", "downloaded_bytes": 100, "total_bytes": 100, "percent": 100})

    manager = LocalModelInstallManager(install)
    assert manager.start("voxcpm2")["accepted"] is True
    assert first_chunk.wait(1)
    assert manager.snapshot()["downloaded_bytes"] == 25
    assert manager.start("whisper")["accepted"] is False
    assert manager.cancel()["accepted"] is True

    deadline = time.monotonic() + 1
    while manager.snapshot()["status"] == "cancelling" and time.monotonic() < deadline:
        time.sleep(0.01)

    state = manager.snapshot()
    assert state["status"] == "cancelled"
    assert state["current_file"] == "weights.bin"


def test_hub_download_reports_actual_weighted_network_progress(tmp_path):
    import threading

    from app.model_downloads import download_hub_repository

    events = []

    class Sibling:
        def __init__(self, filename, size):
            self.rfilename = filename
            self.size = size

    class Api:
        def model_info(self, repository, revision, files_metadata):
            assert repository == "openbmb/VoxCPM2"
            assert revision is None
            assert files_metadata is True
            return type("Info", (), {"sha": "c" * 40, "siblings": [Sibling("config.json", 100), Sibling("model.safetensors", 900)]})()

    def downloader(**arguments):
        progress = arguments["tqdm_class"](total=arguments["filename"] == "config.json" and 100 or 900, desc=arguments["filename"], disable=False)
        progress.update(progress.total // 2)
        progress.update(progress.total - progress.n)
        progress.close()
        return str(tmp_path / arguments["filename"])

    revision = download_hub_repository(
        "openbmb/VoxCPM2", tmp_path / "hub", events.append, threading.Event(),
        api_factory=Api, file_downloader=downloader,
    )

    assert revision == "c" * 40
    assert max(event["downloaded_bytes"] for event in events) == 1_000
    partial = [event for event in events if event.get("percent") == 5]
    assert partial
    assert partial[0]["current_file"] == "config.json"


def test_hub_download_pins_requested_tag_to_the_resolved_commit(tmp_path):
    import threading

    from app.model_downloads import download_hub_repository
    from app.local_models import resolve_hub_revision

    commit = "a" * 40

    class Api:
        def model_info(self, *_args, **_kwargs):
            sibling = type("Sibling", (), {"rfilename": "config.json", "size": 1})()
            return type("Info", (), {"sha": commit, "siblings": [sibling]})()

    download_hub_repository(
        "software-mansion/Reverb-TTS", tmp_path, lambda _event: None, threading.Event(),
        revision="v1.0.0", allowed_files=("config.json",), required_files=("config.json",),
        api_factory=Api, file_downloader=lambda **_kwargs: "cached",
    )

    assert resolve_hub_revision(tmp_path, "software-mansion/Reverb-TTS", "v1.0.0") == commit


def test_hub_download_stops_when_cancelled_during_file_transfer(tmp_path):
    import threading

    from app.model_downloads import download_hub_repository

    cancelled = threading.Event()

    class Api:
        def model_info(self, *_args, **_kwargs):
            sibling = type("Sibling", (), {"rfilename": "model.safetensors", "size": 100})()
            return type("Info", (), {"sha": "e" * 40, "siblings": [sibling]})()

    def downloader(**arguments):
        bar = arguments["tqdm_class"](total=100, desc="model.safetensors", disable=False)
        bar.update(10)
        cancelled.set()
        bar.update(1)

    try:
        download_hub_repository("openbmb/VoxCPM2", tmp_path, lambda _event: None, cancelled, api_factory=Api, file_downloader=downloader)
    except RuntimeError as error:
        assert "anulowano" in str(error)
    else:
        raise AssertionError("Pobieranie powinno zostać przerwane po sygnale anulowania.")


def test_hub_download_rejects_oversized_repository_before_network_transfer(tmp_path):
    import threading

    from app.model_downloads import download_hub_repository

    class Api:
        def model_info(self, *_args, **_kwargs):
            sibling = type("Sibling", (), {"rfilename": "model.safetensors", "size": 8 * 1024**3})()
            return type("Info", (), {"sha": "f" * 40, "siblings": [sibling]})()

    called = []
    try:
        download_hub_repository(
            "openbmb/VoxCPM2", tmp_path, lambda _event: None, threading.Event(),
            api_factory=Api, file_downloader=lambda **_kwargs: called.append(True),
        )
    except RuntimeError as error:
        assert "limit" in str(error).lower() or "rozmiar" in str(error).lower()
    else:
        raise AssertionError("Repozytorium ponad limit nie powinno być pobierane.")
    assert not called


def test_hub_download_checks_free_disk_space_before_transfer(monkeypatch, tmp_path):
    import threading
    import pytest

    from app import model_downloads
    from app.model_downloads import download_hub_repository

    class Api:
        def model_info(self, *_args, **_kwargs):
            sibling = type("Sibling", (), {"rfilename": "config.json", "size": 1})()
            return type("Info", (), {"sha": "d" * 40, "siblings": [sibling]})()

    monkeypatch.setattr(model_downloads.shutil, "disk_usage", lambda _path: type("Usage", (), {"free": 1})())
    called = []
    with pytest.raises(RuntimeError, match="wolnego miejsca"):
        download_hub_repository(
            "openbmb/VoxCPM2", tmp_path, lambda _event: None, threading.Event(),
            api_factory=Api, file_downloader=lambda **_kwargs: called.append(True),
        )
    assert not called


def test_hub_download_rejects_unsafe_file_names(tmp_path):
    import threading

    from app.model_downloads import download_hub_repository

    class Api:
        def model_info(self, *_args, **_kwargs):
            sibling = type("Sibling", (), {"rfilename": "../outside.bin", "size": 10})()
            return type("Info", (), {"sha": "1" * 40, "siblings": [sibling]})()

    try:
        download_hub_repository("openbmb/VoxCPM2", tmp_path, lambda _event: None, threading.Event(), api_factory=Api)
    except RuntimeError as error:
        assert "ścież" in str(error).lower() or "path" in str(error).lower()
    else:
        raise AssertionError("Niebezpieczna ścieżka pliku powinna zostać odrzucona.")


def test_hub_model_inspection_rejects_snapshot_symlinks_outside_blob_store(tmp_path):
    import pytest

    from app.local_models import inspect_hub_model

    repo = tmp_path / "models--openbmb--VoxCPM2"
    snapshot = repo / "snapshots" / "revision"
    blobs = repo / "blobs"
    snapshot.mkdir(parents=True)
    blobs.mkdir()
    (blobs / "weights").write_bytes(b"weights")
    outside = tmp_path / "outside-config.json"
    outside.write_text("{}", encoding="utf-8")
    try:
        (snapshot / "config.json").symlink_to(outside)
    except OSError:
        pytest.skip("System nie pozwala tworzyć dowiązań w katalogu testowym.")
    (snapshot / "model.safetensors").write_bytes(b"weights")

    assert inspect_hub_model(tmp_path, "openbmb/VoxCPM2")["state"] == "unsafe"


def test_hub_model_inspection_rejects_snapshot_directory_redirects(tmp_path, monkeypatch):
    from pathlib import Path
    from app.local_models import inspect_hub_model

    repo = tmp_path / "models--openbmb--VoxCPM2"
    snapshots = repo / "snapshots"
    snapshots.mkdir(parents=True)
    redirected_revision = snapshots / "redirected"
    redirected_revision.mkdir()
    (redirected_revision / "config.json").write_text("{}", encoding="utf-8")
    (redirected_revision / "model.safetensors").write_bytes(b"weights")
    monkeypatch.setattr(Path, "is_junction", lambda path: path == redirected_revision, raising=False)

    assert inspect_hub_model(tmp_path, "openbmb/VoxCPM2")["state"] == "unsafe"


def test_hub_cache_root_redirect_blocks_inspection_and_deletion(tmp_path, monkeypatch):
    from pathlib import Path
    import pytest

    from app.local_models import inspect_hub_model, remove_hub_model_revisions

    cache_root = tmp_path / "hub"
    cache_root.mkdir()
    monkeypatch.setattr(Path, "is_junction", lambda path: path == cache_root, raising=False)

    assert inspect_hub_model(cache_root, "openbmb/VoxCPM2")["state"] == "unsafe"
    with pytest.raises(ValueError, match="cache Hugging Face"):
        remove_hub_model_revisions(cache_root, "openbmb/VoxCPM2", scanner=lambda *_args: None)


def test_hub_download_rejects_redirected_cache_root_before_network_access(tmp_path, monkeypatch):
    import threading
    from pathlib import Path
    import pytest

    from app.model_downloads import download_hub_repository

    cache_root = tmp_path / "hub"
    cache_root.mkdir()
    monkeypatch.setattr(Path, "is_junction", lambda path: path == cache_root, raising=False)
    class Api:
        def model_info(self, *_args, **_kwargs):
            raise AssertionError("Nie należy łączyć się z siecią dla przekierowanego cache.")

    with pytest.raises(ValueError, match="cache Hugging Face"):
        download_hub_repository("openbmb/VoxCPM2", cache_root, lambda _event: None, threading.Event(), api_factory=Api)


def test_install_phase_progress_waits_for_current_phase_total():
    from app.server import _aggregate_install_phase_progress

    mapped = _aggregate_install_phase_progress(
        phases=[{"downloaded": 1_000, "total": 1_000, "files": 1}],
        phase={"downloaded": 100, "total": None, "files": 0},
        phase_index=1,
        phase_weights=(0.45, 0.55),
        event={"stage": "downloading", "downloaded_bytes": 100, "percent": None},
    )

    assert mapped["total_bytes"] is None
    assert mapped["percent"] is None


def test_model_loader_requires_a_complete_pinned_snapshot(monkeypatch, tmp_path):
    import pytest

    monkeypatch.setattr(server, "inspect_hub_model", lambda *_args, **_kwargs: {"ready": False, "state": "unsafe"})

    with pytest.raises(RuntimeError, match="unsafe"):
        server._validated_hub_snapshot(tmp_path, "openbmb/VoxCPM2", "a" * 40)


def test_hub_model_inspection_requires_the_requested_revision(tmp_path):
    from app.local_models import inspect_hub_model

    repo = tmp_path / "models--software-mansion--Reverb-TTS"
    commit = "b" * 40
    snapshot = repo / "snapshots" / commit
    snapshot.mkdir(parents=True)
    (snapshot / "config.json").write_text("{}", encoding="utf-8")
    (snapshot / "model.safetensors").write_bytes(b"weights")
    (repo / "refs").mkdir()
    (repo / "refs" / "v1.0.0").write_text(commit, encoding="utf-8")

    assert inspect_hub_model(tmp_path, "software-mansion/Reverb-TTS", expected_revision="v1.0.0")["ready"] is True
    assert inspect_hub_model(tmp_path, "software-mansion/Reverb-TTS", expected_revision="other-tag")["ready"] is False


def test_active_local_model_installation_blocks_generation_and_model_load(monkeypatch):
    class Manager:
        def snapshot(self):
            return {"status": "downloading", "model_id": "omnivoice"}

    monkeypatch.setattr(server, "LOCAL_MODEL_INSTALL_MANAGER", Manager())
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    generation = client.post("/api/generation", json={})
    loading = client.post("/api/model/load")

    assert generation.status_code == 409
    assert loading.status_code == 409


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
    monkeypatch.setattr(server, "inspect_hub_model", lambda _root, repository, expected_revision=None: {"ready": repository.endswith("VoxCPM2"), "path": str(tmp_path / repository), "size_bytes": 1, "revisions": []})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.get("/api/local-models")

    assert response.status_code == 200
    assert [model["id"] for model in response.json()["models"]] == ["voxcpm2", "reverb", "omnivoice", "whisper", "drama3-q3", "drama3-q4", "drama3-w4a8"]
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
    assert 'id="localModelInstallPanel"' in html
    assert 'id="localModelInstallProgress"' in html


def test_local_model_install_routes_use_the_same_model_job(monkeypatch):
    class Manager:
        def start(self, model_id):
            return {"accepted": True, "job": {"model_id": model_id, "status": "preparing"}}

        def cancel(self, model_id):
            return {"accepted": True, "job": {"model_id": model_id, "status": "cancelling"}}

    monkeypatch.setattr(server, "LOCAL_MODEL_INSTALL_MANAGER", Manager())
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "unloaded", "engine_id": "voxcpm2"})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    started = client.post("/api/local-models/reverb/install")
    cancelled = client.post("/api/local-models/reverb/install/cancel")
    invalid = client.post("/api/local-models/unknown/install")

    assert started.status_code == 200
    assert started.json()["job"]["model_id"] == "reverb"
    assert cancelled.status_code == 200
    assert cancelled.json()["job"]["status"] == "cancelling"
    assert invalid.status_code == 404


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


def test_tts_unload_api_releases_loaded_runtime_and_reports_unloaded(monkeypatch):
    released = []

    class FakeDramaAdapter:
        def unload(self):
            released.append(True)

    monkeypatch.setattr(server, "Drama3Adapter", FakeDramaAdapter)
    monkeypatch.setattr(server, "TTS_MODEL", FakeDramaAdapter())
    monkeypatch.setattr(server, "TORCH_MODULE", None)
    monkeypatch.setattr(server, "MODEL_STATUS", {
        "status": "loaded", "engine_id": "drama3-q4", "loaded_at": 10,
        "device": "cuda", "last_error": None,
    })
    monkeypatch.setattr(server, "state_snapshot", lambda: {"tts_engine": "drama3-q4"})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.delete("/api/model")

    assert response.status_code == 200
    assert response.json()["status"] == "unloaded"
    assert released == [True]
    assert server.MODEL_STATUS["status"] == "unloaded"


def test_whisper_unload_api_reports_released_model(monkeypatch):
    class FakeWhisperRuntime:
        def __init__(self):
            self.state = "loaded"

        def unload(self):
            self.state = "downloaded"
            return {"accepted": True, "state": self.state}

        def status(self):
            return {"state": self.state, "loaded": self.state == "loaded"}

    runtime = FakeWhisperRuntime()
    monkeypatch.setattr(server, "_asr_runtime", lambda: runtime)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.post("/api/game-dubbing/model/unload")

    assert response.status_code == 200
    assert response.json()["accepted"] is True
    assert response.json()["state"] == "downloaded"
    assert response.json()["model"]["loaded"] is False
