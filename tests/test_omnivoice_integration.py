import io
import json
import sys
import struct
import types
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app import server
from app import omnivoice_worker


@pytest.fixture
def client():
    return TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})


def test_omnivoice_model_status_reports_local_install_paths(client):
    response = client.get("/api/omnivoice/model")

    assert response.status_code == 200
    result = response.json()
    assert result["repository"] == "k2-fsa/OmniVoice"
    assert result["path"].endswith("models\\tts\\omnivoice") or result["path"].endswith("models/tts/omnivoice")
    assert "runtime_path" in result


def test_installer_downloads_model_when_weights_directory_already_exists_empty(monkeypatch, tmp_path):
    model_root = tmp_path / "models"
    model_dir = model_root / "tts" / "omnivoice"
    model_dir.mkdir(parents=True)
    staging_dir = model_root / "tts" / ".omnivoice-download"
    runtime_dir = tmp_path / ".tools" / "venvs" / "omnivoice"
    python_path = runtime_dir / "Scripts" / "python.exe"
    python_path.parent.mkdir(parents=True)
    python_path.write_bytes(b"python")
    requirements = tmp_path / "requirements-omnivoice.txt"
    requirements.write_text("", encoding="utf-8")
    runtime_marker = runtime_dir / ".omnivoice-ready.json"
    commands = []

    def run_install_command(command, environment=None, progress_base=0):
        commands.append(command)
        if environment and environment.get("PST_OMNIVOICE_MODEL_DIR"):
            target = Path(environment["PST_OMNIVOICE_MODEL_DIR"])
            for name in ("config.json", "tokenizer.json", "tokenizer_config.json"):
                (target / name).write_text("{}", encoding="utf-8")
            header = json.dumps({"tensor": {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}}).encode("utf-8")
            (target / "model.safetensors").write_bytes(struct.pack("<Q", len(header)) + header + b"data")
            (target / "audio_tokenizer").mkdir()
            (target / "audio_tokenizer" / "config.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(server, "MODEL_ROOT", model_root)
    monkeypatch.setattr(server, "OMNIVOICE_MODEL_DIR", model_dir)
    monkeypatch.setattr(server, "OMNIVOICE_STAGING_DIR", staging_dir)
    monkeypatch.setattr(server, "OMNIVOICE_VENV_DIR", runtime_dir)
    monkeypatch.setattr(server, "OMNIVOICE_RUNTIME_MARKER", runtime_marker)
    monkeypatch.setattr(server, "OMNIVOICE_REQUIREMENTS", requirements)
    monkeypatch.setattr(server, "omnivoice_python_path", lambda: python_path)
    monkeypatch.setattr(server, "validate_removal_target", lambda *args: args[0])
    monkeypatch.setattr(server, "validate_staging_target", lambda *args: args[0])
    monkeypatch.setattr(server, "validate_runtime_target", lambda *args: args[0])
    monkeypatch.setattr(server, "run_omnivoice_install_command", run_install_command)
    monkeypatch.setattr(server, "OMNIVOICE_INSTALL_STATE", {"status": "preparing", "progress": 0, "message": "", "error": None})
    server.OMNIVOICE_STORAGE_LOCK.acquire()

    server.omnivoice_install_worker()

    assert len(commands) == 2
    assert server.OMNIVOICE_INSTALL_STATE["status"] == "complete"
    assert (model_dir / "model.safetensors").is_file()


def test_omnivoice_engine_options_require_confirmed_reference_transcript():
    class Model:
        def prepare_voice(self, path, transcript, language):
            return {"reference_audio": str(path), "reference_text": transcript, "reference_language": language}

    with pytest.raises(RuntimeError, match="zatwierdzonej transkrypcji"):
        server.engine_generation_options("omnivoice", Model(), "Cześć.", {"transcript": ""}, server.ROOT / "reference.wav")


def test_omnivoice_engine_options_preserve_supported_nonverbal_marks():
    class Model:
        def prepare_voice(self, path, transcript, language):
            return {"reference_audio": str(path), "reference_text": transcript, "reference_language": language}

    options = server.engine_generation_options(
        "omnivoice",
        Model(),
        "[sigh] Zostań tutaj.",
        {"transcript": "Przykładowa transkrypcja", "reference_language": "pl", "controls": {"inference_steps": 32}},
        server.ROOT / "reference.wav",
    )

    assert options["text"] == "[sigh] Zostań tutaj."
    assert options["num_step"] == 32
    assert options["language"] == "pl"


def test_omnivoice_transcript_suggestion_requires_explicit_confirmation(client, monkeypatch, tmp_path):
    reference = tmp_path / "reference.wav"
    sf.write(reference, np.zeros(2400, dtype=np.float32), 24000)
    monkeypatch.setattr(server, "profile_reference", lambda speaker_id: ({"reference_language": "pl"}, reference, None))

    class Asr:
        def status(self):
            return {"ready": True}

        def transcribe(self, audio, language="pl"):
            assert language == "pl"
            assert audio.startswith(b"RIFF")
            return {"text": "Proponowany tekst", "words": []}

    monkeypatch.setattr(server, "_asr_runtime", lambda: Asr())
    response = client.post("/api/voices/narrator/transcript/suggest")

    assert response.status_code == 200
    assert response.json() == {"speaker_id": "narrator", "text": "Proponowany tekst", "language": "pl", "confirmed": False, "source": "local-whisper"}


def test_delete_omnivoice_requires_exact_path_confirmation(client):
    response = client.request("DELETE", "/api/omnivoice/model", json={"confirm_path": "models/tts/omnivoice"})

    assert response.status_code == 400
    assert "dokładną ścieżkę" in response.json()["detail"]


def test_worker_applies_selected_lora_adapter_before_loading_model(monkeypatch, tmp_path):
    base_model = object()
    adapted_model = object()
    calls = []

    class OmniVoice:
        @staticmethod
        def from_pretrained(*args, **kwargs):
            calls.append((args, kwargs))
            return base_model

    adapter_root = tmp_path / "adapters"
    adapter_dir = adapter_root / "voice"
    adapter_dir.mkdir(parents=True)
    (adapter_dir / "adapter_config.json").write_text('{"base_model_name_or_path":"Qwen/Qwen3-0.6B"}', encoding="utf-8")
    header = json.dumps({"adapter.weight": {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}}).encode("utf-8")
    (adapter_dir / "adapter_model.safetensors").write_bytes(struct.pack("<Q", len(header)) + header + b"data")
    monkeypatch.setenv("PST_OMNIVOICE_MODEL_DIR", str(tmp_path / "base"))
    monkeypatch.setenv("PST_OMNIVOICE_ADAPTERS_DIR", str(adapter_root))
    monkeypatch.setitem(sys.modules, "omnivoice", types.SimpleNamespace(OmniVoice=OmniVoice))
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(float16="fp16"))
    monkeypatch.setitem(sys.modules, "omnivoice.utils", types.ModuleType("omnivoice.utils"))
    lora_module = types.ModuleType("omnivoice.utils.lora")
    lora_module.load_lora_adapter = lambda model, path: (calls.append((model, path)) or adapted_model)
    monkeypatch.setitem(sys.modules, "omnivoice.utils.lora", lora_module)

    result = omnivoice_worker.respond({"operation": "load", "adapter_path": str(adapter_dir)})

    assert result["model"] is adapted_model
    assert calls[1] == (base_model, str(adapter_dir.resolve()))


def test_omnivoice_worker_disables_remote_transformers_kernels(monkeypatch, tmp_path):
    import io

    from app.omnivoice_runtime import OmniVoiceWorker

    python = tmp_path / "python.exe"
    python.write_bytes(b"python")
    popen_calls = []

    class Process:
        def __init__(self, _command, **kwargs):
            popen_calls.append(kwargs)
            self.stdin = io.StringIO()
            self.stdout = io.StringIO('{"ok":true,"device":"cuda:0","sample_rate":24000}\n')

        def poll(self):
            return None

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr("app.omnivoice_runtime.subprocess.Popen", Process)
    worker = OmniVoiceWorker(tmp_path, tmp_path / "model", python)

    worker.load()

    assert popen_calls[0]["env"]["USE_HUB_KERNELS"] == "NO"
    worker.close()
