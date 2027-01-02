from pathlib import Path

from app import catalog_inventory


def test_ui_reference_only_text_is_not_classified_as_voice_content():
    categories = catalog_inventory._gameTextCategories(
        [], [], [], [], [], [], [], [], [], [], [],
        [{"kind": "ui_reference", "source": "UI.MENU", "field": "FetchString", "record": "button.text"}],
        "Open Journal", "Otwórz dziennik",
    )

    assert categories == ["ui_reference"]


def test_unlinked_bilingual_game_text_gets_a_generatable_fallback_category():
    categories = catalog_inventory._gameTextCategories(
        [], [], [], [], [], [], [], [], [], [], [], [],
        "ARMOR CLASS\n\nThis number represents your overall defense.",
        "KLASA PANCERZA\n\nTa liczba opisuje twoją całkowitą zdolność obrony.",
    )

    assert categories == ["other"]


def test_dialogue_category_takes_precedence_over_ui_reference():
    categories = catalog_inventory._gameTextCategories(
        ["NPCDLG"], [], [], [], [], [], [], [], [], [], [],
        [{"kind": "ui_reference", "source": "UI.MENU", "field": "FetchString", "record": "button.text"}],
        "Open Journal", "Otwórz dziennik",
    )

    assert categories == ["npc_dialogue"]


def test_catalog_summary_includes_ui_references_and_names_in_visible_total():
    summary = catalog_inventory._gameCatalogSummary([
        {"categories": ["npc_dialogue"], "english_game_text": "A line.", "project_polish_audio_line_ids": []},
        {"categories": ["ui_reference"], "english_game_text": "A label.", "project_polish_audio_line_ids": []},
        {"categories": ["empty"], "project_polish_audio_line_ids": []},
        {"categories": ["item"], "english_game_text": "Lockpicks", "project_polish_audio_line_ids": []},
        {"categories": ["character_name"], "english_game_text": "Fhjull", "project_polish_audio_line_ids": []},
    ])

    assert summary["total_strrefs"] == 4
    assert summary["source_total_strrefs"] == 5
    assert summary["ui_reference_strrefs"] == 1
    assert summary["empty_strrefs"] == 1
    assert summary["item_strrefs"] == 1
    assert summary["item_name_only_strrefs"] == 1
    assert summary["character_name_strrefs"] == 1


def test_unlinked_duplicate_item_labels_are_classified_as_item_names():
    items = [
        {"strref": 30, "categories": ["unclassified"], "english_game_text": "Lockpicks", "contexts": {}},
        {"strref": 142, "categories": ["unclassified"], "english_game_text": "Sledgehammer", "contexts": {}},
        {"strref": 143, "categories": ["item"], "english_game_text": "Sledgehammer", "contexts": {}},
        {"strref": 144, "categories": ["unclassified"], "english_game_text": "Greetings", "contexts": {}},
    ]

    catalog_inventory._classifyDuplicateItemNames(items)

    assert items[0]["categories"] == ["item"]
    assert items[1]["categories"] == ["item"]
    assert items[1]["contexts"]["item_name_text_matches"] == [143]
    assert items[3]["categories"] == ["unclassified"]


def test_identical_text_does_not_confirm_a_runtime_quest_context():
    items = [
        {
            "strref": 68040,
            "categories": ["quest"],
            "english_game_text": "Find the missing journal.",
            "project_language_game_text": "Znajdź brakujący dziennik.",
            "text_status": "available",
            "contexts": {"runtime_quests": [{"kind": "quest_entry", "quest_index": 1, "entry_index": 1}]},
        },
        {
            "strref": 68042,
            "categories": ["unclassified"],
            "english_game_text": "Find the missing journal.",
            "project_language_game_text": "Znajdź brakujący dziennik.",
            "text_status": "available",
            "contexts": {},
        },
    ]

    catalog_inventory._classifyUnclassifiedByText(items)

    assert items[0]["categories"] == ["quest"]
    assert items[0]["contexts"]["runtime_quests"]
    assert items[1]["categories"] == ["unclassified"]
    assert "runtime_quests" not in items[1]["contexts"]


def test_game_catalog_includes_en2_strrefs_outside_game_tlk(monkeypatch, tmp_path):
    monkeypatch.setattr(
        catalog_inventory,
        "_sourceFingerprints",
        lambda _paths, _en_paths: {"game_english_tlk": {"sha256": "abc123"}},
    )
    paths = {"language": "PL", "generatedRoot": tmp_path}
    data = {
        "englishStrings": ["", "Known game text"],
        "projectStrings": ["", "Tekst gry"],
        "gameDialogueResources": {},
        "gamePlayerResponses": {},
        "gameItemDescriptions": {},
        "gameSpellDescriptions": {},
        "enRows": [],
        "en2Rows": [{
            "strref": 3,
            "resref": "EN2ONLY",
            "speaker_id": "annnah",
            "english_text": "Text present only in EN2",
            "source_audio": {"relative_path": "EN2ONLY.WAV", "exists": True},
        }],
        "manifest": {"lines": []},
        "enTraPaths": [],
    }

    catalog = catalog_inventory._assembleGameCatalog(paths, data)

    assert catalog["summary"]["game_tlk_entries"] == 2
    assert catalog["summary"]["en2_only_strrefs"] == 1
    assert catalog["summary"]["total_strrefs"] == 2
    assert catalog["summary"]["source_total_strrefs"] == 3
    assert catalog["summary"]["empty_strrefs"] == 1
    assert catalog["summary"]["runtime_catalog_imported"] is False
    assert catalog["summary"]["runtime_quest_records"] == 0
    assert catalog["summary"]["runtime_bestiary_records"] == 0
    assert catalog["items"][-1]["strref"] == 3
    assert catalog["items"][-1]["categories"] == ["en2_only"]
    assert catalog["items"][-1]["sources"]["en2"][0]["resref"] == "EN2ONLY"


def test_game_catalog_does_not_duplicate_en2_refs_already_in_game_tlk(monkeypatch, tmp_path):
    monkeypatch.setattr(
        catalog_inventory,
        "_sourceFingerprints",
        lambda _paths, _en_paths: {"game_english_tlk": {"sha256": "abc123"}},
    )
    paths = {"language": "PL", "generatedRoot": tmp_path}
    data = {
        "englishStrings": ["Game text"],
        "projectStrings": ["Tekst gry"],
        "gameDialogueResources": {},
        "gamePlayerResponses": {},
        "gameItemDescriptions": {},
        "gameSpellDescriptions": {},
        "enRows": [],
        "en2Rows": [{"strref": 0, "resref": "IN_GAME", "english_text": "Game text"}],
        "manifest": {"lines": []},
        "enTraPaths": [],
    }

    catalog = catalog_inventory._assembleGameCatalog(paths, data)

    assert catalog["summary"]["total_strrefs"] == 1
    assert catalog["summary"]["en2_only_strrefs"] == 0
    assert catalog["items"][0]["categories"] == ["other"]


def test_game_catalog_links_cre_owners_by_exact_dialogue_resource_and_keeps_ambiguity(monkeypatch, tmp_path):
    monkeypatch.setattr(
        catalog_inventory,
        "_sourceFingerprints",
        lambda _paths, _en_paths: {"game_english_tlk": {"sha256": "abc123"}},
    )
    catalog = catalog_inventory._assembleGameCatalog(
        {"language": "pl_PL", "generatedRoot": tmp_path},
        {
            "englishStrings": ["English dialogue"], "projectStrings": ["Polski dialog"],
            "gameDialogueResources": {0: ["SHARED"]}, "gamePlayerResponses": {},
            "gameItemDescriptions": {}, "gameSpellDescriptions": {}, "gameJournalContexts": {},
            "gameExamineContexts": {}, "gameBiographyContexts": {}, "gameRuntimeQuestContexts": {},
            "gameRuntimeBestiaryContexts": {}, "enRows": [], "en2Rows": [],
            "manifest": {"lines": []}, "enTraPaths": [],
            "gameNpcs": [
                {"id": "cre:ONE", "cre_resref": "ONE", "name": "NPC One", "dialog_resref": "SHARED"},
                {"id": "cre:TWO", "cre_resref": "TWO", "name": "NPC Two", "dialog_resref": "SHARED"},
                {"id": "cre:OTHER", "cre_resref": "OTHER", "name": "Other", "dialog_resref": "UNRELATED"},
            ],
        },
    )

    item = catalog["items"][0]

    assert [candidate["id"] for candidate in item["contexts"]["npc_owner_candidates"]] == ["cre:ONE", "cre:TWO"]
    assert catalog["summary"]["game_npc_cre_records"] == 3
    assert catalog["summary"]["game_npc_unique_dialogue_resources"] == 2
    assert catalog["summary"]["game_npc_ambiguous_dialogue_resources"] == 1
    assert catalog["summary"]["game_npc_dialogue_strrefs_with_candidates"] == 1
    assert catalog["game_npcs"][0]["linked_dialogue_strref_count"] == 1
    assert catalog["game_npcs"][2]["linked_dialogue_strref_count"] == 0


def test_game_catalog_classifies_exact_cre_name_strrefs_without_treating_names_as_dialogue(monkeypatch, tmp_path):
    monkeypatch.setattr(
        catalog_inventory,
        "_sourceFingerprints",
        lambda _paths, _en_paths: {"game_english_tlk": {"sha256": "abc123"}},
    )
    catalog = catalog_inventory._assembleGameCatalog(
        {"language": "pl_PL", "generatedRoot": tmp_path},
        {
            "englishStrings": ["", "Fhjull Forked-Tongue", "A spoken line"],
            "projectStrings": ["", "Fhjull Rozdwojony Język", "Wypowiadana kwestia"],
            "gameDialogueResources": {2: ["DFHJULL"]}, "gamePlayerResponses": {},
            "gameItemDescriptions": {}, "gameSpellDescriptions": {},
            "gameJournalContexts": {}, "gameExamineContexts": {},
            "gameBiographyContexts": {}, "gameRuntimeQuestContexts": {},
            "gameRuntimeBestiaryContexts": {}, "gameCharacterHelpContexts": {},
            "gameNpcs": [{
                "id": "cre:FHJULL", "cre_resref": "FHJULL", "name": "Fhjull Forked-Tongue",
                "name_strref": 1, "dialog_resref": "DFHJULL",
            }],
            "enRows": [], "en2Rows": [], "manifest": {"lines": []}, "enTraPaths": [],
        },
    )

    name = catalog["items"][1]
    dialogue = catalog["items"][2]

    assert name["categories"] == ["character_name"]
    assert name["contexts"]["character_names"] == [{
        "cre_resref": "FHJULL", "character_name": "Fhjull Forked-Tongue", "dialog_resref": "DFHJULL",
    }]
    assert dialogue["categories"] == ["npc_dialogue"]
    assert dialogue["contexts"]["npc_owner_candidates"][0]["cre_resref"] == "FHJULL"
    assert catalog["summary"]["character_name_strrefs"] == 1


def test_write_game_catalog_uses_compact_atomic_json(tmp_path):
    output = tmp_path / "sigil-catalog.json"

    catalog_inventory.writeGameCatalog({"items": [{"strref": 1}]}, output)

    assert output.read_text(encoding="utf-8") == '{"items":[{"strref":1}]}\n'


def test_game_catalog_separates_item_names_descriptions_and_spells(monkeypatch, tmp_path):
    monkeypatch.setattr(
        catalog_inventory,
        "_sourceFingerprints",
        lambda _paths, _en_paths: {"game_english_tlk": {"sha256": "abc123"}},
    )
    paths = {"language": "PL", "generatedRoot": tmp_path}
    data = {
        "englishStrings": ["Item name", "Item description", "Spell description"],
        "projectStrings": ["Nazwa", "Opis", "Opis czaru"],
        "gameDialogueResources": {},
        "gamePlayerResponses": {},
        "gameItemDescriptions": {
            0: [{"resref": "SWORD", "kind": "identified_name"}],
            1: [{"resref": "SWORD", "kind": "description"}],
        },
        "gameSpellDescriptions": {2: [{"resref": "SPWI112", "kind": "spell_description"}]},
        "enRows": [], "en2Rows": [], "manifest": {"lines": []}, "enTraPaths": [],
    }

    catalog = catalog_inventory._assembleGameCatalog(paths, data)

    assert catalog["items"][0]["categories"] == ["item"]
    assert catalog["items"][1]["categories"] == ["item_description"]
    assert catalog["items"][2]["categories"] == ["spell"]
    assert catalog["summary"]["item_strrefs"] == 1
    assert catalog["summary"]["item_description_strrefs"] == 1
    assert catalog["summary"]["spell_strrefs"] == 1


def test_game_catalog_indexes_the_eight_character_biographies():
    biographyNames = {
        38787: "Nameless One",
        39423: "Morte",
        39424: "Annah",
        39425: "Dak'kon",
        39426: "Fall-From-Grace",
        39427: "Ignus",
        39428: "Nordom",
        39429: "Vhailor",
    }
    englishStrings = [""] * (max(biographyNames) + 1)
    projectStrings = [""] * (max(biographyNames) + 1)
    for strref, name in biographyNames.items():
        englishStrings[strref] = f"Biography: {name}"
        projectStrings[strref] = f"Biografia: {name}"

    contexts = catalog_inventory.biographyContexts(englishStrings, projectStrings)

    assert set(contexts) == set(biographyNames)
    assert contexts[39423] == [{
        "kind": "biography", "character_name": "Morte", "field": "characters[].biography",
    }]
    item = catalog_inventory._gameCatalogItem(
        39423,
        "game-version",
        {"language": "pl_PL", "generatedRoot": Path("generated/audio")},
        {
            "englishStrings": englishStrings,
            "projectStrings": projectStrings,
            "gameDialogueResources": {},
            "gamePlayerResponses": {},
            "gameItemDescriptions": {},
            "gameSpellDescriptions": {},
            "gameJournalContexts": {},
            "gameExamineContexts": {},
            "gameBiographyContexts": contexts,
            "manifest": {"lines": []},
        },
        {},
        {},
        {},
    )

    assert item["categories"] == ["biography"]
    assert item["contexts"]["biographies"] == contexts[39423]
    assert catalog_inventory._gameCatalogSummary([item])["biography_strrefs"] == 1


def test_game_catalog_counts_spell_descriptions_from_2da_contexts(monkeypatch, tmp_path):
    monkeypatch.setattr(
        catalog_inventory,
        "_sourceFingerprints",
        lambda _paths, _en_paths: {"game_english_tlk": {"sha256": "abc123"}},
    )
    data = {
        "englishStrings": ["A spell", "Another spell"],
        "projectStrings": ["Czar", "Drugi czar"],
        "gameDialogueResources": {}, "gamePlayerResponses": {}, "gameItemDescriptions": {},
        "gameSpellDescriptions": {
            0: [{"resref": "SPWI112", "kind": "spell_description", "field": "SPELDESC.DESCRIPTION"}],
            1: [{"resref": "SPWI113", "kind": "spell_description", "field": "SPELDESC.DESCRIPTION"}],
        },
        "gameJournalContexts": {}, "gameExamineContexts": {},
        "enRows": [], "en2Rows": [], "manifest": {"lines": []}, "enTraPaths": [],
    }

    catalog = catalog_inventory._assembleGameCatalog(
        {"language": "PL", "generatedRoot": tmp_path}, data,
    )

    assert [item["categories"] for item in catalog["items"]] == [["spell"], ["spell"]]
    assert catalog["summary"]["spell_strrefs"] == 2
    assert catalog["items"][0]["contexts"]["spell_descriptions"][0]["field"] == "SPELDESC.DESCRIPTION"


def test_game_catalog_dialogue_total_excludes_standalone_spell_names():
    spell_name = {
        "strref": 8804,
        "english_game_text": "Ignus' Fury",
        "project_language_game_text": "Furia Ignusa",
        "categories": ["npc_dialogue", "spell"],
        "contexts": {"spell_descriptions": [{"resref": "SPWI112", "kind": "spell_description"}]},
        "project_polish_audio_line_ids": [],
    }
    spoken_line = {
        "strref": 8805,
        "english_game_text": "Come Here",
        "project_language_game_text": "Chodź tutaj",
        "categories": ["npc_dialogue", "spell"],
        "contexts": {"npc_dialogues": ["DIGNUS"], "spell_descriptions": [{"resref": "SPWI112"}]},
        "project_polish_audio_line_ids": [],
    }

    summary = catalog_inventory._gameCatalogSummary([spell_name, spoken_line])

    assert catalog_inventory._gameCatalogItemIsUnvoicedStandaloneName(spell_name)
    assert not catalog_inventory._gameCatalogItemIsUnvoicedStandaloneName(spoken_line)
    assert summary["npc_dialogue_strrefs"] == 1


def test_game_catalog_keeps_standalone_spell_name_when_english_audio_exists():
    item = {
        "strref": 8804,
        "english_game_text": "Ignus' Fury",
        "project_language_game_text": "Furia Ignusa",
        "categories": ["npc_dialogue", "spell"],
        "contexts": {"spell_descriptions": [{"resref": "SPWI112", "kind": "spell_description"}]},
        "sources": {"en": [{"audio": {"exists": True}}], "en2": []},
        "project_polish_audio_line_ids": [],
    }

    assert not catalog_inventory._gameCatalogItemIsUnvoicedStandaloneName(item)
    assert catalog_inventory._gameCatalogSummary([item])["npc_dialogue_strrefs"] == 1


def test_game_catalog_excludes_unvoiced_standalone_spell_name_without_spell_context():
    item = {
        "strref": 106796,
        "english_game_text": "Help",
        "project_language_game_text": "Pomoc",
        "categories": ["spell"],
        "contexts": {},
        "sources": {"en": [], "en2": []},
        "project_polish_audio_line_ids": [],
    }

    summary = catalog_inventory._gameCatalogSummary([item])

    assert catalog_inventory._gameCatalogItemIsUnvoicedStandaloneName(item)
    assert summary["spell_strrefs"] == 0
    assert summary["total_strrefs"] == 1


def test_game_catalog_excludes_unvoiced_spell_name_with_polish_sentence_case():
    item = {
        "strref": 8623,
        "english_game_text": "Missile of Patience",
        "project_language_game_text": "Pocisk cierpliwości",
        "categories": ["spell"],
        "contexts": {"spell_descriptions": [{"resref": "SPWI113", "kind": "spell_name"}]},
        "sources": {"en": [], "en2": []},
        "project_polish_audio_line_ids": [],
    }

    summary = catalog_inventory._gameCatalogSummary([item])

    assert catalog_inventory._gameCatalogItemIsUnvoicedStandaloneName(item)
    assert summary["spell_strrefs"] == 0
    assert summary["total_strrefs"] == 1


def test_game_catalog_excludes_standalone_bestiary_names_without_english_audio():
    item = {
        "strref": 263,
        "english_game_text": "Deionarra",
        "project_language_game_text": "Deionarra",
        "categories": ["bestiary", "character_name"],
        "contexts": {
            "runtime_bestiary": [{
                "resref": "BESTIARY:16",
                "kind": "bestiary_name",
                "field": "bestiary[].name",
            }],
        },
        "project_polish_audio_line_ids": [],
    }

    assert catalog_inventory._gameCatalogItemIsUnvoicedStandaloneName(item)
    assert catalog_inventory._gameCatalogSummary([item])["total_strrefs"] == 1


def test_game_catalog_classifies_runtime_character_help_strrefs(monkeypatch, tmp_path):
    monkeypatch.setattr(
        catalog_inventory,
        "_sourceFingerprints",
        lambda _paths, _en_paths: {"game_english_tlk": {"sha256": "abc123"}},
    )
    data = {
        "englishStrings": ["", "Strength description"],
        "projectStrings": ["", "Opis siły"],
        "gameDialogueResources": {}, "gamePlayerResponses": {}, "gameItemDescriptions": {},
        "gameSpellDescriptions": {}, "gameJournalContexts": {}, "gameExamineContexts": {},
        "gameCharacterHelpContexts": {
            1: [{"kind": "ability", "index": 1, "field": "desc", "source": "UI.MENU"}],
        },
        "enRows": [], "en2Rows": [], "manifest": {"lines": []}, "enTraPaths": [],
    }

    catalog = catalog_inventory._assembleGameCatalog({"language": "PL", "generatedRoot": tmp_path}, data)

    assert catalog["items"][1]["categories"] == ["character_help"]
    assert catalog["items"][1]["contexts"]["character_help"] == [
        {"kind": "ability", "index": 1, "field": "desc", "source": "UI.MENU"},
    ]
    assert catalog["summary"]["character_help_strrefs"] == 1


def test_runtime_character_help_contexts_preserve_exact_source_fields():
    contexts = catalog_inventory.runtimeCharacterHelpContexts({
        "character_help": [{"kind": "thief_skill", "index": 2, "field": "description", "strref": 114}],
    })

    assert contexts == {114: [{"kind": "thief_skill", "index": 2, "field": "description"}]}


def test_character_help_context_merge_deduplicates_runtime_refs_without_losing_source():
    static = {
        18489: [{"kind": "ability", "index": 1, "field": "desc", "source": "UI.MENU"}],
    }
    runtime = {
        18489: [{"kind": "ability", "index": 1, "field": "desc"}],
        20111: [{"kind": "proficiency", "index": 2, "field": "desc"}],
    }

    merged = catalog_inventory.mergeCharacterHelpContexts(static, runtime)

    assert merged == {
        18489: [{"kind": "ability", "index": 1, "field": "desc", "source": "UI.MENU"}],
        20111: [{"kind": "proficiency", "index": 2, "field": "desc"}],
    }


def test_game_catalog_classifies_journal_quest_and_examine_from_resource_contexts(monkeypatch, tmp_path):
    monkeypatch.setattr(
        catalog_inventory,
        "_sourceFingerprints",
        lambda _paths, _en_paths: {"game_english_tlk": {"sha256": "abc123"}},
    )
    data = {
        "englishStrings": ["Journal note", "Quest stage", "Area description", "Do you know Farod?"],
        "projectStrings": ["Notatka", "Etap zadania", "Opis obszaru", "Czy znasz Faroda?"],
        "gameDialogueResources": {}, "gamePlayerResponses": {3: [{"dialogue": "DFAROD", "transition": 4}]}, "gameItemDescriptions": {},
        "gameSpellDescriptions": {},
        "gameJournalContexts": {
            0: [{"resref": "QUESTDLG", "kind": "journal_note"}],
            1: [{"resref": "QUESTDLG", "kind": "quest_unsolved"}],
        },
        "gameExamineContexts": {
            2: [{"resref": "AR0001", "kind": "examine", "region_name": "CRASH SITE"}],
        },
        "enRows": [], "en2Rows": [], "manifest": {"lines": []}, "enTraPaths": [],
    }

    catalog = catalog_inventory._assembleGameCatalog(
        {"language": "PL", "generatedRoot": tmp_path}, data,
    )

    assert catalog["items"][0]["categories"] == ["journal"]
    assert catalog["items"][1]["categories"] == ["journal", "quest"]
    assert catalog["items"][2]["categories"] == ["examine"]
    assert catalog["items"][3]["categories"] == ["player_response"]
    assert catalog["summary"]["journal_strrefs"] == 2
    assert catalog["summary"]["quest_strrefs"] == 1
    assert catalog["summary"]["examine_strrefs"] == 1
    assert catalog["items"][2]["contexts"]["examine_regions"][0]["region_name"] == "CRASH SITE"


def test_game_catalog_indexes_runtime_quest_entries_and_bestiary_variants(monkeypatch, tmp_path):
    monkeypatch.setattr(
        catalog_inventory,
        "_sourceFingerprints",
        lambda _paths, _en_paths: {"game_english_tlk": {"sha256": "abc123"}},
    )
    data = {
        "englishStrings": ["Quest title", "First stage", "Second stage", "Creature", "Common description", "Variant description"],
        "projectStrings": ["Tytuł", "Etap 1", "Etap 2", "Stworzenie", "Opis", "Wariant"],
        "gameDialogueResources": {}, "gamePlayerResponses": {}, "gameItemDescriptions": {},
        "gameSpellDescriptions": {}, "gameJournalContexts": {}, "gameExamineContexts": {},
        "gameBiographyContexts": {},
        "gameRuntimeQuestContexts": {
            0: [{"resref": "QUEST:1", "kind": "quest_title", "field": "quests[].text", "quest_index": 1}],
            1: [{"resref": "QUEST:1", "kind": "quest_entry", "field": "quests[].entries[1].id", "quest_index": 1, "entry_index": 1}],
            2: [{"resref": "QUEST:1", "kind": "quest_entry", "field": "quests[].entries[2].id", "quest_index": 1, "entry_index": 2}],
        },
        "gameRuntimeBestiaryContexts": {
            3: [{"resref": "BESTIARY:1", "kind": "bestiary_name", "field": "bestiary[].name", "bestiary_index": 1}],
            4: [{"resref": "BESTIARY:1", "kind": "bestiary", "field": "desc0", "bestiary_index": 1}],
            5: [{"resref": "BESTIARY:1", "kind": "bestiary", "field": "desc1", "bestiary_index": 1}],
        },
        "runtimeCatalog": {
            "schema_version": 1,
            "quests": [{"index": 1, "title_strref": 0, "state_type": 0, "entries": [
                {"index": 1, "strref": 1}, {"index": 2, "strref": 2},
            ]}],
            "bestiary": [{"index": 1, "name_strref": 3, "descriptions": [
                {"field": "desc0", "strref": 4}, {"field": "desc1", "strref": 5},
            ]}],
        },
        "enRows": [], "en2Rows": [], "manifest": {"lines": []}, "enTraPaths": [],
    }

    catalog = catalog_inventory._assembleGameCatalog({"language": "PL", "generatedRoot": tmp_path}, data)

    assert [item["categories"] for item in catalog["items"]] == [
        ["quest"], ["quest"], ["quest"], ["bestiary"], ["bestiary"], ["bestiary"],
    ]
    assert catalog["summary"]["quest_strrefs"] == 3
    assert catalog["summary"]["bestiary_strrefs"] == 3
    assert catalog["summary"]["runtime_catalog_imported"] is True
    assert catalog["summary"]["runtime_quest_records"] == 1
    assert catalog["summary"]["runtime_quest_entry_count"] == 2
    assert catalog["summary"]["runtime_bestiary_records"] == 1
    assert catalog["summary"]["runtime_bestiary_description_count"] == 2
    assert catalog["items"][5]["contexts"]["runtime_bestiary"][0]["field"] == "desc1"
