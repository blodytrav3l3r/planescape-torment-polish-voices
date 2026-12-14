import io
import json
import struct
import sys
import types
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.voxcpm2_lora import inspect_voxcpm2_lora_adapter, import_voxcpm2_lora_archive
from app import server


def safetensors_fixture() -> bytes:
    header = json.dumps({"base_lm.layers.0.q_proj.lora_A.weight": {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}}).encode("utf-8")
    return struct.pack("<Q", len(header)) + header + b"data"


def voxcpm2_lora_archive(base_model: str = "openbmb/VoxCPM2") -> bytes:
    config = {
        "base_model": base_model,
        "lora_config": {"enable_lm": True, "enable_dit": True, "enable_proj": False, "r": 32, "alpha": 16, "dropout": 0.0},
    }
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("step_0000500/lora_config.json", json.dumps(config))
        package.writestr("step_0000500/lora_weights.safetensors", safetensors_fixture())
        package.writestr("step_0000500/optimizer.pth", b"training state")
    return archive.getvalue()


def test_import_voxcpm2_lora_archive_keeps_inference_files_only(tmp_path):
    managed_root = tmp_path / "models" / "tts" / "voxcpm2-adapters"

    adapter = import_voxcpm2_lora_archive(voxcpm2_lora_archive(), "deion_voice", managed_root)

    adapter_dir = managed_root / "deion_voice"
    assert adapter["state"] == "ready"
    assert adapter["compatibility"] == "verified"
    assert (adapter_dir / "lora_config.json").is_file()
    assert (adapter_dir / "lora_weights.safetensors").is_file()
    assert not (adapter_dir / "optimizer.pth").exists()
    assert inspect_voxcpm2_lora_adapter(adapter_dir, managed_root)["state"] == "ready"


def test_import_voxcpm2_lora_rejects_adapter_for_another_base_model(tmp_path):
    with pytest.raises(ValueError, match="VoxCPM2"):
        import_voxcpm2_lora_archive(voxcpm2_lora_archive("openbmb/VoxCPM1.5"), "wrong_base", tmp_path / "adapters")


def test_import_voxcpm2_lora_rejects_archive_path_traversal(tmp_path):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("../lora_config.json", "{}")
        package.writestr("lora_weights.safetensors", safetensors_fixture())

    with pytest.raises(ValueError, match="niebezpieczną ścieżkę"):
        import_voxcpm2_lora_archive(archive.getvalue(), "unsafe_voice", tmp_path / "adapters")


def test_import_voxcpm2_lora_rejects_symlink_entry(tmp_path):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("lora_config.json", json.dumps({"base_model": "openbmb/VoxCPM2", "lora_config": {"enable_lm": True, "r": 4, "alpha": 8}}))
        entry = zipfile.ZipInfo("lora_weights.safetensors")
        entry.create_system = 3
        entry.external_attr = (0o120777 << 16)
        package.writestr(entry, "../../unsafe")

    with pytest.raises(ValueError, match="dowiązanie symboliczne"):
        import_voxcpm2_lora_archive(archive.getvalue(), "symlink_voice", tmp_path / "adapters")


@pytest.fixture
def client():
    return TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})


def configure_adapter_store(monkeypatch, tmp_path):
    model_root = tmp_path / "models"
    adapter_root = model_root / "tts" / "voxcpm2-adapters"
    monkeypatch.setattr(server, "MODEL_ROOT", model_root)
    monkeypatch.setattr(server, "VOXCPM2_ADAPTERS_DIR", adapter_root)
    monkeypatch.setattr(server, "VOXCPM2_ADAPTER_SELECTION_PATH", adapter_root / "selection.json")
    monkeypatch.setattr(server, "inspect_hub_model", lambda *args, **kwargs: {"ready": True})
    monkeypatch.setattr(server, "_validated_hub_snapshot", lambda *args, **kwargs: model_root / "snapshot")
    monkeypatch.setattr(server, "TTS_MODEL", None)
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "unloaded", "engine_id": "voxcpm2"})


def test_voxcpm2_adapter_api_imports_lists_activates_and_removes(client, monkeypatch, tmp_path):
    configure_adapter_store(monkeypatch, tmp_path)
    assert client.get("/api/voxcpm2/adapters").status_code == 200
    imported = client.post(
        "/api/voxcpm2/adapters/import",
        data={"name": "deion_voice"},
        files={"file": ("adapter.zip", voxcpm2_lora_archive(), "application/zip")},
    )

    assert imported.status_code == 200
    assert imported.json()["active_id"] is None
    assert imported.json()["adapters"][0]["state"] == "ready"
    activated = client.put("/api/voxcpm2/adapters/active", json={"adapter_id": "deion_voice"})
    assert activated.status_code == 200
    assert activated.json()["active_id"] == "deion_voice"
    blocked = client.request("DELETE", "/api/voxcpm2/adapters/deion_voice", json={"confirm_id": "deion_voice"})
    assert blocked.status_code == 409
    assert client.put("/api/voxcpm2/adapters/active", json={"adapter_id": None}).status_code == 200
    removed = client.request("DELETE", "/api/voxcpm2/adapters/deion_voice", json={"confirm_id": "deion_voice"})
    assert removed.status_code == 200
    assert removed.json()["adapters"] == []


def test_voxcpm2_adapter_api_rejects_oversized_selection_file(client, monkeypatch, tmp_path):
    configure_adapter_store(monkeypatch, tmp_path)
    server.VOXCPM2_ADAPTERS_DIR.mkdir(parents=True)
    server.VOXCPM2_ADAPTER_SELECTION_PATH.write_text(" " * 4097, encoding="utf-8")

    response = client.get("/api/voxcpm2/adapters")

    assert response.status_code == 500
    assert "4 KB" in response.json()["detail"]


def test_voxcpm2_loader_passes_only_selected_managed_lora_path(monkeypatch, tmp_path):
    adapter_root = tmp_path / "models" / "tts" / "voxcpm2-adapters"
    adapter_dir = adapter_root / "voice"
    adapter_dir.mkdir(parents=True)
    (adapter_dir / "lora_config.json").write_text(json.dumps({"base_model": "openbmb/VoxCPM2", "lora_config": {"enable_lm": True, "enable_dit": True, "r": 32, "alpha": 16}}), encoding="utf-8")
    (adapter_dir / "lora_weights.safetensors").write_bytes(safetensors_fixture())
    monkeypatch.setattr(server, "MODEL_ROOT", tmp_path / "models")
    monkeypatch.setattr(server, "VOXCPM2_ADAPTERS_DIR", adapter_root)
    monkeypatch.setattr(server, "VOXCPM2_ADAPTER_SELECTION_PATH", adapter_root / "selection.json")
    monkeypatch.setattr(server, "TTS_MODEL", None)
    monkeypatch.setattr(server, "TORCH_MODULE", None)
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "unloaded", "engine_id": "voxcpm2"})
    monkeypatch.setattr(server, "set_model_status", lambda *args, **kwargs: None)
    monkeypatch.setattr(server, "validate_hub_cache_root", lambda path: tmp_path / "hub")
    monkeypatch.setattr(server, "huggingface_cache_directory", lambda path: tmp_path / "hub")
    monkeypatch.setattr(server, "_validated_hub_snapshot", lambda *args: tmp_path / "snapshot")
    (adapter_root / "selection.json").write_text(json.dumps({"adapter_id": "voice"}), encoding="utf-8")
    calls = []

    class Torch:
        cuda = types.SimpleNamespace(is_available=lambda: True, current_device=lambda: 0)

    class VoxCPM:
        @staticmethod
        def from_pretrained(*args, **kwargs):
            calls.append((args, kwargs))
            return types.SimpleNamespace(tts_model=types.SimpleNamespace(sample_rate=48000, text_tokenizer=lambda text: [text]))

    monkeypatch.setitem(sys.modules, "torch", Torch())
    monkeypatch.setitem(sys.modules, "voxcpm", types.SimpleNamespace(VoxCPM=VoxCPM))

    loaded = server.load_voxcpm()

    assert loaded.engine_id == "voxcpm2"
    assert calls[0][1]["lora_weights_path"] == str(adapter_dir.resolve())
