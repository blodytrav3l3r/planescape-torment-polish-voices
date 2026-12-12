import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import server


class FakeVoxCPM:
    engine_id = "voxcpm2"
    sample_rate = 24000

    def __init__(self):
        self.options = None

    def generate(self, **options):
        self.options = options
        return np.ones(12000, dtype=np.float32)


def test_voice_design_creates_unreferenced_candidate_without_mutating_profile_or_engine(monkeypatch, tmp_path):
    sample_model = FakeVoxCPM()
    controls = {"inference_steps": 18, "cfg_value": 1.6, "normalize": True}
    initial_state = {
        "selected_ids": [],
        "approved_ids": [],
        "voice_profiles": {"dakkon": {"kind": "missing", "transcript": "", "controls": controls}},
        "voice_samples": {},
        "polish_text_overrides": {},
        "excluded_strrefs": [],
        "included_strrefs": [],
        "replace_original_strrefs": [],
        "tts_engine": "reverb",
        "global_inference_steps": 30,
        "voice_quality_version": server.VOICE_QUALITY_VERSION,
        "audio_output_profile": server.DEFAULT_AUDIO_OUTPUT_PROFILE,
    }
    monkeypatch.setattr(server, "STATE", initial_state)
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "samples")
    monkeypatch.setattr(server, "RUNTIME_STATS_PATH", tmp_path / "runtime.json")
    monkeypatch.setattr(server, "TTS_MODEL", None)
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "unloaded", "engine_id": "reverb", "loaded_at": None, "device": None, "last_error": None})
    monkeypatch.setattr(server, "load_voxcpm", lambda: sample_model)

    response = TestClient(server.app, base_url="http://127.0.0.1:8765").post(
        "/api/voices/dakkon/samples/design",
        headers={"Origin": "http://127.0.0.1:8765"},
        json={"description": "A calm, low-pitched male voice", "text": "Przed tobą stoi Dakkon."},
    )

    assert response.status_code == 200
    assert sample_model.options["text"] == "(A calm, low-pitched male voice)Przed tobą stoi Dakkon."
    assert "reference_wav_path" not in sample_model.options
    assert sample_model.options["inference_timesteps"] == 18
    assert sample_model.options["cfg_value"] == 1.6
    assert sample_model.options["normalize"] is True
    assert response.json()["origin"] == "voice-design"
    assert response.json()["transcript_verified"] is False
    assert server.state_snapshot()["voice_profiles"]["dakkon"]["controls"] == controls
    assert server.state_snapshot()["tts_engine"] == "reverb"
    assert server.valid_persisted_state_shape(server.state_snapshot())
    assert server.MODEL_STATUS["status"] == "unloaded"
    assert server.MODEL_STATUS["engine_id"] == "reverb"


def test_voice_design_transcript_must_be_confirmed_before_reverb_activation(monkeypatch, tmp_path):
    sample_id = "voice-design-sample"
    sample_path = tmp_path / "samples" / "dakkon" / f"{sample_id}.wav"
    sample_path.parent.mkdir(parents=True)
    sample_path.write_bytes(b"wav bytes")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "samples")
    monkeypatch.setattr(server, "VOICE_DIR", tmp_path / "voices")
    monkeypatch.setattr(server, "STATE", {
        "selected_ids": [], "approved_ids": [], "voice_profiles": {},
        "voice_samples": {"dakkon": [{
            "id": sample_id, "text": "To tekst podany do syntezy.", "spoken_text": "To tekst podany do syntezy.",
            "description": "A deep voice", "transcript": "", "transcript_verified": False,
            "origin": "voice-design", "language": "pl", "controls": {},
        }]},
        "polish_text_overrides": {}, "excluded_strrefs": [], "included_strrefs": [],
        "replace_original_strrefs": [], "tts_engine": "reverb", "global_inference_steps": 30,
        "voice_quality_version": server.VOICE_QUALITY_VERSION,
        "audio_output_profile": server.DEFAULT_AUDIO_OUTPUT_PROFILE,
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    headers = {"Origin": "http://127.0.0.1:8765"}

    blocked = client.post(f"/api/voices/dakkon/samples/{sample_id}/activate", headers=headers)

    assert blocked.status_code == 409
    confirmed = client.put(
        f"/api/voices/dakkon/samples/{sample_id}/transcript",
        headers=headers,
        json={"transcript": "To są dokładne słowa nagrane w próbce."},
    )
    assert confirmed.status_code == 200
    activated = client.post(f"/api/voices/dakkon/samples/{sample_id}/activate", headers=headers)

    assert activated.status_code == 200
    assert server.state_snapshot()["voice_profiles"]["dakkon"]["transcript"] == "To są dokładne słowa nagrane w próbce."
    assert server.state_snapshot()["tts_engine"] == "reverb"


def test_temporary_voice_design_restores_loaded_reverb_after_generation_failure(monkeypatch):
    reverb_model = object()
    voxcpm_model = FakeVoxCPM()
    monkeypatch.setattr(server, "STATE", {"tts_engine": "reverb"})
    monkeypatch.setattr(server, "JOBS", {})
    monkeypatch.setattr(server, "TTS_MODEL", reverb_model)
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "loaded", "engine_id": "reverb", "loaded_at": 10, "device": "cuda:0", "last_error": None})
    progress_id = server.begin_voice_design_progress()

    def load_voxcpm():
        server.TTS_MODEL = voxcpm_model
        server.set_model_status("loaded", engine_id="voxcpm2", loaded_at=20, device="cuda:0", last_error=None)
        return voxcpm_model

    def release_model():
        server.TTS_MODEL = None

    def load_reverb():
        server.TTS_MODEL = reverb_model
        server.set_model_status("loaded", engine_id="reverb", loaded_at=30, device="cuda:0", last_error=None)
        return reverb_model

    monkeypatch.setattr(server, "load_voxcpm", load_voxcpm)
    monkeypatch.setattr(server, "release_tts_model", release_model)
    monkeypatch.setattr(server, "load_reverb", load_reverb)

    with pytest.raises(RuntimeError, match="test failure"):
        with server.temporary_voxcpm2_for_voice_design(progress_id) as model:
            assert model is voxcpm_model
            assert server.MODEL_STATUS["engine_id"] == "voxcpm2"
            raise RuntimeError("test failure")
    server.set_voice_design_progress(progress_id, "error", "Expected test failure", active=False)

    assert server.TTS_MODEL is reverb_model
    assert server.MODEL_STATUS["status"] == "loaded"
    assert server.MODEL_STATUS["engine_id"] == "reverb"
    assert server.state_snapshot()["tts_engine"] == "reverb"


def test_confirming_design_transcript_updates_an_already_active_voice_profile(monkeypatch, tmp_path):
    sample_id = "voice-design-sample"
    sample_path = tmp_path / "samples" / "dakkon" / f"{sample_id}.wav"
    sample_path.parent.mkdir(parents=True)
    sample_path.write_bytes(b"wav bytes")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "samples")
    monkeypatch.setattr(server, "VOICE_DIR", tmp_path / "voices")
    monkeypatch.setattr(server, "STATE", {
        "selected_ids": [], "approved_ids": [], "voice_profiles": {},
        "voice_samples": {"dakkon": [{
            "id": sample_id, "text": "Tekst do nagrania.", "spoken_text": "Tekst do nagrania.",
            "description": "A deep voice", "transcript": "", "transcript_verified": False,
            "origin": "voice-design", "language": "pl", "controls": {},
        }]},
        "polish_text_overrides": {}, "excluded_strrefs": [], "included_strrefs": [],
        "replace_original_strrefs": [], "tts_engine": "voxcpm2", "global_inference_steps": 30,
        "voice_quality_version": server.VOICE_QUALITY_VERSION,
        "audio_output_profile": server.DEFAULT_AUDIO_OUTPUT_PROFILE,
    })
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    headers = {"Origin": "http://127.0.0.1:8765"}

    activated = client.post(f"/api/voices/dakkon/samples/{sample_id}/activate", headers=headers)
    assert activated.status_code == 200
    assert server.state_snapshot()["voice_profiles"]["dakkon"]["transcript"] == ""

    confirmed = client.put(
        f"/api/voices/dakkon/samples/{sample_id}/transcript",
        headers=headers,
        json={"transcript": "Potwierdzony tekst z nagrania."},
    )

    assert confirmed.status_code == 200
    server.update_state(lambda state: {**state, "tts_engine": "reverb"})
    profile, reference_path, transcript = server.profile_reference("dakkon")
    assert profile["transcript"] == "Potwierdzony tekst z nagrania."
    assert reference_path is not None
    assert transcript == "Potwierdzony tekst z nagrania."


def test_confirmed_design_sample_can_be_assigned_to_another_character(monkeypatch, tmp_path):
    sample_id = "voice-design-sample"
    sample_path = tmp_path / "samples" / "dakkon" / f"{sample_id}.wav"
    sample_path.parent.mkdir(parents=True)
    sample_path.write_bytes(b"wav bytes")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "samples")
    monkeypatch.setattr(server, "STATE", {
        "selected_ids": [], "approved_ids": [], "voice_profiles": {},
        "voice_samples": {"dakkon": [{
            "id": sample_id, "text": "Tekst do nagrania.", "spoken_text": "Tekst do nagrania.",
            "description": "A deep voice", "transcript": "Potwierdzone słowa.", "transcript_verified": True,
            "origin": "voice-design", "language": "pl", "controls": {},
        }]},
        "polish_text_overrides": {}, "excluded_strrefs": [], "included_strrefs": [],
        "replace_original_strrefs": [], "tts_engine": "reverb", "global_inference_steps": 30,
        "voice_quality_version": server.VOICE_QUALITY_VERSION,
        "audio_output_profile": server.DEFAULT_AUDIO_OUTPUT_PROFILE,
    })

    target_speaker_id = next(character_id for character_id in server.CHARACTER_BY_ID if character_id != "dakkon")
    assert server.valid_voice_profile_id("dakkon")
    assigned = server.assign_voice_sample(target_speaker_id, {"source_speaker_id": "dakkon", "sample_id": sample_id})

    assert assigned["voice_reference"]["transcript"] == "Potwierdzone słowa."
    assert assigned["voice_reference"]["source_sample_speaker_id"] == "dakkon"
    assert server.state_snapshot()["tts_engine"] == "reverb"
