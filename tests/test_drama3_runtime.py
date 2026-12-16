from pathlib import Path

import pytest

from app.drama3_runtime import drama3_options, drama3_model_path, DRAMA3_VARIANTS, normalize_drama3_settings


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


def test_reference_and_sampling_are_sent_without_vox_instructions(tmp_path):
    reference = tmp_path / 'voice.wav'
    reference.write_bytes(b'wave')
    options = drama3_options('Ty! Cóż?', reference, 'Próbka głosu.')
    assert options['text'] == 'Ty! Cóż?'
    assert options['reference_text'] == 'Próbka głosu.'
    assert options['voice_ref'] == str(reference.resolve())
    assert options['options']['top_k'] == 4097


def test_missing_transcript_and_unknown_variant_are_rejected(tmp_path):
    with pytest.raises(ValueError):
        drama3_options('Cześć', tmp_path / 'voice.wav', '')
    with pytest.raises(ValueError):
        drama3_model_path(tmp_path, '../outside')
    assert drama3_model_path(tmp_path, 'q3').name == DRAMA3_VARIANTS['q3']['filename']


def test_settings_reject_invalid_context_and_unknown_options():
    with pytest.raises(ValueError):
        normalize_drama3_settings({"context_length": 512, "max_tokens": 1024})
    with pytest.raises(ValueError):
        normalize_drama3_settings({"command": "anything"})
    assert normalize_drama3_settings({"cpu_expert_layers": 12})["cpu_expert_layers"] == 12


def test_cli_adapter_passes_reference_and_seed_and_reads_audio(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf
    from app.drama3_runtime import Drama3Adapter

    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(4410), 44100, subtype="PCM_16")
    commands = []

    class Process:
        returncode = 0

        def __init__(self, command, **kwargs):
            commands.append(command)
            sf.write(command[command.index("--out") + 1], np.zeros(4410), 44100)

        def poll(self):
            return 0

    monkeypatch.setattr("app.drama3_runtime.subprocess.Popen", Process)
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3")
    options = drama3_options("Ty!", reference, "Próbka.")
    audio = adapter.generate(**options)
    assert len(audio) == 4410
    assert commands[0][commands[0].index("--voice-ref") + 1] == str(reference.resolve())
    assert "reference_text=Próbka." in commands[0]
    assert commands[0][commands[0].index("--seed") + 1] == "123"
    assert "fish_drama3.cpu_expert_layers=4" in commands[0]
    assert "fish_drama3.context_length=2048" in commands[0]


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
    import threading
    from app.drama3_runtime import verify_drama3_file

    weights = tmp_path / "weights.gguf"
    weights.write_bytes(b"test weights")
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(RuntimeError, match="anulowana"):
        verify_drama3_file(weights, "q3", cancelled)


def test_cli_rejects_audio_stopped_at_frame_limit(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf
    from app.drama3_runtime import Drama3Adapter

    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(4410), 44100, subtype="PCM_16")

    class Process:
        returncode = 0

        def __init__(self, command, **kwargs):
            kwargs["stdout"].write(b"[fish_drama3] max_tokens reached; audio may be incomplete\n")
            sf.write(command[command.index("--out") + 1], np.zeros(4410), 44100)

        def poll(self):
            return 0

    monkeypatch.setattr("app.drama3_runtime.subprocess.Popen", Process)
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3")
    with pytest.raises(RuntimeError, match="limit ramek"):
        adapter.generate(**drama3_options("Ty!", reference, "Próbka."))


def test_cli_retries_with_larger_context_on_capacity_error(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf
    from app.drama3_runtime import Drama3Adapter

    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(4410), 44100, subtype="PCM_16")
    contexts = []

    class Process:
        def __init__(self, command, **kwargs):
            contexts.append(next(arg for arg in command if arg.startswith("fish_drama3.context_length=")))
            self.returncode = 1 if len(contexts) == 1 else 0
            if self.returncode:
                kwargs["stdout"].write(b"prompt plus max_tokens exceeds fish_drama3.context_length")
            else:
                sf.write(command[command.index("--out") + 1], np.zeros(4410), 44100)

        def poll(self):
            return self.returncode

    monkeypatch.setattr("app.drama3_runtime.subprocess.Popen", Process)
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3")
    assert len(adapter.generate(**drama3_options("Ty!", reference, "Próbka."))) == 4410
    assert contexts == ["fish_drama3.context_length=2048", "fish_drama3.context_length=4096"]


def test_cli_converts_ogg_reference_with_wav_extension(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf
    from app.drama3_runtime import Drama3Adapter

    reference = tmp_path / "reference.wav"
    sf.write(reference, np.zeros(4800), 24000, format="OGG", subtype="VORBIS")
    observed = []

    class Process:
        returncode = 0

        def __init__(self, command, **kwargs):
            converted = Path(command[command.index("--voice-ref") + 1])
            observed.append((converted != reference, sf.info(converted)))
            sf.write(command[command.index("--out") + 1], np.zeros(4410), 44100)

        def poll(self):
            return 0

    monkeypatch.setattr("app.drama3_runtime.subprocess.Popen", Process)
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q3")
    adapter.generate(**drama3_options("Ty!", reference, "Próbka."))
    assert observed[0][0]
    assert observed[0][1].format == "WAV"
    assert observed[0][1].samplerate == 44100

def test_cli_retries_codec_oom_with_chunked_reference_encoder(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf
    from app.drama3_runtime import Drama3Adapter

    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(44100 * 4), 44100, subtype="PCM_16")
    commands = []

    class Process:
        def __init__(self, command, **kwargs):
            commands.append(command)
            if len(commands) == 1:
                self.returncode = 1
                kwargs["stdout"].write(
                    b"ggml_cuda_init: cudaMalloc failed: out of memory\\n"
                    b"failed to allocate Fish DAC codec encode graph"
                )
            else:
                self.returncode = 0
                sf.write(command[command.index("--out") + 1], np.zeros(4410), 44100)

        def poll(self):
            return self.returncode

    monkeypatch.setattr("app.drama3_runtime.subprocess.Popen", Process)
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q4")

    audio = adapter.generate(**drama3_options("Ty!", reference, "Próbka."))

    assert len(audio) == 4410
    assert len(commands) == 2
    assert "fish_drama3.codec_encoder_chunk_samples=65536" not in commands[0]
    assert "fish_drama3.codec_encoder_chunk_samples=65536" in commands[1]
    assert "fish_drama3.cpu_expert_layers=4" in commands[1]


def test_cli_codec_oom_retry_is_bounded_and_actionable(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf
    from app.drama3_runtime import Drama3Adapter

    reference = tmp_path / "voice.wav"
    sf.write(reference, np.zeros(44100 * 4), 44100, subtype="PCM_16")
    commands = []

    class Process:
        returncode = 1

        def __init__(self, command, **kwargs):
            commands.append(command)
            kwargs["stdout"].write(
                b"ggml_cuda_init: cudaMalloc failed: out of memory\\n"
                b"failed to allocate Fish DAC codec encode graph"
            )

        def poll(self):
            return self.returncode

    monkeypatch.setattr("app.drama3_runtime.subprocess.Popen", Process)
    adapter = Drama3Adapter(tmp_path, tmp_path / "model.gguf", "drama3-q4")

    with pytest.raises(RuntimeError, match="zabrakło pamięci GPU.*krótszej próbki Hi"):
        adapter.generate(**drama3_options("Ty!", reference, "Próbka."))

    assert len(commands) == 2
    assert "fish_drama3.codec_encoder_chunk_samples=65536" in commands[1]
