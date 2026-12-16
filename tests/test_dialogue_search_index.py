import time

from fastapi import BackgroundTasks

from app import server


def _brute_force_matches(query, normalized_overrides):
    matches = []
    for line in server.LINES:
        fields = server.DIALOGUE_SEARCH_INDEX[line["id"]]
        polish_text = normalized_overrides.get(str(line["strref"]), fields[1])
        if any(query in field for field in (fields[0], polish_text, fields[2], fields[3])):
            matches.append(line["id"])
    return matches


def test_indexed_dialogue_search_preserves_substring_matches_and_manifest_order():
    server.DIALOGUE_SEARCH_NGRAM_CACHE = None
    query = "Ty!"

    started = time.perf_counter()
    assert server.dialogue_search_matches(query, {}) is None
    assert time.perf_counter() - started < 0.25
    _wait_for_search_index()
    indexed = server.dialogue_search_matches(query, {})

    assert indexed is not None
    assert [line["id"] for line in indexed] == _brute_force_matches(query, {})
    assert len(indexed) < len(server.LINES)


def test_indexed_dialogue_search_uses_polish_overrides_instead_of_old_text():
    _wait_for_search_index()
    line = next(
        candidate for candidate in server.LINES
        if any(len(word) >= 5 for word in server.DIALOGUE_SEARCH_INDEX[candidate["id"]][1].split())
    )
    fields = server.DIALOGUE_SEARCH_INDEX[line["id"]]
    old_word = next(word[:3] for word in fields[1].split() if len(word) >= 5)
    override_text = "wyjątkowyzapisdlaindeksu"
    overrides = {str(line["strref"]): override_text}

    new_matches = server.dialogue_search_matches(override_text, overrides)
    old_matches = server.dialogue_search_matches(old_word, overrides)

    assert new_matches is not None
    assert line["id"] in {item["id"] for item in new_matches}
    assert old_matches is not None
    assert line["id"] not in {item["id"] for item in old_matches}


def test_short_dialogue_search_keeps_the_existing_scan_fallback():
    assert server.dialogue_search_matches("Ty", {}) is None


def test_search_index_build_is_scheduled_as_a_post_response_task(monkeypatch):
    monkeypatch.setattr(server, "DIALOGUE_SEARCH_NGRAM_CACHE", None)
    monkeypatch.setattr(server, "DIALOGUE_SEARCH_NGRAM_BUILDING", False)
    monkeypatch.setattr(server, "DIALOGUE_SEARCH_NGRAM_RETRY", None)
    background_tasks = BackgroundTasks()

    result = server.dialogue_search_ngram_index(background_tasks)

    assert result is None
    assert server.DIALOGUE_SEARCH_NGRAM_BUILDING is True
    assert len(background_tasks.tasks) == 1
    assert background_tasks.tasks[0].func is server._schedule_dialogue_search_ngram_build


def test_failed_search_index_build_backs_off_and_retries_after_cooldown(monkeypatch):
    lines = server.LINES
    monkeypatch.setattr(server, "DIALOGUE_SEARCH_NGRAM_CACHE", None)
    monkeypatch.setattr(server, "DIALOGUE_SEARCH_NGRAM_BUILDING", False)
    monkeypatch.setattr(server, "DIALOGUE_SEARCH_NGRAM_RETRY", None)
    monkeypatch.setattr(server, "DIALOGUE_SEARCH_INDEX", {lines[0]["id"]: None})

    server._build_dialogue_search_ngram_index(lines)

    retry = server.DIALOGUE_SEARCH_NGRAM_RETRY
    assert retry is not None
    assert retry[0] is lines
    assert server.DIALOGUE_SEARCH_NGRAM_BUILDING is False

    before_retry = BackgroundTasks()
    monkeypatch.setattr(server, "perf_counter", lambda: retry[1] - 1)
    assert server.dialogue_search_ngram_index(before_retry) is None
    assert before_retry.tasks == []

    after_retry = BackgroundTasks()
    monkeypatch.setattr(server, "perf_counter", lambda: retry[1] + 1)
    assert server.dialogue_search_ngram_index(after_retry) is None
    assert len(after_retry.tasks) == 1


def test_dialogue_route_keeps_search_results_when_background_index_finishes(monkeypatch):
    monkeypatch.setattr(server, "DIALOGUE_SEARCH_NGRAM_CACHE", None)
    monkeypatch.setattr(server, "DIALOGUE_SEARCH_NGRAM_BUILDING", False)

    fallback = server.dialogues(q="Ty!", page=1, page_size=35)
    _wait_for_search_index()
    indexed = server.dialogues(q="Ty!", page=1, page_size=35)

    assert indexed["total"] == fallback["total"]
    assert [line["id"] for line in indexed["items"]] == [line["id"] for line in fallback["items"]]


def _wait_for_search_index():
    deadline = time.monotonic() + 8
    while server.DIALOGUE_SEARCH_NGRAM_CACHE is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.DIALOGUE_SEARCH_NGRAM_CACHE is not None
