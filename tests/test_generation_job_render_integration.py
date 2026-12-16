import json
import threading
from types import SimpleNamespace
from time import time

import numpy as np

from app import server


def test_generation_job_renders_and_commits_model_audio(monkeypatch, tmp_path):
    line = {
        "id": "line-1",
        "group_id": "dialog",
        "strref": 1,
        "speaker_id": "dakkon",
        "speaker_name": "Dakkon",
        "polish_text": "Witaj.",
    }
    job_id = "a" * 32
    generated_root = tmp_path / "generated"
    audio_path = generated_root / "companions" / "dakkon" / "generated.wav"
    marker_path = tmp_path / "line-1.json"
    profile = {"kind": "upload", "controls": {"mode": "controlled"}}
    initial_state = {"approved_ids": [line["id"]]}
    runtime_state = {
        "tts_engine": "voxcpm2",
        "voice_profiles": {"dakkon": profile},
        "acting_directions": {},
        "approved_ids": [line["id"]],
        "audio_output_profile": server.DEFAULT_AUDIO_OUTPUT_PROFILE,
    }
    jobs = {
        job_id: {
            "id": job_id,
            "state": "queued",
            "total": 1,
            "completed": 0,
            "failed": 0,
            "errors": [],
            "started_at": time(),
            "completed_tokens": 0,
        },
    }
    line_status = {}
    cancel_events = {job_id: threading.Event()}
    generated_requests = []

    monkeypatch.setattr(server, "JOBS", jobs)
    monkeypatch.setattr(server, "LINE_JOB_STATUS", line_status)
    monkeypatch.setattr(server, "CANCEL_EVENTS", cancel_events)
    monkeypatch.setattr(server, "GENERATED_DIR", generated_root)
    monkeypatch.setattr(server, "ensure_voice_transcript", lambda _speaker, state: state)
    monkeypatch.setattr(
        server,
        "line_synthesis_segments",
        lambda _line, _text, _engine: [{"speaker_id": "dakkon", "role": "character", "text": "Witaj."}],
    )
    monkeypatch.setattr(server, "profile_reference", lambda _speaker, _state: (profile, tmp_path / "reference.wav", None))
    monkeypatch.setattr(server, "applicable_acting_direction", lambda _segment, _state: None)
    monkeypatch.setattr(server, "normalized_voice_controls", lambda _payload, _controls: {"mode": "controlled"})
    monkeypatch.setattr(server, "acting_instruction", lambda _direction: "")
    monkeypatch.setattr(server, "hifi_prompt_reference", lambda *_args: (None, None))
    monkeypatch.setattr(server, "speech_text_for_speaker", lambda text, _speaker, _state: text)
    monkeypatch.setattr(server, "engine_generation_options", lambda *_args, **_kwargs: {"text": "Witaj."})
    monkeypatch.setattr(server, "segment_token_text", lambda _engine, _model, segment, _state: segment["text"])
    model = SimpleNamespace(engine_id="voxcpm2", sample_rate=24000, count_tokens=len)
    monkeypatch.setattr(server, "load_selected_engine", lambda: model)
    monkeypatch.setattr(
        server,
        "tracked_generate",
        lambda _model, category, options, _job, _event: generated_requests.append((category, options)) or np.ones(2400, dtype=np.float32),
    )
    monkeypatch.setattr(server, "audio_artifact_filename", lambda *_args, **_kwargs: "line-1.variant-123456abcdef.wav")
    monkeypatch.setattr(server, "audio_artifact_path", lambda *_args, **_kwargs: audio_path)
    monkeypatch.setattr(server, "audio_text_marker_path", lambda _line: marker_path)
    monkeypatch.setattr(
        server,
        "update_audio_storage_marker",
        lambda _line, filename, _profile: {"audio_storage": {"active_file": filename, "variants": []}},
    )
    monkeypatch.setattr(server, "generation_signature", lambda *_args: "signature")
    monkeypatch.setattr(server, "invalidate_project_audio_status_cache", lambda *_args: None)
    monkeypatch.setattr(server, "record_runtime_stats", lambda *_args: None)

    def update_state(transform):
        nonlocal initial_state
        initial_state = transform(initial_state)
        return initial_state

    monkeypatch.setattr(server, "update_state", update_state)

    server.run_generation(job_id, [line], runtime_state, cancel_events[job_id])

    assert jobs[job_id]["state"] == "completed"
    assert jobs[job_id]["completed"] == 1
    assert jobs[job_id]["total_tokens"] == len("Witaj.")
    assert jobs[job_id]["completed_tokens"] == len("Witaj.")
    assert line_status[line["id"]] == "generated"
    assert initial_state["approved_ids"] == []
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    record, archived_audio = server.read_model_audio(line, "voxcpm2", model_root=generated_root / "_models")
    assert marker["model_audio"] == {"engine": "voxcpm2", "revision": record["revision"]}
    assert record["revision"] == marker["model_audio"]["revision"]
    assert record["generation_sha256"] == "signature"
    assert archived_audio is not None
    active_samples, active_rate = server.sf.read(audio_path, dtype="float32")
    archived_samples, archived_rate = server.sf.read(archived_audio, dtype="float32")
    assert active_rate == archived_rate == 24000
    assert np.array_equal(active_samples, archived_samples)
    assert generated_requests == [("dialogue", {"text": "Witaj."})]
