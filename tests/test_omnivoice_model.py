import json
from pathlib import Path
import struct

import pytest

from app import omnivoice_model
from app.omnivoice_model import inspect_lora_adapter, import_lora_adapter_archive, inspect_model, remove_lora_adapter, remove_model_files, validate_removal_target, validate_runtime_target, validate_staging_target


def install_fixture(model_dir: Path) -> None:
    for filename in ("config.json", "tokenizer.json", "tokenizer_config.json"):
        (model_dir / filename).write_text("{}", encoding="utf-8")
    header = json.dumps({"tensor": {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}}).encode("utf-8")
    (model_dir / "model.safetensors").write_bytes(struct.pack("<Q", len(header)) + header + b"data")
    (model_dir / "audio_tokenizer").mkdir()
    (model_dir / "audio_tokenizer" / "config.json").write_text("{}", encoding="utf-8")


def test_inspection_requires_model_checkpoint_and_audio_tokenizer(tmp_path):
    target = tmp_path / "models" / "tts" / "omnivoice"
    assert inspect_model(target).state == "missing"
    target.mkdir(parents=True)
    assert inspect_model(target).missing == (
        "config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json",
        "audio_tokenizer/ (brak plików tokenizera audio)",
    )


def adapter_safetensors() -> bytes:
    header = json.dumps({"adapter.weight": {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}}).encode("utf-8")
    return struct.pack("<Q", len(header)) + header + b"data"


def test_import_lora_archive_validates_and_copies_only_inference_files(tmp_path):
    import io
    import zipfile

    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("checkpoint-500/adapter_config.json", json.dumps({"base_model_name_or_path": "k2-fsa/OmniVoice"}))
        package.writestr("checkpoint-500/adapter_model.safetensors", adapter_safetensors())
        package.writestr("checkpoint-500/optimizer.bin", b"training state")

    adapter = import_lora_adapter_archive(archive.getvalue(), "calm_voice", tmp_path / "adapters", tmp_path / "base")

    assert adapter["state"] == "ready"
    assert (tmp_path / "adapters" / "calm_voice" / "adapter_config.json").is_file()
    assert (tmp_path / "adapters" / "calm_voice" / "adapter_model.safetensors").is_file()
    assert not (tmp_path / "adapters" / "calm_voice" / "optimizer.bin").exists()


def test_lora_validation_rejects_an_adapter_for_another_base_model(tmp_path):
    adapter = tmp_path / "adapters" / "foreign"
    adapter.mkdir(parents=True)
    (adapter / "adapter_config.json").write_text(json.dumps({"base_model_name_or_path": "other/model"}), encoding="utf-8")
    (adapter / "adapter_model.safetensors").write_bytes(adapter_safetensors())

    assert inspect_lora_adapter(adapter, tmp_path / "adapters", "k2-fsa/OmniVoice")["state"] == "incompatible"


def test_lora_removal_is_confined_to_managed_adapter_root(tmp_path):
    managed = tmp_path / "models" / "tts" / "omnivoice-adapters"
    target = managed / "sample"
    target.mkdir(parents=True)
    (target / "adapter_config.json").write_text("{}", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()

    with pytest.raises(ValueError, match="zarządzan"):
        remove_lora_adapter(outside, managed)

    assert target.exists()


def test_inspection_marks_complete_local_snapshot_ready(tmp_path):
    target = tmp_path / "models" / "tts" / "omnivoice"
    target.mkdir(parents=True)
    install_fixture(target)

    result = inspect_model(target)

    assert result.state == "ready"
    assert result.size_bytes > 0
    assert result.missing == ()


def test_removal_is_confined_to_managed_omnivoice_folder(tmp_path):
    managed = tmp_path / "models" / "tts"
    outsider = tmp_path / "models" / "voices"
    outsider.mkdir(parents=True)

    with pytest.raises(ValueError, match="wyłącznie zarządzany"):
        validate_removal_target(outsider, managed)


def test_removal_preserves_environment_and_other_model_directories(tmp_path):
    managed = tmp_path / "models" / "tts"
    target = managed / "omnivoice"
    other_model = managed / "reverb"
    venv = tmp_path / ".tools" / "venvs" / "omnivoice"
    target.mkdir(parents=True)
    other_model.mkdir(parents=True)
    venv.mkdir(parents=True)
    (target / "weights.bin").write_bytes(b"abc")

    removed_size = remove_model_files(target, managed)

    assert removed_size == 3
    assert not target.exists()
    assert other_model.exists()
    assert venv.exists()


def test_removal_rejects_redirected_managed_root(tmp_path):
    actual_root = tmp_path / "outside"
    actual_root.mkdir()
    managed_link = tmp_path / "managed"
    try:
        managed_link.symlink_to(actual_root, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"Symlinks are unavailable: {error}")
    target = managed_link / "omnivoice"

    with pytest.raises(ValueError, match="dowiązanie"):
        validate_removal_target(target, managed_link)


def test_removal_rejects_windows_reparse_point(monkeypatch, tmp_path):
    managed = tmp_path / "models" / "tts"
    target = managed / "omnivoice"
    target.mkdir(parents=True)
    monkeypatch.setattr(omnivoice_model, "_has_reparse_point", lambda path: path == target)

    with pytest.raises(ValueError, match="dowiązaniem|punktem przekierowania"):
        validate_removal_target(target, managed)


def test_staging_rejects_reparse_points_inside_existing_download(monkeypatch, tmp_path):
    managed = tmp_path / "models" / "tts"
    staging = managed / ".omnivoice-download"
    staged_file = staging / "weights.safetensors"
    staged_file.parent.mkdir(parents=True)
    staged_file.touch()
    monkeypatch.setattr(omnivoice_model, "_has_reparse_point", lambda path: path == staged_file)

    with pytest.raises(ValueError, match="punkt przekierowania"):
        validate_staging_target(staging, managed)


def test_runtime_rejects_unmanaged_python_interpreter(tmp_path):
    managed = tmp_path / ".tools" / "venvs"
    runtime = managed / "omnivoice"
    outside_python = tmp_path / "outside" / "python.exe"

    with pytest.raises(ValueError, match="poza zarządzanym"):
        validate_runtime_target(runtime, managed, outside_python)
