import io
import threading

import numpy as np
import pytest
import soundfile as sf

from app.omnivoice_runtime import OmniVoiceAdapter
from app.omnivoice_runtime import OmniVoiceWorker


class FakeWorker:
    def __init__(self):
        buffer = io.BytesIO()
        sf.write(buffer, np.asarray([0.1, -0.1] * 1200, dtype=np.float32), 24000, format="WAV")
        self.payload = buffer.getvalue()
        self.options = None
        self.token_text = None

    def generate(self, cancel_event=None, **options):
        self.options = options
        return self.payload

    def close(self):
        return None

    def count_tokens(self, text):
        self.token_text = text
        return 17


def test_adapter_converts_worker_wav_to_pipeline_waveform():
    worker = FakeWorker()
    adapter = OmniVoiceAdapter(worker)

    waveform = adapter.generate(text="Przykładowy tekst", language="pl")

    assert adapter.sample_rate == 24000
    assert waveform.ndim == 1
    assert waveform.size == 2400
    assert worker.options["text"] == "Przykładowy tekst"


def test_adapter_rejects_empty_reference_transcript(tmp_path):
    adapter = OmniVoiceAdapter(FakeWorker())

    with pytest.raises(ValueError, match="zatwierdzonej transkrypcji"):
        adapter.prepare_voice(tmp_path / "sample.wav", "  ", "pl")


def test_adapter_uses_model_tokenizer_for_token_count():
    worker = FakeWorker()
    adapter = OmniVoiceAdapter(worker)

    token_count = adapter.count_tokens("Cześć, świecie!")

    assert token_count == 17
    assert worker.token_text == "Cześć, świecie!"


class BlockingPipe:
    def __init__(self):
        self.stopped = threading.Event()

    def write(self, value):
        return len(value)

    def flush(self):
        return None

    def readline(self):
        self.stopped.wait()
        return ""


class BlockingProcess:
    def __init__(self):
        self.stdin = BlockingPipe()
        self.stdout = BlockingPipe()
        self.killed = False

    def poll(self):
        return -9 if self.killed else None

    def kill(self):
        self.killed = True
        self.stdout.stopped.set()

    def wait(self, timeout=None):
        return -9


def test_worker_stops_unresponsive_process_after_request_timeout(tmp_path):
    worker = OmniVoiceWorker(tmp_path, tmp_path / "model", tmp_path / "python.exe")
    process = BlockingProcess()
    worker.process = process
    worker.REQUEST_TIMEOUT_SECONDS = 0.02

    with pytest.raises(TimeoutError, match="10 minut"):
        worker._request({"operation": "generate"})

    assert process.killed is True
    assert worker.process is None


def test_worker_and_adapter_report_worker_process_state(tmp_path):
    worker = OmniVoiceWorker(tmp_path, tmp_path / "model", tmp_path / "python.exe")
    process = BlockingProcess()
    worker.process = process
    adapter = OmniVoiceAdapter(worker)

    assert worker.loaded is True
    assert adapter.loaded is True
    process.kill()
    assert worker.loaded is False
    assert adapter.loaded is False


def test_worker_terminates_active_generation_when_cancelled(tmp_path):
    worker = OmniVoiceWorker(tmp_path, tmp_path / "model", tmp_path / "python.exe")
    process = BlockingProcess()
    worker.process = process
    cancelled = threading.Event()
    cancelled.set()

    with pytest.raises(RuntimeError, match="anulowano"):
        worker._request({"operation": "generate"}, cancel_event=cancelled)

    assert process.killed is True
    assert worker.process is None
