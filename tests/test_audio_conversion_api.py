import subprocess
import sys
import textwrap
import time

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from app import server


def test_large_resampled_ogg_conversion_does_not_crash_worker_process():
    script = textwrap.dedent(
        """
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import numpy as np
        import soundfile as sf
        from app.audio_storage import convert_audio_file

        with TemporaryDirectory() as folder:
            source = Path(folder) / "source.wav"
            destination = Path(folder) / "converted.ogg"
            frames = 48_000 * 24
            audio = np.sin(np.linspace(0, 100, frames, dtype=np.float32))
            sf.write(source, audio, 48_000, subtype="PCM_16")
            convert_audio_file(source, destination, {
                "format": "ogg",
                "quality": "balanced",
                "sample_rate": "22050",
            })
        """
    )

    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr or f"worker exited with {result.returncode}"


def test_audio_settings_endpoint_persists_valid_profile(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "STATE", {"selected_ids": [], "approved_ids": [], "voice_profiles": {}, "voice_samples": {}, "polish_text_overrides": {}, "excluded_strrefs": [], "included_strrefs": [], "tts_engine": "voxcpm2", "global_inference_steps": 30, "voice_quality_version": 7})

    response = TestClient(server.app, base_url="http://127.0.0.1:8765").put("/api/audio/settings", headers={"Origin": "http://127.0.0.1:8765"}, json={"format": "flac", "quality": "compact", "sample_rate": "22050"})

    assert response.status_code == 200
    assert response.json() == {"format": "flac", "quality": "compact", "sample_rate": "22050"}
    assert server.state_snapshot()["audio_output_profile"] == response.json()


def test_audio_conversion_creates_active_variant_without_deleting_source(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    line = server.LINE_BY_ID["dakkon-audio"]
    source = server.generated_path(line)
    source.parent.mkdir(parents=True)
    sf.write(source, np.sin(np.linspace(0, 20, 8000, dtype=np.float32)), 8000, subtype="PCM_16")
    monkeypatch.setattr(server, "STATE", {"selected_ids": [], "approved_ids": [line["id"]], "voice_profiles": {}, "voice_samples": {}, "polish_text_overrides": {}, "excluded_strrefs": [], "included_strrefs": []})

    response = TestClient(server.app, base_url="http://127.0.0.1:8765").post("/api/audio/conversions", headers={"Origin": "http://127.0.0.1:8765"}, json={
        "scope": "selected",
        "ids": [line["id"]],
        "profile": {"format": "ogg", "quality": "compact", "sample_rate": "source"},
        "mode": "variant",
    })

    assert response.status_code == 200
    job_id = response.json()["job_id"]
    deadline = time.time() + 5
    while time.time() < deadline:
        job = TestClient(server.app, base_url="http://127.0.0.1:8765").get(f"/api/audio/conversions/{job_id}").json()
        if job["state"] not in {"queued", "running", "cancelling"}:
            break
        time.sleep(0.01)

    assert job["state"] == "completed"
    assert source.is_file()
    active = server.active_generated_path(line)
    assert active.suffix == ".ogg"
    assert active.is_file()
    assert server.audio_ready_for_package(line, server.state_snapshot())


def test_audio_conversion_rejects_filesystem_paths_and_bad_profiles():
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.post("/api/audio/conversions", json={"scope": "selected", "ids": ["..\\outside"], "profile": {"format": "wav", "quality": "high", "sample_rate": "source"}})
    assert response.status_code == 400

    response = client.post("/api/audio/conversions", json={"scope": "project", "profile": {"format": "mp3", "quality": "high", "sample_rate": "source"}})
    assert response.status_code == 400


def test_replace_conversion_keeps_previous_audio_as_recoverable_variant(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    line = server.LINE_BY_ID["circlez-audio"]
    source = server.generated_path(line)
    source.parent.mkdir(parents=True)
    sf.write(source, np.sin(np.linspace(0, 20, 8000, dtype=np.float32)), 8000, subtype="PCM_16")
    original_size = source.stat().st_size

    response = TestClient(server.app, base_url="http://127.0.0.1:8765").post("/api/audio/conversions", headers={"Origin": "http://127.0.0.1:8765"}, json={
        "scope": "selected",
        "ids": [line["id"]],
        "profile": {"format": "ogg", "quality": "balanced", "sample_rate": "source"},
        "mode": "replace",
    })

    assert response.status_code == 200
    job_id = response.json()["job_id"]
    deadline = time.time() + 5
    while time.time() < deadline:
        job = TestClient(server.app, base_url="http://127.0.0.1:8765").get(f"/api/audio/conversions/{job_id}").json()
        if job["state"] not in {"queued", "running", "cancelling"}:
            break
        time.sleep(0.01)

    assert job["state"] == "completed"
    assert server.active_generated_path(line).suffix == ".ogg"
    previous = [variant for variant in server.audio_storage_variants(line) if variant["format"] == "wav"]
    assert previous and previous[0]["size_bytes"] == original_size
