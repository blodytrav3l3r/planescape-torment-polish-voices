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
