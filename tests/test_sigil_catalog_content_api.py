import copy
import json
import threading

import numpy
import pytest
from fastapi.testclient import TestClient

from app import server


def _client(monkeypatch, state, items):
    server.SIGIL_FILTER_CACHE.clear()
    server.SIGIL_AUDITED_CACHE = None
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": items})
    monkeypatch.setattr(server, "state_snapshot", lambda: copy.deepcopy(state))
    monkeypatch.setattr(server, "dialogue_state_snapshot", lambda **_kwargs: state)

    def update(transform):
        state.update(transform(dict(state)))
        return dict(state)

    monkeypatch.setattr(server, "update_state", update)
    return TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})


def _capture_sigil_worker(monkeypatch, worker_name="run_sigil_catalog_content_generation"):
    worker = getattr(server, worker_name)
    arguments = []
    captured = threading.Event()

    def capture(*args):
        arguments.append(args)
        captured.set()

    monkeypatch.setattr(server, worker_name, capture)
    return worker, arguments, captured


def test_sigil_source_rows_report_text_match_against_authoritative_game_tlk():
    item = {
        "strref": 4100,
        "english_game_text": "The original game line.",
        "sources": {
            "project_polish_line_ids": [],
            "en": [{"text": "The original game line."}],
            "en2": [{"text": "Changed wording in EN2."}],
        },
    }

    managed = server._sigilManagedItem(item, {}, None)

    assert managed["source_game_text_match"] == {"en": True, "en2": False}


def test_sigil_manual_category_remains_visible_for_en2_only_audio_item():
    item = {
        "strref": 4109,
        "categories": ["en2_only"],
        "english_game_text": "",
        "project_language_game_text": "",
        "sources": {
            "en": [],
            "en2": [{
                "text": "The golem watches your movements.",
                "audio": {"exists": True},
            }],
        },
        "contexts": {"examine_regions": []},
    }

    display_categories = server._sigilCatalogDisplayCategories(item, "examine")

    assert "examine" in display_categories
    assert "en2_only" in display_categories
    assert "missing_polish" in display_categories
    translated_categories = server._sigilCatalogDisplayCategories(
        item, "examine", {"sigil_text_overrides": {"4109": "Opis golema."}},
    )
    assert "missing_polish" not in translated_categories


def test_sigil_read_aloud_category_uses_legacy_en2_category_override():
    item = {
        "strref": 4110,
        "categories": ["en2_only"],
        "sources": {"en": [], "en2": [{"text": "An EN2 line."}]},
    }
    state = {"revoiced_categories": {"4110": "examine"}}

    assert server._sigilCatalogReadAloudCategory(item, state) == "examine"


def test_sigil_read_aloud_candidates_include_legacy_en2_category_override(monkeypatch):
    item = {
        "strref": 4111,
        "categories": ["en2_only"],
        "english_game_text": "A massive golem watches you.",
        "project_language_game_text": "Wielki golem obserwuje twoje ruchy.",
        "sources": {"en": [], "en2": [{
            "text": "The golem watches your movements.",
            "audio": {"exists": True},
        }]},
        "contexts": {"examine_regions": [{"resref": "AR0100"}]},
    }
    state = {
        "revoiced_categories": {"4111": "examine"},
        "sigil_text_overrides": {"4111": "Opis golema."},
    }
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [item]})

    candidates = server.sigil_catalog_read_aloud_candidate_refs(state, [], [])

    assert candidates == {4111}


def test_sigil_read_aloud_candidates_exclude_test_journal_entry(monkeypatch):
    item = {
        "strref": 61617,
        "categories": ["journal"],
        "english_game_text": "This is a test. Had this been a real journal entry...",
        "project_language_game_text": "To jest testowy wpis dziennika.",
        "contexts": {"journal_entries": [{"kind": "journal_entry"}]},
        "sources": {"en": [], "en2": [], "project_polish_line_ids": []},
    }
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [item]})

    candidates = server.sigil_catalog_read_aloud_candidate_refs({}, [], [])

    assert candidates == set()


def test_sigil_catalog_strrefs_exclude_test_journal_but_keep_real_test_wording(monkeypatch, tmp_path):
    state = {}
    testItem = {
        "strref": 61617, "categories": ["journal"],
        "english_game_text": "This is a test. Had this been a real journal entry...",
        "project_language_game_text": "Testowy wpis dziennika.",
        "contexts": {"journal_entries": [{"kind": "journal_entry"}]},
        "sources": {"en": [], "en2": [], "project_polish_line_ids": []},
    }
    realItem = {
        "strref": 61618, "categories": ["journal"],
        "english_game_text": "This is a test of your courage.",
        "project_language_game_text": "To próba twojej odwagi.",
        "contexts": {"journal_entries": [{"kind": "journal_entry"}]},
        "sources": {"en": [], "en2": [], "project_polish_line_ids": []},
    }
    catalogPath = tmp_path / "sigil-catalog.json"
    catalogPath.touch()
    monkeypatch.setattr(server, "SIGIL_CATALOG_PATH", catalogPath)
    monkeypatch.setattr(server, "_sigilAudioStatusSets", lambda *_args: (set(), set()))
    monkeypatch.setattr(server, "revoiced_voice_audio_index", lambda *_args: {})
    monkeypatch.setattr(server, "sigil_catalog_audio_index", lambda *_args: {})
    monkeypatch.setattr(server, "_nameless_summary", lambda *_args: {
        "models": {}, "_generated_strrefs_by_engine": {}, "_approved_strrefs_by_engine": {},
    })
    client = _client(monkeypatch, state, [testItem, realItem])

    response = client.get("/api/sigil/catalog/strrefs?category=journal")

    assert response.status_code == 200
    assert response.json()["strrefs"] == [61618]


def test_sigil_generation_startup_resumes_only_saved_unaccounted_job_scope(monkeypatch, tmp_path):
    job_id = "a" * 32
    jobs_path = tmp_path / "sigil-jobs.json"
    saved_job = {
        "id": job_id, "kind": "sigil_catalog", "state": "running", "total": 3,
        "completed": 1, "failed": 0, "current": 4100, "generated": [
            {"strref": 4100, "sample_id": "b" * 32, "speaker_id": "narrator"},
        ], "skipped": [],
    }
    saved_recovery = {"kind": "sigil_catalog", "payload": {
        "strrefs": [4100, 4101, 4102], "generation_state": {"sigil_voice_routes": {"4101": "narrator"}},
    }}
    jobs_path.write_text(json.dumps({job_id: {"job": saved_job, "recovery": saved_recovery}}), encoding="utf-8")
    monkeypatch.setattr(server, "SIGIL_GENERATION_JOBS_PATH", jobs_path)
    monkeypatch.setattr(server, "JOBS", {})
    monkeypatch.setattr(server, "CANCEL_EVENTS", {})
    monkeypatch.setattr(server, "SIGIL_JOB_RECOVERY", {})
    captured = threading.Event()
    worker_arguments = []

    def capture_worker(*arguments):
        worker_arguments.append(arguments)
        captured.set()

    monkeypatch.setattr(server, "run_sigil_catalog_content_generation", capture_worker)

    server.resume_sigil_generation_jobs()

    assert captured.wait(1)
    assert worker_arguments[0][0:2] == (job_id, [4100, 4101, 4102])
    assert worker_arguments[0][2] == {"sigil_voice_routes": {"4101": "narrator"}}
    assert server.JOBS[job_id]["state"] == "queued"
    assert worker_arguments[0][3].is_set() is False


def test_sigil_generation_startup_marks_unstarted_cancelled_refs_as_skipped(monkeypatch, tmp_path):
    job_id = "c" * 32
    jobs_path = tmp_path / "sigil-jobs.json"
    saved_job = {
        "id": job_id, "kind": "sigil_catalog", "state": "cancelling", "total": 2,
        "completed": 1, "failed": 0, "current": 4100,
        "generated": [{"strref": 4100, "sample_id": "d" * 32, "speaker_id": "narrator"}], "skipped": [],
    }
    saved_recovery = {"kind": "sigil_catalog", "payload": {
        "strrefs": [4100, 4101], "generation_state": {},
    }}
    jobs_path.write_text(json.dumps({job_id: {"job": saved_job, "recovery": saved_recovery}}), encoding="utf-8")
    monkeypatch.setattr(server, "SIGIL_GENERATION_JOBS_PATH", jobs_path)
    monkeypatch.setattr(server, "JOBS", {})
    monkeypatch.setattr(server, "CANCEL_EVENTS", {})
    monkeypatch.setattr(server, "SIGIL_JOB_RECOVERY", {})

    server.resume_sigil_generation_jobs()

    job = server.JOBS[job_id]
    assert job["state"] == "cancelled"
    assert job["completed"] == 2
    assert job["failed"] == 1
    assert job["skipped"] == [{"strref": 4101, "reason": "przerwano przed wznowieniem aplikacji"}]


def test_sigil_catalog_recovery_payload_contains_only_selected_strrefs():
    state = {
        "sigil_categories": {"4100": "item", "4200": "quest"},
        "sigil_text_overrides": {"4100": "Tekst do wznowienia", "4200": "Prywatna niepowiązana korekta"},
        "sigil_voice_routes": {"4100": "narrator", "4200": "annah"},
        "sigil_acting_directions": {"4100": {"custom_instruction": "spokojnie"}, "4200": {"custom_instruction": "szept"}},
    }

    recovered = server._sigil_catalog_recovery_payload([4100], state)

    assert recovered["strrefs"] == [4100]
    assert recovered["generation_state"]["sigil_text_overrides"] == {"4100": "Tekst do wznowienia"}
    assert recovered["generation_state"]["sigil_voice_routes"] == {"4100": "narrator"}
    assert recovered["generation_state"]["sigil_categories"] == {"4100": "item"}
    assert recovered["generation_state"]["sigil_acting_directions"] == {"4100": {"custom_instruction": "spokojnie"}}


def test_sigil_catalog_recovery_payload_preserves_canonical_content_keys(monkeypatch):
    selected = {
        "strref": 4100,
        "content_id": "pst-ee:f879961e267c9c74:4100",
    }
    unrelated = {
        "strref": 4200,
        "content_id": "pst-ee:f879961e267c9c74:4200",
    }
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [selected, unrelated]})
    state = {
        "sigil_voice_routes": {
            "pst-ee:f879961e267c9c74:4100": "narrator",
            "pst-ee:f879961e267c9c74:4200": "annah",
        },
    }

    recovered = server._sigil_catalog_recovery_payload([4100], state)

    assert recovered["generation_state"]["sigil_voice_routes"] == {
        "pst-ee:f879961e267c9c74:4100": "narrator",
    }


def test_sigil_catalog_w4a8_batch_persists_each_audio_sample(monkeypatch, tmp_path):
    state = {"voice_profiles": {"narrator": {"controls": {}}}, "voice_samples": {}}
    model = object.__new__(server.Drama3W4A8Adapter)
    model.engine_id = server.W4A8_ENGINE_ID
    model.sample_rate = 16000
    audio = numpy.zeros(160, dtype=numpy.float32)
    batch_requests = []

    def generate_batch(self, requests, **_kwargs):
        batch_requests.extend(requests)
        return {request["line_id"]: audio for request in requests}

    monkeypatch.setattr(server, "GENERATION_LOCK", threading.Lock())
    monkeypatch.setattr(server, "load_selected_engine", lambda: model)
    monkeypatch.setattr(server.Drama3W4A8Adapter, "generate_batch", generate_batch)
    monkeypatch.setattr(server, "ensure_voice_transcript", lambda _speaker_id, current: current)
    monkeypatch.setattr(server, "profile_reference", lambda *_args: ({"controls": {}}, tmp_path / "reference.wav", None))
    monkeypatch.setattr(server, "_w4a8_generation_requests", lambda lines, *_args: [{"line_id": row["id"]} for row in lines])
    monkeypatch.setattr(server, "finish_generated_audio", lambda samples, _rate: samples)
    monkeypatch.setattr(server, "normalized_voice_controls", lambda *_args: {})
    monkeypatch.setattr(server, "voice_controls_for_speaker", lambda *_args: {})
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "voice-samples")
    monkeypatch.setattr(server, "state_snapshot", lambda: copy.deepcopy(state))
    monkeypatch.setattr(server, "record_runtime_stats", lambda *_args: None)

    def update(transform):
        state.update(transform(copy.deepcopy(state)))
        return copy.deepcopy(state)

    monkeypatch.setattr(server, "update_state", update)
    entries = [
        ({"strref": 4100, "content_id": "pst-ee:f879961e267c9c74:4100"}, "narrator", "Opis pierwszy.", None),
        ({"strref": 4101, "content_id": "pst-ee:f879961e267c9c74:4101"}, "narrator", "Opis drugi.", None),
    ]

    generated = server._generate_sigil_catalog_w4a8_batch(entries, state, threading.Event(), lambda *_args: None)

    assert len(batch_requests) == 2
    assert {row["strref"] for row in generated} == {4100, 4101}
    assert len(state["voice_samples"]["narrator"]) == 2
    assert {row["sigil_catalog_strref"] for row in state["voice_samples"]["narrator"]} == {4100, 4101}


def test_sigil_catalog_resume_uses_current_w4a8_engine_for_batching(monkeypatch):
    items = [
        {
            "strref": strref,
            "content_id": f"pst-ee:f879961e267c9c74:{strref}",
            "english_game_text": f"Item description {strref}.",
            "categories": ["item_description"],
            "project_language_game_text": f"Opis {strref}.",
            "contexts": {"item_descriptions": [{"kind": "description"}]},
            "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
        }
        for strref in (4100, 4101)
    ]
    state = {
        "tts_engine": server.W4A8_ENGINE_ID,
        "sigil_voice_routes": {
            server._sigilCatalogStateKey(item): "narrator" for item in items
        },
        "sigil_text_overrides": {},
        "voice_samples": {},
    }
    job_id = "f" * 32
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": items})
    state_snapshots = []

    def snapshot_state():
        state_snapshots.append(None)
        return copy.deepcopy(state)

    monkeypatch.setattr(server, "state_snapshot", snapshot_state)
    monkeypatch.setattr(server, "JOBS", {
        job_id: {"id": job_id, "state": "queued", "generated": [], "skipped": [], "total": 2},
    })
    monkeypatch.setattr(server, "_persist_sigil_generation_job_locked", lambda _job_id: None)
    monkeypatch.setattr(server, "_saved_sigil_generation_sample", lambda *_args: None)
    captured = []

    def generate_batch(entries, recovered_state, _cancel_event, _progress_callback):
        captured.append((entries, recovered_state))
        return [
            {"strref": int(item["strref"]), "sample_id": f"{int(item['strref']):032x}", "speaker_id": speaker_id}
            for item, speaker_id, _text, _direction in entries
        ]

    monkeypatch.setattr(server, "_generate_sigil_catalog_w4a8_batch", generate_batch)

    server.run_sigil_catalog_content_generation(
        job_id,
        [4100, 4101],
        {"sigil_voice_routes": state["sigil_voice_routes"], "sigil_text_overrides": {}},
        threading.Event(),
    )

    assert len(captured) == 1
    assert len(captured[0][0]) == 2
    assert captured[0][1]["tts_engine"] == server.W4A8_ENGINE_ID
    assert server.JOBS[job_id]["state"] == "completed"
    assert server.JOBS[job_id]["completed"] == 2
    assert len(state_snapshots) == 1


def test_sigil_catalog_w4a8_batch_failure_retries_entries_individually(monkeypatch):
    refs = (4160, 4161, 4162)
    items = [
        {
            "strref": strref,
            "content_id": f"pst-ee:f879961e267c9c74:{strref}",
            "english_game_text": f"Item description {strref}.",
            "categories": ["item_description"],
            "project_language_game_text": f"Opis {strref}.",
            "contexts": {"item_descriptions": [{"kind": "description"}]},
            "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
        }
        for strref in refs
    ]
    state = {
        "tts_engine": server.W4A8_ENGINE_ID,
        "sigil_voice_routes": {str(strref): "narrator" for strref in refs},
        "sigil_text_overrides": {},
        "voice_samples": {},
    }
    job_id = "9" * 32
    calls = []
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": items})
    monkeypatch.setattr(server, "state_snapshot", lambda: copy.deepcopy(state))
    monkeypatch.setattr(server, "JOBS", {
        job_id: {"id": job_id, "state": "queued", "generated": [], "skipped": [], "total": len(refs)},
    })
    monkeypatch.setattr(server, "_persist_sigil_generation_job_locked", lambda *_args: None)
    monkeypatch.setattr(server, "_generate_sigil_catalog_w4a8_batch", lambda *_args: (_ for _ in ()).throw(RuntimeError("awaria partii")))
    monkeypatch.setattr(server, "sigil_catalog_acting_direction", lambda *_args: None)

    def generate(_speaker_id, payload):
        strref = payload["catalog_strref"]
        calls.append(strref)
        if strref == 4161:
            raise RuntimeError("pojedyncza kwestia nie działa")
        return {"id": f"{strref:032x}"}

    monkeypatch.setattr(server, "generate_voice_sample", generate)

    server.run_sigil_catalog_content_generation(job_id, list(refs), state, threading.Event())

    job = server.JOBS[job_id]
    assert calls == list(refs)
    assert [row["strref"] for row in job["generated"]] == [4160, 4162]
    assert job["skipped"] == [{"strref": 4161, "reason": "pojedyncza kwestia nie działa"}]
    assert job["state"] == "completed_with_errors"


def test_sigil_enqueue_storage_failure_rolls_back_own_edit_and_preserves_concurrent_ref(monkeypatch, tmp_path):
    initial_state = {"sigil_text_overrides": {"4100": "Stary tekst", "4200": "Drugi tekst"}}
    monkeypatch.setattr(server, "STATE", copy.deepcopy(initial_state))
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "JOBS", {})
    monkeypatch.setattr(server, "CANCEL_EVENTS", {})
    monkeypatch.setattr(server, "SIGIL_JOB_RECOVERY", {})
    monkeypatch.setattr(server.LOCAL_MODEL_INSTALL_MANAGER, "snapshot", lambda: {"status": "idle"})
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "unloaded"})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)

    def fail_persist():
        server.STATE["sigil_text_overrides"]["4200"] = "Równoległa korekta drugiego STRREF-u"
        raise OSError("read-only sidecar")

    monkeypatch.setattr(server, "_persist_sigil_generation_jobs_locked", fail_persist)
    state_update = lambda current: {
        **current,
        "sigil_text_overrides": {**current["sigil_text_overrides"], "4100": "Nowy tekst"},
    }

    with pytest.raises(server.HTTPException) as error:
        server._enqueue_sigil_generation_job(
            "sigil_catalog", 1, lambda *_args: None, lambda *_args: (),
            state_update, lambda _state: {"strrefs": [4100]},
        )

    assert error.value.status_code == 503
    assert server.STATE["sigil_text_overrides"] == {
        "4100": "Stary tekst", "4200": "Równoległa korekta drugiego STRREF-u",
    }
    assert server.JOBS == {}
    assert server.SIGIL_JOB_RECOVERY == {}


def test_sigil_catalog_polish_text_can_be_saved_for_classified_unlinked_item(monkeypatch):
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "voice_samples": {}}
    item = {
        "strref": 4100,
        "categories": ["item_description"],
        "project_language_game_text": "Stary opis.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    client = _client(monkeypatch, state, [item])

    response = client.put("/api/sigil/catalog/4100/polish-text", json={"text": "Poprawiony opis."})

    assert response.status_code == 200
    assert response.json()["text"] == "Poprawiony opis."
    assert state["sigil_text_overrides"] == {"4100": "Poprawiony opis."}


def test_sigil_catalog_allows_adding_polish_text_to_unlinked_game_entry(monkeypatch):
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "voice_samples": {}}
    item = {
        "strref": 4101,
        "categories": ["unclassified"],
        "english_game_text": "An unlinked explanation from the game.",
        "project_language_game_text": "",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    client = _client(monkeypatch, state, [item])

    response = client.put("/api/sigil/catalog/4101/polish-text", json={"text": "Wyjaśnienie z gry."})

    assert response.status_code == 200
    assert response.json()["text"] == "Wyjaśnienie z gry."
    assert state["sigil_text_overrides"] == {"4101": "Wyjaśnienie z gry."}


def test_ui_reference_with_game_text_is_visible_and_can_be_generated():
    item = {
        "strref": 4103,
        "categories": ["ui_reference"],
        "english_game_text": "ARMOR CLASS. This number represents your overall defense.",
        "project_language_game_text": "KLASA PANCERZA. Ta liczba opisuje twoją obronę.",
        "sources": {"en": [], "en2": []},
    }

    assert server._matchesSigilCatalogFilters(item, "all", "", "", "all", "all", "all")
    assert server._sigilCatalogContentEligible(item, {})


def test_sigil_catalog_accepts_ui_reference_content_filter(monkeypatch):
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "voice_samples": {}}
    item = {
        "strref": 4103,
        "categories": ["ui_reference"],
        "english_game_text": "ARMOR CLASS",
        "project_language_game_text": "KLASA PANCERZA",
        "sources": {"en": [], "en2": []},
    }
    client = _client(monkeypatch, state, [item])

    response = client.get("/api/sigil/catalog?content_type=ui_reference")

    assert response.status_code == 200
    assert [row["strref"] for row in response.json()["items"]] == [4103]


def test_unlinked_english_entry_without_polish_is_visible_but_waits_for_translation():
    item = {
        "strref": 4109,
        "categories": ["other", "missing_polish"],
        "english_game_text": "A complete explanation from the English game TLK.",
        "project_language_game_text": "",
        "sources": {"en": [], "en2": []},
    }

    assert server._matchesSigilCatalogFilters(item, "all", "", "", "all", "all", "all")
    assert not server._sigilCatalogContentEligible(item, {})


def test_empty_catalog_items_are_excluded_from_all_voice_views():
    item = {
        "strref": 4105,
        "categories": ["empty"],
        "english_game_text": "",
        "project_language_game_text": "",
        "sources": {"en": [], "en2": []},
    }

    assert not server._matchesSigilCatalogFilters(item, "all", "", "", "all", "all", "all")


def test_item_name_only_catalog_items_are_visible_separately_from_descriptions():
    item_name = {
        "strref": 4106,
        "categories": ["item"],
        "english_game_text": "Lockpicks",
        "sources": {"en": [], "en2": []},
    }
    item_description = {
        "strref": 4107,
        "categories": ["item_description"],
        "english_game_text": "These tools can open locks.",
        "sources": {"en": [], "en2": []},
    }

    assert server._matchesSigilCatalogFilters(item_name, "all", "", "", "all", "all", "all")
    assert server._matchesSigilCatalogFilters(item_description, "all", "", "", "all", "all", "all")


def test_character_name_only_catalog_items_are_visible_for_optional_audio():
    item = {
        "strref": 4108,
        "categories": ["character_name"],
        "english_game_text": "Fhjull Forked-Tongue",
        "sources": {"en": [], "en2": []},
    }

    assert server._matchesSigilCatalogFilters(item, "all", "", "", "all", "all", "all")


def test_dialogue_item_with_ui_context_stays_visible():
    item = {
        "strref": 4104,
        "categories": ["npc_dialogue"],
        "english_game_text": "The journal is open.",
        "sources": {"en": [], "en2": []},
    }

    assert server._matchesSigilCatalogFilters(item, "all", "", "", "all", "all", "all")


def test_sigil_catalog_audio_generation_saves_text_and_uses_catalog_sample_flow(monkeypatch):
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "voice_samples": {}}
    item = {
        "strref": 4102,
        "categories": ["quest"],
        "english_game_text": "I learned the proper incantation.",
        "project_language_game_text": "Stary opis.",
        "contexts": {"runtime_quests": [{"task_id": "task-1"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": [{"resref": "VT4102"}]},
    }
    generated = {}

    def generate(speaker_id, payload):
        generated.update({"speaker_id": speaker_id, **payload})
        return {"id": "a" * 32, "speaker_id": speaker_id, "text": payload["text"]}

    monkeypatch.setattr(server, "generate_voice_sample", generate)
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, [item])

    response = client.post("/api/sigil/catalog/4102/polish-audio", json={
        "speaker_id": "narrator", "text": "Poprawiony opis.",
    })

    assert response.status_code == 200
    job_id = response.json()["job_id"]
    assert captured.wait(1)
    state["sigil_text_overrides"]["4102"] = "Późniejsza korekta."
    worker(*worker_arguments[0])
    assert client.get(f"/api/generation/{job_id}").json()["state"] == "completed"
    assert generated == {"speaker_id": "narrator", "text": "Poprawiony opis.", "catalog_strref": 4102}
    assert state["sigil_text_overrides"] == {"4102": "Późniejsza korekta."}
    assert state["sigil_voice_routes"] == {"4102": "narrator"}


def test_sigil_catalog_default_voice_route_includes_en2_only_quest(monkeypatch):
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}}
    item = {
        "strref": 4103,
        "categories": ["quest"],
        "english_game_text": "The quest is complete.",
        "project_language_game_text": "Zadanie zostało ukończone.",
        "contexts": {"runtime_quests": [{"task_id": "task-1"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": [{"resref": "VT4103"}]},
    }
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [])
    client = _client(monkeypatch, state, [item])

    response = client.post("/api/sigil/catalog/voice-route/defaults")

    assert response.status_code == 200
    assert response.json()["updated"] == 1
    assert state["sigil_voice_routes"] == {"4103": server.NAMELESS_PROFILE_ID}


def test_sigil_catalog_bulk_generation_uses_and_saves_default_voice_for_en2_quest(monkeypatch):
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "voice_samples": {}}
    item = {
        "strref": 4105,
        "categories": ["quest"],
        "english_game_text": "I learned the proper incantation.",
        "project_language_game_text": "Nauczyłem się odpowiedniej inkantacji.",
        "contexts": {"runtime_quests": [{"task_id": "task-1"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": [{"resref": "VT4105"}]},
    }
    generated = []
    monkeypatch.setattr(server, "generate_voice_sample", lambda speaker, payload: generated.append((speaker, payload)) or {"id": "b" * 32})
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, [item])

    response = client.post("/api/sigil/catalog/polish-audio/bulk", json={"strrefs": [4105]})

    assert response.status_code == 200
    assert captured.wait(1)
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{response.json()['job_id']}").json()
    assert job["state"] == "completed"
    assert job["skipped"] == []
    assert generated == [(server.NAMELESS_PROFILE_ID, {
        "text": "Nauczyłem się odpowiedniej inkantacji.", "catalog_strref": 4105,
    })]
    assert state["sigil_voice_routes"] == {"4105": server.NAMELESS_PROFILE_ID}


def test_sigil_catalog_bulk_generation_infers_confirmed_npc_voice(monkeypatch):
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "voice_samples": {}}
    item = {
        "strref": 4142,
        "categories": ["npc_dialogue"],
        "english_game_text": "The guard steps aside.",
        "project_language_game_text": "Strażnik odsuwa się na bok.",
        "contexts": {
            "npc_dialogues": ["DGRACE"],
            "npc_dialogue_owners": [{"candidates": [{"cre_resref": "GRACE", "name": "Nie-Sława"}]}],
            "area_actor_contexts": [{"actor_name": "Fall-from-Grace"}],
        },
        "sources": {"project_polish_line_ids": [], "en": [], "en2": [{"resref": "VV4142"}]},
    }
    generated = []
    monkeypatch.setattr(
        server, "generate_voice_sample",
        lambda speaker, payload: generated.append((speaker, payload)) or {"id": "c" * 32},
    )
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, [item])
    monkeypatch.setattr(server, "CHARACTER_BY_ID", {"grace": {"speaker_id": "grace"}})
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    monkeypatch.setattr(server, "_persist_sigil_generation_jobs_locked", lambda: None)
    monkeypatch.setattr(server, "JOBS", {})
    monkeypatch.setattr(server, "CANCEL_EVENTS", {})
    monkeypatch.setattr(server, "SIGIL_JOB_RECOVERY", {})
    monkeypatch.setattr(server.LOCAL_MODEL_INSTALL_MANAGER, "snapshot", lambda: {"status": "idle"})
    monkeypatch.setattr(server, "MODEL_STATUS", {"status": "unloaded"})

    response = client.post(
        "/api/sigil/catalog/polish-audio/bulk",
        json={"strrefs": [4142]},
    )

    assert response.status_code == 200
    assert captured.wait(1)
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{response.json()['job_id']}").json()
    assert job["generated"] == [{"strref": 4142, "sample_id": "c" * 32, "speaker_id": "grace"}]
    assert job["skipped"] == []
    assert generated == [("grace", {"text": "Strażnik odsuwa się na bok.", "catalog_strref": 4142})]
    assert state["sigil_voice_routes"] == {"4142": "grace"}


def test_sigil_catalog_npc_dialogue_requires_confirmed_game_context():
    item = {
        "strref": 4143,
        "categories": ["npc_dialogue"],
        "english_game_text": "An unlinked line.",
        "project_language_game_text": "Niepowiązana kwestia.",
        "contexts": {},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }

    assert server._sigilCatalogContentEligible(item, {}) is True


def test_sigil_catalog_npc_dialogue_linked_to_project_is_not_catalog_eligible():
    item = {
        "strref": 4144,
        "categories": ["npc_dialogue"],
        "english_game_text": "A managed project line.",
        "project_language_game_text": "Zarządzana kwestia projektu.",
        "contexts": {"npc_dialogues": ["DGUARD"]},
        "sources": {"project_polish_line_ids": ["line-4144"], "en": [], "en2": []},
    }

    assert server._sigilCatalogContentEligible(item, {}) is False


def test_sigil_catalog_generation_skip_reason_identifies_unconfirmed_game_context():
    item = {
        "strref": 4106,
        "categories": ["quest"],
        "english_game_text": "A quest sentence.",
        "project_language_game_text": "Zdanie zadania.",
        "contexts": {},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": [{"resref": "VT4106"}]},
    }

    assert server._sigilCatalogGenerationSkipReason(item, {}) == (
        "Wpis nie kwalifikuje się do generowania audio."
    )


def test_sigil_catalog_default_voice_route_maps_item_description_to_narrator():
    item = {
        "strref": 4107,
        "categories": ["item_description"],
        "contexts": {"item_descriptions": [{"kind": "description"}]},
    }

    assert server._sigilCatalogDefaultVoiceRoute(item, {}) == "narrator"


def test_sigil_catalog_acting_direction_is_bound_to_text_and_voice(monkeypatch):
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "sigil_acting_directions": {}, "voice_samples": {}}
    item = {
        "strref": 4106,
        "categories": ["item_description"],
        "project_language_game_text": "Stary opis.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    client = _client(monkeypatch, state, [item])

    response = client.put("/api/sigil/catalog/4106/acting-direction", json={
        "speaker_id": "narrator", "text": "Nowy opis.", "intent": "curious",
        "delivery": "whisper", "custom_instruction": "krótka pauza",
    })

    assert response.status_code == 200
    stored = state["sigil_acting_directions"]["4106"]
    assert stored["speaker_id"] == "narrator"
    assert stored["text_sha256"] == server.text_hash("Nowy opis.")
    assert stored["intent"] == "curious"
    assert stored["delivery"] == "whisper"
    assert state["sigil_text_overrides"] == {"4106": "Nowy opis."}
    assert state["sigil_voice_routes"] == {"4106": "narrator"}


def test_sigil_catalog_generation_uses_only_matching_saved_acting_direction(monkeypatch):
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {"4107": "Nowy opis."},
        "sigil_voice_routes": {}, "sigil_acting_directions": {"4107": {
            "speaker_id": "narrator", "text_sha256": server.text_hash("Stary opis."),
            "intent": "angry", "delivery": "shout", "custom_instruction": "",
        }}, "voice_samples": {},
    }
    item = {
        "strref": 4107, "categories": ["item_description"], "project_language_game_text": "Stary opis.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    generated = {}
    monkeypatch.setattr(server, "generate_voice_sample", lambda speaker_id, payload: generated.update({"speaker_id": speaker_id, **payload}) or {"id": "c" * 32})
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, [item])

    response = client.post("/api/sigil/catalog/4107/polish-audio", json={"speaker_id": "narrator", "text": "Nowy opis."})

    assert response.status_code == 200
    assert captured.wait(1)
    worker(*worker_arguments[0])
    assert "performance_instruction" not in generated


def test_sigil_catalog_generation_passes_matching_direction_to_voice_pipeline(monkeypatch):
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {"4108": "Nowy opis."},
        "sigil_voice_routes": {}, "sigil_acting_directions": {"4108": {
            "speaker_id": "narrator", "text_sha256": server.text_hash("Nowy opis."),
            "intent": "curious", "delivery": "whisper", "custom_instruction": "krótka pauza",
        }}, "voice_samples": {},
    }
    item = {
        "strref": 4108, "categories": ["item_description"], "project_language_game_text": "Stary opis.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    generated = {}
    monkeypatch.setattr(server, "generate_voice_sample", lambda speaker_id, payload: generated.update({"speaker_id": speaker_id, **payload}) or {"id": "d" * 32})
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, [item])

    response = client.post("/api/sigil/catalog/4108/polish-audio", json={"speaker_id": "narrator", "text": "Nowy opis."})

    assert response.status_code == 200
    assert captured.wait(1)
    worker(*worker_arguments[0])
    assert generated["performance_instruction"] == (
        "Convey natural curiosity with light, conversational emphasis. Speak in a quiet whisper. krótka pauza"
    )
    assert generated["acting_direction"]["text_sha256"] == server.text_hash("Nowy opis.")


def test_sigil_catalog_single_generation_conflict_does_not_save_requested_text_or_voice(monkeypatch):
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "voice_samples": {}}
    item = {
        "strref": 4108, "categories": ["item_description"], "project_language_game_text": "Opis z gry.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    client = _client(monkeypatch, state, [item])
    monkeypatch.setattr(server, "project_jobs_active", lambda: True)

    response = client.post("/api/sigil/catalog/4108/polish-audio", json={
        "speaker_id": "narrator", "text": "Tekst oczekujący na generowanie.",
    })

    assert response.status_code == 409
    assert state["sigil_text_overrides"] == {}
    assert state["sigil_voice_routes"] == {}


def test_sigil_catalog_en2_generation_uses_background_job_and_refreshable_status(monkeypatch):
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "voice_samples": {}}
    client = _client(monkeypatch, state, [])
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {"items": [{"source": "revoiced", "strref": 4140}]})
    monkeypatch.setattr(server, "_sigilEnglishSourceStrrefs", lambda: frozenset())
    generated = []

    def generate(strref, payload):
        generated.append((strref, payload.copy()))
        return {"id": "e" * 32, "speaker_id": payload["speaker_id"], "revoiced_strref": strref}

    monkeypatch.setattr(server, "generate_revoiced_polish_audio", generate)
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch, "run_sigil_revoiced_generation")

    response = client.post("/api/sigil/revoiced/4140/polish-audio", json={
        "speaker_id": "narrator", "text": "Tekst EN2 do nagrania.",
    })

    assert response.status_code == 200
    assert response.json()["kind"] == "sigil_revoiced"
    assert captured.wait(1)
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{response.json()['job_id']}").json()
    assert job["state"] == "completed"
    assert job["generated"] == [{"strref": 4140, "sample_id": "e" * 32, "speaker_id": "narrator"}]
    assert generated == [(4140, {"speaker_id": "narrator", "text": "Tekst EN2 do nagrania."})]


def test_sigil_en2_bulk_generation_resolves_refs_and_keeps_en_precedence(monkeypatch, tmp_path):
    state = {
        "revoiced_voice_routes": {"4140": "able"},
        "voice_samples": {},
    }
    catalog_items = [
        {"strref": 4140, "sources": {"en": [], "en2": [{}]}, "speakers": [{"speaker_id": "able"}]},
        {"strref": 4141, "sources": {"en": [{}], "en2": [{}]}, "speakers": [{"speaker_id": "able"}]},
        {"strref": 4142, "sources": {"en": [], "en2": [{}]}, "speakers": [{"speaker_id": "able"}]},
    ]
    report_items = [
        {"source": "revoiced", "strref": 4140, "scope": "dialogue", "dialog_resources": ["DIALOG"], "polish_text": "Tłumaczenie gry."},
        {"source": "revoiced", "strref": 4141, "scope": "dialogue", "dialog_resources": ["DIALOG"], "polish_text": "Nie używaj audio EN2."},
        {"source": "revoiced", "strref": 4142, "scope": "dialogue", "dialog_resources": ["DIALOG"], "polish_text": ""},
    ]
    generated = []
    monkeypatch.setattr(server, "generate_revoiced_polish_audio", lambda strref, payload: generated.append((strref, payload.copy())) or {
        "id": "f" * 32, "speaker_id": payload["speaker_id"], "revoiced_strref": strref,
    })
    monkeypatch.setattr(server, "SIGIL_GENERATION_JOBS_PATH", tmp_path / "sigil-jobs.json")
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {"items": report_items})
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch, "run_sigil_revoiced_batch_generation")
    client = _client(monkeypatch, state, catalog_items)

    response = client.post("/api/sigil/revoiced/polish-audio/bulk", json={
        "strrefs": [4140, 4141, 4142, 4143],
        "overrides": {"4140": {"speaker_id": "narrator", "text": "Poprawiony tekst EN2."}},
    })

    assert response.status_code == 200
    assert response.json()["kind"] == "sigil_revoiced_batch"
    assert response.json()["total"] == 4
    assert captured.wait(1)
    recovery = server.SIGIL_JOB_RECOVERY[response.json()["job_id"]]["payload"]
    assert recovery["lines"] == [{"strref": 4140, "speaker_id": "narrator", "text": "Poprawiony tekst EN2."}]
    assert [item["strref"] for item in recovery["initial_skipped"]] == [4141, 4142, 4143]
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{response.json()['job_id']}").json()
    assert job["state"] == "completed_with_errors"
    assert job["completed"] == 4
    assert job["generated"] == [{"strref": 4140, "sample_id": "f" * 32, "speaker_id": "narrator"}]
    assert job["skipped"] == [
        {"strref": 4141, "reason": "EN ma pierwszeństwo; wpis EN2 pominięto."},
        {"strref": 4142, "reason": "Brak polskiego tekstu."},
        {"strref": 4143, "reason": "Brak wpisu w źródle EN2."},
    ]
    assert generated == [(4140, {"speaker_id": "narrator", "text": "Poprawiony tekst EN2."})]


def test_sigil_en2_bulk_approval_updates_selected_samples_and_reports_skips(monkeypatch):
    state = {"voice_samples": {
        "narrator": [
            {"id": "1" * 32, "purpose": "revoiced-polish", "revoiced_strref": 4140, "created_at": "2026-01-01T10:00:00", "approved": False},
            {"id": "2" * 32, "purpose": "revoiced-polish", "revoiced_strref": 4140, "created_at": "2026-01-02T10:00:00", "approved": False},
            {"id": "3" * 32, "purpose": "revoiced-polish", "revoiced_strref": 4141, "approved": False},
            {"id": "4" * 32, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4140, "approved": False},
        ],
    }}
    client = _client(monkeypatch, state, [])
    def availableSamples(current, *_args):
        indexed = {}
        for samples in current.get("voice_samples", {}).values():
            for sample in samples:
                if sample.get("purpose") == "revoiced-polish":
                    indexed.setdefault(int(sample["revoiced_strref"]), []).append(sample)
        return indexed

    monkeypatch.setattr(server, "revoiced_voice_audio_index", availableSamples)

    response = client.put("/api/sigil/revoiced/polish-audio/approval", json={
        "strrefs": [4140, 4141, 4142], "approved": True,
    })

    assert response.status_code == 200
    assert response.json() == {
        "updated": 2,
        "already_available": [],
        "skipped": [{"strref": 4142, "reason": "Brak polskiego audio."}],
    }
    assert [sample["approved"] for sample in state["voice_samples"]["narrator"]] == [False, True, True, False]
    revoke = client.put("/api/sigil/revoiced/polish-audio/approval", json={
        "strrefs": [4140], "approved": False,
    })
    assert revoke.status_code == 200
    assert revoke.json() == {"updated": 2, "already_available": [], "skipped": []}
    assert [sample["approved"] for sample in state["voice_samples"]["narrator"]] == [False, False, True, False]


def test_polish_audio_sample_approval_accepts_shared_en_and_en2_strref(monkeypatch, tmp_path):
    sample_id = "a" * 32
    speaker_dir = tmp_path / "narrator"
    speaker_dir.mkdir()
    (speaker_dir / f"{sample_id}.wav").write_bytes(b"audio")
    state = {"voice_samples": {"narrator": [{
        "id": sample_id, "purpose": "revoiced-polish", "revoiced_strref": 4144, "approved": False,
    }]}}
    item = {"strref": 4144, "sources": {"en": [{"resref": "EN4144"}], "en2": [{"resref": "EN24144"}]}}
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    client = _client(monkeypatch, state, [item])

    response = client.post(f"/api/revoiced/4144/polish-audio/{sample_id}/approval", json={"approved": True})

    assert response.status_code == 200
    assert state["voice_samples"]["narrator"][0]["approved"] is True


def test_sigil_catalog_strrefs_can_select_missing_en2_audio_without_touching_project_audio(monkeypatch, tmp_path):
    state = {"voice_samples": {"narrator": [
        {"id": "5" * 32, "purpose": "revoiced-polish", "revoiced_strref": 4141},
        {"id": "6" * 32, "purpose": "revoiced-polish", "revoiced_strref": 4142},
    ]}}
    items = [
        {"strref": 4140, "categories": ["journal"], "english_game_text": "Journal entry.",
         "project_language_game_text": "Wpis dziennika.", "contexts": {"journal_entries": [{"kind": "journal"}]},
         "sources": {"en": [], "en2": [{"resref": "ONLY2", "group_id": "read_aloud", "audio": {"exists": True}}]}},
        {"strref": 4141, "categories": ["journal"], "english_game_text": "Another entry.",
         "project_language_game_text": "Kolejny wpis.", "contexts": {"journal_entries": [{"kind": "journal"}]},
         "sources": {"en": [], "en2": [{"resref": "HASPL", "group_id": "read_aloud", "audio": {"exists": True}}]}},
        {"strref": 4142, "categories": ["other"], "sources": {"en": [{"resref": "BOTH"}], "en2": [{"resref": "BOTH2"}]}},
        {"strref": 4143, "categories": ["journal"], "english_game_text": "Not a spoken entry.",
         "project_language_game_text": "Nie jest odczytywany.", "contexts": {"journal_entries": [{"kind": "journal"}]},
         "sources": {"en": [], "en2": [{"resref": "TABLE", "group_id": "journal_table", "audio": {"exists": True}}]}},
        {"strref": 4144, "categories": ["npc_dialogue"], "english_game_text": "A mod dialogue.",
         "project_language_game_text": "Dialog z moda.", "contexts": {"npc_dialogues": ["DIALOG"]},
         "sources": {"en": [], "en2": [{"resref": "MODLINE", "group_id": "dialogue", "audio": {"exists": True}}]}},
    ]
    catalog_path = tmp_path / "sigil-catalog.json"
    catalog_path.touch()
    monkeypatch.setattr(server, "SIGIL_CATALOG_PATH", catalog_path)
    monkeypatch.setattr(server, "_sigilAudioStatusSets", lambda *_args: (set(), set()))
    monkeypatch.setattr(server, "revoiced_voice_audio_index", lambda *_args: {4141: [{}], 4142: [{}]})
    monkeypatch.setattr(server, "sigil_catalog_audio_index", lambda *_args: {})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {"items": [
        {"source": "revoiced", "strref": 4144},
    ]})
    client = _client(monkeypatch, state, items)

    missing = client.get("/api/sigil/catalog/strrefs?revoiced_audio=missing_audio")
    present = client.get("/api/sigil/catalog/strrefs?revoiced_audio=has_audio")

    assert missing.status_code == 200
    assert missing.json()["strrefs"] == [4140, 4144]
    assert present.status_code == 200
    assert present.json()["strrefs"] == [4141]


def test_sigil_en2_bulk_generation_cancels_between_entries(monkeypatch, tmp_path):
    state = {"revoiced_voice_routes": {"4150": "narrator", "4151": "narrator"}, "voice_samples": {}}
    catalog_items = [
        {"strref": value, "sources": {"en": [], "en2": [{}]}, "speakers": [{"speaker_id": "able"}]}
        for value in (4150, 4151)
    ]
    report_items = [
        {"source": "revoiced", "strref": value, "scope": "dialogue", "dialog_resources": ["DIALOG"], "polish_text": f"Tekst {value}."}
        for value in (4150, 4151)
    ]
    monkeypatch.setattr(server, "SIGIL_GENERATION_JOBS_PATH", tmp_path / "sigil-jobs.json")
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {"items": report_items})
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch, "run_sigil_revoiced_batch_generation")
    client = _client(monkeypatch, state, catalog_items)
    response = client.post("/api/sigil/revoiced/polish-audio/bulk", json={
        "strrefs": [4150, 4151],
        "overrides": {"4150": {"speaker_id": "narrator"}, "4151": {"speaker_id": "narrator"}},
    })
    assert response.status_code == 200
    assert captured.wait(1)
    assert worker_arguments[0][2] == []
    assert worker_arguments[0][1] == [
        {"strref": 4150, "speaker_id": "narrator", "text": "Tekst 4150."},
        {"strref": 4151, "speaker_id": "narrator", "text": "Tekst 4151."},
    ]
    cancel_event = worker_arguments[0][-1]
    generated = []

    def generate(strref, payload):
        generated.append((strref, payload.copy()))
        cancel_event.set()
        return {"id": "a" * 32, "speaker_id": payload["speaker_id"]}

    monkeypatch.setattr(server, "generate_revoiced_polish_audio", generate)
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{response.json()['job_id']}").json()
    assert job["state"] == "cancelled"
    assert job["completed"] == 2
    assert job["generated"] == [{"strref": 4150, "sample_id": "a" * 32, "speaker_id": "narrator"}]
    assert job["skipped"] == [{"strref": 4151, "reason": "przerwano przed wykonaniem"}]
    assert generated == [(4150, {"speaker_id": "narrator", "text": "Tekst 4150."})]


def test_sigil_en2_bulk_retries_once_after_engine_returns_empty_audio(monkeypatch, tmp_path):
    state = {"revoiced_voice_routes": {"4152": "narrator"}, "voice_samples": {}}
    catalog_items = [{"strref": 4152, "sources": {"en": [], "en2": [{}]}, "speakers": [{"speaker_id": "narrator"}]}]
    report_items = [{"source": "revoiced", "strref": 4152, "scope": "dialogue",
                     "dialog_resources": ["DIALOG"], "polish_text": "Wypowiedz tekst."}]
    monkeypatch.setattr(server, "SIGIL_GENERATION_JOBS_PATH", tmp_path / "sigil-jobs.json")
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {"items": report_items})
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch, "run_sigil_revoiced_batch_generation")
    client = _client(monkeypatch, state, catalog_items)
    response = client.post("/api/sigil/revoiced/polish-audio/bulk", json={"strrefs": [4152]})
    assert response.status_code == 200
    assert captured.wait(1)
    calls = []

    def generate(strref, payload):
        calls.append((strref, payload.copy()))
        if len(calls) == 1:
            raise server.HTTPException(
                status_code=500,
                detail="Nie udało się wygenerować próbki Drama 3 · W4A8 · PyTorch: "
                       "Silnik zwrócił pusty lub zbyt krótki plik audio (poniżej 0,1 s).",
            )
        return {"id": "c" * 32, "speaker_id": payload["speaker_id"]}

    monkeypatch.setattr(server, "generate_revoiced_polish_audio", generate)
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{response.json()['job_id']}").json()

    assert job["state"] == "completed"
    assert job["generated"] == [{"strref": 4152, "sample_id": "c" * 32, "speaker_id": "narrator"}]
    assert job["skipped"] == []
    assert len(calls) == 2


def test_sigil_en2_bulk_accepts_uncategorized_entries_like_single_generation(monkeypatch, tmp_path):
    state = {"revoiced_voice_routes": {"4153": "narrator"}, "voice_samples": {}}
    catalog_items = [{"strref": 4153, "sources": {"en": [], "en2": [{}]}, "speakers": [{"speaker_id": "narrator"}]}]
    report_items = [{"source": "revoiced", "strref": 4153, "scope": "read_aloud",
                     "category": "unclassified", "polish_text": "Wpis bez przypisanej kategorii."}]
    monkeypatch.setattr(server, "SIGIL_GENERATION_JOBS_PATH", tmp_path / "sigil-jobs.json")
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {"items": report_items})
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch, "run_sigil_revoiced_batch_generation")
    client = _client(monkeypatch, state, catalog_items)

    response = client.post("/api/sigil/revoiced/polish-audio/bulk", json={"strrefs": [4153]})

    assert response.status_code == 200
    assert captured.wait(1)
    assert worker_arguments[0][1] == [{
        "strref": 4153, "speaker_id": "narrator", "text": "Wpis bez przypisanej kategorii.",
    }]
    assert worker_arguments[0][2] == []


def test_sigil_en2_batch_generation_resumes_from_saved_text_and_voice(monkeypatch, tmp_path):
    job_id = "9" * 32
    jobs_path = tmp_path / "sigil-jobs.json"
    saved_job = {
        "id": job_id, "kind": "sigil_revoiced_batch", "state": "running", "total": 2,
        "completed": 1, "failed": 0, "current": 4150,
        "generated": [{"strref": 4150, "sample_id": "b" * 32, "speaker_id": "able"}], "skipped": [],
    }
    saved_recovery = {"kind": "sigil_revoiced_batch", "payload": {
        "lines": [
            {"strref": 4150, "speaker_id": "able", "text": "Tekst 4150."},
            {"strref": 4151, "speaker_id": "narrator", "text": "Poprawka 4151."},
        ],
        "initial_skipped": [{"strref": 4152, "reason": "Brak polskiego tekstu."}],
    }}
    jobs_path.write_text(json.dumps({job_id: {"job": saved_job, "recovery": saved_recovery}}), encoding="utf-8")
    monkeypatch.setattr(server, "SIGIL_GENERATION_JOBS_PATH", jobs_path)
    monkeypatch.setattr(server, "JOBS", {})
    monkeypatch.setattr(server, "CANCEL_EVENTS", {})
    monkeypatch.setattr(server, "SIGIL_JOB_RECOVERY", {})
    captured = threading.Event()
    worker_arguments = []

    def capture_worker(*arguments):
        worker_arguments.append(arguments)
        captured.set()

    monkeypatch.setattr(server, "run_sigil_revoiced_batch_generation", capture_worker)
    server.resume_sigil_generation_jobs()
    assert captured.wait(1)
    assert worker_arguments[0][0:3] == (job_id, saved_recovery["payload"]["lines"], saved_recovery["payload"]["initial_skipped"])
    assert server.JOBS[job_id]["state"] == "queued"
    assert worker_arguments[0][-1].is_set() is False


def test_sigil_catalog_audio_quality_check_returns_informational_report(monkeypatch, tmp_path):
    sample_id = "e" * 32
    audio_root = tmp_path / "voices"
    audio_path = audio_root / "narrator" / f"{sample_id}.wav"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"valid stub")
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {"4109": "Poprawiony opis."},
        "sigil_voice_routes": {"4109": "narrator"}, "voice_samples": {"narrator": [{
            "id": sample_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4109,
            "text": "Poprawiony opis.", "text_sha256": server.text_hash("Poprawiony opis."), "approved": False,
        }]},
    }
    item = {
        "strref": 4109, "categories": ["item_description"], "project_language_game_text": "Oryginalny opis.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }

    class StubAsrRuntime:
        def status(self): return {"ready": True}
        def transcribe(self, _audio_bytes): return {"text": "Poprawiony opis."}

    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", audio_root)
    monkeypatch.setattr(server, "_asr_runtime", lambda: StubAsrRuntime())
    monkeypatch.setattr(server, "_read_bounded_quality_audio", lambda _path: b"stable audio bytes")
    monkeypatch.setattr(server, "analyze_audio", lambda _audio: {"duration_seconds": 1.0, "sample_rate": 24000, "warnings": []})
    client = _client(monkeypatch, state, [item])

    response = client.post(f"/api/sigil/catalog/4109/polish-audio/{sample_id}/quality-check")

    assert response.status_code == 200
    result = response.json()
    assert result["strref"] == 4109
    assert result["sample_id"] == sample_id
    assert result["recognized_text"] == "Poprawiony opis."
    assert result["comparison"]["wer"] == 0
    assert result["waveform"]["sample_rate"] == 24000
    assert result["informational_only"] is True


def test_sigil_catalog_quality_check_rejects_audio_from_another_content_version(monkeypatch, tmp_path):
    sample_id = "c" * 32
    audio_root = tmp_path / "voices"
    audio_path = audio_root / "narrator" / f"{sample_id}.wav"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"valid stub")
    text = "Opis przedmiotu."
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {},
             "voice_samples": {"narrator": [{
                 "id": sample_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4109,
                 "sigil_catalog_content_id": "pst-ee:bbbbbbbbbbbbbbbb:4109",
                 "text_sha256": server.text_hash(text),
             }]}}
    item = {"strref": 4109, "content_id": "pst-ee:aaaaaaaaaaaaaaaa:4109",
            "categories": ["item_description"], "project_language_game_text": text,
            "sources": {"project_polish_line_ids": [], "en": [], "en2": []}}
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", audio_root)
    client = _client(monkeypatch, state, [item])

    response = client.post(f"/api/sigil/catalog/4109/polish-audio/{sample_id}/quality-check")

    assert response.status_code == 404
    assert "Nie znaleziono próbki" in response.json()["detail"]


def test_sigil_catalog_audio_quality_rejects_stale_text_before_whisper(monkeypatch, tmp_path):
    sample_id = "a" * 32
    audio_root = tmp_path / "voices"
    audio_path = audio_root / "narrator" / f"{sample_id}.wav"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"valid stub")
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {"4110": "Bieżący tekst."},
        "sigil_voice_routes": {"4110": "narrator"}, "voice_samples": {"narrator": [{
            "id": sample_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4110,
            "text": "Stary tekst.", "text_sha256": server.text_hash("Stary tekst."),
        }]},
    }
    item = {
        "strref": 4110, "categories": ["item_description"], "project_language_game_text": "Źródło.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", audio_root)
    client = _client(monkeypatch, state, [item])

    response = client.post(f"/api/sigil/catalog/4110/polish-audio/{sample_id}/quality-check")

    assert response.status_code == 409
    assert "innego tekstu" in response.json()["detail"]


def test_sigil_catalog_audio_quality_rejects_audio_replaced_during_whisper(monkeypatch, tmp_path):
    sample_id = "b" * 32
    audio_root = tmp_path / "voices"
    audio_path = audio_root / "narrator" / f"{sample_id}.wav"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"valid stub")
    text = "Stabilny opis."
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {"4111": text},
        "sigil_voice_routes": {"4111": "narrator"}, "voice_samples": {"narrator": [{
            "id": sample_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4111,
            "text": text, "text_sha256": server.text_hash(text),
        }]},
    }
    item = {
        "strref": 4111, "categories": ["item_description"], "project_language_game_text": "Źródło.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }

    class ReplacingAsrRuntime:
        def status(self): return {"ready": True}
        def transcribe(self, _audio_bytes): return {"text": text}

    reads = iter((b"first audio", b"replaced audio"))
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", audio_root)
    monkeypatch.setattr(server, "_asr_runtime", lambda: ReplacingAsrRuntime())
    monkeypatch.setattr(server, "_read_bounded_quality_audio", lambda _path: next(reads))
    monkeypatch.setattr(server, "analyze_audio", lambda _audio: {"duration_seconds": 1.0, "sample_rate": 24000, "warnings": []})
    client = _client(monkeypatch, state, [item])

    response = client.post(f"/api/sigil/catalog/4111/polish-audio/{sample_id}/quality-check")

    assert response.status_code == 409
    assert "zmieniło się" in response.json()["detail"]


def test_sigil_catalog_audio_quality_rejects_symlinked_speaker_directory(monkeypatch, tmp_path):
    sample_id = "c" * 32
    audio_root = tmp_path / "voices"
    speaker_directory = audio_root / "narrator"
    speaker_directory.mkdir(parents=True)
    (speaker_directory / f"{sample_id}.wav").write_bytes(b"outside audio")
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {"4112": "Opis."},
        "sigil_voice_routes": {"4112": "narrator"}, "voice_samples": {"narrator": [{
            "id": sample_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4112,
            "text": "Opis.", "text_sha256": server.text_hash("Opis."),
        }]},
    }
    item = {
        "strref": 4112, "categories": ["item_description"], "project_language_game_text": "Źródło.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", audio_root)
    original_is_symlink = server.Path.is_symlink
    monkeypatch.setattr(server.Path, "is_symlink", lambda path: path == speaker_directory or original_is_symlink(path))
    client = _client(monkeypatch, state, [item])

    response = client.post(f"/api/sigil/catalog/4112/polish-audio/{sample_id}/quality-check")

    assert response.status_code == 404


def test_sigil_catalog_approval_rejects_audio_generated_from_older_text(monkeypatch):
    sample_id = "b" * 32
    state = {
        "sigil_categories": {},
        "sigil_text_overrides": {"4103": "Nowszy tekst."},
        "sigil_voice_routes": {},
        "voice_samples": {"narrator": [{
            "id": sample_id,
            "purpose": "sigil-catalog-polish",
            "sigil_catalog_strref": 4103,
            "text": "Starszy tekst.",
            "text_sha256": server.text_hash("Starszy tekst."),
            "approved": False,
        }]},
    }
    item = {
        "strref": 4103,
        "categories": ["item_description"],
        "project_language_game_text": "Oryginalny opis.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    client = _client(monkeypatch, state, [item])

    response = client.post(
        f"/api/sigil/catalog/4103/polish-audio/{sample_id}/approval", json={"approved": True},
    )

    assert response.status_code == 409
    assert state["voice_samples"]["narrator"][0]["approved"] is False


def test_sigil_catalog_approval_accepts_audio_for_current_text(monkeypatch, tmp_path):
    sample_id = "d" * 32
    audio_dir = tmp_path / "narrator"
    audio_dir.mkdir()
    (audio_dir / f"{sample_id}.wav").write_bytes(b"audio")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    current_text = "Aktualny opis."
    state = {
        "sigil_categories": {},
        "sigil_text_overrides": {"4105": current_text},
        "sigil_voice_routes": {},
        "voice_samples": {"narrator": [{
            "id": sample_id,
            "purpose": "sigil-catalog-polish",
            "sigil_catalog_strref": 4105,
            "text": current_text,
            "text_sha256": server.text_hash(current_text),
            "approved": False,
        }]},
    }
    item = {
        "strref": 4105,
        "categories": ["item_description"],
        "project_language_game_text": "Oryginalny opis.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    client = _client(monkeypatch, state, [item])

    response = client.post(
        f"/api/sigil/catalog/4105/polish-audio/{sample_id}/approval", json={"approved": True},
    )

    assert response.status_code == 200
    assert state["voice_samples"]["narrator"][0]["approved"] is True


def test_sigil_catalog_details_expose_corrected_text_and_only_allow_unlinked_categories():
    state = {"sigil_text_overrides": {"4104": "Poprawiony tekst."}, "sigil_voice_routes": {"4104": "narrator"}}
    item = {
        "strref": 4104,
        "categories": ["item_description"],
        "project_language_game_text": "Tekst gry.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }

    details = server._sigilCatalogContentDetails(item, state, None, {})
    linked_item = item | {"sources": {"project_polish_line_ids": ["project-line"]}}
    linked_details = server._sigilCatalogContentDetails(linked_item, state, None, {})
    en2_item = item | {"sources": {"project_polish_line_ids": [], "en": [], "en2": [{"resref": "EN2"}]}}
    en2_details = server._sigilCatalogContentDetails(en2_item, state, None, {})

    assert details["sigil_polish_text"] == "Poprawiony tekst."
    assert details["sigil_can_generate"] is True
    assert linked_details["sigil_can_generate"] is False
    assert en2_details["sigil_can_generate"] is True


def test_sigil_catalog_details_prefer_versioned_content_state_over_legacy_strref_state():
    content_id = f"pst-ee:{'a' * 16}:4104"
    item = {
        "content_id": content_id,
        "strref": 4104,
        "categories": ["item_description"],
        "project_language_game_text": "Tekst gry.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    state = {
        "sigil_text_overrides": {"4104": "Stara wersja", content_id: "Poprawka dla tej wersji"},
        "sigil_voice_routes": {"4104": "ann", content_id: "narrator"},
    }

    details = server._sigilCatalogContentDetails(item, state, None, {})

    assert details["sigil_polish_text"] == "Poprawka dla tej wersji"
    assert details["sigil_voice_route"] == "narrator"


def test_sigil_catalog_bulk_approval_updates_current_audio_and_skips_stale_text(monkeypatch, tmp_path):
    current_id = "e" * 32
    stale_id = "f" * 32
    audio_dir = tmp_path / "narrator"
    audio_dir.mkdir()
    for sample_id in (current_id, stale_id):
        (audio_dir / f"{sample_id}.wav").write_bytes(b"audio")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    current_text = "Aktualny opis."
    state = {
        "sigil_categories": {},
        "sigil_text_overrides": {"4110": current_text},
        "sigil_voice_routes": {},
        "voice_samples": {"narrator": [
            {"id": current_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4110,
             "sigil_catalog_content_id": "pst-ee:aaaaaaaaaaaaaaaa:4110",
             "text_sha256": server.text_hash(current_text), "approved": False},
            {"id": stale_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4111,
             "sigil_catalog_content_id": "pst-ee:bbbbbbbbbbbbbbbb:4111",
             "text_sha256": server.text_hash("Inny opis."), "approved": False},
        ]},
    }
    items = [
        {"strref": 4110, "content_id": "pst-ee:aaaaaaaaaaaaaaaa:4110",
         "categories": ["item_description"], "project_language_game_text": "Opis.",
         "sources": {"project_polish_line_ids": ["project-linked-4110"], "en": [], "en2": []}},
        {"strref": 4111, "content_id": "pst-ee:aaaaaaaaaaaaaaaa:4111",
         "categories": ["item_description"], "project_language_game_text": "Inny opis.",
         "sources": {"project_polish_line_ids": [], "en": [], "en2": []}},
    ]
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": items})
    client = _client(monkeypatch, state, items)

    response = client.put(
        "/api/sigil/catalog/polish-audio/approval",
        json={"strrefs": [4110, 4111], "approved": True},
    )

    assert response.status_code == 200
    assert response.json()["updated"] == 1
    assert response.json()["skipped"] == 1
    assert response.json()["activated"] == 1
    assert response.json()["approved"] is True
    assert response.json()["skipped_strrefs"] == [{"strref": 4111, "reason": "wpis katalogu zmienił się od wygenerowania próbki"}]
    assert [sample["approved"] for sample in state["voice_samples"]["narrator"]] == [True, False]
    assert state["sigil_active_catalog_samples"] == {"pst-ee:aaaaaaaaaaaaaaaa:4110": current_id}
    audioIndex = server.sigil_catalog_audio_index(state, {"items": items})
    counts = server._sigilStatusCounts(items, set(), set(), sigilAudioByStrref=audioIndex)
    assert counts["item_description_generated_strrefs"] == 1
    assert counts["item_description_approved_strrefs"] == 1


def test_sigil_catalog_bulk_approval_reports_selected_entries_without_audio(monkeypatch, tmp_path):
    sample_id = "d" * 32
    audio_dir = tmp_path / "narrator"
    audio_dir.mkdir()
    (audio_dir / f"{sample_id}.wav").write_bytes(b"audio")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    text = "Aktualny opis."
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {"4113": text}, "sigil_voice_routes": {},
        "voice_samples": {"narrator": [{
            "id": sample_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4113,
            "text_sha256": server.text_hash(text), "approved": False,
        }]},
    }
    items = [
        {"strref": 4113, "categories": ["item_description"], "project_language_game_text": "Opis.", "sources": {"project_polish_line_ids": [], "en": [], "en2": []}},
        {"strref": 4114, "categories": ["item_description"], "project_language_game_text": "Opis bez audio.", "sources": {"project_polish_line_ids": [], "en": [], "en2": []}},
    ]
    client = _client(monkeypatch, state, items)

    response = client.put("/api/sigil/catalog/polish-audio/approval", json={"strrefs": [4113, 4114], "approved": True})

    assert response.status_code == 200
    assert response.json()["updated"] == 1
    assert response.json()["skipped"] == 1
    assert response.json()["skipped_strrefs"] == [{"strref": 4114, "reason": "brak aktualnego audio katalogu"}]


def test_sigil_catalog_bulk_generation_runs_as_trackable_background_job(monkeypatch):
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    state = {
        "sigil_categories": {},
        "sigil_text_overrides": {"4120": "Poprawiony tekst."},
        "sigil_voice_routes": {"4120": "narrator"},
        "voice_samples": {},
    }
    item = {
        "strref": 4120,
        "categories": ["item_description"],
        "project_language_game_text": "Opis gry.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    generated = []
    monkeypatch.setattr(server, "generate_voice_sample", lambda speaker, payload: generated.append((speaker, payload)) or {"id": "a" * 32})
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, [item])

    response = client.post("/api/sigil/catalog/polish-audio/bulk", json={"strrefs": [4120]})

    assert response.status_code == 200
    assert response.json()["kind"] == "sigil_catalog"
    assert response.json()["total"] == 1
    job_id = response.json()["job_id"]
    assert captured.wait(1)
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{job_id}").json()
    assert job["state"] == "completed"
    assert job["generated"] == [{"strref": 4120, "sample_id": "a" * 32, "speaker_id": "narrator"}]
    assert job["skipped"] == []
    assert generated == [("narrator", {"text": "Poprawiony tekst.", "catalog_strref": 4120})]


def test_sigil_catalog_bulk_generation_accepts_polish_game_text_without_english_audio(monkeypatch):
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {},
        "sigil_voice_routes": {"4124": "narrator"}, "voice_samples": {},
    }
    item = {
        "strref": 4124,
        "categories": ["item_description"],
        "english_game_text": "A description that has no recorded source audio.",
        "project_language_game_text": "Polski opis z plików gry.",
        "contexts": {"item_descriptions": [{"kind": "description"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    generated = []
    monkeypatch.setattr(
        server, "generate_voice_sample",
        lambda speaker, payload: generated.append((speaker, payload)) or {"id": "d" * 32},
    )
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, [item])

    response = client.post("/api/sigil/catalog/polish-audio/bulk", json={"strrefs": [4124]})

    assert response.status_code == 200
    assert captured.wait(1)
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{response.json()['job_id']}").json()
    assert job["state"] == "completed"
    assert job["generated"] == [{"strref": 4124, "sample_id": "d" * 32, "speaker_id": "narrator"}]
    assert job["skipped"] == []
    assert generated == [("narrator", {"text": "Polski opis z plików gry.", "catalog_strref": 4124})]


def test_sigil_catalog_bulk_generation_accepts_polish_spell_text_without_english_source(monkeypatch):
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {},
        "sigil_voice_routes": {"51333": "narrator"}, "voice_samples": {},
    }
    item = {
        "strref": 51333,
        "categories": ["spell"],
        "english_game_text": "REMOVE CURSE",
        "project_language_game_text": "ZDJĘCIE KLĄTWY. Po rzuceniu tego zaklęcia przeklęte przedmioty można zdjąć.",
        "contexts": {},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    generated = []
    monkeypatch.setattr(
        server, "generate_voice_sample",
        lambda speaker, payload: generated.append((speaker, payload)) or {"id": "f" * 32},
    )
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, [item])

    response = client.post("/api/sigil/catalog/polish-audio/bulk", json={"strrefs": [51333]})

    assert response.status_code == 200
    assert captured.wait(1)
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{response.json()['job_id']}").json()
    assert job["state"] == "completed"
    assert job["generated"] == [{"strref": 51333, "sample_id": "f" * 32, "speaker_id": "narrator"}]
    assert job["skipped"] == []
    assert generated == [("narrator", {
        "text": "ZDJĘCIE KLĄTWY. Po rzuceniu tego zaklęcia przeklęte przedmioty można zdjąć.",
        "catalog_strref": 51333,
    })]


def test_sigil_catalog_hides_and_skips_unvoiced_standalone_spell_names(monkeypatch):
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "voice_samples": {}}
    item = {
        "strref": 8612,
        "categories": ["spell"],
        "english_game_text": "Armor",
        "project_language_game_text": "Zbroja",
        "contexts": {"spell_descriptions": [{"resref": "SPWI112", "kind": "spell_description"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    generated = []
    monkeypatch.setattr(server, "generate_voice_sample", lambda *_args: generated.append(True) or {"id": "e" * 32})
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, [item])

    catalog = client.get("/api/sigil/catalog?category=spell&polish_audio=all")
    response = client.post("/api/sigil/catalog/polish-audio/bulk", json={"strrefs": [8612]})

    assert catalog.status_code == 200
    assert [row["strref"] for row in catalog.json()["items"]] == [8612]
    assert response.status_code == 200
    assert captured.wait(1)
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{response.json()['job_id']}").json()
    assert [row["strref"] for row in job["generated"]] == [8612]
    assert job["skipped"] == []
    assert generated == [True]


def test_sigil_catalog_hides_unvoiced_spell_name_with_sentence_case_polish(monkeypatch):
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "voice_samples": {}}
    item = {
        "strref": 8623,
        "categories": ["spell"],
        "english_game_text": "Missile of Patience",
        "project_language_game_text": "Pocisk cierpliwości",
        "contexts": {"spell_descriptions": [{"resref": "SPWI113", "kind": "spell_name"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    generated = []
    monkeypatch.setattr(server, "generate_voice_sample", lambda *_args: generated.append(True) or {"id": "e" * 32})
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, [item])

    catalog = client.get("/api/sigil/catalog?category=spell&polish_audio=all")
    response = client.post("/api/sigil/catalog/polish-audio/bulk", json={"strrefs": [8623]})

    assert catalog.status_code == 200
    assert [row["strref"] for row in catalog.json()["items"]] == [8623]
    assert response.status_code == 200
    assert captured.wait(1)
    worker(*worker_arguments[0])
    job = client.get(f"/api/generation/{response.json()['job_id']}").json()
    assert [row["strref"] for row in job["generated"]] == [8623]
    assert job["skipped"] == []
    assert generated == [True]


def test_sigil_catalog_excludes_no_text_items_from_ui_and_counts():
    item = {
        "strref": 0,
        "categories": ["spell", "character_help"],
        "english_game_text": "<NO TEXT>",
        "project_language_game_text": "<NO TEXT>",
        "contexts": {},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
        "_sigil_audited": True,
    }
    audio = {0: [{"id": "a" * 32, "text_current": True, "approved_current": True}]}

    matches = server._matchesSigilCatalogFilters(
        item, "all", "", "", "all", "all", "all", state={},
    )
    group_counts = server._sigilGroupCounts([item])
    status_counts = server._sigilStatusCounts([item], set(), set(), sigilAudioByStrref=audio)

    assert matches is False
    assert group_counts["spell_strrefs"] == 0
    assert status_counts["spell_generated_strrefs"] == 0
    assert status_counts["spell_approved_strrefs"] == 0


def test_sigil_catalog_bulk_generation_uses_visible_text_and_voice_overrides(monkeypatch):
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {},
        "sigil_voice_routes": {"4120": server.NAMELESS_PROFILE_ID, "4121": server.NAMELESS_PROFILE_ID}, "voice_samples": {},
    }
    items = [
        {"strref": value, "categories": ["item_description"],
         "english_game_text": f"Base item description {value}.",
         "project_language_game_text": f"Opis bazowy {value}.",
         "contexts": {"item_descriptions": [{"kind": "description"}]},
         "sources": {"project_polish_line_ids": [], "en": [], "en2": []}}
        for value in (4120, 4121)
    ]
    generated = []
    monkeypatch.setattr(
        server, "generate_voice_sample",
        lambda speaker, payload: generated.append((speaker, payload)) or {"id": f"{payload['catalog_strref']:032x}"},
    )
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, items)

    response = client.post("/api/sigil/catalog/polish-audio/bulk", json={
        "strrefs": [4120, 4121],
        "overrides": {"4120": {"text": "Tekst wpisany w formularzu.", "speaker_id": "narrator"}},
    })

    assert response.status_code == 200
    assert captured.wait(1)
    worker(*worker_arguments[0])
    assert generated == [
        ("narrator", {"text": "Tekst wpisany w formularzu.", "catalog_strref": 4120}),
        (server.NAMELESS_PROFILE_ID, {"text": "Opis bazowy 4121.", "catalog_strref": 4121}),
    ]
    assert state["sigil_text_overrides"] == {"4120": "Tekst wpisany w formularzu."}
    assert state["sigil_voice_routes"] == {
        "4120": "narrator", "4121": server.NAMELESS_PROFILE_ID,
    }


def test_sigil_catalog_bulk_generation_keeps_unfinished_entries_retryable_after_cancel(monkeypatch):
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {},
        "sigil_voice_routes": {"4120": "narrator", "4121": "narrator"}, "voice_samples": {},
    }
    items = [
        {"strref": value, "categories": ["item_description"], "project_language_game_text": f"Opis {value}.",
         "sources": {"project_polish_line_ids": [], "en": [], "en2": []}}
        for value in (4120, 4121)
    ]
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    client = _client(monkeypatch, state, items)
    response = client.post("/api/sigil/catalog/polish-audio/bulk", json={"strrefs": [4120, 4121]})
    job_id = response.json()["job_id"]
    assert captured.wait(1)
    worker_args = worker_arguments[0]
    cancel_event = worker_args[-1]
    generated = []

    def generate(_speaker, payload):
        generated.append(payload["catalog_strref"])
        cancel_event.set()
        return {"id": "b" * 32}

    monkeypatch.setattr(server, "generate_voice_sample", generate)
    worker(*worker_args)

    job = client.get(f"/api/generation/{job_id}").json()
    assert job["state"] == "cancelled"
    assert generated == [4120]
    assert job["generated"][0]["strref"] == 4120
    assert job["skipped"] == [{"strref": 4121, "reason": "przerwano przed wykonaniem"}]


def test_sigil_catalog_bulk_generation_reports_catalog_read_failure_per_entry(monkeypatch):
    monkeypatch.setattr(server, "project_jobs_active", lambda: False)
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {}, "voice_samples": {}}
    worker, worker_arguments, captured = _capture_sigil_worker(monkeypatch)
    items = [
        {"strref": value, "categories": ["other"], "english_game_text": "Game text.", "project_language_game_text": "Tekst gry."}
        for value in (4122, 4123)
    ]
    client = _client(monkeypatch, state, items)
    response = client.post("/api/sigil/catalog/polish-audio/bulk", json={"strrefs": [4122, 4123]})
    job_id = response.json()["job_id"]
    assert captured.wait(1)

    def fail_catalog_read():
        raise OSError("catalog unavailable")

    monkeypatch.setattr(server, "_readSigilCatalog", fail_catalog_read)
    worker(*worker_arguments[0])

    job = client.get(f"/api/generation/{job_id}").json()
    assert job["state"] == "failed"
    assert job["completed"] == 2
    assert job["failed"] == 2
    assert [row["strref"] for row in job["skipped"]] == [4122, 4123]


def test_sigil_catalog_active_sample_requires_current_audio_and_persists_selection(monkeypatch, tmp_path):
    sample_id = "9" * 32
    audio_dir = tmp_path / "narrator"
    audio_dir.mkdir()
    (audio_dir / f"{sample_id}.wav").write_bytes(b"audio")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    current_text = "Aktualny opis."
    state = {
        "sigil_categories": {},
        "sigil_text_overrides": {"4121": current_text},
        "sigil_voice_routes": {},
        "sigil_active_catalog_samples": {},
        "voice_samples": {"narrator": [{
            "id": sample_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4121,
            "text_sha256": server.text_hash(current_text), "approved": False,
        }]},
    }
    item = {
        "strref": 4121, "categories": ["item_description"], "project_language_game_text": "Opis.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    client = _client(monkeypatch, state, [item])

    response = client.put(f"/api/sigil/catalog/4121/polish-audio/{sample_id}/active")

    assert response.status_code == 200
    assert response.json() == {"strref": 4121, "sample_id": sample_id, "active": True}
    assert state["sigil_active_catalog_samples"] == {"4121": sample_id}


def test_sigil_catalog_audio_history_filters_and_paginates_samples(monkeypatch, tmp_path):
    sample_id = "8" * 32
    audio_dir = tmp_path / "narrator"
    audio_dir.mkdir()
    (audio_dir / f"{sample_id}.wav").write_bytes(b"audio")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    text = "Opis w katalogu."
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {},
        "sigil_active_catalog_samples": {"4122": sample_id},
        "voice_samples": {"narrator": [{
            "id": sample_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4122,
            "text_sha256": server.text_hash(text), "approved": True, "created_at": 10,
        }]},
    }
    item = {
        "strref": 4122, "categories": ["item_description"], "project_language_game_text": text,
        "english_game_text": "Game description.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    client = _client(monkeypatch, state, [item])

    response = client.get("/api/sigil/catalog/audio-history?q=4122&speaker_id=narrator&page=1&page_size=1")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["active"] is True
    assert response.json()["items"][0]["approved_current"] is True


def test_sigil_audio_history_keeps_generated_standalone_spell_name(monkeypatch, tmp_path):
    sample_id = "6" * 32
    audio_dir = tmp_path / "narrator"
    audio_dir.mkdir()
    (audio_dir / f"{sample_id}.wav").write_bytes(b"audio")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    text = "Zbroja"
    state = {
        "sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {},
        "sigil_active_catalog_samples": {"8612": sample_id},
        "voice_samples": {"narrator": [{
            "id": sample_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 8612,
            "text_sha256": server.text_hash(text), "approved": True,
        }]},
    }
    item = {
        "strref": 8612, "categories": ["spell"], "english_game_text": "Armor",
        "project_language_game_text": text,
        "contexts": {"spell_descriptions": [{"resref": "SPWI112", "kind": "spell_name"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    client = _client(monkeypatch, state, [item])

    response = client.get("/api/sigil/catalog/audio-history?source=catalog")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["strref"] == 8612


def test_sigil_catalog_audio_index_uses_content_id_for_text_and_active_sample(monkeypatch, tmp_path):
    current_id = "pst-ee:aaaaaaaaaaaaaaaa:4122"
    old_id = "pst-ee:bbbbbbbbbbbbbbbb:4122"
    current_sample = "8" * 32
    stale_sample = "7" * 32
    audio_dir = tmp_path / "narrator"
    audio_dir.mkdir()
    (audio_dir / f"{current_sample}.wav").write_bytes(b"current")
    (audio_dir / f"{stale_sample}.wav").write_bytes(b"stale")
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    text = "Aktualny opis przedmiotu."
    state = {
        "sigil_categories": {},
        "sigil_text_overrides": {current_id: text, old_id: "Poprzedni tekst."},
        "sigil_active_catalog_samples": {current_id: current_sample},
        "voice_samples": {"narrator": [
            {"id": stale_sample, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4122,
             "sigil_catalog_content_id": old_id, "text_sha256": server.text_hash(text)},
            {"id": current_sample, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 4122,
             "sigil_catalog_content_id": current_id, "text_sha256": server.text_hash(text)},
        ]},
    }
    item = {
        "strref": 4122, "content_id": current_id, "categories": ["item_description"],
        "project_language_game_text": "Opis źródłowy.",
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }

    audio = server.sigil_catalog_audio_index(state, {"items": [item]})

    assert [sample["id"] for sample in audio[4122]] == [current_sample]
    details = server._sigilCatalogContentDetails(item, state, None, audio)
    assert details["sigil_polish_text"] == text
    assert details["sigil_catalog_audio"][0]["active"] is True


def test_saved_sigil_generation_sample_rejects_old_content_id():
    state = {"voice_samples": {"narrator": [{
        "id": "1" * 32,
        "purpose": "sigil-catalog-polish",
        "sigil_catalog_strref": 1903,
        "sigil_catalog_content_id": "pst-ee:f879961e267c9c74:1903",
        "text": "CHARYZMA. Tekst do wygenerowania.",
        "text_sha256": server.text_hash("CHARYZMA. Tekst do wygenerowania."),
    }]}}

    sample = server._saved_sigil_generation_sample(
        state,
        "sigil-catalog-polish",
        1903,
        "narrator",
        "CHARYZMA. Tekst do wygenerowania.",
        "pst-ee:14d014d33f02a8be:1903",
    )

    assert sample is None


def test_sigil_catalog_audio_history_includes_project_dialogue_and_filters_sources(monkeypatch):
    state = {"approved_ids": ["line-1"], "sigil_categories": {}, "sigil_text_overrides": {},
             "sigil_voice_routes": {}, "sigil_active_catalog_samples": {}, "voice_samples": {},
             "nameless_responses": {}, "revoiced_voice_routes": {}}
    item = {"strref": 4123, "project_language_game_text": "Tłumaczenie dialogu.",
            "english_game_text": "Dialogue line.", "sources": {"en": [], "en2": [], "project_polish_line_ids": ["line-1"]}}
    line = {"id": "line-1", "strref": 4123, "speaker_id": "ann", "speaker_name": "Annah",
            "english_text": "Dialogue line.", "polish_text": "Tłumaczenie dialogu."}
    monkeypatch.setattr(server, "audio_library_audio_index", lambda: [(line, {}, server.Path("audio.wav"))])
    monkeypatch.setattr(server, "current_generated_audio", lambda line, state: True)
    monkeypatch.setattr(server, "revoiced_voice_audio_index", lambda state: {})
    monkeypatch.setattr(server, "nameless_audio_file_inventory", lambda: set())
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    client = _client(monkeypatch, state, [item])

    all_response = client.get("/api/sigil/catalog/audio-history?source=all")
    dialogue_response = client.get("/api/sigil/catalog/audio-history?source=dialogue&speaker_id=ann")

    assert all_response.status_code == 200
    assert all_response.json()["total"] == 1
    assert all_response.json()["items"][0]["source_kind"] == "project_dialogue"
    assert all_response.json()["items"][0]["approved_current"] is True
    assert dialogue_response.json()["total"] == 1
    assert dialogue_response.json()["items"][0]["speaker_name"] == "Annah"


def test_sigil_catalog_audio_history_includes_en2_and_nameless_audio(monkeypatch):
    nameless_id = "7" * 32
    en2_id = "6" * 32
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {},
             "sigil_active_catalog_samples": {}, "voice_samples": {"ann": [{
                 "id": en2_id, "purpose": "revoiced-polish", "revoiced_strref": 4124,
                 "text": "Tekst EN2.", "approved": True,
             }]}, "nameless_responses": {"4125": [{"id": nameless_id, "text": "Wybór gracza.",
                                                        "approved": True, "engine": "voxcpm2"}]}}
    items = [
        {"strref": 4124, "project_language_game_text": "Tekst EN2.", "sources": {"en": [], "en2": [{"resref": "EN2LINE"}]}},
        {"strref": 4125, "project_language_game_text": "Wybór gracza.", "sources": {"en": [], "en2": []}},
    ]
    monkeypatch.setattr(server, "revoiced_voice_audio_index", lambda current: {4124: [{
        "id": en2_id, "speaker_id": "ann", "speaker_name": "Annah", "text": "Tekst EN2.",
        "approved": True, "audio_url": "/en2.wav",
    }]})
    monkeypatch.setattr(server, "nameless_audio_file_inventory", lambda: {(4125, nameless_id)})
    monkeypatch.setattr(server, "nameless_rows", lambda: {4125: {"strref": 4125, "polish": "Wybór gracza.", "english": "Player choice."}})
    monkeypatch.setattr(server, "nameless_voice_speaker", lambda row, current: "nameless")
    monkeypatch.setattr(server, "nameless_version_is_current", lambda row, version, current: True)
    monkeypatch.setattr(server, "audio_library_audio_index", lambda: [])
    client = _client(monkeypatch, state, items)

    en2 = client.get("/api/sigil/catalog/audio-history?source=en2")
    nameless = client.get("/api/sigil/catalog/audio-history?source=nameless")

    assert en2.json()["items"][0]["source_kind"] == "en2_polish"
    assert en2.json()["items"][0]["approved_current"] is True
    assert nameless.json()["items"][0]["source_kind"] == "nameless_response"
    assert nameless.json()["items"][0]["audio_url"] == f"/api/nameless/audio/4125/{nameless_id}"


def test_sigil_catalog_audio_history_excludes_test_journal_audio(monkeypatch, tmp_path):
    sample_id = "8" * 32
    audio_dir = tmp_path / "narrator"
    audio_dir.mkdir()
    (audio_dir / f"{sample_id}.wav").write_bytes(b"audio")
    item = {
        "strref": 61617, "categories": ["journal"],
        "english_game_text": "This is a test. Had this been a real journal entry...",
        "project_language_game_text": "To jest testowy wpis dziennika.",
        "contexts": {"journal_entries": [{"kind": "journal_entry"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": [{"resref": "TEST", "text": "This is a test."}]},
    }
    state = {"sigil_categories": {}, "sigil_text_overrides": {}, "sigil_voice_routes": {},
             "voice_samples": {"narrator": [{
                 "id": sample_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 61617,
                 "text": "To jest testowy wpis dziennika.",
                 "text_sha256": server.text_hash("To jest testowy wpis dziennika."),
             }]}}
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    monkeypatch.setattr(server, "revoiced_voice_audio_index", lambda _state: {61617: [{
        "id": "9" * 32, "speaker_id": "narrator", "text": "To jest testowy wpis dziennika.",
        "audio_url": "/test.wav",
    }]})
    monkeypatch.setattr(server, "audio_library_audio_index", lambda: [])
    client = _client(monkeypatch, state, [item])

    catalog = client.get("/api/sigil/catalog?category=journal&polish_audio=all")
    history = client.get("/api/sigil/catalog/audio-history?source=all")

    assert catalog.status_code == 200
    assert catalog.json()["items"] == []
    assert history.status_code == 200
    assert history.json()["total"] == 0


def test_sigil_catalog_default_voice_routes_force_journal_to_nameless(monkeypatch):
    state = {
        "sigil_categories": {},
        "sigil_voice_routes": {"4130": "narrator"},
        "revoiced_voice_routes": {"4131": "narrator"},
    }
    items = [
        {"strref": 4130, "categories": ["journal"], "sources": {"en": [], "en2": []}},
        {"strref": 4131, "categories": ["journal"], "sources": {"en": [], "en2": [{"text": "Wpis EN2."}]}},
    ]
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [])
    client = _client(monkeypatch, state, items)

    response = client.post("/api/sigil/catalog/voice-route/defaults")

    assert response.status_code == 200
    assert state["sigil_voice_routes"]["4130"] == "nameless"
    assert state["sigil_voice_routes"]["4131"] == "nameless"
    assert state["revoiced_voice_routes"]["4131"] == "narrator"


def test_sigil_en2_approval_counts_project_audio_as_available(monkeypatch):
    strref = 4143
    item = {
        "strref": strref,
        "sources": {"project_polish_line_ids": ["project-line"], "en": [], "en2": []},
    }
    client = _client(monkeypatch, {"voice_samples": {}}, [item])
    monkeypatch.setattr(server, "_sigilEnglishSourceStrrefs", lambda: frozenset())
    monkeypatch.setattr(server, "_sigilAudioStatusSets", lambda _catalog, _state: ({"project-line"}, set()))
    monkeypatch.setattr(server, "revoiced_voice_audio_index", lambda *_args: {})
    monkeypatch.setattr(server, "sigil_catalog_audio_index", lambda *_args: {})

    response = client.put("/api/sigil/revoiced/polish-audio/approval", json={
        "strrefs": [strref], "approved": True,
    })

    assert response.status_code == 200
    assert response.json() == {"updated": 0, "already_available": [strref], "skipped": []}
