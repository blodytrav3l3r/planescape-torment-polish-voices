import threading
import types

from app import server


def test_model_load_endpoint_enables_voxcpm_compile_optimization(monkeypatch, tmp_path):
    calls = []
    fake_torch = types.ModuleType("torch")
    fake_torch.cuda = types.SimpleNamespace(is_available=lambda: True, current_device=lambda: 0)
    fake_voxcpm = types.ModuleType("voxcpm")

    class FakeVoxCPM:
        @staticmethod
        def from_pretrained(*args, **kwargs):
            calls.append((args, kwargs))
            return types.SimpleNamespace(tts_model=types.SimpleNamespace(sample_rate=48000))

    class ImmediateThread:
        def __init__(self, target, **_kwargs):
            self.target = target

        def start(self):
            self.target()

    fake_voxcpm.VoxCPM = FakeVoxCPM
    monkeypatch.setitem(__import__("sys").modules, "torch", fake_torch)
    monkeypatch.setitem(__import__("sys").modules, "voxcpm", fake_voxcpm)
    monkeypatch.setattr(server.threading, "Thread", ImmediateThread)
    monkeypatch.setattr(server, "TTS_MODEL", None)
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "unloaded", "loaded_at": None, "device": None, "last_error": None})
    monkeypatch.setattr(server, "MODEL_LOCK", threading.Lock())
    monkeypatch.setattr(server, "_validated_hub_snapshot", lambda *_args: tmp_path / "snapshot")

    response = server.start_model_load()

    assert response == {"status": "loading"}
    assert len(calls) == 1
    assert calls[0][1]["optimize"] is True
    assert server.MODEL_STATUS["status"] == "loaded"


def test_polish_generation_instruction_prioritizes_verbatim_articulation(tmp_path):
    options = server.generation_options(
        "Nie odchodź, Dakkonie.",
        {"controls": {"inference_steps": 10, "retry_badcase_max_times": 3}},
        tmp_path / "reference.wav",
    )

    assert options["inference_timesteps"] == 10
    assert options["retry_badcase_max_times"] == 3
    assert "Read the Polish text clearly and exactly" in options["text"]
    assert "not English pronunciation patterns" in options["text"]


def test_preview_generation_uses_ten_steps_without_retry(tmp_path):
    options = server.generation_options(
        "Nie odchodź, Dakkonie.",
        {"controls": {"inference_steps": 10, "retry_badcase_max_times": 3}},
        tmp_path / "reference.wav",
        preview=True,
    )

    assert options["inference_timesteps"] == 10
    assert options["retry_badcase"] is False


def test_tts_text_removes_markup_and_simplifies_ellipsis_and_repeated_punctuation():
    source = r"Witaj, \*wędrowcze\*... Co?!"

    assert server.clean_tts_text(source) == "Witaj, wędrowcze. Co?"
    assert server.clean_tts_text("Wędrowcze... co teraz?") == "Wędrowcze, co teraz?"
    assert server.clean_tts_text("Czekaj---- tam!!") == "Czekaj— tam!"


def test_tts_text_preserves_canonical_unicode_and_spoken_punctuation():
    samples = (
        "Zażółć gęślą jaźń.",
        "Apostrof 'i' oraz (nawias).",
        "Cóż? Tak! Dobrze, dziękuję.",
    )

    assert [server.clean_tts_text(sample) for sample in samples] == list(samples)
    assert server.clean_tts_text("Cafe\u0301,  wędrowcze.") == "Café, wędrowcze."
    assert server.clean_tts_text("Zażółć\u00a0gęślą jaźń.") == "Zażółć gęślą jaźń."
    assert server.clean_tts_text("Witaj , świecie,, dobrze.") == "Witaj, świecie, dobrze."


def test_tts_text_drops_game_notes_and_editorial_annotations():
    source = 'To działa…\n\n^NNOTE: <PICKLOCKS> Otwórz zamek.^- [Tymczasowy tekst tłumacza]'

    assert server.clean_tts_text(source) == "To działa."


def test_generation_options_clean_only_the_tts_input(tmp_path):
    source = r'"Otwórz \*te drzwi\*... teraz!?!"'
    options = server.generation_options(source, {}, tmp_path / "reference.wav")

    assert source not in options["text"]
    assert "Otwórz te drzwi, teraz?" in options["text"]
