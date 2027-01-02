from app import server
from fastapi.testclient import TestClient


def test_summary_uses_light_audio_status_mode(monkeypatch):
    line = {
        "id": "summary-line", "strref": 4100, "group_id": "companions",
        "speaker_id": "annnah", "polish_text": "Cześć.", "resref": "HELLO",
    }
    state = {
        "approved_ids": [line["id"]], "selected_ids": [], "polish_text_overrides": {},
        "excluded_strrefs": [], "silent_strrefs": [], "tts_engine": "voxcpm2",
    }
    received = {}
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "state_snapshot", lambda: state)
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    monkeypatch.setattr(server, "project_audio_status_index", lambda _state, **kwargs: (
        received.update(kwargs) or {line["id"]: {"saved": True, "current": False, "approved": True}}
    ))
    monkeypatch.setattr(server, "model_audio_catalog", lambda: {})

    result = server._summary_data(include_model_counts=False)

    assert result["approved"] == 1
    assert result["generated"] == 1
    assert received["summary_only"] is True


def test_project_summary_counts_match_all_character_roster_counts():
    with TestClient(server.app) as client:
        summaryResponse = client.get("/api/summary?include_model_counts=false")
        rosterResponse = client.get("/api/characters/roster")

    assert summaryResponse.status_code == 200
    assert rosterResponse.status_code == 200
    summary = summaryResponse.json()
    roster = rosterResponse.json()["characters"]
    assert roster
    for field in ("total", "generated", "approved", "to_review"):
        assert sum(int(character.get(field, 0) or 0) for character in roster) == int(summary[field])
    group_stats = {row["id"]: row for row in summary["group_stats"]}
    for group_id, expected in group_stats.items():
        group_roster = [character for character in roster if character.get("group_id") == group_id]
        for field in ("total", "generated", "approved", "to_review"):
            assert sum(int(character.get(field, 0) or 0) for character in group_roster) == int(expected[field])


def test_sigil_status_counts_use_manual_content_classification(monkeypatch):
    line = {"id": "companion-line", "group_id": "companions", "speaker_id": "annnah"}
    monkeypatch.setattr(server, "LINE_BY_ID", {line["id"]: line})
    item = {
        "strref": 4100,
        "categories": ["unclassified"],
        "sources": {"project_polish_line_ids": [line["id"]]},
    }

    counts = server._sigilStatusCounts(
        [item], {line["id"]}, {line["id"]}, {"4100": "quest"},
    )

    assert counts["quest_generated_strrefs"] == 1
    assert counts["quest_approved_strrefs"] == 1
    assert counts["quest_project_lines"] == 1
    assert counts["quest_active_audio_files"] == 1
    assert counts["quest_approved_project_lines"] == 1
    assert counts["unclassified_generated_strrefs"] == 0
    assert counts["unclassified_project_lines"] == 0
    assert counts["companions_project_lines"] == 1


def test_sigil_status_counts_skip_incomplete_project_line_without_crashing(monkeypatch):
    line = {"id": "incomplete-line", "group_id": "companions"}
    monkeypatch.setattr(server, "LINE_BY_ID", {line["id"]: line})
    item = {
        "strref": 4100,
        "categories": ["quest"],
        "sources": {"project_polish_line_ids": [line["id"]]},
    }

    counts = server._sigilStatusCounts([item], {line["id"]}, {line["id"]})

    assert counts["quest_generated_strrefs"] == 0
    assert counts["quest_approved_strrefs"] == 0
    assert counts["quest_project_lines"] == 0


def test_sigil_all_counts_union_bezimienny_strrefs_without_double_counting(monkeypatch):
    line = {"id": "player-line", "group_id": "player_response", "speaker_id": server.NAMELESS_PROFILE_ID}
    monkeypatch.setattr(server, "LINE_BY_ID", {line["id"]: line})
    item = {"strref": 4200, "categories": ["player_response"], "sources": {"project_polish_line_ids": [line["id"]]}}

    counts = server._sigilStatusCounts(
        [item], {line["id"]}, {line["id"]},
        playerResponseGeneratedRefs={4200, 4201}, playerResponseApprovedRefs={4200, 4201},
    )

    assert counts["all_generated_strrefs"] == 2
    assert counts["all_approved_strrefs"] == 2
    assert counts["player_response_generated_strrefs"] == 2
    assert counts["player_response_approved_strrefs"] == 2


def test_sigil_status_counts_include_nameless_audio_in_overlapping_game_categories():
    item = {
        "strref": 27608,
        "categories": ["player_response", "quest"],
        "sources": {"project_polish_line_ids": []},
    }

    counts = server._sigilStatusCounts(
        [item], set(), set(),
        playerResponseGeneratedRefs={27608}, playerResponseApprovedRefs={27608},
    )

    assert counts["quest_generated_strrefs"] == 1
    assert counts["quest_approved_strrefs"] == 1
    assert counts["player_response_generated_strrefs"] == 1
    assert counts["player_response_approved_strrefs"] == 1


def test_sigil_test_journal_entry_is_excluded_from_audio_counts_and_generation():
    item = {
        "strref": 61617,
        "categories": ["journal"],
        "english_game_text": "This is a test. Had this been a real journal entry...",
        "project_language_game_text": "To jest testowy wpis dziennika.",
        "contexts": {"journal_entries": [{"kind": "journal_entry"}]},
        "sources": {"en": [], "en2": [], "project_polish_line_ids": []},
    }

    groupCounts = server._sigilGroupCounts([item])
    statusCounts = server._sigilStatusCounts([item], set(), set())

    assert groupCounts["journal_strrefs"] == 0
    assert statusCounts["journal_generated_strrefs"] == 0
    assert server._sigilCatalogReadAloudCategory(item, {}) == ""
    assert not server._sigilCatalogContentEligible(item, {})


def test_sigil_status_counts_keep_automatic_content_classification(monkeypatch):
    line = {"id": "item-line", "group_id": "minor_npcs", "speaker_id": "able"}
    monkeypatch.setattr(server, "LINE_BY_ID", {line["id"]: line})
    item = {
        "strref": 4101,
        "categories": ["item_description", "quest"],
        "sources": {"project_polish_line_ids": [line["id"]]},
    }

    counts = server._sigilStatusCounts([item], {line["id"]}, set())

    assert counts["quest_generated_strrefs"] == 1
    assert counts["quest_project_lines"] == 1


def test_sigil_en2_category_is_imported_only_when_no_en_source_exists():
    items = [
        {"strref": 4102, "categories": ["en2_only"], "sources": {"en": [], "en2": [{"resref": "QUEST"}]}},
        {"strref": 4103, "categories": ["npc_dialogue"], "sources": {"en": [{"resref": "EN"}], "en2": [{"resref": "EN2"}]}},
    ]
    state = {"sigil_categories": {}, "revoiced_categories": {"4102": "quest", "4103": "journal"}}

    overrides = server._sigilCatalogCategoryOverrides(items, state)
    counts = server._sigilGroupCounts(items, overrides)

    assert overrides == {"4102": "quest"}
    assert counts["quest_strrefs"] == 1
    assert counts["quest_source_strrefs"] == 0
    assert counts["quest_manual_delta"] == 1
    assert counts["journal_strrefs"] == 0


def test_sigil_manual_classification_moves_item_out_of_unclassified_filter():
    item = {"strref": 4102, "categories": ["unclassified"], "sources": {}}

    assert server._matchesSigilCatalogFilters(
        item, "quest", "", "", "all", "all", "all", customCategory="quest",
    )
    assert not server._matchesSigilCatalogFilters(
        item, "unclassified", "", "", "all", "all", "all", customCategory="quest",
    )


def test_sigil_counts_revoiced_audio_for_en2_only_entries():
    item = {
        "strref": 4103,
        "categories": ["en2_only"],
        "sources": {"en": [], "en2": [{"resref": "EN2VOICE"}], "project_polish_line_ids": []},
    }
    audio = {4103: [{"id": "sample-1", "approved": True}]}

    counts = server._sigilStatusCounts([item], set(), set(), revoicedAudioByStrref=audio)

    assert counts["all_generated_strrefs"] == 1
    assert counts["all_approved_strrefs"] == 1
    assert counts["en2_only_generated_strrefs"] == 1
    assert counts["en2_only_approved_strrefs"] == 1
    assert counts["en2_only_revoiced_audio_files"] == 1
    assert counts["en2_only_approved_revoiced_audio_files"] == 1


def test_sigil_polish_audio_status_ignores_en_or_en2_text_source():
    item = {
        "strref": 4104, "categories": ["examine"], "_sigil_audited": True,
        "_sigil_has_saved_audio": True,
        "sources": {"en": [{"resref": "EN4104"}], "en2": [{"resref": "EN24104"}],
                    "project_polish_line_ids": []},
    }
    polishSamples = {4104: [{"id": "sample-1", "approved": True}]}

    assert server._matchesSigilCatalogFilters(
        item, "examine", "", "", "has_audio", "all", "all",
        revoicedAudioByStrref=polishSamples,
    )
    assert not server._matchesSigilCatalogFilters(
        item, "examine", "", "", "missing_audio", "all", "all",
        revoicedAudioByStrref=polishSamples,
    )
    assert server._matchesSigilCatalogFilters(
        item, "examine", "", "", "all", "all", "all", status="approved",
        revoicedAudioByStrref=polishSamples,
    )
    assert not server._matchesSigilCatalogFilters(
        item, "examine", "", "", "all", "all", "all", status="to_review",
        revoicedAudioByStrref=polishSamples,
    )


def test_sigil_item_name_and_description_count_is_a_unique_strref_union():
    items = [
        {"strref": 1, "categories": ["item"], "sources": {}},
        {"strref": 2, "categories": ["item_description"], "sources": {}},
        {"strref": 3, "categories": ["item", "item_description"], "sources": {}},
    ]

    counts = server._sigilGroupCounts(items)

    assert counts["item_strrefs"] == 2
    assert counts["item_description_strrefs"] == 2
    assert counts["item_name_description_strrefs"] == 3


def test_sigil_group_counts_unique_existing_source_audio_and_ignores_en2_when_en_exists():
    items = [
        {
            "strref": 1,
            "categories": ["npc_dialogue", "companions"],
            "sources": {
                "en": [
                    {"group_id": "companions", "audio": {"relative_path": "Annah/LINE.WAV", "exists": True}},
                    {"group_id": "companions", "audio": {"relative_path": "annah/line.wav", "exists": True}},
                ],
                "en2": [{"audio": {"relative_path": "LINE.WAV", "exists": True}}],
            },
        },
        {
            "strref": 2,
            "categories": ["en2_only", "quest"],
            "sources": {
                "en": [],
                "en2": [{"audio": {"relative_path": "QUEST.WAV", "exists": True}}],
            },
        },
        {
            "strref": 3,
            "categories": ["item"],
            "sources": {"en": [{"audio": {"relative_path": "MISSING.WAV", "exists": False}}]},
        },
        {
            "strref": 4,
            "categories": ["player_response"],
            "sources": {"en": [], "en2": [{"audio": {"relative_path": "PLAYER.WAV", "exists": True}}]},
        },
    ]

    counts = server._sigilGroupCounts(items)

    assert counts["all_en_source_audio_files"] == 1
    assert counts["all_en2_source_audio_files"] == 2
    assert counts["companions_en_source_audio_files"] == 1
    assert counts["companions_en2_source_audio_files"] == 0
    assert counts["en2_only_en2_source_audio_files"] == 1
    assert counts["quest_en2_source_audio_files"] == 1
    assert counts["player_response_en2_source_audio_files"] == 1


def test_sigil_character_source_audio_counts_are_unique_and_prefer_en_per_strref():
    items = [
        {
            "strref": 1,
            "sources": {
                "en": [
                    {"speaker_id": "annah", "audio": {"relative_path": "Annah/LINE.WAV", "exists": True}},
                    {"speaker_id": "annah", "audio": {"relative_path": "annah/line.wav", "exists": True}},
                ],
                "en2": [{"speaker_id": "annah", "audio": {"relative_path": "EN2/LINE.WAV", "exists": True}}],
            },
        },
        {
            "strref": 2,
            "sources": {
                "en": [],
                "en2": [{"speaker_id": "annah", "audio": {"relative_path": "EN2/ONLY.WAV", "exists": True}}],
            },
        },
        {
            "strref": 3,
            "sources": {
                "en": [{"speaker_id": "annah", "audio": {"relative_path": "Annah/MISSING.WAV", "exists": False}}],
                "en2": [],
            },
        },
        {
            "strref": 4,
            "sources": {
                "en": [{"speaker_id": "morte", "audio": {"relative_path": "Morte/ONE.WAV", "exists": True}}],
                "en2": [{"speaker_id": "morte", "audio": {"relative_path": "Morte/IGNORED.WAV", "exists": True}}],
            },
        },
    ]

    counts = server._sigilCharacterSourceAudioIndex(items)

    assert counts["annah"] == {"en": 1, "en2": 1}
    assert counts["morte"] == {"en": 1, "en2": 0}


def test_sigil_does_not_count_en2_audio_when_en_source_is_present():
    item = {
        "strref": 4104,
        "categories": ["npc_dialogue"],
        "sources": {"en": [{"resref": "ENVOICE"}], "en2": [{"resref": "EN2VOICE"}], "project_polish_line_ids": []},
    }

    counts = server._sigilStatusCounts(
        [item], set(), set(), revoicedAudioByStrref={4104: [{"id": "sample-2", "approved": True}]},
    )

    assert counts["all_generated_strrefs"] == 0
    assert counts["all_revoiced_audio_files"] == 0


def test_sigil_filters_include_en2_only_audio_status_and_polish_audio():
    item = {
        "strref": 4107,
        "categories": ["en2_only"],
        "sources": {"en": [], "en2": [{"resref": "EN2VOICE"}], "project_polish_line_ids": []},
    }
    audio = {4107: [{"id": "sample-approved", "approved": True}]}

    assert server._matchesSigilCatalogFilters(
        item, "all", "", "", "has_audio", "all", "all", status="approved",
        revoicedAudioByStrref=audio,
    )
    assert not server._matchesSigilCatalogFilters(
        item, "all", "", "", "all", "all", "all", status="to_review",
        revoicedAudioByStrref=audio,
    )
    assert not server._matchesSigilCatalogFilters(
        item, "all", "", "", "all", "all", "all", status="missing_audio",
        revoicedAudioByStrref=audio,
    )


def test_sigil_game_dlg_filter_matches_exact_resource_not_prefix():
    exact = {
        "strref": 4107, "categories": ["npc_dialogue"],
        "contexts": {"npc_dialogues": ["AR0100"]},
        "sources": {"en": [], "en2": [], "project_polish_line_ids": []},
    }
    prefix = {
        "strref": 4108, "categories": ["npc_dialogue"],
        "contexts": {"npc_dialogues": ["AR0100A"]},
        "sources": {"en": [], "en2": [], "project_polish_line_ids": []},
    }

    assert server._matchesSigilCatalogFilters(
        exact, "npc_dialogue", "", "", "all", "all", "all", gameDlg="AR0100",
    )
    assert not server._matchesSigilCatalogFilters(
        prefix, "npc_dialogue", "", "", "all", "all", "all", gameDlg="AR0100",
    )


def test_sigil_standalone_character_name_entries_are_not_visible():
    item = {
        "strref": 3097,
        "categories": ["character_name"],
        "contexts": {"character_names": [{
            "cre_resref": "FHJULL", "character_name": "Fhjull Forked-Tongue", "dialog_resref": "DFHJULL",
        }]},
        "sources": {"en": [], "en2": [], "project_polish_line_ids": []},
    }

    assert not server._matchesSigilCatalogFilters(
        item, "character_name", "fhjull", "", "all", "all", "all", contentType="character_name",
    )
    assert not server._matchesSigilCatalogFilters(
        item, "character_name", "dfhjull", "", "all", "all", "all",
    )
    assert not server._matchesSigilCatalogFilters(
        item, "npc_dialogue", "fhjull", "", "all", "all", "all",
    )


def test_sigil_game_npc_status_counts_audio_and_approval_per_exact_dlg(monkeypatch):
    monkeypatch.setattr(server, "LINE_BY_ID", {
        "line-active": {"speaker_id": "annah"}, "line-pending": {"speaker_id": "annah"},
    })
    monkeypatch.setattr(server, "CHARACTER_BY_ID", {"annah": {"speaker_id": "annah", "speaker_name": "Annah"}})
    npc = {"id": "cre:NPC", "cre_resref": "NPC", "name": "NPC", "dialog_resref": "DTEST"}
    item = {
        "strref": 4109,
        "contexts": {"npc_dialogues": ["DTEST"]},
        "sources": {
            "en": [{"speaker_id": "annah", "audio": {"exists": True, "relative_path": "npc/line.wav"}}],
            "en2": [{"audio": {"exists": True, "relative_path": "LINE.wav"}}],
            "project_polish_line_ids": ["line-active", "line-pending"],
        },
    }

    result = server._sigilGameNpcStatusIndex(
        [npc], [item], {"line-active"}, {"line-active"},
        {4109: []}, {4109: [{"id": "catalog-sample", "text_current": True, "approved_current": True}]},
    )
    assert result[0]["dialogue_strref_count"] == 1
    assert result[0]["generated_strrefs"] == 1
    assert result[0]["approved_strrefs"] == 1
    assert result[0]["polish_audio_files"] == 2
    assert result[0]["approved_audio_files"] == 2
    assert result[0]["en_source_audio_files"] == 1
    assert result[0]["en2_source_audio_files"] == 0
    assert result[0]["project_voice_profiles"] == [{
        "speaker_id": "annah", "speaker_name": "Annah", "strref_count": 1, "project_line_count": 2,
    }]


def test_sigil_en2_only_unapproved_audio_matches_review_filter():
    item = {
        "strref": 4108,
        "categories": ["en2_only"],
        "sources": {"en": [], "en2": [{"resref": "EN2VOICE"}], "project_polish_line_ids": []},
    }

    assert server._matchesSigilCatalogFilters(
        item, "all", "", "", "all", "all", "all", status="to_review",
        revoicedAudioByStrref={4108: [{"id": "sample-pending", "approved": False}]},
    )


def test_sigil_en2_only_without_generated_audio_matches_missing_filter():
    item = {
        "strref": 4109,
        "categories": ["en2_only"],
        "_sigil_audited": True,
        "_sigil_has_saved_audio": False,
        "sources": {"en": [], "en2": [{"resref": "EN2VOICE"}], "project_polish_line_ids": []},
    }

    assert server._matchesSigilCatalogFilters(
        item, "all", "", "", "all", "all", "all", status="missing_audio",
        revoicedAudioByStrref={},
    )


def test_sigil_filters_count_indexed_polish_audio_without_en2_source():
    item = {"strref": 4110, "categories": ["other"], "sources": {"en": [], "en2": []}}
    audio = {4110: [{"id": "stale-sample", "approved": True}]}

    assert server._matchesSigilCatalogFilters(
        item, "all", "", "", "has_audio", "all", "all", status="approved",
        revoicedAudioByStrref=audio,
    )


def test_sigil_nameless_counts_union_en2_revoiced_strrefs():
    items = [
        {
            "strref": 4111,
            "categories": ["player_response", "en2_only"],
            "sources": {"en": [], "en2": [{"resref": "EN2VOICE"}]},
        },
        {
            "strref": 4112,
            "categories": ["player_response", "en2_only"],
            "sources": {"en": [], "en2": [{"resref": "EN2VOICE"}]},
        },
    ]
    generated, approved = server._sigilNamelessRevoicedStrrefs(
        items, {}, {4111: [{"id": "sample-1", "approved": True}], 4112: [{"id": "sample-2", "approved": False}]},
    )

    assert generated == {4111, 4112}
    assert approved == {4111}
    assert server._sigilUniqueStrrefCount({100, 101}, generated) == 4
    assert server._sigilUniqueStrrefCount({100}, approved) == 2


def test_sigil_character_counts_include_en2_only_samples(monkeypatch):
    monkeypatch.setattr(server, "CHARACTER_BY_ID", {
        "able": {"speaker_id": "able", "speaker_name": "Able", "group_id": "side_npcs", "group_name": "NPC poboczni"},
    })
    items = [{
        "strref": 4113,
        "sources": {"en": [], "en2": [{"resref": "EN2VOICE"}]},
    }]

    result = server._sigilCharacterStatusIndex(
        [{"speaker_id": "able", "speaker_name": "Able", "group_id": "side_npcs", "group_name": "NPC poboczni", "total": 1, "project_line_count": 0}],
        {"line_locations": {}}, set(), set(), items,
        {4113: [{"id": "sample-3", "speaker_id": "able", "approved": True}]},
        {4113: [{"id": "catalog-sample", "speaker_id": "able", "text_current": True, "approved_current": False}]},
    )

    assert result[0]["generated"] == 1
    assert result[0]["approved"] == 1
    assert result[0]["active_audio_files"] == 2
    assert result[0]["revoiced_audio_files"] == 1
    assert result[0]["sigil_catalog_audio_files"] == 1
    assert result[0]["total"] == 1


def test_sigil_character_counts_report_stale_saved_project_audio_separately():
    result = server._sigilCharacterStatusIndex(
        [{"speaker_id": "able", "speaker_name": "Able", "group_id": "side_npcs", "group_name": "NPC poboczni", "total": 1, "project_line_count": 1, "strrefs": [4118]}],
        {"line_locations": {"line-1": ("able", 4118)}, "generated_line_ids": frozenset({"line-1"})},
        set(), set(), [{"strref": 4118, "sources": {"en": [], "en2": []}}], {}, {},
    )

    assert result[0]["active_audio_files"] == 0
    assert result[0]["stale_audio_files"] == 1
    assert result[0]["stale_strrefs"] == 1
    assert result[0]["total"] == 1


def test_sigil_status_counts_include_catalog_audio_for_unlinked_item():
    item = {
        "strref": 4114,
        "categories": ["item_description"],
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    audio = {4114: [{
        "id": "catalog-sample", "text_current": True, "approved_current": True,
    }]}

    counts = server._sigilStatusCounts([item], set(), set(), sigilAudioByStrref=audio)

    assert counts["all_generated_strrefs"] == 1
    assert counts["all_approved_strrefs"] == 1
    assert counts["item_description_generated_strrefs"] == 1
    assert counts["item_description_approved_strrefs"] == 1
    assert counts["all_sigil_catalog_audio_files"] == 1
    assert counts["all_approved_sigil_catalog_audio_files"] == 1


def test_sigil_status_counts_ignore_hidden_item_name_audio():
    items = [
        {"strref": 30, "categories": ["item"], "sources": {"project_polish_line_ids": [], "en": [], "en2": []}},
        {"strref": 4114, "categories": ["item_description"], "sources": {"project_polish_line_ids": [], "en": [], "en2": []}},
    ]
    audio = {
        30: [{"id": "hidden-item-name", "text_current": True, "approved_current": True}],
        4114: [{"id": "visible-item-description", "text_current": True, "approved_current": True}],
    }

    counts = server._sigilStatusCounts(items, set(), set(), sigilAudioByStrref=audio)

    assert counts["all_generated_strrefs"] == 1
    assert counts["all_approved_strrefs"] == 1
    assert counts["all_sigil_catalog_audio_files"] == 1
    assert counts["all_approved_sigil_catalog_audio_files"] == 1


def test_sigil_status_counts_ignore_hidden_character_names():
    item = {"strref": 4108, "categories": ["character_name"], "sources": {"en": [], "en2": []}}
    audio = {4108: [{"id": "hidden-character-name", "text_current": True, "approved_current": True}]}

    counts = server._sigilStatusCounts([item], set(), set(), sigilAudioByStrref=audio)

    assert counts["all_generated_strrefs"] == 0
    assert counts["all_approved_strrefs"] == 0
    assert counts["all_sigil_catalog_audio_files"] == 0


def test_sigil_status_filter_counts_current_catalog_sample_as_approved():
    item = {
        "strref": 4115,
        "categories": ["item_description"],
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }

    assert server._matchesSigilCatalogFilters(
        item, "item_description", "", "", "has_audio", "all", "all", status="approved",
        sigilAudioByStrref={4115: [{"id": "catalog-sample", "approved_current": True}]},
    )


def test_sigil_character_counts_include_generic_catalog_audio():
    character = {"speaker_id": "narrator", "speaker_name": "Narrator", "group_id": "special", "group_name": "Głos specjalny", "total": 0, "project_line_count": 0}

    result = server._sigilCharacterStatusIndex(
        [], {"line_locations": {}}, set(), set(), [{"strref": 4117, "sources": {"en": [], "en2": []}}], {},
        {4117: [{"id": "catalog-sample", "speaker_id": "narrator", "text_current": True, "approved_current": True}]},
    )

    assert result[0]["speaker_id"] == character["speaker_id"]
    assert result[0]["generated"] == 1
    assert result[0]["approved"] == 1
    assert result[0]["active_audio_files"] == 1


def test_sigil_catalog_audio_index_marks_text_version_current_and_approved(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path)
    sample_id = "c" * 32
    speaker_dir = tmp_path / "narrator"
    speaker_dir.mkdir()
    (speaker_dir / f"{sample_id}.wav").write_bytes(b"audio")
    state = {
        "sigil_text_overrides": {"4116": "Poprawiony opis."},
        "voice_samples": {"narrator": [{
            "id": sample_id,
            "purpose": "sigil-catalog-polish",
            "sigil_catalog_strref": 4116,
            "text": "Poprawiony opis.",
            "text_sha256": server.text_hash("Poprawiony opis."),
            "approved": True,
        }]},
    }

    indexed = server.sigil_catalog_audio_index(state, {"items": [{
        "strref": 4116, "categories": ["item_description"], "project_language_game_text": "Oryginalny opis.",
    }]})

    assert 4116 in indexed
    assert indexed[4116][0]["text_current"] is True
    assert indexed[4116][0]["approved_current"] is True
    changed = server.sigil_catalog_audio_index(
        {**state, "sigil_text_overrides": {"4116": "Inny opis."}},
        {"items": [{"strref": 4116, "categories": ["item_description"], "project_language_game_text": "Oryginalny opis."}]},
    )
    assert changed[4116][0]["text_current"] is False
    assert changed[4116][0]["approved_current"] is False
    linked = server.sigil_catalog_audio_index(state, {"items": [{
        "strref": 4116,
        "categories": ["item_description"],
        "sources": {"project_polish_line_ids": ["project-line"], "en": [], "en2": []},
    }]})
    en2Only = server.sigil_catalog_audio_index(state, {"items": [{
        "strref": 4116,
        "categories": ["item_description"],
        "sources": {"project_polish_line_ids": [], "en": [], "en2": [{"resref": "EN2"}]},
    }]})
    assert linked == {}
    assert en2Only == {}


def test_sigil_revoiced_details_follow_en_source_priority():
    sample = {"id": "sample-3", "text": "Polski tekst", "approved": False}
    state = {"revoiced_voice_routes": {"4105": "annnah"}}
    only_en2 = {
        "strref": 4105,
        "sources": {"en": [], "en2": [{"resref": "EN2VOICE"}]},
    }
    shared = {
        "strref": 4106,
        "sources": {"en": [{"resref": "ENVOICE"}], "en2": [{"resref": "EN2VOICE"}]},
    }

    details = server._sigilRevoicedItemAudio(only_en2, state, {4105: [sample]})
    shared_details = server._sigilRevoicedItemAudio(shared, state, {4106: [sample]})

    assert details["revoiced_polish_audio"] == [sample]
    assert details["revoiced_voice_route"] == "annnah"
    assert details["revoiced_polish_text"] == "Polski tekst"
    assert shared_details["revoiced_polish_audio"] == [sample]


def test_nameless_summary_counts_audio_files_separately_from_strrefs(monkeypatch):
    state = {
        "tts_engine": "engine-a",
        "nameless_text_overrides": {},
        "nameless_responses": {
            "4100": [
                {"id": "a" * 32, "engine": "engine-a", "text": "Tekst", "approved": True},
                {"id": "b" * 32, "engine": "engine-a", "text": "Tekst", "approved": False},
            ],
            "4101": [
                {"id": "c" * 32, "engine": "engine-a", "text": "Tekst", "approved": False},
            ],
        },
    }
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "TTS_ENGINES", ("engine-a",))
    monkeypatch.setattr(server, "NAMELESS_SUMMARY_CACHE", None)
    monkeypatch.setattr(server, "nameless_current_project_texts", lambda: {4100: "Tekst", 4101: "Tekst"})
    monkeypatch.setattr(server, "nameless_rows", lambda: {4100: {"polish": "Tekst"}, 4101: {"polish": "Tekst"}})
    monkeypatch.setattr(server, "nameless_audio_file_inventory", lambda: {
        (4100, "a" * 32), (4100, "b" * 32), (4101, "c" * 32),
    })
    monkeypatch.setattr(server, "nameless_version_is_current", lambda row, version, current_state: version["id"] != "c" * 32)

    summary = server._nameless_summary(total_count=2)

    assert summary["models"]["engine-a"]["generated"] == 1
    assert summary["models"]["engine-a"]["approved"] == 1
    assert summary["models"]["engine-a"]["active_audio_files"] == 2
    assert summary["models"]["engine-a"]["approved_audio_files"] == 1


def test_nameless_summary_ignores_audio_for_text_filtered_out_of_the_catalog(monkeypatch):
    state = {
        "tts_engine": "engine-a",
        "nameless_text_overrides": {},
        "nameless_responses": {
            str(strref): [{"id": f"{strref:032x}", "engine": "engine-a", "text": "Tekst", "approved": True}]
            for strref in (4100, 4101)
        },
    }
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "TTS_ENGINES", ("engine-a",))
    monkeypatch.setattr(server, "NAMELESS_SUMMARY_CACHE", None)
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [{
        "strref": 4100,
        "categories": ["player_response"],
        "english_game_text": "English text",
        "project_language_game_text": "Polski tekst",
    }]})
    monkeypatch.setattr(server, "nameless_current_project_texts", lambda: {4100: "Tekst", 4101: "Tekst"})
    monkeypatch.setattr(server, "nameless_rows", lambda: {4100: {"polish": "Tekst"}, 4101: {"polish": "Tekst"}})
    monkeypatch.setattr(server, "nameless_audio_file_inventory", lambda: {
        (4100, f"{4100:032x}"), (4101, f"{4101:032x}"),
    })
    monkeypatch.setattr(server, "nameless_version_is_current", lambda _row, _version, _state: True)

    summary = server._nameless_summary()

    assert summary["total"] == 1
    assert summary["models"]["engine-a"]["generated"] == 1
    assert summary["models"]["engine-a"]["approved"] == 1


def test_nameless_summary_reads_immutable_state_without_deepcopy(monkeypatch):
    state = {"tts_engine": "engine-a", "nameless_responses": {}, "nameless_text_overrides": {}}
    original_deepcopy = server.copy.deepcopy
    copied = []
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "TTS_ENGINES", ("engine-a",))
    monkeypatch.setattr(server, "NAMELESS_SUMMARY_CACHE", None)
    monkeypatch.setattr(server, "nameless_current_project_texts", lambda: {})
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    monkeypatch.setattr(server, "nameless_audio_file_inventory", lambda: set())
    monkeypatch.setattr(server.copy, "deepcopy", lambda value: copied.append(value) or original_deepcopy(value))

    first = server._nameless_summary(total_count=0)
    second = server._nameless_summary(total_count=0)

    assert first == second
    assert copied == []


def test_nameless_summary_cache_tracks_catalog_total_without_state_change(monkeypatch):
    state = {"tts_engine": "engine-a", "nameless_responses": {}, "nameless_text_overrides": {}}
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "TTS_ENGINES", ("engine-a",))
    monkeypatch.setattr(server, "NAMELESS_SUMMARY_CACHE", None)
    monkeypatch.setattr(server, "nameless_current_project_texts", lambda: {})
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    monkeypatch.setattr(server, "nameless_audio_file_inventory", lambda: set())

    first = server._nameless_summary(total_count=10)
    refreshed = server._nameless_summary(total_count=12)

    assert first["total"] == 10
    assert refreshed["total"] == 12


def test_nameless_summary_refreshes_when_audio_inventory_ttl_expires(monkeypatch):
    state = {"tts_engine": "engine-a", "nameless_responses": {}, "nameless_text_overrides": {}}
    current_time = [100]
    inventory_calls = []
    monkeypatch.setattr(server, "STATE", state)
    monkeypatch.setattr(server, "TTS_ENGINES", ("engine-a",))
    monkeypatch.setattr(server, "NAMELESS_SUMMARY_CACHE", None)
    monkeypatch.setattr(server, "time", lambda: current_time[0])
    monkeypatch.setattr(server, "nameless_current_project_texts", lambda: {})
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    monkeypatch.setattr(server, "nameless_audio_file_inventory", lambda: inventory_calls.append(1) or set())

    server._nameless_summary(total_count=0)
    server._nameless_summary(total_count=0)
    current_time[0] += server.NAMELESS_AUDIO_INVENTORY_CACHE_SECONDS + 1
    server._nameless_summary(total_count=0)

    assert len(inventory_calls) == 2


def test_sigil_catalog_skips_en_en2_comparison_when_filter_is_all(monkeypatch):
    monkeypatch.setattr(
        server, "_sigilSourceMatch",
        lambda en_sources, en2_sources: (_ for _ in ()).throw(AssertionError("unneeded comparison")),
    )

    matches = server._matchesSigilCatalogFilters(
        {"strref": 4103, "categories": ["item_description"], "sources": {"en": [], "en2": []}},
        "all", "", "", "all", "all", "all",
    )

    assert matches is True


def test_sigils_lightweight_state_snapshot_skips_nameless_records(monkeypatch):
    class LargeStateValue:
        def __deepcopy__(self, _memo):
            raise AssertionError("large Nameless state should not be copied")

    state = {
        "approved_ids": ["line-1"],
        "legacy_approved_ids": ["legacy-line"],
        "selected_ids": ["line-1"],
        "sigil_categories": {"4104": "journal"},
        "nameless_responses": LargeStateValue(),
        "nameless_response_overrides": LargeStateValue(),
        "nameless_voice_assignments": LargeStateValue(),
        "nameless_directions": LargeStateValue(),
        "nameless_text_overrides": LargeStateValue(),
    }
    monkeypatch.setattr(server, "STATE", state)

    snapshot = server.dialogue_state_snapshot(exclude_nameless_state=True)

    assert snapshot["approved_ids"] == frozenset({"line-1"})
    assert snapshot["legacy_approved_ids"] == frozenset({"legacy-line"})
    assert snapshot["selected_ids"] == frozenset({"line-1"})
    assert snapshot["sigil_categories"] == {"4104": "journal"}
    assert not any(key.startswith("nameless_") for key in snapshot)


def test_nameless_audio_inventory_reuses_scan_and_supports_immediate_invalidation(monkeypatch, tmp_path):
    scans = []
    current_time = [100]
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "time", lambda: current_time[0])
    monkeypatch.setattr(
        server, "_scanNamelessAudioFileInventory",
        lambda audio_root: scans.append(audio_root) or frozenset({(4105, "a" * 32)}),
    )
    server._clearNamelessAudioFileInventoryCache()

    first = server.nameless_audio_file_inventory()
    second = server.nameless_audio_file_inventory()
    server._clearNamelessAudioFileInventoryCache()
    third = server.nameless_audio_file_inventory()
    current_time[0] += server.NAMELESS_AUDIO_INVENTORY_CACHE_SECONDS + 1
    fourth = server.nameless_audio_file_inventory()

    assert first == second == third == fourth == {(4105, "a" * 32)}
    assert len(scans) == 3


def test_sigil_catalog_summary_exposes_nameless_file_counts(monkeypatch, tmp_path):
    catalog_path = tmp_path / "sigil-catalog.json"
    catalog_path.write_text("{}", encoding="utf-8")
    item = {
        "strref": 4102,
        "categories": ["player_response", "quest"],
        "sources": {"project_polish_line_ids": [], "en": [], "en2": [{"resref": "EN2VOICE"}]},
    }
    state = {"tts_engine": "engine-a", "sigil_categories": {}, "replace_original_strrefs": []}
    nameless_summary = {
        "total": 1,
        "models": {"engine-a": {"active_audio_files": 2, "approved_audio_files": 1}},
        "_generated_strrefs_by_engine": {"engine-a": [4102]},
        "_approved_strrefs_by_engine": {"engine-a": [4102]},
    }
    monkeypatch.setattr(server, "SIGIL_CATALOG_PATH", catalog_path)
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [item], "summary": {"player_response_strrefs": 1}})
    monkeypatch.setattr(server, "dialogue_state_snapshot", lambda **_kwargs: state)
    monkeypatch.setattr(server, "_sigilAudioStatusSets", lambda catalog, current_state: (set(), set()))
    monkeypatch.setattr(server, "revoiced_voice_audio_index", lambda current_state: {
        4102: [{"id": "revoiced-sample", "approved": True}],
    })
    monkeypatch.setattr(server, "sigil_catalog_audio_index", lambda current_state, catalog: {
        4102: [{"id": "catalog-sample", "approved_current": False, "text_current": True}],
    })
    monkeypatch.setattr(server, "_nameless_summary", lambda total_count: nameless_summary)
    monkeypatch.setattr(server, "nameless_rows", lambda: {})

    result = server.getSigilCatalog(limit=1)

    assert result["summary"]["player_response_generated_strrefs"] == 1
    assert result["summary"]["player_response_approved_strrefs"] == 1
    assert result["summary"]["quest_generated_strrefs"] == 1
    assert result["summary"]["quest_approved_strrefs"] == 1
    assert result["summary"]["player_response_text_strrefs"] == 1
    assert result["summary"]["player_response_missing_audio_strrefs"] == 0
    assert result["summary"]["player_response_nameless_audio_files"] == 2
    assert result["summary"]["player_response_nameless_approved_audio_files"] == 1
    assert result["summary"]["player_response_audio_files_total"] == 4
    assert result["summary"]["player_response_approved_audio_files_total"] == 2


def test_sigil_catalog_project_totals_include_manifest_lines_without_catalog_strrefs(monkeypatch, tmp_path):
    catalog_path = tmp_path / "sigil-catalog.json"
    catalog_path.write_text("{}", encoding="utf-8")
    linked_line = {"id": "linked", "strref": 4101, "speaker_id": "able", "group_id": "side_npcs"}
    unlinked_line = {"id": "unlinked", "strref": 99001, "speaker_id": "able", "group_id": "side_npcs"}
    item = {
        "strref": 4101,
        "categories": ["npc_dialogue", "side_npcs"],
        "speakers": [{"speaker_id": "able", "speaker_name": "Able", "group_id": "side_npcs"}],
        "sources": {"project_polish_line_ids": ["linked"], "en": [], "en2": []},
    }
    state = {"tts_engine": "engine-a", "sigil_categories": {}, "replace_original_strrefs": []}
    monkeypatch.setattr(server, "SIGIL_CATALOG_PATH", catalog_path)
    monkeypatch.setattr(server, "LINES", [linked_line, unlinked_line])
    monkeypatch.setattr(server, "LINE_BY_ID", {"linked": linked_line, "unlinked": unlinked_line})
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [item], "summary": {"total_strrefs": 1}})
    monkeypatch.setattr(server, "dialogue_state_snapshot", lambda **_kwargs: state)
    monkeypatch.setattr(server, "_sigilAudioStatusSets", lambda catalog, current_state: ({"linked", "unlinked"}, {"linked"}))
    monkeypatch.setattr(server, "revoiced_voice_audio_index", lambda current_state: {})
    monkeypatch.setattr(server, "sigil_catalog_audio_index", lambda current_state, catalog: {})
    monkeypatch.setattr(server, "_sigilCatalogManagedItem", lambda current, *args: {"strref": current["strref"], "managed_lines": []})
    monkeypatch.setattr(server, "_sigilRevoicedItemAudio", lambda current, current_state, audio: {})
    monkeypatch.setattr(server, "_sigilCatalogContentDetails", lambda current, current_state, category, audio: {})
    monkeypatch.setattr(server, "_nameless_summary", lambda total_count: {"models": {"engine-a": {}}, "_generated_strrefs_by_engine": {}, "_approved_strrefs_by_engine": {}})

    result = server.getSigilCatalog(limit=1)

    assert result["summary"]["project_line_count"] == 2
    assert result["summary"]["project_active_audio_files"] == 2
    assert result["summary"]["project_approved_audio_files"] == 1
    assert result["summary"]["project_lines_without_audio"] == 0
    assert result["summary"]["all_project_lines"] == 2
    assert result["summary"]["all_active_audio_files"] == 2
    assert result["summary"]["all_approved_project_lines"] == 1
    assert result["summary"]["side_npcs_project_lines"] == 2
    assert result["summary"]["side_npcs_active_audio_files"] == 2


def test_sigil_missing_polish_read_aloud_items_remain_visible_without_runtime_context():
    item = {
        "strref": 4109,
        "categories": ["examine"],
        "english_game_text": "A clear English source text.",
        "project_language_game_text": "Wyraźny polski tekst do odczytu.",
        "sources": {"en": [], "en2": [], "project_polish_line_ids": []},
        "contexts": {"examine_regions": []},
    }

    audited = server._sigilCatalogAuditedItems(
        [item], {}, {}, set(), {}, {}, set(),
    )

    assert [row["strref"] for row in audited] == [4109]
