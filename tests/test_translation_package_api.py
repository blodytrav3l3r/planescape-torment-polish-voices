import io
import json
import os
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import server


def api_client():
    return TestClient(server.app, base_url="http://127.0.0.1:8765")


def reset_state(monkeypatch, tmp_path):
    state_path = tmp_path / "studio-state.json"
    monkeypatch.setattr(server, "STATE_PATH", state_path)
    monkeypatch.setattr(server, "STATE", {"selected_ids": [], "approved_ids": [], "voice_profiles": {}, "voice_samples": {}, "polish_text_overrides": {}, "excluded_strrefs": []})
    monkeypatch.setattr(server, "PROJECT_POLISH_TEXT_OVERRIDES", {})
    monkeypatch.setattr(server, "PROJECT_EXCLUDED_STRREFS", set())
    monkeypatch.setattr(server, "PROJECT_SILENT_STRREFS", set())
    return state_path


def test_source_placeholder_nodes_are_not_project_dialogue_or_package_lines():
    placeholder_strrefs = {63485, 59631, 59632, 59633, 59634, 40231, 40234, 40266}
    assert server.NON_DIALOGUE_PLACEHOLDER_STRREFS == placeholder_strrefs

    manifest = {
        "lines": [
            {"strref": strref, "speaker_id": "test", "group_id": "companions", "resref": f"R{strref}", "has_original_audio": True, "polish_text_missing": True, "original_audio_missing": False}
            for strref in placeholder_strrefs
        ] + [
            {"strref": 777, "speaker_id": "test", "group_id": "companions", "resref": "REAL", "has_original_audio": True, "polish_text_missing": False, "original_audio_missing": False}
        ],
        "characters": [{"speaker_id": "test", "total": 9}],
        "summary": {"total_lines": 9, "groups": {"companions": 9}},
    }

    filtered = server.manifest_without_non_dialogue_placeholders(manifest)

    assert [line["strref"] for line in filtered["lines"]] == [777]
    assert filtered["summary"]["total_lines"] == 1
    assert filtered["summary"]["groups"] == {"companions": 1}
    assert filtered["characters"][0]["total"] == 1


def test_corrupt_persisted_state_fails_closed_without_overwriting_it(monkeypatch, tmp_path):
    state_path = tmp_path / "studio-state.json"
    corrupt_state = "{invalid json"
    state_path.write_text(corrupt_state, encoding="utf-8")
    monkeypatch.setattr(server, "STATE_PATH", state_path)

    with pytest.raises(RuntimeError, match="Nie można wczytać stanu aplikacji"):
        server.read_state()

    assert state_path.read_text(encoding="utf-8") == corrupt_state


@pytest.mark.parametrize(
    "contents",
    [
        "[]",
        "null",
        "{\"voice_profiles\": []}",
        "{\"polish_text_overrides\": {\"2844\": []}}",
        "{\"voice_profiles\": {\"dakkon\": {\"kind\": []}}}",
        "{\"voice_profiles\": {\"dakkon\": {\"kind\": \"upload\", \"filename\": \"x.wav\", \"controls\": {\"inference_steps\": []}}}}",
        "{\"voice_samples\": {\"dakkon\": [{\"text\": \"próbka\"}]}}",
    ],
)
def test_invalid_persisted_state_shape_fails_clearly(monkeypatch, tmp_path, contents):
    state_path = tmp_path / "studio-state.json"
    state_path.write_text(contents, encoding="utf-8")
    monkeypatch.setattr(server, "STATE_PATH", state_path)

    with pytest.raises(RuntimeError, match="Nieprawidłowy format stanu aplikacji"):
        server.read_state()


def test_translation_endpoint_saves_working_text_for_strref(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    state = server.state_snapshot()
    line = next(line for line in server.LINES if server.line_is_selectable_for_package(line, state))

    response = server.update_translation(line["id"], {"text": "Dakkon mówi po polsku."})

    assert response["polish_text"] == "Dakkon mówi po polsku."
    assert response["source_polish_text"] == line["polish_text"]
    assert response["translation_overridden"] is True
    assert json.loads((tmp_path / "studio-state.json").read_text(encoding="utf-8"))["polish_text_overrides"][str(line["strref"])] == "Dakkon mówi po polsku."


def test_missing_text_filter_returns_only_editable_unresolved_texts(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    response = server.dialogues(missing_only=True, page=1, page_size=100)
    rows = response["items"]

    assert response["total"] == 78
    assert {row["strref"] for row in rows} == {row["strref"] for row in rows if row["polish_text_missing"] and not row["excluded"]}


def test_speaker_filter_preserves_manifest_order_and_pagination(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    expected_lines = server.LINES_BY_CHARACTER["circlez"]

    response = server.dialogues(speaker_id="circlez", page=1, page_size=1)

    assert response["total"] == len(expected_lines)
    assert response["items"][0]["id"] == expected_lines[0]["id"]


def test_bulk_select_filtered_results_then_approve_saved_audio(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    speaker_id = "circlez"
    state = server.state_snapshot()
    line = next(line for line in server.LINES_BY_CHARACTER[speaker_id] if server.line_is_selectable_for_package(line, state))
    query = str(line["strref"])
    page = server.dialogues(speaker_id=speaker_id, q=query, page=1, page_size=100)
    expected_ids = {
        item["id"] for item in page["items"]
        if server.line_is_selectable_for_package(server.LINE_BY_ID[item["id"]], state)
    }
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.put("/api/selection/filtered", json={"speaker_id": speaker_id, "q": query, "selected": True})

    assert response.status_code == 200
    assert set(server.state_snapshot()["selected_ids"]) == expected_ids
    assert response.json()["selected_in_scope"] == len(expected_ids)

    saved_id = next(iter(expected_ids))
    monkeypatch.setattr(server, "has_saved_generated_audio", lambda candidate, _state: candidate["id"] == saved_id)
    monkeypatch.setattr(server, "review_model_audio", lambda *_args: None)
    approved = client.post("/api/review/bulk", json={"scope": "selected"})

    assert approved.status_code == 200
    assert approved.json() == {"approved": 1, "skipped": len(expected_ids) - 1, "requested": len(expected_ids)}


def test_bulk_select_includes_saved_audio_even_when_not_package_selectable(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = server.LINES[0]
    query = str(line["strref"])
    page = server.dialogues(q=query, page=1, page_size=10)
    assert [item["id"] for item in page["items"]] == [line["id"]]
    monkeypatch.setattr(server, "line_is_selectable_for_package", lambda *_args: False)
    monkeypatch.setattr(server, "has_saved_generated_audio", lambda candidate, _state: candidate["id"] == line["id"])
    monkeypatch.setattr(server, "review_model_audio", lambda *_args: None)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    selected = client.put("/api/selection/filtered", json={"q": query, "selected": True})
    approved = client.post("/api/review/bulk", json={"scope": "selected"})

    assert selected.status_code == 200
    assert selected.json()["selected_in_scope"] == 1
    assert selected.json()["skipped"] == 0
    assert server.state_snapshot()["selected_ids"] == [line["id"]]
    assert approved.status_code == 200
    assert approved.json() == {"approved": 1, "skipped": 0, "requested": 1}


def test_bulk_approve_all_pending_saved_audio_without_selection(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    first, second = server.LINES[:2]
    monkeypatch.setattr(server, "has_saved_generated_audio", lambda candidate, _state: candidate["id"] in {first["id"], second["id"]})
    monkeypatch.setattr(server, "review_model_audio", lambda *_args: None)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.post("/api/review/bulk", json={"scope": "all"})

    assert response.status_code == 200
    assert response.json() == {"approved": 2, "skipped": len(server.LINES) - 2, "requested": len(server.LINES)}
    assert set(server.state_snapshot()["approved_ids"]) == {first["id"], second["id"]}


def test_bulk_review_progress_endpoint_reports_approved_count_while_running(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    first, second = server.LINES[:2]
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "selected_ids": [first["id"], second["id"]]})
    monkeypatch.setattr(server, "has_saved_generated_audio", lambda candidate, _state: candidate["id"] in {first["id"], second["id"]})
    second_review_started = threading.Event()
    finish_second_review = threading.Event()
    review_count = 0

    def wait_on_second_review(*_args):
        nonlocal review_count
        review_count += 1
        if review_count == 2:
            second_review_started.set()
            assert finish_second_review.wait(timeout=5)

    monkeypatch.setattr(server, "review_model_audio", wait_on_second_review)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    started = client.post("/api/review/bulk", json={"scope": "selected", "track_progress": True})
    assert started.status_code == 202
    operation_id = started.json()["operation_id"]
    try:
        assert second_review_started.wait(timeout=2)
        progress = client.get(f"/api/review/bulk/{operation_id}")
        assert progress.status_code == 200
        assert progress.json()["status"] == "running"
        assert progress.json()["phase"] == "approving"
        assert progress.json()["approved"] == 1
        assert progress.json()["total"] == 2
        assert progress.json()["eligible_total"] == 2
    finally:
        finish_second_review.set()

    deadline = time.monotonic() + 2
    finished = client.get(f"/api/review/bulk/{operation_id}")
    while finished.json().get("status") == "running" and time.monotonic() < deadline:
        time.sleep(0.01)
        finished = client.get(f"/api/review/bulk/{operation_id}")
    assert finished.status_code == 200
    assert finished.json()["status"] == "completed"
    assert finished.json()["result"] == {"approved": 2, "skipped": 0, "requested": 2}


def test_tts_engine_cannot_change_while_bulk_review_is_queued(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = server.LINES[0]
    submitted = []

    class CaptureExecutor:
        def submit(self, worker, *args):
            submitted.append((worker, args))

    monkeypatch.setattr(server, "REVIEW_BULK_JOBS", {})
    monkeypatch.setattr(server, "REVIEW_BULK_EXECUTOR", CaptureExecutor())
    monkeypatch.setattr(server.LOCAL_MODEL_INSTALL_MANAGER, "snapshot", lambda: {"status": "idle"})
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    queued = client.post("/api/review/bulk", json={"scope": "ids", "line_ids": [line["id"]], "track_progress": True})
    assert queued.status_code == 202
    assert len(submitted) == 1

    changed = client.put("/api/model/engine", json={"engine_id": "drama3-q3"})

    assert changed.status_code == 409
    assert "zbiorczego zatwierdzania" in changed.json()["detail"]


def test_bulk_review_rechecks_saved_audio_after_text_changes_while_queued(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = server.LINES[0]
    queued_state = server.state_snapshot()
    queued_state = {**queued_state, "polish_text_overrides": {line["id"]: "old text"}}
    current_state = {**queued_state, "polish_text_overrides": {line["id"]: "new text"}}
    monkeypatch.setattr(server, "STATE", current_state)
    monkeypatch.setattr(
        server,
        "has_saved_generated_audio",
        lambda candidate, state: state.get("polish_text_overrides", {}).get(candidate["id"]) == "old text",
    )
    monkeypatch.setattr(server, "review_model_audio", lambda *_args: None)

    result = server.perform_bulk_audio_review([line], state=queued_state)

    assert result == {"approved": 0, "skipped": 1, "requested": 1}
    assert line["id"] not in server.state_snapshot()["approved_ids"]


def test_bulk_review_counts_only_audio_with_saved_approval_metadata(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    first, second = server.LINES[:2]
    selected_ids = {first["id"], second["id"]}
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "selected_ids": list(selected_ids)})
    monkeypatch.setattr(server, "has_saved_generated_audio", lambda candidate, _state: candidate["id"] in selected_ids)

    def fail_second(candidate, *_args):
        if candidate["id"] == second["id"]:
            raise OSError("marker is locked")

    monkeypatch.setattr(server, "review_model_audio", fail_second)

    result = server.review_lines_bulk({"scope": "selected"})

    assert result == {"approved": 1, "skipped": 0, "requested": 2, "failed": 1}
    assert set(server.state_snapshot()["approved_ids"]) == selected_ids - {second["id"]}


def test_dubbing_filter_reuses_replacement_index_for_page_and_cards(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)

    class CountingValues(list):
        iterations = 0

        def __iter__(self):
            self.iterations += 1
            return super().__iter__()

    state = server.state_snapshot()
    replacements = CountingValues(state.get("replace_original_strrefs", []))
    state["replace_original_strrefs"] = replacements
    monkeypatch.setattr(server, "ORIGINAL_SOUNDS", {server.LINES[0]["strref"]: "TEST001"})
    monkeypatch.setattr(server, "STATE", state)

    response = server.dialogues(dubbing="protected", page=1, page_size=1)

    assert response["items"]
    assert replacements.iterations == 1


def test_dialogue_reads_do_not_copy_the_unrelated_legacy_approval_archive(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)

    class CopyTrackedArchive(list):
        copies = 0

        def __deepcopy__(self, _memo):
            self.copies += 1
            return self

    archive = CopyTrackedArchive([line["id"] for line in server.LINES])
    server.STATE["legacy_approved_ids"] = archive

    response = server.dialogues(page=1, page_size=1)

    assert response["items"]
    assert archive.copies == 0


def test_voice_structure_filter_finds_mixed_lines_and_keeps_pagination(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = server.LINES[0]
    server.update_translation(line["id"], {"text": 'Narrator speaks. "The character replies."'})
    state = server.state_snapshot()
    mixed = [
        line for line in server.LINES
        if {segment["role"] for segment in server.line_voice_segments(line, server.effective_polish_text(line, state))}
        == {"narrator", "character"}
    ]

    response = server.dialogues(voice_structure="mixed", page=1, page_size=1)

    assert response["total"] == len(mixed)
    assert response["pages"] == len(mixed)
    assert len(response["items"]) == 1
    assert all({segment["role"] for segment in row["voice_segments"]} == {"narrator", "character"} for row in response["items"])


def test_voice_structure_bulk_selection_skips_protected_mixed_lines(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    mixed_line = server.LINES[0]
    server.update_translation(mixed_line["id"], {"text": 'Narrator speaks. "The character replies."'})
    state = server.state_snapshot()
    monkeypatch.setattr(server, "ORIGINAL_SOUNDS", {mixed_line["strref"]: "TEST001"})
    monkeypatch.setattr(server, "has_saved_generated_audio", lambda line, state: False)

    result = server.select_dialogues_without_audio({"voice_structure": "mixed"})
    assert result["matched"] == 0
    assert mixed_line["id"] not in server.state_snapshot()["selected_ids"]

    server.update_translation(mixed_line["id"], {"replace_original": True})
    result = server.select_dialogues_without_audio({"voice_structure": "mixed"})
    assert mixed_line["id"] in server.state_snapshot()["selected_ids"]


def test_voice_structure_filter_rejects_unknown_value(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)

    with pytest.raises(server.HTTPException, match="struktury głosów"):
        server.dialogues(voice_structure="unexpected")


def test_silent_lines_are_available_as_a_dedicated_group(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "PROJECT_SILENT_STRREFS", {4002})
    monkeypatch.setattr(server, "PROJECT_POLISH_TEXT_OVERRIDES", {"4002": "."})

    response = server.dialogues(group_id="silent", page=1, page_size=10)

    assert response["total"] == 1
    assert response["items"][0]["strref"] == 4002
    assert response["items"][0]["silent_audio"] is True
    assert server.summary()["silent"] == 1
    assert next(item for item in server.characters() if item["speaker_id"] == "circlez")["silent_total"] == 1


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


def test_character_roster_checks_freshness_only_for_saved_audio(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_CACHE", None)
    state = server.state_snapshot()
    lines = [
        line for speaker_id in server.CHARACTER_BY_ID
        for line in server.LINES_BY_CHARACTER[speaker_id]
        if server.line_is_selectable_for_package(line, state)
    ]
    audio_line = lines[0]
    audio_path = server.generated_path(audio_line)
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"audio")
    calls = []
    monkeypatch.setattr(
        server,
        "generated_audio_is_current",
        lambda line, text, state=None, profiles=None, **_kwargs: calls.append(line["id"]) or False,
    )

    server.characters()

    assert calls == [audio_line["id"]]


def test_character_counts_distinguish_saved_approved_audio_from_current_audio(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    lines = [
        line for line in server.LINES_BY_CHARACTER["dakkon"]
        if server.line_is_selectable_for_package(line, server.state_snapshot())
    ][:2]
    assert len(lines) == 2
    stale_approved_id = lines[0]["id"]
    current_pending_id = lines[1]["id"]
    monkeypatch.setattr(server, "STATE", {**server.STATE, "approved_ids": [stale_approved_id]})
    monkeypatch.setattr(
        server,
        "has_saved_generated_audio",
        lambda line, state: line["id"] in {stale_approved_id, current_pending_id},
    )
    monkeypatch.setattr(
        server,
        "current_generated_audio",
        lambda line, state, profiles=None: line["id"] == current_pending_id,
    )

    counts = server.counts_for_lines(lines, server.state_snapshot(), excluded=set(), profile_signatures={})

    assert counts["saved_audio"] == 2
    assert counts["current_generated"] == 1
    assert counts["stale_audio"] == 1
    assert counts["approved_stale"] == 1
    assert counts["generated"] == 2
    assert counts["approved"] == 1


def test_generation_signature_reuses_read_only_profile_snapshot(monkeypatch):
    profile_reads = []
    monkeypatch.setattr(server, "voice_profile_signature", lambda speaker_id, state: profile_reads.append(speaker_id) or {"speaker_id": speaker_id})
    state = server.state_snapshot()
    line = next(item for item in server.LINES if item["speaker_id"] == "dakkon")
    line_one = {**line, "polish_text": '"Mówię wyraźnie."'}
    line_two = {**line, "id": line["id"] + "-second", "polish_text": '"Jeszcze jedna kwestia."'}
    profiles = server.profile_signature_snapshot({"dakkon", server.NARRATOR_PROFILE_ID}, state)
    expected = [server.generation_signature(item, item["polish_text"], state) for item in (line_one, line_two)]
    profile_reads.clear()

    actual = [server.generation_signature(item, item["polish_text"], state, profiles) for item in (line_one, line_two)]

    assert actual == expected
    assert profile_reads == []


def test_audio_output_settings_are_validated_and_persisted_separately_from_tts_controls(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)

    saved = server.set_audio_output_settings({"format": "ogg", "quality": "balanced", "sample_rate": "24000"})

    assert saved == {"format": "ogg", "quality": "balanced", "sample_rate": "24000"}
    assert server.get_audio_output_settings() == saved
    assert server.state_snapshot()["voice_profiles"] == {}
    with pytest.raises(HTTPException) as error:
        server.set_audio_output_settings({"format": "mp3", "quality": "balanced", "sample_rate": "24000"})
    assert error.value.status_code == 400


def test_global_voice_quality_updates_existing_profiles_and_project_default(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(
        server,
        "STATE",
        {
            "selected_ids": [],
            "approved_ids": [],
            "voice_profiles": {
                "narrator": {"kind": "upload", "filename": "narrator.wav", "controls": {"inference_steps": 20, "cfg_value": 2.4}},
                "dakkon": {"kind": "mod", "line_id": "x", "controls": {"inference_steps": 30, "cfg_value": 1.8}},
            },
            "voice_samples": {},
            "polish_text_overrides": {},
            "excluded_strrefs": [],
            "included_strrefs": [],
            "global_inference_steps": 50,
        },
    )

    response = server.set_project_voice_quality({"inference_steps": 42})

    assert response == {"inference_steps": 42}
    updated = server.state_snapshot()
    assert updated["global_inference_steps"] == 42
    assert updated["voice_profiles"]["narrator"]["controls"]["inference_steps"] == 42
    assert updated["voice_profiles"]["dakkon"]["controls"]["inference_steps"] == 42
    assert updated["voice_profiles"]["narrator"]["controls"]["cfg_value"] == 2.4

    server.set_voice_settings(
        "dakkon",
        {"inference_steps": 30, "inference_steps_changed": False, "cfg_value": 2.0},
    )
    assert server.state_snapshot()["voice_profiles"]["dakkon"]["controls"]["inference_steps"] == 42


def test_quality_v3_migrates_previous_defaults_and_keeps_custom_values(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(
        server,
        "STATE",
        {
            "selected_ids": [],
            "approved_ids": [],
            "voice_profiles": {
                "dakkon": {"kind": "mod", "line_id": "x", "controls": {"inference_steps": 50, "retry_badcase_max_times": 3}},
                "morte": {"kind": "mod", "line_id": "y", "controls": {"inference_steps": 24, "retry_badcase_max_times": 1}},
            },
            "voice_samples": {},
            "polish_text_overrides": {},
            "excluded_strrefs": [],
            "included_strrefs": [],
            "global_inference_steps": 50,
            "voice_quality_version": 2,
        },
    )

    server.migrate_voice_quality_defaults()
    migrated = server.state_snapshot()

    assert migrated["global_inference_steps"] == server.DEFAULT_GLOBAL_INFERENCE_STEPS
    assert migrated["voice_profiles"]["dakkon"]["controls"]["inference_steps"] == server.DEFAULT_GLOBAL_INFERENCE_STEPS
    assert migrated["voice_profiles"]["dakkon"]["controls"]["retry_badcase_max_times"] == 3
    assert migrated["voice_profiles"]["morte"]["controls"]["inference_steps"] == server.DEFAULT_GLOBAL_INFERENCE_STEPS
    assert migrated["voice_profiles"]["morte"]["controls"]["retry_badcase_max_times"] == 1
    assert migrated["voice_quality_version"] == server.VOICE_QUALITY_VERSION


def test_quality_v1_settings_migrate_to_model_defaults(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(
        server,
        "STATE",
        {
            "selected_ids": [],
            "approved_ids": [],
            "voice_profiles": {"dakkon": {"kind": "mod", "line_id": "x", "controls": {"inference_steps": 30}}},
            "voice_samples": {},
            "polish_text_overrides": {},
            "excluded_strrefs": [],
            "included_strrefs": [],
            "global_inference_steps": 30,
            "voice_quality_version": 1,
        },
    )

    server.migrate_voice_quality_defaults()
    migrated = server.state_snapshot()

    assert migrated["global_inference_steps"] == server.DEFAULT_GLOBAL_INFERENCE_STEPS
    assert migrated["voice_profiles"]["dakkon"]["controls"]["inference_steps"] == server.DEFAULT_GLOBAL_INFERENCE_STEPS
    assert migrated["voice_profiles"]["dakkon"]["controls"]["retry_badcase_max_times"] == 3
    assert migrated["voice_quality_version"] == server.VOICE_QUALITY_VERSION


def test_project_voice_defaults_match_voxcpm_api_defaults(monkeypatch):
    monkeypatch.setattr(server, "STATE", {"global_inference_steps": 10})

    defaults = server.project_default_voice_controls()

    assert defaults["inference_steps"] == 10
    assert defaults["cfg_value"] == 2.0
    assert defaults["retry_badcase"] is True
    assert defaults["retry_badcase_max_times"] == 3
    assert defaults["retry_badcase_ratio_threshold"] == 6.0
    assert defaults["normalize"] is False


def test_global_voice_quality_accepts_50_steps_but_rejects_values_above_the_range(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    accepted = server.set_project_voice_quality({"inference_steps": 50})

    assert accepted == {"inference_steps": 50}
    with pytest.raises(HTTPException) as error:
        server.set_project_voice_quality({"inference_steps": 51})
    assert error.value.status_code == 400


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
    state = server.state_snapshot()
    server.audio_text_marker_path(line).write_text(json.dumps({"generation_sha256": server.generation_signature(line, line["polish_text"], state)}), encoding="utf-8")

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


def test_package_build_events_keep_a_bounded_live_log_and_current_item(monkeypatch, tmp_path):
    job_id = "a" * 32
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: {"id": job_id, "state": "running", "events": [], "event_count": 0}})

    for index in range(105):
        server.record_package_job_event(job_id, f"event {index}", current={"strref": index})

    job = server.PACKAGE_JOBS[job_id]
    assert len(job["events"]) == server.PACKAGE_JOB_LOG_LIMIT
    assert job["events"][0]["message"] == f"event {105 - server.PACKAGE_JOB_LOG_LIMIT}"
    assert job["events"][-1]["message"] == "event 104"
    assert job["current"] == {"strref": 104}


def test_package_build_status_reports_nameless_audio_progress(monkeypatch, tmp_path):
    job_id = "d" * 32
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    monkeypatch.setattr(server, "PACKAGE_JOBS", {
        job_id: {"id": job_id, "state": "running", "stage": "nameless", "queued_at": time.time(),
                "events": [], "event_count": 0},
    })

    server.record_package_job_event(
        job_id, "Bezimienny: przetworzono 2 / 8 plików audio; STRREF 2894.",
        stage="nameless", current={"group": "Odpowiedzi Bezimiennego", "speaker": "Bezimienny", "strref": 2894},
        nameless_completed=2, nameless_total=8,
    )

    response = api_client().get(f"/api/package/build/{job_id}")
    assert response.status_code == 200
    status = response.json()
    assert status["stage"] == "nameless"
    assert status["nameless_completed"] == 2
    assert status["nameless_total"] == 8
    assert status["current"]["strref"] == 2894


def test_package_build_status_retries_transient_windows_job_file_lock(monkeypatch, tmp_path):
    job_id = "e" * 32
    package_root = tmp_path / "packages"
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    job = {"id": job_id, "state": "completed", "queued_at": time.time(), "events": [], "event_count": 0}
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: job})
    server.persist_package_job(job)
    job_path = server.package_job_file_path(job_id)
    original_read_text = Path.read_text
    attempts = 0

    def read_text_with_transient_lock(path, *args, **kwargs):
        nonlocal attempts
        if path == job_path:
            attempts += 1
            if attempts == 1:
                raise PermissionError("temporary Windows sharing violation")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text_with_transient_lock)

    response = api_client().get(f"/api/package/build/{job_id}")

    assert response.status_code == 200
    assert response.json()["id"] == job_id
    assert attempts == 2


def test_package_build_persists_current_item_at_progress_checkpoint(monkeypatch, tmp_path):
    job_id = "b" * 32
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: {"id": job_id, "state": "running", "completed": 25}})

    server.record_package_job_event(job_id, None, current={"strref": 1234, "speaker": "Dakkon"})

    persisted = server.read_package_job(job_id)
    assert persisted["current"] == {"strref": 1234, "speaker": "Dakkon"}


def test_package_worker_monitor_failure_keeps_job_discoverable(monkeypatch, tmp_path):
    job_id = "c" * 32
    package_root = tmp_path / "packages"
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    queued_job = {"id": job_id, "state": "queued", "queued_at": time.time()}
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: queued_job})
    server.persist_package_job(queued_job)

    class WorkerProcess:
        pid = server.os.getpid()

    class FailedMonitor:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            raise RuntimeError("no monitor threads available")

    monkeypatch.setattr(server.subprocess, "Popen", lambda *args, **kwargs: WorkerProcess())
    monkeypatch.setattr(server.threading, "Thread", FailedMonitor)

    server.start_package_worker(job_id)

    assert server.read_package_job(job_id)["state"] == "queued"
    assert (package_root / ".jobs" / f"{job_id}.log").is_file()


def test_package_worker_monitor_constructor_failure_does_not_orphan_job(monkeypatch, tmp_path):
    job_id = "d" * 32
    package_root = tmp_path / "packages"
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    queued_job = {"id": job_id, "state": "queued", "queued_at": time.time()}
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: queued_job})
    server.persist_package_job(queued_job)

    class WorkerProcess:
        pid = server.os.getpid()

    def fail_to_create_monitor(*args, **kwargs):
        raise RuntimeError("no monitor resources available")

    monkeypatch.setattr(server.subprocess, "Popen", lambda *args, **kwargs: WorkerProcess())
    monkeypatch.setattr(server.threading, "Thread", fail_to_create_monitor)

    server.start_package_worker(job_id)

    assert server.read_package_job(job_id)["state"] == "queued"
    assert (package_root / ".jobs" / f"{job_id}.log").is_file()


def test_audio_change_invalidates_package_snapshot(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    line = next(line for line in server.LINES if line.get("canonical_for_package"))
    audio = server.generated_path(line)
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"first audio")

    snapshot = server.package_audio_snapshot([line])
    audio.write_bytes(b"replacement audio")

    assert not server.package_audio_snapshot_matches([line], snapshot)


def test_placeholder_strref_can_be_excluded_from_package(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    line = next(line for line in server.LINES if line["strref"] == 2844)

    response = server.update_translation(line["id"], {"excluded": True})
    readiness = server.get_package_readiness()

    assert response["excluded"] is True
    assert 2844 in json.loads((tmp_path / "studio-state.json").read_text(encoding="utf-8"))["excluded_strrefs"]
    assert readiness["ready"] is True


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
    launcher = tmp_path / "PST_Voices_Launcher.exe"
    launcher.write_bytes(b"LAUNCHER TEST EXECUTABLE")
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    monkeypatch.setattr(server, "sigil_catalog_read_aloud_candidate_refs", lambda *_args: set())
    monkeypatch.setattr(server, "GENERATED_DIR", audio_root)
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "PACKAGE_JOBS", {})
    monkeypatch.setattr(server, "WEIDU_EXE", weidu)
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", launcher)
    monkeypatch.setattr(server, "package_nameless_selection", lambda state: ({}, []))
    monkeypatch.setattr(server, "start_package_worker", lambda job_id: threading.Thread(target=server.build_package_archive, args=(job_id,), daemon=True).start())
    monkeypatch.setattr(server, "convert_game_audio", lambda source, destination: destination.write_bytes(source.read_bytes()))
    audio_path = server.generated_path(line)
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"RIFF-test-wave")
    state = server.state_snapshot()
    server.audio_text_marker_path(line).write_text(json.dumps({"generation_sha256": server.generation_signature(line, line["polish_text"], state)}), encoding="utf-8")

    response = api_client().post("/api/package/build", json={"version": "0.2.0", "release_type": "full", "notes": "Pierwsze publiczne wydanie."}, headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 200
    job_id = response.json()["job_id"]
    for _ in range(100):
        result = server.package_build_status(job_id)
        if result["state"] in {"completed", "failed"}:
            break
        time.sleep(0.02)
    assert result["state"] == "completed", result
    event_messages = [event["message"] for event in result["events"]]
    assert any("Rozpoczynam komponent: Towarzysze" in message for message in event_messages)
    assert any("Wydanie v0.2.0 gotowe" in message for message in event_messages)
    download = server.download_package(result["download_url"].rsplit("/", 1)[-1])

    assert download.path.name == result["download_url"].rsplit("/", 1)[-1]
    archive_path = package_root / result["download_url"].rsplit("/", 1)[-1]
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        assert "setup-PST_PL_Voices.exe" not in names
        assert "PST_Voices_Launcher.exe" in names
        assert archive.read("PST_Voices_Launcher.exe") == b"LAUNCHER TEST EXECUTABLE"
        assert "launcher-manifest.json" in names
        assert "setup-PST_PL_Voices.tp2" in names
        assert "PST_PL_Voices/tra/pl_PL/companions.tra" in names
        assert "PST_PL_Voices/audio/companions/HA106497.WAV" in names
        tp2 = archive.read("setup-PST_PL_Voices.tp2").decode("utf-8")
        tra = archive.read("PST_PL_Voices/tra/pl_PL/companions.tra").decode("utf-8")
        release_manifest = json.loads(archive.read("PST_PL_Voices/release-manifest.json"))
        launcher_manifest = json.loads(archive.read("launcher-manifest.json"))
        assert "STRING_SET 2844 @2844" in tp2
        assert 'VERSION ~v0.2.0~' in tp2
        assert "@2844 = ~Dakkon mówi po polsku.~ [HA106497]" in tra
        assert release_manifest["version"] == "0.2.0"
        assert release_manifest["notes"] == "Pierwsze publiczne wydanie."
        assert release_manifest["installer_type"] == "launcher"
        assert launcher_manifest["schema_version"] == 1
        assert launcher_manifest["mod_root"] == "PST_PL_Voices"
        assert launcher_manifest["tp2_file"] == "setup-PST_PL_Voices.tp2"
        assert launcher_manifest["version"] == "0.2.0"
        assert launcher_manifest["line_count"] == 1
        assert launcher_manifest["components"] == ["companions", "key_npcs", "side_npcs", "minor_npcs", "game_strref_toggle"]
        assert launcher_manifest["payload"] == ["setup-PST_PL_Voices.tp2", "PST_PL_Voices"]

    release_response = api_client().get("/api/package/releases")
    assert release_response.status_code == 200
    assert release_response.json()["releases"][0]["version"] == "0.2.0"


def test_update_release_requires_a_saved_base_and_a_higher_semver(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    package_root.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "package_readiness", lambda: {"ready": True, "included": 1})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    (package_root / "releases.json").write_text(json.dumps({"schema_version": 1, "releases": [{"id": "base-id", "version": "1.4.2", "release_type": "full"}]}), encoding="utf-8")
    client = api_client()
    origin = {"Origin": "http://127.0.0.1:8765"}

    missing_base = client.post("/api/package/build", json={"version": "1.4.3", "release_type": "update"}, headers=origin)
    stale_version = client.post("/api/package/build", json={"version": "1.4.1", "release_type": "update", "base_release_id": "base-id"}, headers=origin)
    bad_semver = client.post("/api/package/build", json={"version": "v1.4.3", "release_type": "full"}, headers=origin)
    bad_type = client.post("/api/package/build", json={"version": "1.4.3", "release_type": []}, headers=origin)
    huge_semver = client.post("/api/package/build", json={"version": "9" * 5000 + ".0.0", "release_type": "update", "base_release_id": "base-id"}, headers=origin)

    assert missing_base.status_code == 400
    assert stale_version.status_code == 400
    assert bad_semver.status_code == 400
    assert bad_type.status_code == 400
    assert huge_semver.status_code == 400


def test_standalone_nameless_build_archives_only_nameless_component(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    package_root.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "PACKAGE_JOBS", {})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "missing-weidu.exe")
    monkeypatch.setattr(server, "nameless_rows", lambda: {242: {"polish": "Witaj, Bezimienny."}})
    monkeypatch.setattr(server, "selected_nameless_audio", lambda rows, state, source, version: [(242, tmp_path / "answer.ogg")])
    monkeypatch.setattr(server, "write_nameless_assets", lambda root, rows, selected, job_id=None: ((root / "audio").mkdir(parents=True, exist_ok=True), (root / "audio" / "PN0000F2.wav").write_bytes(b"nameless-audio"), (root / "M_PNCLK.lua").write_text('pstNamelessSounds[242] = "PN0000F2"', encoding="utf-8")))
    monkeypatch.setattr(server, "start_package_worker", lambda job_id: threading.Thread(target=server.build_package_archive, args=(job_id,), daemon=True).start())

    response = api_client().post("/api/package/build", json={"version": "0.1.0", "package_scope": "nameless", "audio_source": "drama3-w4a8", "nameless_preview": True, "include_weidu_exe": False}, headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 200
    job_id = response.json()["job_id"]
    for _ in range(100):
        result = server.package_build_status(job_id)
        if result["state"] in {"completed", "failed"}:
            break
        time.sleep(0.02)
    assert result["state"] == "completed", result
    archive_path = package_root / result["archive"]
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        assert "setup-PST_Nameless.tp2" in names
        assert "setup-PST_Nameless.exe" not in names
        assert "PST_Voices_Launcher.exe" not in names
        assert "launcher-manifest.json" not in names
        assert "PST_Nameless/nameless/audio/PN0000F2.wav" in names
        assert "PST_Nameless/nameless/M_PNCLK.lua" in names
        assert "PST_Nameless/M_PNPRV.lua" not in names
        assert "PST_PL_Voices/audio" not in "\n".join(names)
        tp2 = archive.read("setup-PST_Nameless.tp2").decode("utf-8")
        manifest = json.loads(archive.read("PST_Nameless/release-manifest.json"))
        assert "STRING_SET 242 @242" in tp2
        assert "COPY ~PST_Nameless/nameless/M_PNCLK.lua~" in tp2
        assert "~pstNamelessReplyClick(~" in tp2
        assert "REQUIRE_COMPONENT ~setup-PST_Nameless.tp2~ 0" in tp2
        assert "SetPrivateProfileString('Program Options','Strref On',1)" in tp2
        assert "SetPrivateProfileString('Program Options','Strref On',0)" in tp2
        assert manifest["mod_id"] == "PST_Nameless"
        assert manifest["components"] == ["nameless", "nameless_preview", "game_strref_toggle"]
        assert manifest["installer_type"] == "none"
        assert manifest["line_count"] == 1


def test_package_build_scope_is_validated():
    with pytest.raises(HTTPException, match="Nieobsługiwany zakres"):
        server.validate_package_release({"version": "1.0.0", "package_scope": "unknown"})


def test_custom_package_sections_can_include_nameless_without_sigil(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    release = server.validate_package_release({
        "version": "1.0.0", "package_scope": "custom",
        "package_sections": ["characters", "nameless"], "include_weidu_exe": False,
    })

    assert release["package_sections"] == ["characters", "nameless"]
    assert server.package_component_keys(release, [42]) == [
        "companions", "key_npcs", "side_npcs", "minor_npcs", "nameless", "nameless_preview", "game_strref_toggle",
    ]


def test_custom_package_writer_emits_selected_nameless_component(monkeypatch, tmp_path):
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    written = []
    monkeypatch.setattr(server, "write_package_component", lambda group, component, rows, state, roots, job_id, mod_root: written.append((group, mod_root)))
    monkeypatch.setattr(server, "write_nameless_component", lambda roots, state, **_kwargs: written.append(("nameless", "PST_PL_Voices")))

    server.write_package_sources(
        work_dir, [], {"package_game_strref_toggle": True}, "a" * 32,
        "1.0.0", False, package_scope="custom", package_sections=("characters", "nameless"),
    )

    assert written == [
        ("companions", "PST_PL_Voices"), ("key_npcs", "PST_PL_Voices"),
        ("side_npcs", "PST_PL_Voices"), ("minor_npcs", "PST_PL_Voices"),
        ("nameless", "PST_PL_Voices"),
    ]
    tp2 = (work_dir / "setup-PST_PL_Voices.tp2").read_text(encoding="utf-8")
    assert "SetPrivateProfileString('Program Options','Strref On',1)" in tp2


def test_custom_package_nameless_preview_uses_actual_component_index(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "nameless_rows", lambda: {42: {"polish": "Odpowiedź."}})
    monkeypatch.setattr(server, "selected_nameless_audio", lambda *_args: [(42, tmp_path / "42.wav")])
    monkeypatch.setattr(server, "write_nameless_assets", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(server, "record_package_job_event", lambda *_args, **_kwargs: None)

    for sections, expected_index in ((("nameless",), 0), (("characters", "nameless"), 4)):
        work_dir = tmp_path / ("work-" + str(expected_index))
        work_dir.mkdir()
        server.write_package_sources(
            work_dir, [], {"nameless_responses": True, "package_nameless_preview": True},
            "b" * 32, "1.0.0", False, package_scope="custom",
            package_sections=sections,
        )
        tp2 = (work_dir / "setup-PST_PL_Voices.tp2").read_text(encoding="utf-8")
        assert f"REQUIRE_COMPONENT ~setup-PST_PL_Voices.tp2~ {expected_index} " in tp2


def test_custom_package_sections_reject_unknown_or_empty_values(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    for package_sections in ([], ["unknown"], "characters"):
        with pytest.raises(HTTPException, match="Wybierz"):
            server.validate_package_release({
                "version": "1.0.0", "package_scope": "custom",
                "package_sections": package_sections, "include_weidu_exe": False,
            })


def test_package_installer_blockers_require_built_launcher_and_weidu(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "missing-weidu.exe")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "missing-launcher.exe")

    assert {blocker["code"] for blocker in server.package_installer_blockers(True)} == {"missing_weidu", "missing_mod_launcher"}
    assert server.package_installer_blockers(False) == []

    (tmp_path / "weidu.exe").write_bytes(b"stub")
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "weidu.exe")
    with pytest.raises(HTTPException, match="zbudowanego launchera"):
        server.validate_package_release({"version": "9.9.9"})

    (tmp_path / "launcher.exe").write_bytes(b"stub")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "launcher.exe")
    assert server.package_installer_blockers(True) == []


def test_launcher_manifest_uses_component_order_for_each_package_scope():
    releases = [
        ({"version": "1.0.0", "package_scope": "full", "game_strref_toggle": True}, [42], "PST_PL_Voices", ["companions", "key_npcs", "side_npcs", "minor_npcs", "nameless", "game_strref_toggle"]),
        ({"version": "1.0.0", "package_scope": "characters", "game_strref_toggle": True}, None, "PST_PL_Characters", ["companions", "key_npcs", "side_npcs", "minor_npcs"]),
        ({"version": "1.0.0", "package_scope": "nameless", "game_strref_toggle": True}, [42], "PST_Nameless", ["nameless", "game_strref_toggle"]),
    ]
    for release, nameless_refs, mod_root, components in releases:
        manifest = server.launcher_manifest_payload(release, server.package_component_keys(release, nameless_refs), 5)
        assert manifest["mod_id"] == mod_root
        assert manifest["tp2_file"] == f"setup-{mod_root}.tp2"
        assert manifest["mod_folder"] == mod_root
        assert manifest["components"] == components
        assert manifest["payload"] == [f"setup-{mod_root}.tp2", mod_root]
        assert manifest["installer_type"] == "launcher"


def test_sigil_v2_release_scope_is_a_standalone_read_aloud_package(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    release = {
        "package_scope": "sigil", "version": "1.0.0", "revoiced_read_aloud_count": 12,
        "revoiced_dialogue_count": 0, "nameless_preview": False, "game_strref_toggle": False,
    }

    assert server.package_mod_root("sigil") == "PST_Sigil_V2"
    assert server.package_component_keys(release) == ["revoiced_read_aloud"]
    manifest = server.launcher_manifest_payload(release, ["revoiced_read_aloud"], 12)
    assert manifest["mod_root"] == "PST_Sigil_V2"
    assert manifest["components"] == ["revoiced_read_aloud"]
    validated = server.validate_package_release({
        "package_scope": "sigil", "version": "1.0.0", "include_weidu_exe": False,
    })
    assert validated["package_scope"] == "sigil"
    assert validated["nameless_preview"] is False
    assert validated["game_strref_toggle"] is False


def test_sigil_v2_release_archives_use_their_own_root_and_history_validation(monkeypatch, tmp_path):
    package_dir = tmp_path / "packages"
    package_dir.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_dir)
    work = tmp_path / "work"
    root = work / "PST_Sigil_V2"
    root.mkdir(parents=True)
    (root / "release-manifest.json").write_text(json.dumps({
        "version": "1.0.0", "package_scope": "sigil", "files": [],
    }), encoding="utf-8")

    archive_path = server.archive_package(work, package_scope="sigil")
    release = {
        "archive": archive_path.name, "version": "1.0.0", "package_scope": "sigil",
        "include_weidu_exe": False, "bytes": archive_path.stat().st_size,
    }

    assert archive_path.name.startswith("PST_Sigil_V2_")
    assert server.package_release_archive_check(release)["status"] == "ok"
    release["package_sections"] = ["characters"]
    assert server.package_release_archive_check(release)["status"] == "invalid"


def test_character_only_scope_has_its_own_release_version_and_excludes_nameless_preview(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    package_root.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "weidu.exe")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "launcher.exe")
    (tmp_path / "weidu.exe").write_bytes(b"stub")
    (tmp_path / "launcher.exe").write_bytes(b"stub")
    (package_root / "releases.json").write_text(json.dumps({"releases": [{"version": "1.0.0", "package_scope": "full"}]}), encoding="utf-8")

    release = server.validate_package_release({"version": "1.0.0", "package_scope": "characters", "nameless_preview": True})

    assert release["package_scope"] == "characters"
    assert release["nameless_preview"] is False
    assert release["game_strref_toggle"] is False

    with pytest.raises(HTTPException, match="przełącznika STRREF"):
        server.validate_package_release({"version": "1.0.1", "package_scope": "characters", "game_strref_toggle": 1})


def test_update_release_requires_base_from_same_scope(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    package_root.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "weidu.exe")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "launcher.exe")
    (tmp_path / "weidu.exe").write_bytes(b"stub")
    (tmp_path / "launcher.exe").write_bytes(b"stub")
    (package_root / "releases.json").write_text(json.dumps({"releases": [{"id": "nameless-base", "version": "1.0.0", "package_scope": "nameless"}]}), encoding="utf-8")

    nameless_update = server.validate_package_release({"version": "1.0.1", "package_scope": "nameless", "release_type": "update", "base_release_id": "nameless-base"})
    assert nameless_update["base_version"] == "1.0.0"
    with pytest.raises(HTTPException, match="tego samego zakresu"):
        server.validate_package_release({"version": "1.0.1", "package_scope": "characters", "release_type": "update", "base_release_id": "nameless-base"})


def test_character_only_sources_use_separate_weidu_mod_files(monkeypatch, tmp_path):
    roots_seen = []
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    monkeypatch.setattr(server, "write_package_component", lambda group, component, rows, state, roots, job_id, mod_root: roots_seen.append(mod_root))
    monkeypatch.setattr(server, "write_nameless_component", lambda roots, state: pytest.fail("Nameless component must not be added to characters-only mod"))

    server.write_package_sources(work_dir, [], {}, "a" * 32, "2.0.0", False, package_scope="characters")

    assert roots_seen == ["PST_PL_Characters"] * 4
    tp2 = (work_dir / "setup-PST_PL_Characters.tp2").read_text(encoding="utf-8")
    assert "SetPrivateProfileString('Program Options','Strref On',1)" not in tp2
    assert "SetPrivateProfileString('Program Options','Strref On',0)" not in tp2
    assert "BEGIN ~Przełącznik STRREF w dialogach (eksperymentalne)~" not in tp2
    assert not (work_dir / "setup-PST_PL_Voices.tp2").exists()


def test_partial_package_component_omits_lines_without_text_or_ready_audio(monkeypatch, tmp_path):
    rows = [
        {"id": "ready", "strref": 1, "group_id": "companions", "speaker_name": "Annah", "resref": "ANN001", "polish_text": "Gotowa kwestia."},
        {"id": "no-text", "strref": 2, "group_id": "companions", "speaker_name": "Annah", "resref": "ANN002", "polish_text": ""},
        {"id": "no-audio", "strref": 3, "group_id": "companions", "speaker_name": "Annah", "resref": "ANN003", "polish_text": "Brak nagrania."},
    ]
    audio_root = tmp_path / "audio"
    tra_root = tmp_path / "tra"
    work_dir = tmp_path / "work"
    tra_root.mkdir()
    job_id = "partial-package"
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: {"completed": 0, "total": len(rows)}})
    monkeypatch.setattr(server, "record_package_job_event", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(server, "check_package_build_cancelled", lambda _job_id: None)
    monkeypatch.setattr(server, "audio_ready_for_package", lambda line, _state: line["id"] != "no-audio")
    monkeypatch.setattr(server, "package_source_audio_path", lambda *_args: tmp_path / "source.ogg")

    def convert_tasks(tasks, _executor, _job_id):
        for _strref, _source, destination in tasks:
            destination.write_bytes(b"audio")
        return []

    monkeypatch.setattr(server, "_convert_package_audio_tasks", convert_tasks)
    roots = (audio_root, tra_root, work_dir, [])

    server.write_package_component("companions", 1, rows, {"polish_text_overrides": {}}, roots, job_id)

    tra_text = (tra_root / "companions.tra").read_text(encoding="utf-8")
    assert "@1 = ~Gotowa kwestia.~ [ANN001]" in tra_text
    assert "@2" not in tra_text
    assert "@3" not in tra_text
    assert (audio_root / "companions" / "ANN001.WAV").is_file()
    assert not (audio_root / "companions" / "ANN002.WAV").exists()
    assert not (audio_root / "companions" / "ANN003.WAV").exists()
    manifest = server.package_release_manifest(work_dir, {"package_scope": "full"}, rows, {"polish_text_overrides": {}})
    assert manifest["line_count"] == 1
    assert [line["strref"] for line in manifest["lines"]] == [1]


def test_nameless_package_readiness_uses_only_approved_nameless_audio(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "nameless_rows", lambda: {242: {"polish": "Witaj."}})
    monkeypatch.setattr(server, "selected_nameless_audio", lambda rows, state, source, version: [(242, tmp_path / "approved.ogg")])
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "missing-weidu.exe")

    response = api_client().get("/api/package/readiness?package_scope=nameless&audio_source=drama3-w4a8&include_weidu_exe=false")

    assert response.status_code == 200
    assert response.json()["ready"] is True
    assert response.json()["included"] == 1
    assert response.json()["protected_originals"] == 0


def test_nameless_package_readiness_reports_each_eligible_response_without_audio(monkeypatch, tmp_path):
    state = {"tts_engine": "drama3-w4a8", "nameless_responses": {}}
    rows = {
        242: {"strref": 242, "polish": "Witaj."},
        243: {"strref": 243, "polish": "Chodźmy."},
    }
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "nameless_rows", lambda: rows)
    monkeypatch.setattr(server, "selected_nameless_audio", lambda *_args: [(242, tmp_path / "approved.ogg")])

    readiness = server.nameless_package_readiness(state, include_weidu_exe=False)

    assert readiness["total"] == 2
    assert readiness["included"] == 1
    assert readiness["missing_audio"] == 1
    assert readiness["missing_audio_strrefs"] == [243]
    assert readiness["ready"] is True
    assert readiness["warnings"] == [{
        "code": "missing_nameless_audio", "count": 1,
        "message": "Brakujące odpowiedzi Bezimiennego zostaną pominięte w paczce.", "strrefs": [243],
    }]


def test_nameless_package_readiness_allows_empty_eligible_scope(monkeypatch):
    state = {"tts_engine": "drama3-w4a8", "nameless_responses": {}}
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    monkeypatch.setattr(server, "selected_nameless_audio", lambda *_args: [])

    readiness = server.nameless_package_readiness(state, include_weidu_exe=False)

    assert readiness["total"] == 0
    assert readiness["included"] == 0
    assert readiness["missing_audio"] == 0
    assert readiness["ready"] is True


def test_full_package_readiness_includes_nameless_and_project_line_counts(monkeypatch):
    base = {
        "ready": True, "total": 2, "included": 2, "excluded": 0, "silent": 0,
        "protected_originals": 0, "missing_text": 0, "missing_audio": 0,
        "missing_audio_strrefs": [], "revoiced_included": 0, "revoiced_read_aloud": 0,
        "sigil_catalog_included": 0, "sigil_catalog_read_aloud": 0,
        "native_runtime_included": False, "blockers": [],
    }
    state = {"package_audio_source": "active"}
    rows = {
        242: {"strref": 242, "polish": "Witaj."},
        243: {"strref": 243, "polish": "Chodźmy."},
    }
    monkeypatch.setattr(server, "state_snapshot", lambda: state)
    monkeypatch.setattr(server, "package_readiness", lambda *_args, **_kwargs: base)
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [{"strref": 242}, {"strref": 243}])
    monkeypatch.setattr(server, "LINES", [{"strref": 242}, {"strref": 242}, {"strref": 243}])
    monkeypatch.setattr(server, "nameless_rows", lambda: rows)
    monkeypatch.setattr(server, "selected_nameless_audio", lambda *_args: [(242, __file__)])

    readiness = server.package_scope_readiness("full", "active", False)

    assert readiness["dialogue_unique_strrefs"] == 2
    assert readiness["dialogue_project_lines"] == 3
    assert readiness["nameless_total"] == 2
    assert readiness["nameless_included"] == 1
    assert readiness["nameless_missing_audio"] == 1
    assert readiness["ready"] is True


def test_open_package_folder_opens_only_the_managed_packages_directory(monkeypatch, tmp_path):
    root = tmp_path / "project"
    package_dir = root / "generated" / "packages"
    root.mkdir()
    opened = []
    monkeypatch.setattr(server, "ROOT", root)
    monkeypatch.setattr(server, "PACKAGE_DIR", package_dir)
    monkeypatch.setattr(server.subprocess, "Popen", lambda command, **kwargs: opened.append((command, kwargs)))
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.post("/api/package/open-folder")

    assert response.status_code == 200
    assert response.json()["path"] == str(package_dir.resolve())
    assert package_dir.is_dir()
    assert len(opened) == 1
    assert str(package_dir.resolve()) in opened[0][0]


def test_open_package_folder_rejects_a_directory_outside_the_project(monkeypatch, tmp_path):
    root = tmp_path / "project"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    opened = []
    monkeypatch.setattr(server, "ROOT", root)
    monkeypatch.setattr(server, "PACKAGE_DIR", outside)
    monkeypatch.setattr(server.subprocess, "Popen", lambda *_args, **_kwargs: opened.append(True))
    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})

    response = client.post("/api/package/open-folder")

    assert response.status_code == 400
    assert opened == []


def test_delete_package_release_removes_archive_and_history_only(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    package_root.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    release_id = "a" * 32
    archive_name = "PST_PL_Voices_20260101_000000_000000.zip"
    archive_path = package_root / archive_name
    archive_path.write_bytes(b"release")
    unrelated_archive = package_root / "PST_Nameless_20260102_000000_000000.zip"
    unrelated_archive.write_bytes(b"keep")
    server.save_package_release({"id": release_id, "version": "1.0.0", "package_scope": "full", "archive": archive_name})

    response = api_client().delete(f"/api/package/releases/{release_id}", headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 200
    assert response.json() == {"deleted": True, "release_id": release_id, "archive_deleted": True}
    assert not archive_path.exists()
    assert unrelated_archive.read_bytes() == b"keep"
    assert server.package_release_history() == []


def test_delete_package_release_rejects_archive_path_outside_managed_folder(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    package_root.mkdir()
    outside_archive = tmp_path / "outside.zip"
    outside_archive.write_bytes(b"keep")
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    release_id = "b" * 32
    server.save_package_release({"id": release_id, "version": "1.0.0", "archive": "../outside.zip"})

    response = api_client().delete(f"/api/package/releases/{release_id}", headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 409
    assert outside_archive.read_bytes() == b"keep"
    assert server.package_release_history()[0]["id"] == release_id


def test_package_release_history_reports_missing_files_inside_archive(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    package_root.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    archive_name = "PST_Nameless_20260101_000000_000000.zip"
    with zipfile.ZipFile(package_root / archive_name, "w") as archive:
        archive.writestr("PST_Nameless/release-manifest.json", json.dumps({
            "version": "1.0.0", "package_scope": "nameless",
            "files": [
                {"path": "PST_Nameless/audio/PN0000F2.wav", "bytes": 13},
                {"path": "PST_Nameless/tra/choices.tra", "bytes": 20},
            ],
        }))
        archive.writestr("PST_Nameless/audio/PN0000F2.wav", b"audio-is-here")
    server.save_package_release({
        "id": "c" * 32, "version": "1.0.0", "package_scope": "nameless",
        "archive": archive_name, "bytes": (package_root / archive_name).stat().st_size,
    })

    response = api_client().get("/api/package/releases")

    assert response.status_code == 200
    assert response.json()["releases"][0]["archive_check"] == {
        "status": "incomplete", "archive_exists": True, "missing_files": 1,
        "size_mismatches": 0, "archive_size": (package_root / archive_name).stat().st_size,
        "message": "Brak 1 pliku w ZIP-ie.",
    }


def test_package_release_history_reports_missing_archive(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    package_root.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    server.save_package_release({
        "id": "d" * 32, "version": "1.0.0", "package_scope": "nameless",
        "archive": "PST_Nameless_20260101_000000_000000.zip", "bytes": 100,
    })

    response = api_client().get("/api/package/releases")

    assert response.status_code == 200
    assert response.json()["releases"][0]["archive_check"]["status"] == "missing"
    assert response.json()["releases"][0]["archive_check"]["archive_exists"] is False


def test_game_audio_conversion_reads_large_sources_in_bounded_chunks(monkeypatch, tmp_path):
    import numpy as np
    import soundfile
    from scipy.signal import resample_poly

    source = tmp_path / "source.wav"
    destination = tmp_path / "converted.wav"
    source_rate = 44100
    source_audio = np.linspace(-0.5, 0.5, 100000, dtype=np.float32)
    soundfile.write(source, source_audio, source_rate, subtype="PCM_16")
    observed_read_sizes = []
    original_read = soundfile.SoundFile.read

    def tracked_read(handle, frames=-1, *args, **kwargs):
        observed_read_sizes.append(frames)
        return original_read(handle, frames, *args, **kwargs)

    monkeypatch.setattr(soundfile.SoundFile, "read", tracked_read)

    server.convert_game_audio(source, destination)

    monkeypatch.setattr(soundfile.SoundFile, "read", original_read)
    converted, sample_rate = soundfile.read(destination, dtype="float32")
    expected = resample_poly(source_audio, 1, 2)
    assert sample_rate == 22050
    assert len(converted) == len(expected)
    assert max(observed_read_sizes) < len(source_audio)
    # OGG Vorbis is lossy; allow codec error while catching chunk-boundary/phase errors.
    assert np.allclose(converted, expected, atol=2e-2)


def test_package_build_starts_without_running_full_readiness_scan_in_request(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    package_root = tmp_path / "packages"
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "PACKAGE_JOBS", {})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    (tmp_path / "weidu.exe").write_bytes(b"stub")
    (tmp_path / "launcher.exe").write_bytes(b"stub")
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "weidu.exe")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "launcher.exe")
    monkeypatch.setattr(server, "package_readiness", lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("readiness must run in worker")))
    monkeypatch.setattr(server, "start_package_worker", lambda _job_id: None)

    client_request_id = "a" * 32
    response = api_client().post("/api/package/build", json={"version": "1.0.0", "client_request_id": client_request_id}, headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 200, response.json()
    job = server.package_build_status(response.json()["job_id"])
    assert job["state"] == "queued"
    assert job["total"] == len(server.canonical_package_lines())
    assert job["client_request_id"] == client_request_id
    assert "zadanie przyjęte" in job["events"][0]["message"].lower()


def test_package_build_isolated_worker_failure_stays_visible_to_api(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    package_root = tmp_path / "packages"
    package_root.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "PACKAGE_JOBS", {})
    monkeypatch.setattr(server, "package_readiness", lambda: {"ready": True, "included": 1})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    (tmp_path / "weidu.exe").write_bytes(b"stub")
    (tmp_path / "launcher.exe").write_bytes(b"stub")
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "weidu.exe")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "launcher.exe")
    launched = {}
    actual_popen = server.subprocess.Popen

    def fake_popen(command, **kwargs):
        launched["command"] = command
        return actual_popen([sys.executable, "-c", "raise SystemExit(17)"], **kwargs)

    monkeypatch.setattr(server.subprocess, "Popen", fake_popen)
    response = api_client().post("/api/package/build", json={"version": "1.0.0"}, headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 200
    job_id = response.json()["job_id"]
    assert launched["command"][-2:] == ["app.package_worker", job_id]
    monkeypatch.setattr(server, "PACKAGE_JOBS", {})
    failed = api_client().get(f"/api/package/build/{job_id}")
    for _ in range(100):
        if failed.json()["state"] == "failed":
            break
        time.sleep(0.01)
        failed = api_client().get(f"/api/package/build/{job_id}")
    assert failed.status_code == 200
    assert failed.json()["state"] == "failed"
    assert "17" in failed.json()["error"]


def test_package_build_rolls_back_job_if_worker_cannot_start(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    package_root.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "PACKAGE_JOBS", {})
    monkeypatch.setattr(server, "package_readiness", lambda: {"ready": True, "included": 1})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    (tmp_path / "weidu.exe").write_bytes(b"stub")
    (tmp_path / "launcher.exe").write_bytes(b"stub")
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "weidu.exe")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "launcher.exe")

    def fail_to_start(*args, **kwargs):
        raise OSError("worker process unavailable")

    monkeypatch.setattr(server.subprocess, "Popen", fail_to_start)
    response = api_client().post("/api/package/build", json={"version": "1.0.0"}, headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 503
    assert not any(job["state"] == "queued" for job in server.PACKAGE_JOBS.values())


def test_package_build_rolls_back_job_if_initial_persistence_fails(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    package_root.mkdir()
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "PACKAGE_JOBS", {})
    monkeypatch.setattr(server, "package_readiness", lambda: {"ready": True, "included": 1})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    (tmp_path / "weidu.exe").write_bytes(b"stub")
    (tmp_path / "launcher.exe").write_bytes(b"stub")
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "weidu.exe")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "launcher.exe")
    def fail_to_persist(job):
        raise OSError("disk unavailable")

    monkeypatch.setattr(server, "persist_package_job", fail_to_persist)

    response = api_client().post("/api/package/build", json={"version": "1.0.0"}, headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 503
    assert server.PACKAGE_JOBS == {}
    assert not list((package_root / ".jobs").glob("*.json"))


def test_package_build_job_list_shows_incomplete_jobs_only(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    jobs = [
        {"id": "1" * 32, "state": "running", "queued_at": time.time()},
        {"id": "2" * 32, "state": "failed", "queued_at": time.time() - 1},
        {"id": "3" * 32, "state": "completed", "queued_at": time.time() - 2},
    ]
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job["id"]: job for job in jobs})
    for job in jobs:
        server.persist_package_job(job)

    response = api_client().get("/api/package/jobs")

    assert response.status_code == 200
    assert {job["state"] for job in response.json()["jobs"]} == {"running", "failed"}


def test_package_build_job_list_can_recover_completed_job_by_request_id(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    jobs = [
        {"id": "5" * 32, "state": "completed", "queued_at": time.time(), "version": "1.2.0", "client_request_id": "a" * 32},
        {"id": "6" * 32, "state": "completed", "queued_at": time.time() - 20, "version": "1.2.0", "client_request_id": "b" * 32},
        {"id": "7" * 32, "state": "completed", "queued_at": time.time() + 3, "version": "1.1.0", "client_request_id": "c" * 32},
    ]
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job["id"]: job for job in jobs})
    for job in jobs:
        server.persist_package_job(job)

    response = api_client().get(f"/api/package/jobs?request_id={'a' * 32}")

    assert response.status_code == 200
    assert [job["id"] for job in response.json()["jobs"]] == ["5" * 32]


def test_cancel_package_build_marks_job_and_writes_worker_signal(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    job_id = "4" * 32
    job = {"id": job_id, "state": "running", "stage": "building", "queued_at": time.time(), "worker_pid": os.getpid()}
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: job})
    server.persist_package_job(job)

    response = api_client().post(f"/api/package/build/{job_id}/cancel", headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 200
    assert response.json()["state"] == "cancelling"
    assert server.package_job_cancel_path(job_id).is_file()
    assert server.read_package_job(job_id)["state"] == "cancelling"


def test_cannot_cancel_package_after_publication_starts(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    job_id = "5" * 32
    job = {"id": job_id, "state": "running", "stage": "publishing", "queued_at": time.time(), "worker_pid": os.getpid()}
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: job})
    server.persist_package_job(job)

    response = api_client().post(f"/api/package/build/{job_id}/cancel", headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 409
    assert not server.package_job_cancel_path(job_id).exists()


def test_cancelled_package_build_cleans_staging_and_keeps_terminal_status(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    job_id = "6" * 32
    job = {"id": job_id, "state": "cancelling", "stage": "building", "queued_at": time.time(), "worker_pid": os.getpid()}
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: job})
    server.persist_package_job(job)
    server.package_job_cancel_path(job_id).write_text("cancel\n", encoding="ascii")
    work_dir = package_root / f".build-{job_id}"
    work_dir.mkdir(parents=True)
    (work_dir / "partial.bin").write_bytes(b"partial")

    server.build_package_archive(job_id)

    assert server.read_package_job(job_id)["state"] == "cancelled"
    assert not work_dir.exists()


def test_delete_failed_package_build_removes_only_job_artifacts(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    package_root = tmp_path / "packages"
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    job_id = "7" * 32
    job = {"id": job_id, "state": "failed", "queued_at": time.time(), "worker_pid": None}
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: job})
    server.persist_package_job(job)
    server.package_jobs_directory().mkdir(parents=True, exist_ok=True)
    (server.package_jobs_directory() / f"{job_id}.log").write_text("worker failed", encoding="utf-8")
    server.package_job_cancel_path(job_id).write_text("cancel\n", encoding="ascii")
    server.package_job_publish_lock_path(job_id).write_bytes(b"\0")
    work_dir = package_root / f".build-{job_id}"
    work_dir.mkdir(parents=True)
    (work_dir / "partial.bin").write_bytes(b"partial")
    unrelated_release = package_root / "PST_PL_Voices_20260101_000000_000000.zip"
    unrelated_release.write_bytes(b"keep")

    response = api_client().delete(f"/api/package/build/{job_id}", headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 200
    assert response.json()["deleted"]
    assert not server.package_job_file_path(job_id).exists()
    assert not server.package_job_cancel_path(job_id).exists()
    assert not (server.package_jobs_directory() / f"{job_id}.log").exists()
    assert not server.package_job_publish_lock_path(job_id).exists()
    assert not work_dir.exists()
    assert unrelated_release.read_bytes() == b"keep"


def test_active_package_build_cannot_be_deleted(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    job_id = "8" * 32
    job = {"id": job_id, "state": "running", "queued_at": time.time(), "worker_pid": os.getpid()}
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: job})
    server.persist_package_job(job)

    response = api_client().delete(f"/api/package/build/{job_id}", headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 409
    assert server.read_package_job(job_id)["state"] == "running"


def test_worker_persists_pid_before_server_import(monkeypatch, tmp_path):
    import json

    from app import package_worker

    job_id = "a" * 32
    project_root = tmp_path / "project"
    jobs_dir = project_root / "generated" / "packages" / ".jobs"
    jobs_dir.mkdir(parents=True)
    job_path = jobs_dir / f"{job_id}.json"
    job_path.write_text(json.dumps({"id": job_id, "state": "queued"}), encoding="utf-8")
    fake_worker_path = project_root / "app" / "package_worker.py"
    monkeypatch.setattr(package_worker, "__file__", str(fake_worker_path))

    assert package_worker.persist_worker_pid(job_id)
    persisted = json.loads(job_path.read_text(encoding="utf-8"))
    assert persisted["worker_pid"] == os.getpid()
    assert persisted["state"] == "running"
    assert persisted["stage"] == "starting"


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


def test_game_audio_conversion_writes_long_ogg_audio_in_chunks(tmp_path):
    import numpy
    import soundfile

    source = tmp_path / "long-generated.wav"
    destination = tmp_path / "long-resource.WAV"
    soundfile.write(source, numpy.zeros(22050 * 25, dtype=numpy.float32), 22050, format="WAV")

    server.convert_game_audio(source, destination)

    info = soundfile.info(destination)
    assert (info.format, info.samplerate, info.channels) == ("OGG", 22050, 1)
    assert info.duration == pytest.approx(25, abs=0.1)


def test_game_audio_conversion_copies_ogg_already_in_package_format(tmp_path):
    import numpy
    import soundfile

    source = tmp_path / "generated.ogg"
    destination = tmp_path / "resource.WAV"
    samples = numpy.linspace(-0.4, 0.4, 22050, dtype=numpy.float32)
    soundfile.write(source, samples, 22050, format="OGG", subtype="VORBIS")
    original_bytes = source.read_bytes()

    server.convert_game_audio(source, destination)

    assert destination.read_bytes() == original_bytes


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


def test_mutation_requires_a_matching_local_origin(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    response = api_client().delete("/api/selection", headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": "https://attacker.example"},
        {"Host": "attacker.example", "Origin": "http://127.0.0.1:8765"},
        {"Origin": "http://localhost:8766"},
    ],
)
def test_mutation_rejects_missing_or_untrusted_origin_and_host(headers):
    response = api_client().delete("/api/selection", headers=headers)

    assert response.status_code == 403


def test_narrator_profile_api_is_separate_from_character_roster():
    client = api_client()

    characters = client.get("/api/characters")
    narrator = client.get("/api/voices/narrator")

    assert characters.status_code == narrator.status_code == 200
    assert len(characters.json()) == len(server.MANIFEST["characters"])
    assert all(character["speaker_id"] != "narrator" for character in characters.json())
    assert all(character["voice_reference_audit"]["status"] for character in characters.json())
    assert narrator.json()["speaker_id"] == "narrator"


def test_lightweight_character_roster_preserves_counts_but_omits_voice_details(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    client = api_client()

    full_characters = client.get("/api/characters").json()
    monkeypatch.setattr(
        server, "state_snapshot",
        lambda: (_ for _ in ()).throw(AssertionError("roster should use the lightweight state snapshot")),
    )
    roster_response = client.get("/api/characters/roster")

    assert roster_response.status_code == 200
    assert roster_response.headers.get("content-encoding") == "gzip"
    assert "accept-encoding" in roster_response.headers.get("vary", "").lower()
    assert int(roster_response.headers["content-length"]) < 100_000
    roster = roster_response.json()
    assert set(roster) == {"characters", "narrator_review"}
    assert len(roster["characters"]) == len(full_characters)
    for compact, full in zip(roster["characters"], full_characters, strict=True):
        for key in (
            "speaker_id", "speaker_name", "group_id", "group_name", "total", "generated",
            "saved_audio", "current_generated", "to_review", "approved", "stale_audio",
            "stale_to_review", "approved_stale", "silent_total", "package_total",
            "package_selectable", "package_selected", "character_selected",
        ):
            assert compact[key] == full[key]
        assert compact["reference_review"]["status"] == full["voice_reference_audit"]["status"]
        assert not {"voice_reference", "voice_reference_url", "voice_reference_audit", "voice_samples", "suggested_sample_text"} & compact.keys()


def test_lightweight_roster_progress_endpoint_streams_same_compact_contract(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)

    response = api_client().get("/api/characters/roster/progress")

    assert response.status_code == 200
    assert "content-encoding" not in response.headers
    assert response.headers.get("content-type", "").startswith("text/event-stream")
    assert '"characters"' in response.text
    assert '"narrator_review"' in response.text
    assert '"voice_samples"' not in response.text


def test_dialogue_page_uses_gzip_only_when_client_accepts_it():
    client = api_client()

    compressed = client.get("/api/dialogues?page=1&page_size=35")
    identity = client.get("/api/dialogues?page=1&page_size=35", headers={"accept-encoding": "identity"})

    assert compressed.status_code == identity.status_code == 200
    assert compressed.headers.get("content-encoding") == "gzip"
    assert int(compressed.headers["content-length"]) < len(compressed.content)
    assert "accept-encoding" in compressed.headers.get("vary", "").lower()
    assert "content-encoding" not in identity.headers
    assert compressed.json() == identity.json()


def test_dialogue_page_reads_selected_engine_record_once_per_line(monkeypatch):
    read_counts = {}
    original_read = server.read_model_audio

    def count_reads(line, engine, version=None, model_root=None):
        read_counts[line["id"]] = read_counts.get(line["id"], 0) + 1
        return original_read(line, engine, version, model_root)

    monkeypatch.setattr(server, "read_model_audio", count_reads)
    response = api_client().get("/api/dialogues?page=1&page_size=4", headers={"accept-encoding": "identity"})

    assert response.status_code == 200
    line_ids = [item["id"] for item in response.json()["items"]]
    assert len(line_ids) == 4
    assert read_counts == {line_id: 1 for line_id in line_ids}


@pytest.mark.parametrize("approved", [False, True])
def test_dialogue_page_computes_audio_review_state_once_per_card(monkeypatch, tmp_path, approved):
    reset_state(monkeypatch, tmp_path)
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "LINES_BY_CHARACTER", {line["speaker_id"]: [line]})
    monkeypatch.setattr(server, "_hybrid_record_items", lambda _state=None: {})
    state = server.read_state()
    monkeypatch.setattr(server, "STATE", {**state, "tts_engine": "voxcpm2"})
    source = tmp_path / "source.wav"
    source.write_bytes(b"audio")
    server.archive_model_audio(line, "voxcpm2", source, "outdated-signature", line["polish_text"])
    if approved:
        record_path = server.model_audio_record_path(line, "voxcpm2")
        record = json.loads(record_path.read_text(encoding="utf-8"))
        server.write_model_audio_record(record_path, {**record, "approved": True})

    current_calls = 0
    saved_calls = 0
    original_current = server.current_generated_audio
    original_saved = server.has_saved_generated_audio

    def count_current(*args, **kwargs):
        nonlocal current_calls
        current_calls += 1
        return original_current(*args, **kwargs)

    def count_saved(*args, **kwargs):
        nonlocal saved_calls
        saved_calls += 1
        return original_saved(*args, **kwargs)

    monkeypatch.setattr(server, "current_generated_audio", count_current)
    monkeypatch.setattr(server, "has_saved_generated_audio", count_saved)

    response = api_client().get(
        f"/api/dialogues?speaker_id={line['speaker_id']}&page_size=1",
        headers={"accept-encoding": "identity"},
    )

    assert response.status_code == 200
    card = response.json()["items"][0]
    assert card["status"] == ("approved" if approved else "stale")
    assert card["reviewable_audio"] is True
    assert card["approved_with_old_settings"] is approved
    assert current_calls == 1
    assert saved_calls == (0 if approved else 1)


def test_summary_can_skip_model_audio_catalog_for_startup(monkeypatch):
    monkeypatch.setattr(
        server, "project_audio_status_index",
        lambda _state, lines=None, progress_callback=None, **_kwargs: {
            line["id"]: {"saved": False, "current": False, "approved": False}
            for line in (server.LINES if lines is None else lines)
        },
    )
    monkeypatch.setattr(
        server, "model_audio_catalog",
        lambda: pytest.fail("startup summary must defer the model audio catalog"),
    )

    response = api_client().get("/api/summary?include_model_counts=false")

    assert response.status_code == 200
    assert "model_audio_counts" not in response.json()


def test_character_voice_sample_suggestions_contain_only_quoted_character_speech(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)

    characters = api_client().get("/api/characters").json()
    with_suggestions = [character for character in characters if character["suggested_sample_text"]]

    assert with_suggestions
    assert all(
        character["suggested_sample_text"].startswith('"')
        and character["suggested_sample_text"].endswith('"')
        for character in with_suggestions
    )


def test_narrator_voice_sample_suggestion_uses_unquoted_narration(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)

    response = api_client().get("/api/voices/narrator")

    assert response.status_code == 200
    suggestion = response.json()["suggested_sample_text"]
    assert suggestion
    assert not suggestion.startswith('"')
    assert not suggestion.endswith('"')


def test_character_voice_profile_prefers_a_clean_english_dialogue_reference(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)

    response = api_client().get("/api/voices/circlez")
    profile = response.json()

    assert response.status_code == 200
    assert profile["reference_audit"]["status"] == "clean_dialogue"
    assert profile["reference_audit"]["line_id"] == profile["voice_reference"]["line_id"]
    assert profile["reference_audit"]["english_text"].startswith('"')
    assert profile["reference_audit"]["english_text"].endswith('"')


def test_character_reference_options_are_single_speaker_dialogue(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)

    response = api_client().get("/api/voices/circlez/reference-options")

    assert response.status_code == 200
    options = response.json()["options"]
    assert options
    assert all(option["quality"] == "clean_dialogue" for option in options)
    assert all(option["speaker_id"] == "circlez" for option in options)
    assert all(option["english_text"].startswith('"') and option["english_text"].endswith('"') for option in options)


def test_narrator_reference_catalog_searches_all_mod_speakers_and_paginates(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    mod_root = tmp_path / "mod"
    audio_root = mod_root / "voices"
    audio_root.mkdir(parents=True)
    lines = []
    for index, (speaker_id, speaker_name) in enumerate((("circlez", "Circlez"), ("dakkon", "Dakkon")), start=1):
        audio_path = audio_root / f"voice-{index}.wav"
        audio_path.write_bytes(b"audio")
        source = next(line for line in server.LINES if line["speaker_id"] == speaker_id and line["original_audio"])
        lines.append({**source, "id": f"narrator-option-{index}", "strref": 990000 + index, "resref": f"NARR{index}", "english_text": f'"{speaker_name} speaks clearly for the narration reference."', "original_audio": f"voices/voice-{index}.wav"})
    monkeypatch.setattr(server, "LINES", lines)
    monkeypatch.setattr(server, "MOD_ROOT", mod_root)
    monkeypatch.setattr(server, "audio_duration_seconds", lambda _: 8.0)
    monkeypatch.setattr(server, "DIALOGUE_SEARCH_INDEX", {
        line["id"]: (
            line["english_text"].casefold(), line["polish_text"].casefold(),
            str(line["strref"]), line["speaker_name"].casefold(),
        )
        for line in lines
    })
    server._build_dialogue_search_ngram_index(lines)
    inventory_line_ids = []
    original_inventory = server.reference_audio_inventory

    def track_inventory(source_lines, root):
        inventory_line_ids.append([line["id"] for line in source_lines])
        return original_inventory(source_lines, root)

    monkeypatch.setattr(server, "reference_audio_inventory", track_inventory)
    monkeypatch.setattr(
        server,
        "state_snapshot",
        lambda: pytest.fail("Reference search should snapshot only the Polish text overrides"),
    )

    first_page = server.reference_audio_catalog("narrator", query="dakkon", limit=1)
    next_page = server.reference_audio_catalog("narrator", limit=1, offset=1)
    api_options = server.get_voice_reference_options("narrator", include_all=True, query="", offset=0, limit=1)

    assert first_page["total"] == 1
    assert first_page["options"][0]["speaker_id"] == "dakkon"
    assert first_page["options"][0]["line_id"] == "narrator-option-2"
    assert inventory_line_ids[0] == ["narrator-option-2"]
    resref_page = server.reference_audio_catalog("narrator", query="narr2", limit=1)
    assert resref_page["total"] == 1
    assert resref_page["options"][0]["line_id"] == "narrator-option-2"
    assert inventory_line_ids[-1] == ["narrator-option-2"]
    assert next_page["total"] == 2
    assert next_page["options"][0]["line_id"] == "narrator-option-2"
    assert api_options["total"] == 2
    assert api_options["options"][0]["line_id"] == "narrator-option-1"
    monkeypatch.setattr(
        server,
        "STATE",
        {**server.STATE, "polish_text_overrides": {"990001": "zzoverrideterm w tekście roboczym"}},
    )
    override_page = server.reference_audio_catalog("narrator", query="zzoverrideterm", limit=1)
    assert override_page["total"] == 1
    assert override_page["options"][0]["line_id"] == "narrator-option-1"


def test_narrator_can_select_any_original_mod_recording(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = next(line for line in server.LINES if line["speaker_id"] == "dakkon" and line["original_audio"])

    profile = server.set_voice_reference("narrator", {"line_id": line["id"]})

    assert profile["voice_reference"]["kind"] == "mod"
    assert profile["voice_reference"]["line_id"] == line["id"]
    assert profile["audio_url"] == "/api/media/voice/narrator"
    assert server.profile_reference("narrator")[1] == server.MOD_ROOT / line["original_audio"]
    from starlette.requests import Request

    request = Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"", "client": ("127.0.0.1", 1)})
    assert server.voice_audio("narrator", request).status_code == 200


def test_profile_reference_accepts_pre_resolved_mod_root(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = next(line for line in server.LINES if line["speaker_id"] == "dakkon" and line["original_audio"])
    mod_root = tmp_path / "mod"
    audio_path = mod_root / line["original_audio"]
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"audio")
    monkeypatch.setattr(server, "MOD_ROOT", mod_root)
    state = server.state_snapshot()
    state["voice_profiles"] = {
        "dakkon": {"kind": "mod", "line_id": line["id"], "transcript": "Profile transcript"}
    }

    profile, path, transcript = server.profile_reference(
        "dakkon", state, resolved_mod_root=mod_root.resolve()
    )

    assert profile["line_id"] == line["id"]
    assert path == audio_path.resolve()
    assert transcript == "Profile transcript"

    outside_path = tmp_path / "outside.wav"
    outside_path.write_bytes(b"outside")
    monkeypatch.setattr(server, "LINE_BY_ID", {
        **server.LINE_BY_ID,
        line["id"]: {**line, "original_audio": "../outside.wav"},
    })
    _, escaped_path, _ = server.profile_reference(
        "dakkon", state, resolved_mod_root=mod_root.resolve()
    )
    assert escaped_path is None


def test_character_roster_survives_unavailable_mod_root(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "_resolve_mod_root", lambda: None)

    roster = server._characters_roster_data()

    assert len(roster["characters"]) == len(server.MANIFEST["characters"])


def test_resolve_mod_root_handles_invalid_path(monkeypatch):
    monkeypatch.setattr(server, "MOD_ROOT", Path("invalid\0mod-root"))

    assert server._resolve_mod_root() is None


def test_profile_reference_rejects_voice_sample_directory_outside_library(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    sample_id = "a" * 32
    library_root = tmp_path / "voice-samples"
    outside_directory = tmp_path / "outside"
    outside_directory.mkdir()
    (outside_directory / f"{sample_id}.wav").write_bytes(b"outside")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", library_root)
    state = server.state_snapshot()
    state["voice_profiles"] = {
        "dakkon": {
            "kind": "upload", "source_sample_id": sample_id,
            "source_sample_speaker_id": "dakkon", "transcript": "sample",
        }
    }
    state["voice_samples"] = {"dakkon": [{"id": sample_id, "text": "sample"}]}
    original_resolve = Path.resolve

    def resolve_with_external_sample_directory(path, *args, **kwargs):
        if path == library_root / "dakkon":
            return outside_directory
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", resolve_with_external_sample_directory)

    profile, path, _ = server.profile_reference("dakkon", state)

    assert profile is not None
    assert path is None


def test_profile_reference_fails_closed_when_sample_path_cannot_resolve(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    sample_id = "b" * 32
    library_root = tmp_path / "voice-samples"
    sample_directory = library_root / "dakkon"
    sample_directory.mkdir(parents=True)
    (sample_directory / f"{sample_id}.wav").write_bytes(b"sample")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", library_root)
    state = server.state_snapshot()
    state["voice_profiles"] = {
        "dakkon": {
            "kind": "upload", "source_sample_id": sample_id,
            "source_sample_speaker_id": "dakkon", "transcript": "sample",
        }
    }
    state["voice_samples"] = {"dakkon": [{"id": sample_id, "text": "sample"}]}
    original_resolve = Path.resolve

    def resolve_with_loop(path, *args, **kwargs):
        if path == sample_directory / f"{sample_id}.wav":
            raise RuntimeError("symlink loop")
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", resolve_with_loop)

    profile, path, _ = server.profile_reference("dakkon", state)

    assert profile is not None
    assert path is None


def test_profile_reference_does_not_resolve_regular_uploaded_file(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    voice_root = tmp_path / "voices"
    voice_root.mkdir()
    audio_path = voice_root / "uploaded.wav"
    audio_path.write_bytes(b"voice")
    monkeypatch.setattr(server, "VOICE_DIR", voice_root)
    state = server.state_snapshot()
    state["voice_profiles"] = {
        "dakkon": {"kind": "upload", "filename": audio_path.name, "transcript": "sample"}
    }
    original_resolve = Path.resolve

    def resolve_without_regular_candidate(path, *args, **kwargs):
        if path == audio_path:
            raise AssertionError("regular upload should not require final-path resolution")
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", resolve_without_regular_candidate)

    profile, path, _ = server.profile_reference("dakkon", state)

    assert profile is not None
    assert path == audio_path


def test_profile_reference_rejects_uploaded_symlink_outside_voice_root(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    voice_root = tmp_path / "voices"
    voice_root.mkdir()
    outside_audio = tmp_path / "outside.wav"
    outside_audio.write_bytes(b"outside voice")
    linked_audio = voice_root / "uploaded.wav"
    try:
        linked_audio.symlink_to(outside_audio)
    except OSError:
        pytest.skip("Windows environment does not permit creating file symlinks")
    monkeypatch.setattr(server, "VOICE_DIR", voice_root)
    state = server.state_snapshot()
    state["voice_profiles"] = {
        "dakkon": {"kind": "upload", "filename": linked_audio.name, "transcript": "sample"}
    }

    profile, path, _ = server.profile_reference("dakkon", state)

    assert profile is not None
    assert path is None


def test_characters_data_resolves_mod_root_once(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    original_reference = server.profile_reference
    roots_by_speaker = {}

    def tracked_reference(
        speaker_id,
        state=None,
        *,
        resolved_mod_root=server._UNRESOLVED_MOD_ROOT,
        resolved_voice_root=server._UNRESOLVED_VOICE_ROOT,
        resolved_voice_sample_root=server._UNRESOLVED_VOICE_SAMPLE_ROOT,
    ):
        roots_by_speaker.setdefault(speaker_id, []).append(
            (resolved_mod_root, resolved_voice_root, resolved_voice_sample_root)
        )
        return original_reference(
            speaker_id, state, resolved_mod_root=resolved_mod_root, resolved_voice_root=resolved_voice_root,
            resolved_voice_sample_root=resolved_voice_sample_root,
        )

    monkeypatch.setattr(server, "profile_reference", tracked_reference)

    characters = server._characters_data()

    assert len(characters) == len(server.MANIFEST["characters"])
    for character in characters:
        assert any(
            mod_root == server.MOD_ROOT.resolve()
            and voice_root == server.VOICE_DIR.resolve()
            and sample_root == server.VOICE_SAMPLE_DIR.resolve()
            for mod_root, voice_root, sample_root in roots_by_speaker[character["speaker_id"]]
        )


def test_characters_data_resolves_voice_root_once(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    original_resolve = server._resolve_voice_root
    calls = []

    def counted_resolve():
        calls.append(None)
        return original_resolve()

    monkeypatch.setattr(server, "_resolve_voice_root", counted_resolve)

    characters = server._characters_data()

    assert len(characters) == len(server.MANIFEST["characters"])
    assert len(calls) == 1


def test_characters_data_reuses_precomputed_package_eligibility(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    original_is_selectable = server.line_is_selectable_for_package
    checks = []

    def counted_is_selectable(line, state, excluded=None):
        checks.append(line["id"])
        return original_is_selectable(line, state, excluded)

    monkeypatch.setattr(server, "line_is_selectable_for_package", counted_is_selectable)

    characters = server._characters_data()

    assert len(characters) == len(server.MANIFEST["characters"])
    assert len(checks) < len(server.LINES) * 2


def test_suggested_voice_sample_text_cache_tracks_exact_source_text(monkeypatch):
    cache = server._suggested_voice_sample_text_cached
    cache.cache_clear()
    original_segments = server.line_voice_segments
    calls = []

    def counted_segments(line, text):
        calls.append(text)
        return original_segments(line, text)

    monkeypatch.setattr(server, "line_voice_segments", counted_segments)
    line = server.LINES_BY_CHARACTER["dakkon"][1]
    try:
        state = server.state_snapshot()
        first = server.suggested_voice_sample_text("dakkon", [line], state)
        count_after_first = len(calls)
        repeated = server.suggested_voice_sample_text("dakkon", [line], state)
        effective_text = line["polish_text"] + " Zmiana tekstu."
        state["polish_text_overrides"][str(line["strref"])] = effective_text
        server.suggested_voice_sample_text("dakkon", [line], state)

        assert first == repeated
        assert count_after_first > 0
        assert len(calls) == count_after_first * 2
        assert calls[-1] == effective_text
    finally:
        cache.cache_clear()


def test_narrator_can_trim_a_selected_mod_recording_before_setting_a_reference(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    import numpy
    import soundfile

    mod_root = tmp_path / "mod"
    source_path = mod_root / "voices" / "character.wav"
    source_path.parent.mkdir(parents=True)
    soundfile.write(source_path, numpy.arange(16000, dtype=numpy.float32) / 16000, 8000, format="WAV")
    source = next(line for line in server.LINES if line["speaker_id"] == "circlez" and line["original_audio"])
    selected = {**source, "id": "narrator-trim-source", "strref": 991003, "original_audio": "voices/character.wav"}
    voice_dir = tmp_path / "voices"
    monkeypatch.setattr(server, "MOD_ROOT", mod_root)
    monkeypatch.setattr(server, "VOICE_DIR", voice_dir)
    monkeypatch.setattr(server, "LINE_BY_ID", {**server.LINE_BY_ID, selected["id"]: selected})

    profile = server.trim_voice_reference("narrator", {"source_line_id": selected["id"], "start_seconds": 0.25, "end_seconds": 1.25, "transcript": "Narrator sample."})

    reference = profile["voice_reference"]
    assert reference["kind"] == "upload"
    assert reference["source_line_id"] == selected["id"]
    audit = profile["reference_audit"]
    assert audit["status"] == "trimmed_accepted"
    assert audit["source_strref"] == selected["strref"]
    assert audit["source_start_seconds"] == 0.25
    assert audit["source_end_seconds"] == 1.25
    assert soundfile.info(voice_dir / reference["filename"]).frames == 8000


def test_reference_audio_catalog_includes_mixed_dialogue_and_paginates(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    import numpy
    import soundfile

    mod_root = tmp_path / "mod"
    audio_path = mod_root / "voices" / "mixed.wav"
    audio_path.parent.mkdir(parents=True)
    soundfile.write(audio_path, numpy.zeros(16000, dtype=numpy.float32), 8000, format="WAV")
    source = next(line for line in server.LINES if line["speaker_id"] == "circlez" and line["original_audio"])
    mixed = {**source, "id": "circlez-mixed-source", "strref": 991001, "resref": "MIXEDSRC", "english_text": 'He looks at Circlez. "I am Circlez, and I speak."', "original_audio": "voices/mixed.wav"}
    mixed_next = {**mixed, "id": "circlez-mixed-source-2", "strref": 991002, "resref": "MIXEDNEXT"}
    monkeypatch.setattr(server, "MOD_ROOT", mod_root)
    monkeypatch.setattr(server, "LINES_BY_CHARACTER", {**server.LINES_BY_CHARACTER, "circlez": [mixed, mixed_next]})
    monkeypatch.setattr(server, "LINE_BY_ID", {**server.LINE_BY_ID, mixed["id"]: mixed, mixed_next["id"]: mixed_next})

    client = api_client()
    response = client.get("/api/voices/circlez/reference-audio?limit=1")
    second_page = client.get("/api/voices/circlez/reference-audio?limit=1&offset=1")
    audit_picker = client.get("/api/voices/circlez/reference-options?include_all=true&limit=1")

    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert response.json()["options"][0]["quality"] == "mixed_dialogue"
    assert response.json()["options"][0]["audio_url"] == f"/api/media/original/{mixed['id']}"
    assert second_page.json()["options"][0]["line_id"] == mixed_next["id"]
    assert audit_picker.json()["options"][0]["quality"] == "mixed_dialogue"


def test_reference_audio_catalog_resolves_each_audio_directory_once(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    mod_root = tmp_path / "mod"
    audio_dir = mod_root / "voices"
    audio_dir.mkdir(parents=True)
    source = next(line for line in server.LINES if line["speaker_id"] == "circlez" and line["original_audio"])
    lines = []
    for index in range(24):
        filename = f"sample-{index}.wav"
        (audio_dir / filename).write_bytes(b"audio")
        lines.append({**source, "id": f"circlez-inventory-{index}", "strref": 992000 + index, "resref": f"INV{index:04d}", "original_audio": f"voices/{filename}"})
    outside_audio = tmp_path / "outside.wav"
    outside_audio.write_bytes(b"outside")
    lines.append({**source, "id": "circlez-inventory-traversal", "strref": 992100, "resref": "INVBAD", "original_audio": "../outside.wav"})
    has_symlink = False
    try:
        (audio_dir / "escape.wav").symlink_to(outside_audio)
        lines.append({**source, "id": "circlez-inventory-symlink", "strref": 992101, "resref": "INVSYM", "original_audio": "voices/escape.wav"})
        has_symlink = True
    except OSError:
        pass
    monkeypatch.setattr(server, "MOD_ROOT", mod_root)
    monkeypatch.setattr(server, "LINES_BY_CHARACTER", {**server.LINES_BY_CHARACTER, "circlez": lines})
    monkeypatch.setattr(server, "reference_line_quality", lambda speaker_id, line: {"status": "clean_dialogue", "message": "clean"})
    monkeypatch.setattr(server, "suggested_character_transcript", lambda line: line["english_text"])
    monkeypatch.setattr(server, "audio_duration_seconds", lambda path: 4.0)
    original_resolve = type(mod_root).resolve
    audio_resolve_calls = []
    original_scandir = server.os.scandir
    audio_directory_scans = []

    def count_audio_resolve(path, *args, **kwargs):
        if path.suffix.casefold() == ".wav":
            audio_resolve_calls.append(path)
        return original_resolve(path, *args, **kwargs)

    def count_audio_directory_scans(path, *args, **kwargs):
        candidate = os.path.normcase(os.path.normpath(os.fspath(path)))
        expected = os.path.normcase(os.path.normpath(os.fspath(audio_dir)))
        if candidate == expected:
            audio_directory_scans.append(path)
        return original_scandir(path, *args, **kwargs)

    monkeypatch.setattr(type(mod_root), "resolve", count_audio_resolve)
    monkeypatch.setattr(server.os, "scandir", count_audio_directory_scans)

    result = server.reference_audio_catalog("circlez", limit=1)

    assert result["total"] == 24
    assert len(result["options"]) == 1
    # One resolve validates the selected audio file; an escaping symlink also needs a resolve to reject it.
    assert len(audio_resolve_calls) <= 1 + int(has_symlink)
    assert len(audio_directory_scans) == 1


def test_reference_line_quality_reuses_text_classification(monkeypatch):
    line = next(line for line in server.LINES if line.get("english_text"))
    original_split = server.split_voice_segments
    split_count = 0

    def count_splits(text, speaker_id):
        nonlocal split_count
        split_count += 1
        return original_split(text, speaker_id)

    monkeypatch.setattr(server, "split_voice_segments", count_splits)

    first = server.reference_line_quality(line["speaker_id"], line)
    second = server.reference_line_quality(line["speaker_id"], line)
    changed_line = {**line, "english_text": line["english_text"] + " ..."}
    changed = server.reference_line_quality(line["speaker_id"], changed_line)

    assert first == second
    assert changed["english_text"] == changed_line["english_text"]
    assert split_count == 2


def test_reference_audio_inventory_rechecks_replaced_symlinks_and_directory_containment(tmp_path):
    mod_root = tmp_path / "mod"
    audio_dir = mod_root / "voices"
    audio_dir.mkdir(parents=True)
    source_audio = audio_dir / "mutable.wav"
    source_audio.write_bytes(b"inside")
    line = {"original_audio": "voices/mutable.wav"}
    inventory = server.reference_audio_inventory([line], mod_root)
    outside_audio = tmp_path / "outside.wav"
    outside_audio.write_bytes(b"outside")

    source_audio.unlink()
    try:
        source_audio.symlink_to(outside_audio)
    except OSError as error:
        pytest.skip(f"Symlinks are unavailable: {error}")

    assert server.reference_audio_path_within_root(inventory[os.path.normcase(os.path.normpath("voices/mutable.wav"))], mod_root.resolve()) is None

    outside_dir = tmp_path / "outside-dir"
    outside_dir.mkdir()
    (outside_dir / "voice.wav").write_bytes(b"outside")
    linked_dir = mod_root / "linked"
    try:
        linked_dir.symlink_to(outside_dir, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"Directory symlinks are unavailable: {error}")
    escaped_directory_line = {"original_audio": "linked/voice.wav"}

    assert server.reference_audio_inventory([escaped_directory_line], mod_root) == {}


def test_reference_audio_path_rechecks_target_after_inventory_scan(monkeypatch, tmp_path):
    mod_root = tmp_path / "mod"
    audio_dir = mod_root / "voices"
    audio_dir.mkdir(parents=True)
    audio_path = audio_dir / "voice.wav"
    audio_path.write_bytes(b"inside")
    outside_audio = tmp_path / "outside.wav"
    outside_audio.write_bytes(b"outside")
    outside_dir = tmp_path / "outside-dir"
    outside_dir.mkdir()
    (outside_dir / "voice.wav").write_bytes(b"outside")
    linked_dir = mod_root / "linked"
    linked_dir.mkdir()
    original_resolve = type(mod_root).resolve

    def resolve_after_replacement(path, *args, **kwargs):
        if path == audio_path:
            return outside_audio
        if path == linked_dir:
            return outside_dir
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(type(mod_root), "resolve", resolve_after_replacement)

    assert server.reference_audio_path_within_root(audio_path, original_resolve(mod_root)) is None
    assert server.reference_audio_inventory([{"original_audio": "linked/voice.wav"}], mod_root) == {}


def test_reference_audio_inventory_fails_closed_on_symlink_loop(monkeypatch, tmp_path):
    mod_root = tmp_path / "mod"
    mod_root.mkdir()
    voices_dir = mod_root / "voices"
    original_resolve = type(mod_root).resolve

    def resolve_with_loop(path, *args, **kwargs):
        if path in {voices_dir, voices_dir / "voice.wav"}:
            raise RuntimeError("symlink loop")
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(type(mod_root), "resolve", resolve_with_loop)

    assert server.reference_audio_inventory([{"original_audio": "voices/voice.wav"}], mod_root) == {}
    assert server.reference_audio_path_within_root(voices_dir / "voice.wav", mod_root) is None


def test_reference_audio_inventory_fails_closed_on_nul_path(tmp_path):
    mod_root = tmp_path / "mod"
    mod_root.mkdir()

    assert server.reference_audio_inventory([{"original_audio": "voices\x00/voice.wav"}], mod_root) == {}


def test_reference_catalog_suggests_character_speech_for_trim_transcript(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    import numpy
    import soundfile

    mod_root = tmp_path / "mod"
    audio_path = mod_root / "voices" / "mixed.wav"
    audio_path.parent.mkdir(parents=True)
    soundfile.write(audio_path, numpy.zeros(8000, dtype=numpy.float32), 8000, format="WAV")
    source = next(line for line in server.LINES if line["speaker_id"] == "circlez" and line["original_audio"])
    mixed = {**source, "id": "circlez-transcript-source", "strref": 991004, "english_text": 'He looks at Circlez. "I am Circlez, and I speak." She walks away.', "original_audio": "voices/mixed.wav"}
    monkeypatch.setattr(server, "MOD_ROOT", mod_root)
    monkeypatch.setattr(server, "LINES_BY_CHARACTER", {**server.LINES_BY_CHARACTER, "circlez": [mixed]})

    option = server.reference_audio_catalog("circlez")["options"][0]

    assert option["quality"] == "mixed_dialogue"
    assert option["suggested_transcript"] == "I am Circlez, and I speak."


def test_trimming_selected_character_audio_uses_that_line_not_active_profile(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    import numpy
    import soundfile

    mod_root = tmp_path / "mod"
    source_path = mod_root / "voices" / "circlez.wav"
    source_path.parent.mkdir(parents=True)
    soundfile.write(source_path, numpy.arange(24000, dtype=numpy.float32) / 24000, 8000, format="WAV")
    voice_dir = tmp_path / "voices"
    voice_dir.mkdir()
    active_path = voice_dir / "active.wav"
    soundfile.write(active_path, numpy.ones(16000, dtype=numpy.float32), 8000, format="WAV")
    source = next(line for line in server.LINES if line["speaker_id"] == "circlez" and line["original_audio"])
    selected = {**source, "id": "circlez-trim-source", "strref": 991002, "original_audio": "voices/circlez.wav"}
    monkeypatch.setattr(server, "MOD_ROOT", mod_root)
    monkeypatch.setattr(server, "VOICE_DIR", voice_dir)
    monkeypatch.setattr(server, "LINE_BY_ID", {**server.LINE_BY_ID, selected["id"]: selected})
    server.update_state(lambda state: {**state, "voice_profiles": {"circlez": {"kind": "upload", "filename": active_path.name, "transcript": "active"}}})

    response = api_client().post(
        "/api/voices/circlez/trim",
        json={"source_line_id": selected["id"], "start_seconds": 1, "end_seconds": 2, "transcript": "source clip"},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 200
    reference = response.json()["voice_reference"]
    assert reference["source_line_id"] == selected["id"]
    assert soundfile.info(voice_dir / reference["filename"]).frames == 8000


def test_generation_job_progress_reports_remaining_elapsed_and_text_tokens():
    job = {"id": "job", "state": "running", "total": 5, "completed": 2, "failed": 0, "current": "line-3", "started_at": 100.0, "total_tokens": 240, "completed_tokens": 80}

    progress = server.generation_progress(job, now=160.0)

    assert progress["remaining_items"] == 3
    assert progress["elapsed_seconds"] == 60
    assert progress["eta_seconds"] == 90
    assert progress["total_text_tokens"] == 240
    assert progress["completed_text_tokens"] == 80
    assert server.generation_progress({**job, "completed": 0}, now=160.0)["eta_seconds"] is None
    assert server.generation_progress({**job, "state": "completed", "completed": 5}, now=160.0)["eta_seconds"] == 0


def test_trimming_rejects_audio_from_a_different_character(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    other_character_line = next(line for line in server.LINES if line["speaker_id"] == "circlez" and line["original_audio"])
    response = api_client().post(
        "/api/voices/dakkon/trim",
        json={"source_line_id": other_character_line["id"], "start_seconds": 0, "end_seconds": 1},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 400


def test_setting_a_clean_voice_reference_updates_the_audit(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    client = api_client()
    option = client.get("/api/voices/circlez/reference-options").json()["options"][0]

    response = client.put(
        "/api/voices/circlez/reference",
        json={"line_id": option["line_id"]},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 200
    assert response.json()["reference_audit"]["status"] == "clean_dialogue"
    assert response.json()["reference_audit"]["line_id"] == option["line_id"]
    assert response.json()["audio_counts"] == server.counts_for_lines(
        server.LINES_BY_CHARACTER["circlez"], server.state_snapshot()
    )


def test_review_line_returns_targeted_counts_and_summary_delta(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    state = server.state_snapshot()
    line = next(line for line in server.LINES if server.line_is_selectable_for_package(line, state))
    monkeypatch.setattr(server, "has_saved_generated_audio", lambda candidate, state: candidate["id"] == line["id"])
    monkeypatch.setattr(server, "current_generated_audio", lambda candidate, state, profiles=None: False)
    monkeypatch.setattr(
        server,
        "project_audio_status_index",
        lambda _state, lines, progress_callback=None: {
            candidate["id"]: {"saved": candidate["id"] == line["id"], "current": False}
            for candidate in lines
        },
    )

    response = api_client().put(
        f"/api/review/{line['id']}",
        json={"approved": True},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["approved"] is True
    assert result["status"] == "approved"
    assert result["audio_counts"]["approved"] == 1
    assert result["summary_delta"] == {
        "approved": 1,
        "generated": 1,
        "completed": 1,
        "to_review": -1,
        "group_id": line["group_id"],
    }


def test_resetting_voice_reference_restores_default_without_losing_voice_controls_or_samples(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    speaker_id = "circlez"
    default = server.default_reference(speaker_id)
    preserved_samples = [{"id": "saved-sample", "text": "Zapisana próbka", "language": "pl"}]
    server.update_state(lambda state: {
        **state,
        "voice_profiles": {
            **state["voice_profiles"],
            speaker_id: {
                "kind": "upload",
                "filename": "custom.wav",
                "transcript": "Custom reference",
                "reference_language": "en",
                "controls": {"timbre": "chropowaty", "style": "spokojnie"},
            },
        },
        "voice_samples": {**state["voice_samples"], speaker_id: preserved_samples},
    })

    response = api_client().delete(f"/api/voices/{speaker_id}/reference", headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 200, response.text
    assert response.json()["voice_reference"]["kind"] == "mod"
    assert response.json()["voice_reference"]["line_id"] == default["line_id"]
    assert response.json()["voice_reference"]["controls"]["timbre"] == "chropowaty"
    assert response.json()["profile_is_custom"] is False
    assert server.state_snapshot()["voice_samples"][speaker_id] == preserved_samples


def test_narrator_cannot_be_reset_to_a_nonexistent_default_voice_reference(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    server.update_state(lambda state: {
        **state,
        "voice_profiles": {"narrator": {"kind": "upload", "filename": "narrator.wav", "controls": {}}},
    })

    response = api_client().delete("/api/voices/narrator/reference", headers={"Origin": "http://127.0.0.1:8765"})

    assert response.status_code == 409


def test_voice_upload_rejects_non_audio_and_oversized_data(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "VOICE_DIR", tmp_path / "voices")
    monkeypatch.setattr(server, "MAX_UPLOAD_BYTES", 4096)
    client = api_client()
    headers = {"Origin": "http://127.0.0.1:8765"}
    import numpy
    import soundfile

    audio_data = io.BytesIO()
    soundfile.write(audio_data, numpy.zeros(800, dtype=numpy.float32), 8000, format="WAV")
    valid_audio = audio_data.getvalue()

    invalid_audio = client.post(
        "/api/voices/dakkon/upload",
        files={"file": ("sample.wav", b"not audio", "audio/wav")},
        headers=headers,
    )
    unsupported_audio = client.post(
        "/api/voices/dakkon/upload",
        files={"file": ("sample.txt", valid_audio, "text/plain")},
        headers=headers,
    )
    oversized_audio = client.post(
        "/api/voices/dakkon/upload",
        files={"file": ("sample.wav", b"x" * 4097, "audio/wav")},
        headers=headers,
    )
    accepted_audio = client.post(
        "/api/voices/dakkon/upload",
        files={"file": ("sample.wav", valid_audio, "audio/wav")},
        headers=headers,
    )

    assert invalid_audio.status_code == 400
    assert unsupported_audio.status_code == 400
    assert oversized_audio.status_code == 413
    assert accepted_audio.status_code == 200
    assert accepted_audio.json()["voice_reference"]["kind"] == "upload"
    assert len(list((tmp_path / "voices").glob("*.wav"))) == 1


def test_external_voice_sample_can_be_listened_to_and_activated(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    sample_root = tmp_path / "voice-samples"
    voice_root = tmp_path / "voices"
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", sample_root)
    monkeypatch.setattr(server, "VOICE_DIR", voice_root)
    import numpy
    import soundfile

    audio_data = io.BytesIO()
    soundfile.write(audio_data, numpy.zeros(8000, dtype=numpy.float32), 8000, format="WAV")
    voice_root.mkdir()
    active_reference = voice_root / "dakkon-existing.wav"
    active_reference.write_bytes(audio_data.getvalue())
    server.update_state(lambda state: {
        **state,
        "voice_profiles": {"dakkon": {"kind": "upload", "filename": active_reference.name, "transcript": "Poprzedni głos.", "reference_language": "en"}},
    })
    response = api_client().post(
        "/api/voices/dakkon/samples/import",
        files={"file": ("my-polish-voice.wav", audio_data.getvalue(), "audio/wav")},
        data={"transcript": "Jestem Dakkon.", "reference_language": "pl"},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 200
    sample = response.json()["sample"]
    assert sample["origin"] == "external"
    assert sample["text"] == "Jestem Dakkon."
    assert response.json()["voice_samples"][-1]["is_active"] is False
    assert api_client().get(sample["audio_url"]).status_code == 200
    assert api_client().get("/api/voices/dakkon").json()["voice_reference"]["filename"] == active_reference.name

    activated = api_client().post(f"/api/voices/dakkon/samples/{sample['id']}/activate", headers={"Origin": "http://127.0.0.1:8765"})

    assert activated.status_code == 200
    assert activated.json()["voice_reference"]["source_sample_id"] == sample["id"]
    assert activated.json()["transcript"] == "Jestem Dakkon."
    assert next(item for item in activated.json()["voice_samples"] if item["id"] == sample["id"])["is_active"] is True


def test_external_voice_sample_rejects_non_audio_files(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "voice-samples")
    headers = {"Origin": "http://127.0.0.1:8765"}
    client = api_client()

    unsupported = client.post(
        "/api/voices/dakkon/samples/import",
        files={"file": ("notes.txt", b"not audio", "text/plain")},
        headers=headers,
    )
    malformed = client.post(
        "/api/voices/dakkon/samples/import",
        files={"file": ("sample.wav", b"not audio", "audio/wav")},
        headers=headers,
    )

    assert unsupported.status_code == 400
    assert malformed.status_code == 400
    assert server.state_snapshot()["voice_samples"] == {}


def test_trimming_active_voice_reference_saves_only_selected_audio_segment(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    voice_dir = tmp_path / "voices"
    voice_dir.mkdir()
    monkeypatch.setattr(server, "VOICE_DIR", voice_dir)
    source_path = voice_dir / "dakkon-source.wav"
    source_audio = io.BytesIO()
    import numpy
    import soundfile

    soundfile.write(source_audio, numpy.arange(16000, dtype=numpy.float32) / 16000, 8000, format="WAV")
    source_path.write_bytes(source_audio.getvalue())
    server.update_state(lambda state: {
        **state,
        "voice_profiles": {"dakkon": {"kind": "upload", "filename": source_path.name, "transcript": "Narrator and Dakkon."}},
    })

    response = api_client().post(
        "/api/voices/dakkon/trim",
        json={"start_seconds": 0.5, "end_seconds": 1.5, "transcript": "Dakkon's line."},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 200
    reference = response.json()["voice_reference"]
    assert reference["kind"] == "upload"
    assert reference["transcript"] == "Dakkon's line."
    assert reference["filename"] != source_path.name
    assert response.json()["reference_audit"]["duration_seconds"] == 1.0
    trimmed = voice_dir / reference["filename"]
    metadata = soundfile.info(trimmed)
    assert metadata.frames == 8000
    assert metadata.samplerate == 8000
    assert source_path.is_file()


def test_trimming_voice_reference_rejects_invalid_ranges_without_creating_audio(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    voice_dir = tmp_path / "voices"
    voice_dir.mkdir()
    monkeypatch.setattr(server, "VOICE_DIR", voice_dir)
    source_path = voice_dir / "dakkon-source.wav"
    import numpy
    import soundfile

    soundfile.write(source_path, numpy.zeros(16000, dtype=numpy.float32), 8000, format="WAV")
    server.update_state(lambda state: {
        **state,
        "voice_profiles": {"dakkon": {"kind": "upload", "filename": source_path.name, "transcript": "Source."}},
    })

    response = api_client().post(
        "/api/voices/dakkon/trim",
        json={"start_seconds": 1.5, "end_seconds": 2.5, "transcript": "Out of range."},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 400
    assert list(voice_dir.glob("*.wav")) == [source_path]


def test_trimming_voice_reference_rejects_huge_times_and_invalid_controls_without_orphans(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    voice_dir = tmp_path / "voices"
    voice_dir.mkdir()
    monkeypatch.setattr(server, "VOICE_DIR", voice_dir)
    source_path = voice_dir / "dakkon-source.wav"
    import numpy
    import soundfile

    soundfile.write(source_path, numpy.zeros(16000, dtype=numpy.float32), 8000, format="WAV")
    server.update_state(lambda state: {
        **state,
        "voice_profiles": {"dakkon": {"kind": "upload", "filename": source_path.name, "transcript": "Source."}},
    })
    client = api_client()
    headers = {"Origin": "http://127.0.0.1:8765"}

    huge_range = client.post(
        "/api/voices/dakkon/trim",
        json={"start_seconds": 10**400, "end_seconds": 10**400 + 1},
        headers=headers,
    )
    invalid_controls = client.post(
        "/api/voices/dakkon/trim",
        json={"start_seconds": 0, "end_seconds": 1, "cfg_value": 99},
        headers=headers,
    )
    huge_cfg = client.post(
        "/api/voices/dakkon/trim",
        json={"start_seconds": 0, "end_seconds": 1, "cfg_value": 10**400},
        headers=headers,
    )
    invalid_mode = client.post(
        "/api/voices/dakkon/trim",
        json={"start_seconds": 0, "end_seconds": 1, "mode": []},
        headers=headers,
    )

    assert huge_range.status_code == 400
    assert invalid_controls.status_code == 400
    assert huge_cfg.status_code == 400
    assert invalid_mode.status_code == 400
    assert list(voice_dir.glob("*.wav")) == [source_path]


def test_trimming_voice_reference_does_not_replace_a_concurrently_changed_profile(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    voice_dir = tmp_path / "voices"
    voice_dir.mkdir()
    monkeypatch.setattr(server, "VOICE_DIR", voice_dir)
    source_path = voice_dir / "dakkon-source.wav"
    replacement_path = voice_dir / "dakkon-replacement.wav"
    import numpy
    import soundfile

    soundfile.write(source_path, numpy.zeros(16000, dtype=numpy.float32), 8000, format="WAV")
    soundfile.write(replacement_path, numpy.ones(16000, dtype=numpy.float32), 8000, format="WAV")
    original_write = server.sf.write

    def write_then_change_profile(*args, **kwargs):
        result = original_write(*args, **kwargs)
        server.update_state(lambda state: {
            **state,
            "voice_profiles": {"dakkon": {"kind": "upload", "filename": replacement_path.name, "transcript": "New source."}},
        })
        return result

    monkeypatch.setattr(server.sf, "write", write_then_change_profile)
    server.update_state(lambda state: {
        **state,
        "voice_profiles": {"dakkon": {"kind": "upload", "filename": source_path.name, "transcript": "Old source."}},
    })

    response = api_client().post(
        "/api/voices/dakkon/trim",
        json={"start_seconds": 0, "end_seconds": 1, "transcript": "Old source crop."},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 409
    assert server.state_snapshot()["voice_profiles"]["dakkon"]["filename"] == replacement_path.name
    assert {path.name for path in voice_dir.glob("*.wav")} == {source_path.name, replacement_path.name}


def test_voice_reference_rejects_path_traversal(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    voice_dir = tmp_path / "voices"
    voice_dir.mkdir()
    outside_audio = tmp_path / "outside.wav"
    outside_audio.write_bytes(b"not a reference")
    monkeypatch.setattr(server, "VOICE_DIR", voice_dir)
    client = api_client()
    profile_before = client.get("/api/voices/dakkon").json()

    response = client.put(
        "/api/voices/dakkon/reference",
        json={"filename": "../outside.wav", "transcript": "próba"},
        headers={"Origin": "http://127.0.0.1:8765"},
    )

    assert response.status_code == 400
    assert client.get("/api/voices/dakkon").json() == profile_before
    assert outside_audio.read_bytes() == b"not a reference"

def test_voice_structure_filter_uses_updated_text_after_previous_query(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    line = server.LINES[0]

    server.dialogues(speaker_id=line["speaker_id"], voice_structure="narrator", page=1, page_size=100)
    server.update_translation(line["id"], {"text": 'Narrator mówi. "Postać odpowiada."'})

    response = server.dialogues(speaker_id=line["speaker_id"], voice_structure="mixed", page=1, page_size=100)

    assert line["id"] in {item["id"] for item in response["items"]}

def test_dialogue_page_reuses_its_state_for_hybrid_records(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    observed_states = []
    monkeypatch.setattr(server, "_hybrid_record_items", lambda state=None: observed_states.append(state) or {})

    server.dialogues(page=1, page_size=1)

    assert len(observed_states) == 1
    assert observed_states[0] is not None

def test_dialogue_page_reads_legacy_audio_marker_once_per_line(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "_hybrid_record_items", lambda state=None: {})
    monkeypatch.setattr(server, "read_model_audio", lambda *_args, **_kwargs: ({}, None))
    observed_line_ids = []
    monkeypatch.setattr(
        server,
        "read_audio_marker",
        lambda line, **_kwargs: observed_line_ids.append(line["id"]) or {},
    )
    expected_line = server.LINES[0]

    server.dialogues(speaker_id=expected_line["speaker_id"], page=1, page_size=1)

    assert observed_line_ids == [expected_line["id"]]

def test_dialogue_page_resolves_model_audio_storage_root_once(monkeypatch, tmp_path):
    reset_state(monkeypatch, tmp_path)
    root = tmp_path / "audio" / "_models"
    root.mkdir(parents=True)
    resolve_calls = []
    original_resolver = server.model_audio_storage_root

    def counted_resolver():
        resolve_calls.append(True)
        return original_resolver()

    monkeypatch.setattr(server, "model_audio_storage_root", counted_resolver)
    monkeypatch.setattr(server, "_hybrid_record_items", lambda state=None: {})
    monkeypatch.setattr(server, "read_model_audio", lambda *_args, **_kwargs: ({}, None))
    monkeypatch.setattr(server, "GENERATED_DIR", root.parent)

    server.dialogues(page=1, page_size=3)

    assert len(resolve_calls) == 1
