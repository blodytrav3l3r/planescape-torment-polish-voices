import json
import time
import zipfile

import pytest
from fastapi import HTTPException

from app import server


def reset_state(monkeypatch, tmp_path):
    state_path = tmp_path / "studio-state.json"
    monkeypatch.setattr(server, "STATE_PATH", state_path)
    monkeypatch.setattr(server, "STATE", {"selected_ids": [], "approved_ids": [], "voice_profiles": {}, "voice_samples": {}, "polish_text_overrides": {}, "excluded_strrefs": []})
    return state_path


def test_translation_endpoint_saves_working_text_for_strref(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = next(line for line in server.LINES if line["strref"] == 2844)

    response = server.update_translation(line["id"], {"text": "Dakkon mówi po polsku."})

    assert response["polish_text"] == "Dakkon mówi po polsku."
    assert response["source_polish_text"] == "."
    assert response["translation_overridden"] is True
    assert json.loads((tmp_path / "studio-state.json").read_text(encoding="utf-8"))["polish_text_overrides"]["2844"] == "Dakkon mówi po polsku."


def test_missing_text_filter_returns_only_editable_unresolved_texts():
    response = server.dialogues(missing_only=True, page=1, page_size=100)
    rows = response["items"]

    assert response["total"] == 78
    assert {row["strref"] for row in rows} == {row["strref"] for row in rows if row["polish_text_missing"] and not row["excluded"]}


def test_saving_missing_polish_text_removes_that_strref_from_filter(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = next(item for item in server.LINES if item["strref"] == 2844)
    before = server.dialogues(missing_only=True, page=1, page_size=100)

    server.update_translation(line["id"], {"text": "Dakkon mówi po polsku."})
    after = server.dialogues(missing_only=True, page=1, page_size=100)

    assert before["total"] == 78
    assert after["total"] == 77
    assert 2844 not in {item["strref"] for item in after["items"]}


def test_missing_text_count_matches_filter_after_exclusions(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = next(item for item in server.LINES if item["strref"] == 2844)
    server.update_translation(line["id"], {"excluded": True})

    count = server.summary()["missing_polish_text"]
    filtered = server.dialogues(missing_only=True, page=1, page_size=100)

    assert count == filtered["total"] == 77


def test_placeholder_translation_cannot_be_saved_or_selected(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = next(line for line in server.LINES if line["strref"] == 2844)

    with pytest.raises(HTTPException) as error:
        server.update_translation(line["id"], {"text": "(.)"})
    selection = server.update_selection({"ids": [line["id"]], "selected": True})

    assert error.value.status_code == 400
    assert selection["selected"] == 0
    assert selection["skipped"] == 1


def test_translation_edit_makes_previous_audio_stale(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    line = next(line for line in server.LINES if line["strref"] == 2844)
    audio = server.generated_path(line)
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"old audio")
    server.audio_text_marker_path(line).write_text(json.dumps({"text_sha256": server.text_hash(line["polish_text"])}), encoding="utf-8")

    assert server.generated_audio_is_current(line, line["polish_text"])
    server.update_translation(line["id"], {"text": "Dakkon mówi po polsku."})

    assert not server.generated_audio_is_current(line, "Dakkon mówi po polsku.")


def test_translation_change_invalidates_package_snapshot(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    state = server.state_snapshot()
    line = next(line for line in server.LINES if line["strref"] == 2844)

    assert server.package_text_state_matches(state)
    server.update_translation(line["id"], {"text": "Dakkon mówi po polsku."})

    assert not server.package_text_state_matches(state)


def test_placeholder_strref_can_be_excluded_from_package(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = next(line for line in server.LINES if line["strref"] == 2844)

    response = server.update_translation(line["id"], {"excluded": True})
    readiness = server.get_package_readiness()

    assert response["excluded"] is True
    assert 2844 in json.loads((tmp_path / "studio-state.json").read_text(encoding="utf-8"))["excluded_strrefs"]
    assert readiness["ready"] is False


def test_ready_package_build_creates_downloadable_weidu_zip(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = {
        "id": "canonical-2844",
        "strref": 2844,
        "speaker_id": "dakkon",
        "speaker_name": "Dakkon",
        "group_id": "companions",
        "group_name": "Towarzysze",
        "resref": "HA106497V",
        "polish_text": "Dakkon mówi po polsku.",
        "canonical_for_package": True,
    }
    audio_root = tmp_path / "audio"
    package_root = tmp_path / "packages"
    weidu = tmp_path / "weidu.exe"
    weidu.write_bytes(b"WEIDU TEST EXECUTABLE")
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    monkeypatch.setattr(server, "GENERATED_DIR", audio_root)
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "WEIDU_EXE", weidu)
    monkeypatch.setattr(server, "convert_game_audio", lambda source, destination: destination.write_bytes(source.read_bytes()))
    audio_path = server.generated_path(line)
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"RIFF-test-wave")
    server.audio_text_marker_path(line).write_text(json.dumps({"text_sha256": server.text_hash(line["polish_text"])}), encoding="utf-8")

    started = server.start_package_build()
    job_id = started["job_id"]
    for _ in range(100):
        result = server.package_build_status(job_id)
        if result["state"] in {"completed", "failed"}:
            break
        time.sleep(0.02)
    assert result["state"] == "completed", result
    download = server.download_package(result["download_url"].rsplit("/", 1)[-1])

    assert download.path.name == result["download_url"].rsplit("/", 1)[-1]
    archive_path = package_root / result["download_url"].rsplit("/", 1)[-1]
    with zipfile.ZipFile(archive_path) as archive:
        assert "setup-PST_PL_Voices.exe" in archive.namelist()
        assert "setup-PST_PL_Voices.tp2" in archive.namelist()
        assert "PST_PL_Voices/tra/pl_PL/companions.tra" in archive.namelist()
        assert "PST_PL_Voices/audio/companions/HA106497.WAV" in archive.namelist()
        tp2 = archive.read("setup-PST_PL_Voices.tp2").decode("utf-8")
        tra = archive.read("PST_PL_Voices/tra/pl_PL/companions.tra").decode("utf-8")
        assert "STRING_SET 2844 @2844" in tp2
        assert "@2844 = ~Dakkon mówi po polsku.~ [HA106497]" in tra


def test_long_source_resrefs_shorten_without_collisions():
    lines = server.canonical_package_lines()
    normalized = [server.package_resref(line) for line in lines]
    source_names = [str(line["resref"]).upper() for line in lines]

    assert all(1 <= len(name) <= 8 for name in normalized)
    assert len(set(normalized)) == len(set(source_names))


def test_game_audio_conversion_matches_source_mod_format(tmp_path):
    import numpy
    import soundfile

    source = tmp_path / "generated.wav"
    destination = tmp_path / "resource.WAV"
    soundfile.write(source, numpy.zeros((4800, 2), dtype=numpy.float32), 48000, format="WAV")

    server.convert_game_audio(source, destination)
    info = soundfile.info(destination)

    assert destination.read_bytes()[:4] == b"OggS"
    assert (info.format, info.subtype, info.samplerate, info.channels) == ("OGG", "VORBIS", 22050, 1)


def test_delete_voice_sample_removes_candidate_but_keeps_active_voice(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    character = next(item for item in server.MANIFEST["characters"] if item["speaker_name"] == "Dakkon")
    speaker_id = character["speaker_id"]
    sample_id = "candidate-123"
    sample_root = tmp_path / "voice-samples"
    voice_root = tmp_path / "voices"
    candidate = sample_root / speaker_id / f"{sample_id}.wav"
    active_voice = voice_root / "active.wav"
    candidate.parent.mkdir(parents=True)
    active_voice.parent.mkdir(parents=True)
    candidate.write_bytes(b"candidate audio")
    active_voice.write_bytes(b"active voice")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", sample_root)
    monkeypatch.setattr(server, "VOICE_DIR", voice_root)
    server.update_state(lambda state: {
        **state,
        "voice_samples": {speaker_id: [{"id": sample_id, "text": "Próbka kandydująca."}]},
        "voice_profiles": {speaker_id: {"kind": "upload", "filename": "active.wav"}},
    })

    result = server.delete_voice_sample(speaker_id, sample_id)

    assert result["deleted"] is True
    assert server.state_snapshot()["voice_samples"][speaker_id] == []
    assert not candidate.exists()
    assert active_voice.read_bytes() == b"active voice"
    assert server.state_snapshot()["voice_profiles"][speaker_id]["filename"] == "active.wav"


def test_delete_voice_sample_preserves_samples_added_concurrently(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    character = next(item for item in server.MANIFEST["characters"] if item["speaker_name"] == "Dakkon")
    speaker_id = character["speaker_id"]
    sample_root = tmp_path / "voice-samples"
    deleted_id = "candidate-to-delete"
    concurrent_id = "candidate-added-during-delete"
    audio = sample_root / speaker_id / f"{deleted_id}.wav"
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"candidate audio")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", sample_root)
    server.update_state(lambda state: {**state, "voice_samples": {speaker_id: [{"id": deleted_id, "text": "Do usunięcia."}]}})
    update_state = server.update_state

    def update_with_concurrent_sample(transform):
        update_state(lambda current: {
            **current,
            "voice_samples": {speaker_id: [*current["voice_samples"][speaker_id], {"id": concurrent_id, "text": "Nowa próbka."}]},
        })
        return update_state(transform)

    monkeypatch.setattr(server, "update_state", update_with_concurrent_sample)

    server.delete_voice_sample(speaker_id, deleted_id)

    assert [sample["id"] for sample in server.state_snapshot()["voice_samples"][speaker_id]] == [concurrent_id]


def test_long_resref_filter_exposes_source_and_package_names():
    response = server.dialogues(long_resref_only=True, page=1, page_size=100)
    source_names = {item["resref"] for item in response["items"]}
    package_names = {server.package_resref(item) for item in response["items"]}

    assert response["total"] == 2
    assert source_names == {"HA106497V", "VH106513V"}
    assert package_names == {"HA106497", "VH106513"}
    assert all(item["resref_exceeds_limit"] for item in response["items"])
