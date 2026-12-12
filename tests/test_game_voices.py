"""Synthetic archives only. No recordings from the game are stored in tests."""

import io
import subprocess
import wave
from struct import pack

import pytest

from app import game_voices


@pytest.fixture
def game(tmp_path):
    lang = tmp_path / "lang/pl_PL"
    (lang / "data").mkdir(parents=True)
    name = b"data\\voice.bif\0"
    key = pack("<8sIIII", b"KEY V1  ", 1, 2, 24, 36 + len(name))
    index = pack("<IIHH", 0, 36, len(name), 0) + name
    resources = pack("<8sHI8sHI", b"TEST1", 4, 0, b"IGNORE", 2051, 1)
    (tmp_path / "chitin.key").write_bytes(key + index + resources)
    text = "Próba".encode()
    tlk = pack("<8sHII", b"TLK V1  ", 0, 1, 44)
    (lang / "dialog.tlk").write_bytes(tlk + pack("<H8s8xII", 3, b"test1", 0, len(text)) + text)
    acm = pack("<4sIHHH", b"\x97\x28\x03\x01", 2, 1, 22050, 134)
    wavc = pack("<8sIIIHHH2x", b"WAVCV1.0", 4, len(acm), 28, 1, 16, 22050) + acm
    bif = pack("<8sIII", b"BIFFV1  ", 1, 0, 20)
    (lang / "data/voice.bif").write_bytes(bif + pack("<IIIHH", 0, 36, len(wavc), 4, 0) + wavc)
    return tmp_path


def test_catalog_joins_only_polish_sounds_by_resref(game):
    assert game_voices.catalog(game) == [{"id": "TEST1", "text": "Próba"}]


def test_preview_is_mono_pcm_in_memory(game, monkeypatch):
    def decode(args, **kwargs):
        assert kwargs["input"].startswith(b"\x97\x28\x03\x01")
        return subprocess.CompletedProcess(args, 0, b"abcd", b"")

    monkeypatch.setattr(subprocess, "run", decode)
    audio = game_voices.wav(game, "TEST1")

    with wave.open(io.BytesIO(audio)) as stream:
        assert stream.getparams()[:4] == (1, 2, 22050, 2)
        assert stream.readframes(2) == b"abcd"
    assert not list(game.rglob("*.wav"))


@pytest.mark.parametrize("name", ["../TEST1", "IGNORE", "MISSING", ""])
def test_rejects_non_audio_or_unknown_resources(game, name):
    with pytest.raises(ValueError):
        game_voices.wav(game, name)


def test_reports_corrupt_archive(game):
    (game / "lang/pl_PL/data/voice.bif").write_bytes(b"bad")
    with pytest.raises(ValueError):
        game_voices.wav(game, "TEST1")


def test_reports_missing_decoder(game, monkeypatch):
    def unavailable(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess, "run", unavailable)
    with pytest.raises(RuntimeError, match="FFmpeg"):
        game_voices.wav(game, "TEST1")

def test_retries_incomplete_acm_block_with_padding(game, monkeypatch):
    def decode(args, **kwargs):
        raw = kwargs["input"]
        return subprocess.CompletedProcess(args, 0, b"abcd" if len(raw) > 14 else b"ab", b"")

    monkeypatch.setattr(subprocess, "run", decode)
    assert game_voices.wav(game, "TEST1").endswith(b"abcd")

def test_duration_uses_wavc_header_without_decoding(game):
    from app.game_voice_library import durations

    assert durations(game) == {"TEST1": 0.0}
    path = game / "lang/pl_PL/data/voice.bif"
    blob = path.read_bytes()
    path.write_bytes(blob[:44] + pack("<I", 44100 * 5) + blob[48:] + b"x")
    assert durations(game) == {"TEST1": 5.0}
