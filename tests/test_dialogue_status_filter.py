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

    server._summary_data(lambda completed, total: progress.append((completed, total)))

    completed_values = [completed for completed, _total in progress]
    assert completed_values == sorted(completed_values)
    assert any(completed > 0 for completed in completed_values)
    assert progress[-1][0] == progress[-1][1]


def test_audio_status_invalidation_does_not_wait_for_a_cold_scan(monkeypatch, tmp_path):
    scan_started = Event()
    allow_scan_to_finish = Event()
    errors = []
    line = server.LINES[0]
    state = server.state_snapshot()
    audio_path = tmp_path / "generated-test-audio.wav"
    audio_path.write_bytes(b"audio")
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
    server.invalidate_project_audio_status_cache()
    allow_scan_to_finish.set()
    worker.join(timeout=2)

    assert not worker.is_alive()
    assert errors == []
    assert server.PROJECT_AUDIO_STATUS_CACHE is None
