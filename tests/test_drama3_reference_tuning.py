import numpy as np
import pytest

from app.drama3_reference import normalize_reference_tuning, tune_reference


def test_reference_tuning_preserves_duration_and_source():
    rate = 22050
    source = np.sin(2 * np.pi * 220 * np.arange(rate) / rate).astype("float32") * 0.2
    original = source.copy()
    tuned = tune_reference(source, rate, {"pitch": 2, "volume": -6})
    assert len(tuned) == len(source)
    np.testing.assert_array_equal(source, original)
    peak = np.argmax(abs(np.fft.rfft(tuned))) * rate / len(tuned)
    assert abs(peak - 220 * 2 ** (2 / 12)) < 5


def test_reference_tuning_rejects_out_of_range():
    with pytest.raises(ValueError):
        normalize_reference_tuning({"pitch": 20})
    with pytest.raises(ValueError):
        normalize_reference_tuning({"unexpected": 1})
    for key in ("formant", "sibilance", "compression", "reverb", "gate"):
        with pytest.raises(ValueError):
            normalize_reference_tuning({key: 101})


@pytest.mark.parametrize("setting,value", [
    ("formant", 3), ("sibilance", 100), ("compression", 100), ("reverb", 30), ("gate", 100),
])
def test_new_reference_effects_are_available_and_keep_audio_length(setting, value):
    rate = 22050
    random = np.random.default_rng(42)
    source = (random.normal(0, .08, rate * 2)).astype("float32")
    tuned = tune_reference(source, rate, {setting: value})
    assert len(tuned) == len(source)
    assert np.isfinite(tuned).all()
    assert not np.allclose(tuned, source)


def test_reference_tuning_api_saves_per_character_and_rejects_invalid_values():
    from fastapi.testclient import TestClient
    from app import server

    client = TestClient(server.app, base_url="http://127.0.0.1:8765",
                        headers={"Origin": "http://127.0.0.1:8765"})
    path = "/api/voices/narrator/drama3-reference-tuning"
    previous = client.get(path).json()
    try:
        assert client.put(path, json={"pitch": 2, "warmth": 3}).status_code == 200
        assert client.get(path).json()["pitch"] == 2
        assert client.put(path, json={"denoise": 101}).status_code == 400
        assert client.get(path).json()["pitch"] == 2
        assert client.get("/api/voices/not-a-character/drama3-reference-tuning").status_code == 404
    finally:
        client.put(path, json=previous)


def test_reference_preview_rejects_overlapping_dsp_requests(monkeypatch, tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from fastapi.testclient import TestClient
    from app import server

    client = TestClient(server.app, base_url="http://127.0.0.1:8765",
                        headers={"Origin": "http://127.0.0.1:8765"})
    reference = tmp_path / "reference.wav"
    import soundfile as sf
    sf.write(reference, np.zeros(24000, dtype=np.float32), 24000)
    monkeypatch.setattr(server, "profile_reference", lambda speaker_id, state: ({"kind": "upload"}, reference, ""))
    started = Event()
    release = Event()

    def slow_preview(path, tuning):
        started.set()
        assert release.wait(5)
        return np.zeros(24000, dtype=np.float32), 24000

    monkeypatch.setattr(server, "read_tuned_reference", slow_preview)
    url = "/api/voices/narrator/drama3-reference-tuning/preview"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(client.post, url, json={})
        assert started.wait(2)
        second = pool.submit(client.post, url, json={})
        try:
            second_response = second.result(timeout=1)
        finally:
            release.set()
        first_response = first.result(timeout=5)

    assert second_response.status_code == 409
    assert first_response.status_code == 200
