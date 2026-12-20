import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.drama3_runtime import (
    DRAMA3_VARIANTS,
    Drama3Adapter,
    drama3_model_path,
    drama3_options,
    drama3_session_settings,
    normalize_drama3_settings,
    verify_drama3_file,
)


def _wav_bytes() -> bytes:
    output = io.BytesIO()
    sf.write(output, np.zeros(4410, dtype=np.float32), 44100, format="WAV", subtype="PCM_16")
    return output.getvalue()


def _install_audio_cpp_stub(monkeypatch, root: Path, log_on_startup: bytes = b"",
                            port_collision_count: int = 0, response_errors: tuple[str, ...] = ()):
    from scipy.signal import resample_poly

    resample_poly(np.zeros(4), 1, 1)
    requests = []
    processes = []
    response_audio = _wav_bytes()
    executable = root / ".tools" / "audio-cpp" / "build" / "windows-cuda-release" / "bin" / "audiocpp_server.exe"
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.write_bytes(b"stub")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/v1/models":
                self.send_error(404)
                return
            if log_on_startup and processes:
                processes[0].log_stream.write(log_on_startup)
                processes[0].log_stream.flush()
            body = json.dumps({"data": [{"id": "drama3", "loaded": True}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path != "/v1/audio/speech":
                self.send_error(404)
                return
            size = int(self.headers["Content-Length"])
            payload = json.loads(self.rfile.read(size))
            reference = Path(payload["voice_ref"])
            info = sf.info(reference) if reference.is_file() else None
            requests.append({**payload, "reference_exists": info is not None,
                             "reference_info": info,
                             "context_length": processes[-1].config["models"][0]["session_options"]["fish_drama3.context_length"]})
            failure_index = len(requests) - 1
            if failure_index < len(response_errors):
                body = response_errors[failure_index].encode("utf-8")
                self.send_response(500)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(response_audio)))
            self.end_headers()
            self.wfile.write(response_audio)

        def log_message(self, format, *args):
            return

    class Process:
        def __init__(self, command, **kwargs):
            config_path = Path(command[command.index("--config") + 1])
            self.config = json.loads(config_path.read_text(encoding="utf-8"))
            self.log_stream = kwargs["stdout"]
            self.returncode = None
            if len(processes) < port_collision_count:
                self.returncode = 1
                self.log_stream.write(b"bind: address already in use\n")
                self.log_stream.flush()
                processes.append(self)
                return
            self.server = ThreadingHTTPServer(("127.0.0.1", self.config["port"]), Handler)
            self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
            self.thread.start()
            processes.append(self)

        def poll(self):
            return self.returncode

        def terminate(self):
            if hasattr(self, "server"):
                self.server.shutdown()
                self.server.server_close()
                self.thread.join(timeout=3)
            self.returncode = 0

        def wait(self, timeout=None):
            self.thread.join(timeout=timeout)
            return self.returncode

        def kill(self):
            self.terminate()

    monkeypatch.setattr("app.drama3_runtime.subprocess.Popen", Process)
    return processes, requests


@pytest.mark.parametrize("engine", ["drama3-q3", "drama3-q4"])
def test_long_drama3_lines_split_without_losing_text_or_speaker(engine):
    from app import server

    line = {"id": "example", "speaker_id": "deion"}
    text = " ".join(["Rozgląda się powoli i dostrzega ciebie."] * 20)
    chunks = server.line_synthesis_segments(line, text, engine)
    assert len(chunks) > 1
    assert " ".join(chunk["text"] for chunk in chunks) == text
    assert all(len(chunk["text"]) <= 360 for chunk in chunks)
    assert all(chunk["segment_index"] == 0 for chunk in chunks)


@pytest.mark.parametrize(("engine", "expected_layers"), [("drama3-q3", 0), ("drama3-q4", 4)])
def test_generation_options_use_only_selected_variant_settings(tmp_path, engine, expected_layers):
    reference = tmp_path / "voice.wav"
    reference.write_bytes(b"wave")

    options = drama3_options("Ty! Cóż?", reference, "Próbka głosu.", engine_id=engine)

    assert options["text"] == "Ty! Cóż?"
    assert options["reference_text"] == "Próbka głosu."
    assert options["voice_ref"] == str(reference.resolve())
    assert options["options"]["cpu_expert_layers"] == expected_layers
    assert "cpu_expert_layers_q3" not in options["options"]
    assert "cpu_expert_layers_q4" not in options["options"]
    assert options["options"]["top_k"] == 4097


@pytest.mark.parametrize("engine", ["drama3-q3", "drama3-q4"])
def test_disk_expert_settings_reach_the_audio_cpp_runtime(tmp_path, monkeypatch, engine):
    processes, _requests = _install_audio_cpp_stub(monkeypatch, tmp_path)
    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(4410, dtype=np.float32), 44100, subtype="PCM_16")
    settings = {"disk_experts": True, "expert_cache_size": 8}
    options = drama3_options("Ty! Cóż?", reference, "Próbka głosu.", settings, engine)
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", engine)

    adapter.generate(**options)

    session = processes[0].config["models"][0]["session_options"]
    assert session["fish_drama3.disk_experts"] is True
    assert session["fish_drama3.expert_cache_size"] == 8
    adapter.unload()


def test_missing_transcript_and_unknown_variant_are_rejected(tmp_path):
    with pytest.raises(ValueError):
        drama3_options("Cześć", tmp_path / "voice.wav", "")
    with pytest.raises(ValueError):
        drama3_model_path(tmp_path, "../outside")
    assert drama3_model_path(tmp_path, "q3").name == DRAMA3_VARIANTS["q3"]["filename"]


def test_settings_reject_invalid_context_and_unknown_options():
    with pytest.raises(ValueError):
        normalize_drama3_settings({"context_length": 512, "max_tokens": 1024})
    with pytest.raises(ValueError):
        normalize_drama3_settings({"command": "anything"})
    assert normalize_drama3_settings({"cpu_expert_layers": 12})["cpu_expert_layers"] == 12


def test_disk_expert_settings_are_opt_in_and_cache_is_bounded():
    defaults = normalize_drama3_settings({})
    assert defaults["disk_experts"] is False
    assert defaults["expert_cache_size"] == 8
    assert normalize_drama3_settings({"disk_experts": True, "expert_cache_size": 16})["disk_experts"] is True
    for settings in ({"disk_experts": 1}, {"expert_cache_size": 7}, {"expert_cache_size": 257}):
        with pytest.raises(ValueError):
            normalize_drama3_settings(settings)


def test_settings_api_persists_disk_expert_profile():
    from fastapi.testclient import TestClient
    from app import server

    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})
    response = client.put("/api/drama3/settings", json={"disk_experts": True, "expert_cache_size": 8})

    assert response.status_code == 200
    assert response.json()["disk_experts"] is True
    assert response.json()["expert_cache_size"] == 8
    assert client.get("/api/drama3/settings").json() == response.json()
    invalid = client.put("/api/drama3/settings", json={"disk_experts": "yes", "expert_cache_size": 8})
    assert invalid.status_code == 400


def test_server_reuses_one_loaded_process_for_multiple_audio_requests(tmp_path, monkeypatch):
    processes, requests = _install_audio_cpp_stub(monkeypatch, tmp_path)
    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(4410, dtype=np.float32), 44100, subtype="PCM_16")
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q4")
    options = drama3_options("Ty! Cóż?", reference, "Próbka głosu.")

    first_audio = adapter.generate(**options)
    second_audio = adapter.generate(**options)

    assert len(first_audio) == len(second_audio) == 4410
    assert len(processes) == 1
    assert len(requests) == 2
    assert all(item["model"] == "drama3" for item in requests)
    assert all(item["reference_exists"] for item in requests)
    assert all(item["reference_text"] == "Próbka głosu." for item in requests)
    assert processes[0].config["idle_unload_ms"] == 0
    assert processes[0].config["lazy_load"] is False
    adapter.unload()
    assert processes[0].returncode == 0


def test_server_restarts_only_when_session_settings_change(tmp_path, monkeypatch):
    processes, _ = _install_audio_cpp_stub(monkeypatch, tmp_path)
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3")
    default_session = drama3_session_settings("drama3-q3")

    adapter.start(default_session)
    adapter.start(default_session)
    adapter.start({**default_session, "context_length": default_session["context_length"] * 2})

    assert len(processes) == 2
    assert processes[0].returncode == 0
    assert processes[1].returncode is None
    adapter.unload()
    assert processes[1].returncode == 0


def test_server_retries_when_audio_cpp_cannot_bind_local_port(tmp_path, monkeypatch):
    processes, _ = _install_audio_cpp_stub(monkeypatch, tmp_path, port_collision_count=1)
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3")

    adapter.start(drama3_session_settings("drama3-q3"))

    assert len(processes) == 2
    assert processes[0].returncode == 1
    assert processes[1].returncode is None
    adapter.unload()


def test_cancelled_server_start_terminates_owned_process(tmp_path, monkeypatch):
    processes, _ = _install_audio_cpp_stub(monkeypatch, tmp_path)
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3")
    cancelled = threading.Event()
    cancelled.set()

    with pytest.raises(RuntimeError, match="anulowano"):
        adapter.start(drama3_session_settings("drama3-q3"), cancel_event=cancelled)

    assert len(processes) == 1
    assert processes[0].returncode == 0


def test_old_server_log_warning_does_not_fail_new_audio_request(tmp_path, monkeypatch):
    processes, _ = _install_audio_cpp_stub(
        monkeypatch, tmp_path, b"[fish_drama3] max_tokens reached; audio may be incomplete on earlier request\n"
    )
    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(4410, dtype=np.float32), 44100, subtype="PCM_16")
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3")

    audio = adapter.generate(**drama3_options("Ty!", reference, "Próbka."))

    assert len(audio) == 4410
    assert len(processes) == 1
    adapter.unload()


def test_server_context_error_retries_with_larger_context(tmp_path, monkeypatch):
    processes, _ = _install_audio_cpp_stub(
        monkeypatch, tmp_path,
        response_errors=("prompt plus max_tokens exceeds fish_drama3.context_length",),
    )
    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(4410, dtype=np.float32), 44100, subtype="PCM_16")
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3")

    audio = adapter.generate(**drama3_options("Ty!", reference, "Próbka.", engine_id="drama3-q3"))

    assert len(audio) == 4410
    assert len(processes) == 2
    assert processes[0].returncode == 0
    assert processes[1].config["models"][0]["session_options"]["fish_drama3.context_length"] == 4096
    adapter.unload()


def test_context_expansion_is_reused_for_later_lines(tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO", logger="app.drama3_runtime")
    processes, requests = _install_audio_cpp_stub(
        monkeypatch, tmp_path,
        response_errors=("prompt plus max_tokens exceeds fish_drama3.context_length",),
    )
    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(4410, dtype=np.float32), 44100, subtype="PCM_16")
    other_reference = tmp_path / "other-voice.wav"
    sf.write(other_reference, np.ones(4410, dtype=np.float32) * 0.1, 44100, subtype="PCM_16")
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q4")
    options = drama3_options(" ".join(["Długa"] * 40), reference, "Długa transkrypcja próbki.")

    first_audio = adapter.generate(**options)
    second_audio = adapter.generate(**options)
    short_text_audio = adapter.generate(**drama3_options("Tak.", reference, "Długa transkrypcja próbki."))
    other_audio = adapter.generate(**drama3_options("Inna kwestia.", other_reference, "Inna próbka."))

    assert len(first_audio) == len(second_audio) == len(short_text_audio) == len(other_audio) == 4410
    assert len(processes) == 3
    assert len(requests) == 5
    assert [request["context_length"] for request in requests] == [2048, 4096, 4096, 2048, 2048]
    assert processes[1].config["models"][0]["session_options"]["fish_drama3.context_length"] == 4096
    assert processes[2].config["models"][0]["session_options"]["fish_drama3.context_length"] == 2048
    assert "2048 → 4096" in caplog.text
    adapter.unload()


def test_multi_step_context_expansion_is_reused_for_later_lines(tmp_path, monkeypatch):
    processes, requests = _install_audio_cpp_stub(
        monkeypatch, tmp_path,
        response_errors=(
            "prompt plus max_tokens exceeds fish_drama3.context_length",
            "prompt plus max_tokens exceeds fish_drama3.context_length",
        ),
    )
    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(4410, dtype=np.float32), 44100, subtype="PCM_16")
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q4")
    options = drama3_options("Ty! Cóż?", reference, "Długa transkrypcja próbki.")

    first_audio = adapter.generate(**options)
    second_audio = adapter.generate(**options)

    assert len(first_audio) == len(second_audio) == 4410
    assert len(processes) == 3
    assert len(requests) == 4
    assert [process.config["models"][0]["session_options"]["fish_drama3.context_length"]
            for process in processes] == [2048, 4096, 8192]
    adapter.unload()


def test_server_codec_oom_retries_with_chunked_reference_encoder(tmp_path, monkeypatch):
    processes, _ = _install_audio_cpp_stub(
        monkeypatch, tmp_path,
        response_errors=("out of memory: failed to allocate Fish DAC codec encode graph",),
    )
    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(44100 * 4, dtype=np.float32), 44100, subtype="PCM_16")
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q4")

    audio = adapter.generate(**drama3_options("Ty!", reference, "Próbka."))

    assert len(audio) == 4410
    assert len(processes) == 2
    assert processes[1].config["models"][0]["session_options"]["fish_drama3.codec_encoder_chunk_samples"] == 65_536
    adapter.unload()


def test_server_codec_oom_retry_is_bounded_and_actionable(tmp_path, monkeypatch):
    processes, _ = _install_audio_cpp_stub(
        monkeypatch, tmp_path,
        response_errors=(
            "out of memory: failed to allocate Fish DAC codec encode graph",
            "out of memory: failed to allocate Fish DAC codec encode graph",
        ),
    )
    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(44100 * 4, dtype=np.float32), 44100, subtype="PCM_16")
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q4")

    with pytest.raises(RuntimeError, match="zabrakło pamięci GPU.*krótszej próbki Hi"):
        adapter.generate(**drama3_options("Ty!", reference, "Próbka."))

    assert len(processes) == 2


def test_ogg_reference_is_normalized_before_server_request(tmp_path, monkeypatch):
    _, requests = _install_audio_cpp_stub(monkeypatch, tmp_path)
    reference = tmp_path / "voice.ogg"
    sf.write(reference, np.zeros(4800, dtype=np.float32), 24000, format="OGG", subtype="VORBIS")
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3")

    adapter.generate(**drama3_options("Ty!", reference, "Próbka.", engine_id="drama3-q3"))

    info = requests[0]["reference_info"]
    assert info.format == "WAV"
    assert info.samplerate == 44100
    assert info.channels == 1
    adapter.unload()


def test_idle_timeout_releases_server_and_next_generation_reloads_it(tmp_path, monkeypatch):
    processes, _ = _install_audio_cpp_stub(monkeypatch, tmp_path)
    timers = []

    class ControlledTimer:
        def __init__(self, interval, function, args=(), kwargs=None):
            self.interval = interval
            self.function = function
            self.args = args
            self.kwargs = kwargs or {}
            self.daemon = False
            self.cancelled = False
            timers.append(self)

        def start(self):
            return None

        def cancel(self):
            self.cancelled = True

        def fire(self):
            if not self.cancelled:
                self.function(*self.args, **self.kwargs)

    monkeypatch.setattr("app.drama3_runtime.threading.Timer", ControlledTimer)
    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(4410, dtype=np.float32), 44100, subtype="PCM_16")
    idle_callbacks = []
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3",
                            on_idle_unload=idle_callbacks.append)
    options = drama3_options("Ty!", reference, "Próbka.", engine_id="drama3-q3")

    adapter.generate(**options)
    assert timers[-1].interval == 300
    assert processes[0].returncode is None

    timers[-1].fire()
    assert processes[0].returncode == 0
    assert idle_callbacks == [adapter]
    adapter.generate(**options)
    assert len(processes) == 2
    adapter.unload()


def test_catalog_exposes_both_pilot_variants_without_loading(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import server

    monkeypatch.setattr(server, "MODEL_ROOT", tmp_path / "models")
    response = TestClient(server.app).get("/api/local-models")
    assert response.status_code == 200
    models = {item["id"]: item for item in response.json()["models"]}
    assert models["drama3-q3"]["state"] == "missing"
    assert models["drama3-q4"]["path"].endswith("Q4_K_S.gguf")
    assert models["drama3-q3"]["loaded"] is False


def test_settings_api_rejects_unknown_fields():
    from fastapi.testclient import TestClient
    from app import server

    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})
    response = client.put("/api/drama3/settings", json={"command": "x"})
    assert response.status_code == 400


def test_hash_verification_can_be_cancelled(tmp_path):
    weights = tmp_path / "weights.gguf"
    weights.write_bytes(b"test weights")
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(RuntimeError, match="anulowana"):
        verify_drama3_file(weights, "q3", cancelled)
