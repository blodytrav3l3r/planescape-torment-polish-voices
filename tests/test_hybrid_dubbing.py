import io
import json
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
import soundfile as sf
import pytest
from fastapi.testclient import TestClient

from app import server
from app.asr_runtime import AsrModelRuntime
from app.hybrid_dubbing import LocalWhisperTranscriber, compose_candidate_wav, model_directory_status, propose_hybrid_segments, read_transcriptions, segments_match_target, validate_hybrid_segments


def _mock_asr_dependencies(monkeypatch):
    monkeypatch.setattr("app.asr_runtime.importlib.util.find_spec", lambda _name: object())


def test_whisper_controls_have_a_dedicated_statistics_section():
    html = (Path(__file__).parents[1] / "web" / "index.html").read_text(encoding="utf-8")

    class ModelPanelParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.model_depth = 0
            self.model_ids = set()
            self.stats_group_found = False
            self.header_contains_model = False
            self.in_studio_header = False

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if tag == "header" and "hybrid-studio-header" in attributes.get("class", ""):
                self.in_studio_header = True
            if tag == "section" and attributes.get("id") == "hybridModelSection":
                self.model_depth = 1
            elif tag == "section" and self.model_depth:
                self.model_depth += 1
            if self.in_studio_header and attributes.get("id") == "hybridModelSection":
                self.header_contains_model = True
            if self.model_depth:
                if attributes.get("id"):
                    self.model_ids.add(attributes["id"])
                if "hybrid-model-stat-grid" in attributes.get("class", ""):
                    self.stats_group_found = attributes.get("role") == "group" and bool(attributes.get("aria-label"))

        def handle_endtag(self, tag):
            if tag == "header" and self.in_studio_header:
                self.in_studio_header = False
            if tag == "section" and self.model_depth:
                self.model_depth -= 1

    parser = ModelPanelParser()
    parser.feed(html)

    assert not parser.header_contains_model
    assert parser.stats_group_found
    assert {"hybridModelSection", "hybridModelState", "hybridModelDevice", "hybridModelRevision", "hybridModelSize", "hybridModelDisk"} <= parser.model_ids


def test_asr_runtime_reports_missing_model_and_starts_explicit_install(tmp_path, monkeypatch):
    _mock_asr_dependencies(monkeypatch)
    runtime = AsrModelRuntime(tmp_path / "whisper", download_fn=lambda path, progress, cancelled: progress({"downloaded_bytes": 100, "total_bytes": 100, "percent": 100}))

    assert runtime.status()["state"] == "missing"
    result = runtime.start_download()
    runtime.wait_for_idle()

    assert result["accepted"] is True
    assert runtime.status()["state"] == "error"
    assert "brakuje wymaganych plików modelu" in runtime.status()["error"]


def test_asr_runtime_download_can_be_cancelled_before_worker_starts(tmp_path, monkeypatch):
    import threading

    _mock_asr_dependencies(monkeypatch)
    started = threading.Event()
    release = threading.Event()

    def download(path, progress, cancelled):
        started.set()
        release.wait(2)
        if cancelled.is_set():
            raise RuntimeError("Pobieranie anulowane.")

    runtime = AsrModelRuntime(tmp_path / "whisper", download_fn=download)
    assert runtime.start_download()["accepted"] is True
    assert started.wait(1)
    assert runtime.cancel_download()["accepted"] is True
    release.set()
    runtime.wait_for_idle()

    assert runtime.status()["state"] == "cancelled"


def test_asr_runtime_installs_only_to_model_directory_and_reports_ready(tmp_path, monkeypatch):
    _mock_asr_dependencies(monkeypatch)
    model_path = tmp_path / "asr" / "whisper"

    def download(path, progress, cancelled):
        path.mkdir(parents=True, exist_ok=True)
        for filename in ("config.json", "generation_config.json", "preprocessor_config.json", "tokenizer.json", "model.safetensors"):
            (path / filename).write_text("{}", encoding="utf-8")
        progress({"downloaded_bytes": 100, "total_bytes": 100, "percent": 100, "current_file": "Model gotowy"})

    runtime = AsrModelRuntime(model_path, download_fn=download)

    assert runtime.start_download()["accepted"] is True
    runtime.wait_for_idle()

    status = runtime.status()
    assert status["state"] == "downloaded"
    assert status["ready"] is True
    assert status["progress"]["percent"] == 100


def test_asr_runtime_loads_and_unloads_model_on_request(tmp_path, monkeypatch):
    _mock_asr_dependencies(monkeypatch)
    model_path = tmp_path / "whisper"
    model_path.mkdir()
    for filename in ("config.json", "generation_config.json", "preprocessor_config.json", "tokenizer.json", "model.safetensors"):
        (model_path / filename).write_text("{}", encoding="utf-8")

    class FakeTranscriber:
        def __init__(self, _):
            self._pipeline = None
            self._torch_module = None
            self.closed = False

        def load(self):
            self._pipeline = object()

        def close(self):
            self._pipeline = None
            self.closed = True

    runtime = AsrModelRuntime(model_path, transcriber_factory=FakeTranscriber)

    assert runtime.start_load()["accepted"] is True
    runtime.wait_for_idle()
    assert runtime.status()["state"] == "loaded"
    assert runtime.unload()["accepted"] is True
    runtime.wait_for_idle()
    assert runtime.status()["state"] == "downloaded"


def test_asr_runtime_rejects_unload_while_transcription_is_running(tmp_path):
    import threading

    model_path = tmp_path / "whisper"
    model_path.mkdir()
    for filename in ("config.json", "generation_config.json", "preprocessor_config.json", "tokenizer.json", "model.safetensors"):
        (model_path / filename).write_text("{}", encoding="utf-8")
    started = threading.Event()
    release = threading.Event()

    class BlockingTranscriber:
        def __init__(self, _):
            self._pipeline = None
            self._torch_module = None

        def load(self):
            self._pipeline = object()

        def transcribe(self, *_args, **_kwargs):
            started.set()
            release.wait(2)
            return {"text": "ok", "words": [], "language": "pl", "timestamp_method": "test"}

        def close(self):
            self._pipeline = None

    runtime = AsrModelRuntime(model_path, transcriber_factory=BlockingTranscriber)
    worker = threading.Thread(target=runtime.transcribe, args=(b"audio",))
    worker.start()
    assert started.wait(1)

    assert runtime.status()["state"] == "transcribing"
    assert runtime.unload()["accepted"] is False
    release.set()
    worker.join(2)

    assert runtime.status()["state"] == "loaded"
    assert runtime.unload()["accepted"] is True
    runtime.wait_for_idle()
    assert runtime.status()["state"] == "downloaded"


def test_proposal_preserves_exactly_matching_spoken_words_and_marks_missing_words_for_ai():
    result = propose_hybrid_segments(
        "„To jest teraz ważne.”",
        [
            {"text": "To", "start": 0.1, "end": 0.3},
            {"text": "jest", "start": 0.31, "end": 0.5},
            {"text": "bardzo", "start": 0.51, "end": 0.8},
            {"text": "ważne", "start": 0.81, "end": 1.2},
        ],
        speaker_id="ignus",
    )

    assert [segment["source"] for segment in result["segments"]] == ["game", "ai", "game"]
    assert result["segments"][0] == {
        "source": "game", "text": "To jest", "start": 0.1, "end": 0.5,
        "speaker_id": "ignus", "role": "character",
    }
    assert result["segments"][1]["text"] == "teraz"
    assert result["segments"][2]["text"] == "ważne."
    assert result["match_ratio"] == 3 / 4


def test_proposal_ignores_punctuation_and_is_case_insensitive_but_not_accent_insensitive():
    result = propose_hybrid_segments(
        "ŁĄKA, potem łódź.",
        [
            {"text": "łąka", "start": 0.0, "end": 0.4},
            {"text": "potem", "start": 0.5, "end": 0.9},
            {"text": "lodz", "start": 1.0, "end": 1.4},
        ],
        speaker_id="able",
    )

    assert [segment["source"] for segment in result["segments"]] == ["game", "ai"]
    assert result["segments"][0]["text"] == "ŁĄKA, potem"
    assert result["segments"][1]["text"] == "łódź."


def test_unquoted_narration_uses_narrator_profile():
    result = propose_hybrid_segments(
        "To jest narracja.",
        [{"text": "To", "start": 0.0, "end": 0.2}],
        speaker_id="ignus",
    )

    assert result["segments"][0]["role"] == "narrator"
    assert result["segments"][0]["speaker_id"] == "narrator"


def test_model_directory_requires_safe_local_safetensors_and_valid_shards(tmp_path):
    for filename in ("config.json", "generation_config.json", "preprocessor_config.json", "tokenizer.json"):
        (tmp_path / filename).write_text("{}", encoding="utf-8")
    (tmp_path / "model.safetensors.index.json").write_text(json.dumps({"weight_map": {"x": "weights-00001.safetensors"}}), encoding="utf-8")

    assert not model_directory_status(tmp_path)["ready"]
    (tmp_path / "weights-00001.safetensors").write_bytes(b"mock")

    assert model_directory_status(tmp_path)["ready"]

    (tmp_path / "model.safetensors.index.json").write_text(json.dumps({"weight_map": {"x": "../private.safetensors"}}), encoding="utf-8")
    assert not model_directory_status(tmp_path)["ready"]


def test_corrupt_local_transcription_file_fails_closed(tmp_path):
    record_path = tmp_path / "hybrid.json"
    record_path.write_text("{broken", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Nie można bezpiecznie wczytać"):
        read_transcriptions(record_path)


def test_local_transcriber_uses_polish_word_timestamps_without_downloading(tmp_path):
    for filename in ("config.json", "generation_config.json", "preprocessor_config.json", "tokenizer.json", "model.safetensors"):
        (tmp_path / filename).write_text("{}", encoding="utf-8")
    source_buffer = io.BytesIO()
    sf.write(source_buffer, np.zeros(22050, dtype=np.float32), 22050, format="WAV")
    calls = []
    progress = []

    def factory(model_path):
        assert model_path == tmp_path.resolve()

        def fake_pipeline(audio, **options):
            calls.append((audio, options))
            return {"text": "zostań tutaj", "chunks": [{"text": "zostań", "timestamp": (0.1, 0.5)}, {"text": "tutaj", "timestamp": (0.51, 0.8)}]}

        return fake_pipeline

    result = LocalWhisperTranscriber(tmp_path, factory).transcribe(source_buffer.getvalue(), progress.append)

    assert result["language"] == "pl"
    assert result["words"][0]["start"] == 0.1
    assert calls[0][1]["generate_kwargs"] == {"language": "polish", "task": "transcribe"}
    assert progress == ["loading_model", "recognizing"]


def test_transcription_save_requires_known_game_line_and_explicit_review(monkeypatch, tmp_path):
    line = next(item for item in server.LINES if item["strref"] == 4001)
    monkeypatch.setattr(server, "ORIGINAL_SOUNDS", {**server.ORIGINAL_SOUNDS, line["strref"]: "TEST_AUDIO"})
    monkeypatch.setattr(server, "HYBRID_RECORDS_PATH", tmp_path / "hybrid.json")
    target_text = server.effective_polish_text(line, server.state_snapshot())
    server.hybrid_dubbing.write_transcriptions(server.HYBRID_RECORDS_PATH, {
        "schema_version": 1,
        "items": {line["id"]: {
            "state": "needs_review", "target_sha256": server.text_hash(target_text), "duration": 2.0,
            "transcript": "Mówię wyraźnie.", "segments": [],
        }},
    })
    payload = {
        "transcript": "Mówię wyraźnie.", "confirm_segments": True,
        "segments": [{"source": "game", "text": "Mówię wyraźnie, aby przetestować próbkę głosu.", "start": 0.1, "end": 0.8, "speaker_id": line["speaker_id"], "role": "character"}],
    }

    with pytest.raises(server.HTTPException) as error:
        server.save_game_dubbing_transcription("unknown", payload)
    assert error.value.status_code == 404

    with pytest.raises(server.HTTPException) as error:
        server.save_game_dubbing_transcription(line["id"], payload)
    assert error.value.status_code == 409

    payload["segments"] = [
        {"source": "game", "text": "Mówię wyraźnie, aby przetestować", "start": 0.1, "end": 0.6, "speaker_id": line["speaker_id"], "role": "character"},
        {"source": "ai", "text": "próbkę głosu.", "start": None, "end": None, "speaker_id": line["speaker_id"], "role": "character"},
    ]
    payload["acknowledge_unmatched_source_words"] = True
    saved = server.save_game_dubbing_transcription(line["id"], payload)
    assert saved["state"] == "ready"
    assert saved["segments"][1]["source"] == "ai"


def test_deleting_previous_candidate_does_not_confirm_unreviewed_segmentation(monkeypatch, tmp_path):
    line = next(item for item in server.LINES if item["strref"] == 4001)
    monkeypatch.setattr(server, "ORIGINAL_SOUNDS", {**server.ORIGINAL_SOUNDS, line["strref"]: "TEST_AUDIO"})
    monkeypatch.setattr(server, "HYBRID_RECORDS_PATH", tmp_path / "hybrid.json")
    monkeypatch.setattr(server, "HYBRID_CANDIDATE_DIR", tmp_path / "candidates")
    monkeypatch.setattr(server, "HYBRID_DUBBING_JOBS", {})
    candidate_id = "a" * 32
    candidate_dir = tmp_path / "candidates" / line["id"]
    candidate_dir.mkdir(parents=True)
    (candidate_dir / f"{candidate_id}.wav").write_bytes(b"mock")
    server.hybrid_dubbing.write_transcriptions(server.HYBRID_RECORDS_PATH, {
        "schema_version": 1,
        "items": {line["id"]: {
            "state": "needs_review", "candidate_id": candidate_id,
            "duration": 2.0, "target_sha256": server.text_hash(server.effective_polish_text(line, server.state_snapshot())),
            "segments": [{"source": "ai", "text": "próbkę", "start": None, "end": None, "speaker_id": line["speaker_id"], "role": "character"}],
        }},
    })

    result = server.delete_game_dubbing_candidate(line["id"])

    assert result["state"] == "needs_review"
    assert result["candidate_id"] is None
    assert not (candidate_dir / f"{candidate_id}.wav").exists()


def test_candidate_directory_rejects_path_escape(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "HYBRID_CANDIDATE_DIR", tmp_path / "candidates")

    with pytest.raises(ValueError, match="Nieprawidłowy katalog"):
        server._hybrid_candidate_directory("..\\..\\outside")


def test_game_dubbing_api_reports_local_model_and_refuses_missing_model_without_network(monkeypatch, tmp_path):
    line = next(item for item in server.LINES if item["strref"] == 4001)
    monkeypatch.setattr(server, "ORIGINAL_SOUNDS", {**server.ORIGINAL_SOUNDS, line["strref"]: "TEST_AUDIO"})
    monkeypatch.setattr(server, "HYBRID_ASR_MODEL_PATH", tmp_path / "model-missing")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    status = client.get("/api/game-dubbing/status")
    response = client.post(f"/api/game-dubbing/{line['id']}/transcribe")

    assert status.status_code == 200
    assert status.json()["offline"] is True
    assert status.json()["asr_model"]["ready"] is False
    assert response.status_code == 409
    assert str(tmp_path / "model-missing") in response.json()["detail"]


def test_segment_validation_rejects_out_of_range_game_audio_and_empty_ai_text():
    valid = [
        {"source": "game", "text": "zostań", "start": 0.2, "end": 0.8, "speaker_id": "ignus", "role": "character"},
        {"source": "ai", "text": "tutaj", "start": None, "end": None, "speaker_id": "ignus", "role": "character"},
    ]
    assert validate_hybrid_segments(valid, duration=2.0) == valid

    invalid_game = [{**valid[0], "end": 2.1}]
    assert validate_hybrid_segments(invalid_game, duration=2.0) is None
    invalid_ai = [{**valid[1], "text": "   "}]
    assert validate_hybrid_segments(invalid_ai, duration=2.0) is None
    assert validate_hybrid_segments([valid[1]] * 41, duration=2.0) is None
    assert not segments_match_target([valid[1]], "zostań tutaj")
    assert segments_match_target([
        {**valid[0], "text": "zostań"}, {**valid[1], "text": "tutaj"},
    ], "Zostań tutaj.")


def test_composition_keeps_selected_source_frames_and_inserts_only_requested_ai_audio():
    original = np.linspace(-0.5, 0.5, 22050, dtype=np.float32)
    source_buffer = io.BytesIO()
    sf.write(source_buffer, original, 22050, format="WAV", subtype="PCM_16")
    segments = [
        {"source": "game", "start": 0.2, "end": 0.4},
        {"source": "ai"},
        {"source": "game", "start": 0.6, "end": 0.8},
    ]
    generated = {1: (np.ones(2205, dtype=np.float32) * 0.25, 22050)}

    result, rate = sf.read(io.BytesIO(compose_candidate_wav(source_buffer.getvalue(), segments, generated)), dtype="float32")

    assert rate == 22050
    assert np.allclose(result[:4410], original[4410:8820], atol=2 / 32768)
    assert np.allclose(result[4410 + 1764:4410 + 1764 + 2205], 0.25, atol=2 / 32768)


def test_composition_rejects_candidate_over_two_minutes():
    source_buffer = io.BytesIO()
    sf.write(source_buffer, np.zeros(22050, dtype=np.float32), 22050, format="WAV")
    segments = [{"source": "ai"}]

    with pytest.raises(ValueError, match="120 sekund"):
        compose_candidate_wav(source_buffer.getvalue(), segments, {0: (np.zeros(22050 * 121, dtype=np.float32), 22050)})
