from app.dialogue_query import DialogueQueryDependencies, query_dialogues


def build_dependencies(lines, *, statuses=None, search_result=None):
    status_map = statuses or {}
    return DialogueQueryDependencies(
        lines=lines,
        lines_by_character={"hero": [line for line in lines if line["speaker_id"] == "hero"]},
        lines_by_group={"companions": [line for line in lines if line["group_id"] == "companions"]},
        original_sounds=frozenset({1, 2, 4}),
        search_index={
            line["id"]: (line["english"].casefold(), line["polish"].casefold(), str(line["strref"]), line["speaker"].casefold())
            for line in lines
        },
        project_audio_status_index=lambda _state, _lines: status_map,
        is_silent_strref=lambda line, _state: line["strref"] == 5,
        line_voice_structure=lambda line, _state: line["structure"],
        effective_polish_text=lambda line, state: state["polish_text_overrides"].get(str(line["strref"]), line["polish"]),
        has_polish_text=lambda text: bool(text.strip()),
        dialogue_search_matches=lambda _query, _overrides, _tasks: search_result,
    )


def fixture_lines():
    return [
        {"id": "l1", "strref": 1, "group_id": "companions", "speaker_id": "hero", "english": "Hello", "polish": "Cześć", "speaker": "Hero", "structure": "narrator", "resref": "SHORT"},
        {"id": "l2", "strref": 2, "group_id": "companions", "speaker_id": "hero", "english": "Goodbye", "polish": "Żegnaj", "speaker": "Hero", "structure": "character", "resref": "SHORT"},
        {"id": "l3", "strref": 3, "group_id": "companions", "speaker_id": "hero", "english": "Wait", "polish": "Czekaj", "speaker": "Hero", "structure": "mixed", "resref": "SHORT"},
        {"id": "l4", "strref": 4, "group_id": "narrator", "speaker_id": "narrator", "english": "Welcome", "polish": "Witaj", "speaker": "Narrator", "structure": "narrator", "resref": "LONG_RESREF"},
        {"id": "l5", "strref": 5, "group_id": "silent", "speaker_id": "narrator", "english": "Quiet", "polish": "", "speaker": "Narrator", "structure": "narrator", "resref": "SHORT"},
        {"id": "l6", "strref": 6, "group_id": "companions", "speaker_id": "hero", "english": "Missing", "polish": "", "speaker": "Hero", "structure": "character", "resref": "SHORT"},
    ]


def test_query_preserves_order_filters_and_paginates():
    lines = fixture_lines()
    result = query_dialogues(
        speaker_id="hero", group_id=None, query="", missing_only=False, dubbing=None,
        hide_polish_audio=False, long_resref_only=False, audio_status=None,
        voice_structure=None, page=2, page_size=1, state={"polish_text_overrides": {}},
        replacement_strrefs=set(), excluded_strrefs=set(), dependencies=build_dependencies(lines),
    )

    assert [line["id"] for line in result.items] == ["l2"]
    assert (result.total, result.page, result.pages) == (4, 2, 4)


def test_query_uses_polish_overrides_for_search_and_missing_filter():
    lines = fixture_lines()
    result = query_dialogues(
        speaker_id=None, group_id=None, query="nowe", missing_only=False, dubbing=None,
        hide_polish_audio=False, long_resref_only=False, audio_status=None,
        voice_structure=None, page=1, page_size=35,
        state={"polish_text_overrides": {"1": "Nowe tłumaczenie"}},
        replacement_strrefs=set(), excluded_strrefs=set(), dependencies=build_dependencies(lines),
    )

    assert [line["id"] for line in result.items] == ["l1"]


def test_query_applies_review_and_structure_filters_in_manifest_order():
    lines = fixture_lines()
    statuses = {
        "l1": {"saved": True, "approved": False},
        "l2": {"saved": True, "approved": True},
        "l3": {"saved": False, "approved": False},
        "l6": {"saved": False, "approved": False},
    }
    result = query_dialogues(
        speaker_id="hero", group_id=None, query="", missing_only=False, dubbing=None,
        hide_polish_audio=False, long_resref_only=False, audio_status="review",
        voice_structure="narrator", page=1, page_size=35,
        state={"polish_text_overrides": {}}, replacement_strrefs=set(), excluded_strrefs=set(),
        dependencies=build_dependencies(lines, statuses=statuses),
    )

    assert [line["id"] for line in result.items] == ["l1"]


def test_query_pagination_returns_empty_items_but_stable_page_count():
    lines = fixture_lines()
    result = query_dialogues(
        speaker_id=None, group_id=None, query="", missing_only=False, dubbing=None,
        hide_polish_audio=False, long_resref_only=False, audio_status=None,
        voice_structure=None, page=9, page_size=2, state={"polish_text_overrides": {}},
        replacement_strrefs=set(), excluded_strrefs=set(), dependencies=build_dependencies(lines),
    )

    assert result.items == ()
    assert result.total == 6
    assert result.pages == 3


def test_query_combines_speaker_and_group_and_handles_silent_scope():
    lines = fixture_lines()
    dependencies = build_dependencies(lines)
    shared = {
        "query": "", "missing_only": False, "dubbing": None,
        "hide_polish_audio": False, "long_resref_only": False, "audio_status": None,
        "voice_structure": None, "page": 1, "page_size": 35,
        "state": {"polish_text_overrides": {}}, "replacement_strrefs": set(),
        "excluded_strrefs": set(), "dependencies": dependencies,
    }
    combined = query_dialogues(speaker_id="hero", group_id="companions", **shared)
    nonmatching_group = query_dialogues(speaker_id="hero", group_id="narrator", **shared)
    silent = query_dialogues(speaker_id=None, group_id="silent", **shared)

    assert [line["id"] for line in combined.items] == ["l1", "l2", "l3", "l6"]
    assert nonmatching_group.items == ()
    assert [line["id"] for line in silent.items] == ["l5"]


def test_query_supports_each_dubbing_filter():
    lines = fixture_lines()
    expected = {
        "original": ["l1", "l2", "l4"],
        "protected": ["l2", "l4"],
        "override": ["l1"],
        "none": ["l3", "l5", "l6"],
    }
    for mode, line_ids in expected.items():
        result = query_dialogues(
            speaker_id=None, group_id=None, query="", missing_only=False, dubbing=mode,
            hide_polish_audio=False, long_resref_only=False, audio_status=None,
            voice_structure=None, page=1, page_size=35,
            state={"polish_text_overrides": {}}, replacement_strrefs={1}, excluded_strrefs=set(),
            dependencies=build_dependencies(lines),
        )
        assert [line["id"] for line in result.items] == line_ids


def test_query_handles_missing_text_and_long_resrefs():
    lines = fixture_lines()
    shared = {
        "speaker_id": None, "group_id": None, "query": "", "dubbing": None,
        "hide_polish_audio": False, "audio_status": None, "voice_structure": None,
        "page": 1, "page_size": 35, "state": {"polish_text_overrides": {}},
        "replacement_strrefs": set(), "excluded_strrefs": set(),
        "dependencies": build_dependencies(lines),
    }
    missing = query_dialogues(missing_only=True, long_resref_only=False, **shared)
    long_resref = query_dialogues(missing_only=False, long_resref_only=True, **shared)

    assert [line["id"] for line in missing.items] == ["l6"]
    assert [line["id"] for line in long_resref.items] == ["l4"]


def test_query_search_uses_global_order_without_filters_and_intersects_filtered_lines():
    lines = fixture_lines()
    search_result = [lines[0], lines[2]]
    dependencies = build_dependencies(lines, search_result=search_result)
    shared = {
        "group_id": None, "query": "hello", "missing_only": False, "dubbing": None,
        "hide_polish_audio": False, "long_resref_only": False, "audio_status": None,
        "voice_structure": None, "page": 1, "page_size": 35,
        "state": {"polish_text_overrides": {}}, "replacement_strrefs": set(),
        "excluded_strrefs": set(), "dependencies": dependencies,
    }
    all_lines = query_dialogues(speaker_id=None, **shared)
    filtered = query_dialogues(speaker_id="hero", **shared)

    assert [line["id"] for line in all_lines.items] == ["l1", "l3"]
    assert [line["id"] for line in filtered.items] == ["l1", "l3"]
