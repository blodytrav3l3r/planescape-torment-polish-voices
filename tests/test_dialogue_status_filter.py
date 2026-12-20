"""Keep audio status scans scoped to the dialogue filter's candidate lines."""

from threading import Event, Thread

from app import server


def test_audio_status_filter_indexes_candidate_lines(monkeypatch):
    requested_lines = []

    def index_statuses(state, lines):
        requested_lines.extend(lines)
        return {line["id"]: {"saved": False, "current": False} for line in lines}

    monkeypatch.setattr(server, "project_audio_status_index", index_statuses)
    speaker_id = next(iter(server.LINES_BY_CHARACTER))

    result = server.dialogues(speaker_id=speaker_id, audio_status="review", page=1, page_size=1)

    assert requested_lines == server.LINES_BY_CHARACTER[speaker_id]
    assert result["items"] == []


def test_audio_status_index_reports_progress_during_its_scan(monkeypatch):
    progress = []
    line = server.LINES[0]
    monkeypatch.setattr(server, "profile_signature_snapshot", lambda _speakers, _state, progress_callback=None: {})
    monkeypatch.setattr(server, "line_voice_segments", lambda _line, _text: [])
    monkeypatch.setattr(server, "has_saved_generated_audio", lambda _line, _state: False)
    monkeypatch.setattr(server, "current_generated_audio", lambda *_args: False)

    server.project_audio_status_index(
        server.state_snapshot(),
        [line],
        progress_callback=lambda completed, total: progress.append((completed, total)),
    )

    assert progress[0] == (0, 1)
    assert progress[-1] == (1, 1)


def test_audio_status_index_reports_preparation_progress_before_profile_checks(monkeypatch):
    progress = []
    lines = server.LINES[:20]
    monkeypatch.setattr(server, "line_voice_segments", lambda _line, _text: [])
    monkeypatch.setattr(
        server,
        "profile_signature_snapshot",
        lambda speakers, _state, progress_callback=None: _profile_signatures_after_progress(progress, speakers, progress_callback),
    )
    monkeypatch.setattr(server, "has_saved_generated_audio", lambda _line, _state: False)
    monkeypatch.setattr(server, "current_generated_audio", lambda *_args: False)

    server.project_audio_status_index(
        server.state_snapshot(),
        lines,
        progress_callback=lambda completed, total: progress.append((completed, total)),
    )

    assert progress[-1] == (20, 20)


def _assert_progress_started(progress):
    assert any(completed > 0 for completed, _total in progress)


def _profile_signatures_after_progress(progress, speakers, progress_callback):
    _assert_progress_started(progress)
    if progress_callback:
        progress_callback(len(speakers), len(speakers))
    return {}


def test_summary_progress_includes_audio_index_work(monkeypatch):
    progress = []

    def indexed_statuses(_state, lines=None, progress_callback=None):
        requested = server.LINES if lines is None else lines
        if progress_callback:
            progress_callback(0, len(requested))
            progress_callback(len(requested) // 2, len(requested))
            progress_callback(len(requested), len(requested))
        return {line["id"]: {"saved": False, "current": False} for line in requested}

    monkeypatch.setattr(server, "project_audio_status_index", indexed_statuses)

    server._summary_data(lambda completed, total, _detail=None: progress.append((completed, total)))

    completed_values = [completed for completed, _total in progress]
    assert completed_values == sorted(completed_values)
    assert any(completed > 0 for completed in completed_values)
    assert progress[-1][0] == progress[-1][1]


def test_summary_progress_reports_the_current_work_phase(monkeypatch):
    progress = []

    def indexed_statuses(_state, lines=None, progress_callback=None):
        requested = server.LINES if lines is None else lines
        if progress_callback:
            progress_callback(0, len(requested))
            progress_callback(len(requested), len(requested))
        return {line["id"]: {"saved": False, "current": False} for line in requested}

    monkeypatch.setattr(server, "project_audio_status_index", indexed_statuses)
    server._summary_data(lambda completed, total, detail=None: progress.append((completed, total, detail)))

    details = [detail for _completed, _total, detail in progress]
    assert details[0] == "Odczytuję stan projektu"
    assert any(detail and "Indeksuję pliki audio" in detail for detail in details)
    assert any(detail and "Podsumowuję dialogi" in detail for detail in details)
    assert any(detail and "Sprawdzam kompletność paczki" in detail for detail in details)


def test_audio_status_invalidation_does_not_wait_for_a_cold_scan(monkeypatch, tmp_path):
    scan_started = Event()
    allow_scan_to_finish = Event()
    errors = []
    line = server.LINES[0]
    state = server.state_snapshot()
    audio_root = tmp_path / "generated"
    audio_path = audio_root / line["group_id"] / line["speaker_id"] / f"{line['id']}.wav"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"audio")
    monkeypatch.setattr(server, "GENERATED_DIR", audio_root)
    monkeypatch.setattr(server, "generated_path", lambda _line: audio_path)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_CACHE", None)
    monkeypatch.setattr(server, "profile_signature_snapshot", lambda _speakers, _state, progress_callback=None: {})
    monkeypatch.setattr(server, "line_voice_segments", lambda _line, _text: [])

    def slow_current_audio_check(*_args, **_kwargs):
        scan_started.set()
        assert allow_scan_to_finish.wait(timeout=2)
        return False

    monkeypatch.setattr(server, "active_generated_path", lambda *_args, **_kwargs: audio_path)
    monkeypatch.setattr(server, "generated_audio_is_current", slow_current_audio_check)

    def scan():
        try:
            server.project_audio_status_index(state, [line])
        except Exception as error:  # noqa: BLE001 - surfaced in the main test thread
            errors.append(error)

    worker = Thread(target=scan)
    worker.start()
    assert scan_started.wait(timeout=2)
    server.invalidate_project_audio_status_cache({line["id"]})
    allow_scan_to_finish.set()
    worker.join(timeout=2)

    assert not worker.is_alive()
    assert errors == []
    assert server.PROJECT_AUDIO_STATUS_CACHE is None


def test_targeted_audio_invalidation_preserves_other_cached_statuses(monkeypatch, tmp_path):
    lines = server.LINES[:2]
    generated_root = tmp_path / "generated"
    audio_paths = {
        line["id"]: generated_root / line["id"] / f"{line['id']}.wav"
        for line in lines
    }
    for path in audio_paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"audio")
    state = {
        **server.state_snapshot(),
        "tts_engine": "voxcpm2",
        "legacy_audio_engine": "voxcpm2",
        "approved_ids": [],
        "legacy_approved_ids": [],
    }
    current_checks = []
    monkeypatch.setattr(server, "GENERATED_DIR", generated_root)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_CACHE", None)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_REVISION", server.PROJECT_AUDIO_STATUS_REVISION + 1)
    monkeypatch.setattr(server, "selected_model_records_for_lines", lambda *_args: {})
    monkeypatch.setattr(server, "line_voice_segments", lambda _line, _text: [])
    monkeypatch.setattr(server, "profile_signature_snapshot", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(server, "read_audio_marker", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(server, "active_generated_path", lambda line, *_args, **_kwargs: audio_paths[line["id"]])
    monkeypatch.setattr(server, "generated_path", lambda line: generated_root / line["id"] / f"{line['id']}.wav")
    monkeypatch.setattr(server, "is_silent_strref", lambda *_args: False)

    def check_current(line, *_args, **_kwargs):
        current_checks.append(line["id"])
        return False

    monkeypatch.setattr(server, "generated_audio_is_current", check_current)

    initial = server.project_audio_status_index(state, lines)
    approved_state = {**state, "approved_ids": [lines[1]["id"]]}
    updated_approval = server.project_audio_status_index(approved_state, [lines[1]])
    cache_before_invalidation = server.PROJECT_AUDIO_STATUS_CACHE
    assert cache_before_invalidation is not None
    previous_revision = cache_before_invalidation[0]
    audio_root = str(generated_root.resolve())
    preserved_inventory = server.generated_audio_file_inventory(lines, allow_internal_symlinks=True)
    original_audio_path = audio_paths[lines[0]["id"]]
    updated_audio_path = audio_paths[lines[0]["id"]].with_name(
        audio_paths[lines[0]["id"]].stem + ".variant-123456abcdef.wav"
    )
    updated_audio_path.write_bytes(b"new audio")
    audio_paths[lines[0]["id"]] = updated_audio_path
    monkeypatch.setattr(server, "AUDIO_LIBRARY_INVENTORY_CACHE", (previous_revision, audio_root, preserved_inventory))

    server.invalidate_project_audio_status_cache({lines[0]["id"]})
    cache_after_invalidation = server.PROJECT_AUDIO_STATUS_CACHE
    assert cache_after_invalidation is not None
    assert cache_after_invalidation[0] == previous_revision + 1
    assert set(cache_after_invalidation[2]) == {lines[1]["id"]}
    inventory_after_invalidation = server.AUDIO_LIBRARY_INVENTORY_CACHE
    assert inventory_after_invalidation is not None
    assert inventory_after_invalidation[:2] == (previous_revision + 1, audio_root)
    changed_directory = audio_paths[lines[0]["id"]].parent
    unaffected_directory = audio_paths[lines[1]["id"]].parent
    assert set(inventory_after_invalidation[2][changed_directory]) == {
        original_audio_path.name,
        updated_audio_path.name,
    }
    assert inventory_after_invalidation[2][unaffected_directory] == preserved_inventory[unaffected_directory]
    refreshed = server.project_audio_status_index(approved_state, lines)

    assert initial[lines[0]["id"]]["approved"] is False
    assert updated_approval[lines[1]["id"]]["approved"] is True
    assert refreshed[lines[0]["id"]]["saved"] is True
    assert refreshed[lines[1]["id"]]["approved"] is True
    assert current_checks == [lines[0]["id"], lines[1]["id"], lines[1]["id"], lines[0]["id"]]
