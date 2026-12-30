from struct import pack, pack_into

from app.sigil_sources import (
    areaExamineContexts,
    bcsJournalContexts,
    dialogueJournalContexts,
    itemDescriptionContexts,
    gameNpcRoster,
    spellDescriptionContexts,
    uiReferenceContexts,
    uiMenuCharacterHelpContexts,
)


def _bif(items):
    tableStart = 20
    dataStart = tableStart + 16 * len(items)
    offsets = []
    cursor = dataStart
    for _, data in items:
        offsets.append(cursor)
        cursor += len(data)
    table = b"".join(
        pack("<IIIHH", index, offsets[index], len(data), resourceType, 0)
        for index, (resourceType, data) in enumerate(items)
    )
    return pack("<8sIII", b"BIFFV1  ", len(items), 0, tableStart) + table + b"".join(data for _, data in items)


def _game(tmp_path, resources):
    (tmp_path / "data").mkdir()
    bifName = b"data/catalog.bif\0"
    bifTableOffset = 24
    bifNameOffset = bifTableOffset + 12
    resourceOffset = bifNameOffset + len(bifName)
    key = pack("<8sIIII", b"KEY V1  ", 1, len(resources), bifTableOffset, resourceOffset)
    key += pack("<IIHH", 0, bifNameOffset, len(bifName), 0)
    key += bifName
    key += b"".join(pack("<8sHI", name.encode(), kind, index) for index, (name, kind, _) in enumerate(resources))
    (tmp_path / "chitin.key").write_bytes(key)
    (tmp_path / "data/catalog.bif").write_bytes(_bif([(kind, data) for _, kind, data in resources]))
    return tmp_path


def _record(signature, refs):
    data = bytearray(0x58)
    data[:8] = signature
    for offset, value in zip((0x08, 0x0C, 0x50, 0x54), refs):
        data[offset:offset + 4] = value.to_bytes(4, "little")
    return bytes(data)


def test_item_and_spell_text_contexts_are_read_from_original_resources(tmp_path):
    game = _game(tmp_path, [
        ("SWORD", 0x03ED, _record(b"ITM V1.1", (10, 11, 12, 13))),
        ("FIREBALL", 0x03EE, _record(b"SPL V1.0", (20, 0xFFFFFFFF, 21, 0xFFFFFFFF))),
    ])

    items = itemDescriptionContexts(game)
    spells = spellDescriptionContexts(game)

    assert {row["kind"] for row in items[10]} == {"name"}
    assert {row["kind"] for row in items[12]} == {"description"}
    assert {row["kind"] for row in items[13]} == {"identified_description"}
    assert spells[20] == [{"resref": "FIREBALL", "kind": "spell_name"}]
    assert spells[21] == [{"resref": "FIREBALL", "kind": "spell_description"}]


def test_game_npc_roster_keeps_shared_dialogue_candidates_and_validates_tlk_refs(tmp_path):
    first = bytearray(0x2D4)
    first[:8] = b"CRE V1.0"
    first[8:12] = (1).to_bytes(4, "little")
    first[0x2CC:0x2D4] = b"SHARED\0\0"
    first[0xA4:0xA8] = (2).to_bytes(4, "little")
    second = bytearray(first)
    second[8:12] = (99).to_bytes(4, "little")
    second[0x2CC:0x2D4] = b"SHARED\0\0"
    game = _game(tmp_path, [
        ("NPCONE", 0x03F1, bytes(first)),
        ("NPCTWO", 0x03F1, bytes(second)),
    ])

    roster = gameNpcRoster(game, ["", "Fhjull Forked-Tongue", "voice line"], "en")

    assert roster == [
        {
            "id": "cre:NPCONE", "cre_resref": "NPCONE", "name_strref": 1,
            "name": "Fhjull Forked-Tongue", "name_language": "en", "dialog_resref": "SHARED",
            "voice_sound_strrefs": [2],
        },
        {
            "id": "cre:NPCTWO", "cre_resref": "NPCTWO", "name_strref": 99,
            "name": "", "name_language": "en", "dialog_resref": "SHARED", "voice_sound_strrefs": [2],
        },
    ]


def test_spell_description_table_adds_tlk_refs_missing_from_spell_resources(tmp_path):
    table = (
        b"2DA V1.0\r\n-1\r\nDESCRIPTION SOUND_EFFECT\r\n"
        b"SPPR102 52401 CUREL03\r\nSPPR202 52726 CUREM03\r\nSPPR303 -1 NONE\r\n"
    )
    game = _game(tmp_path, [("SPELDESC", 0x03F4, table)])

    spells = spellDescriptionContexts(game)

    assert spells[52401] == [{
        "resref": "SPPR102", "kind": "spell_description", "field": "SPELDESC.DESCRIPTION",
    }]
    assert spells[52726] == [{
        "resref": "SPPR202", "kind": "spell_description", "field": "SPELDESC.DESCRIPTION",
    }]
    assert -1 not in spells


def test_ui_menu_indexes_fixed_character_ability_help_strrefs(tmp_path):
    override = tmp_path / "override"
    override.mkdir()
    (override / "UI.MENU").write_text("""
chargen.ability = {
    {desc = 18489, roll = 9, activeSummary = -1, worst = 33954, couldbeworse = 00000}, -- str
    {desc = 18487, roll = 9, activeSummary = -1, worst = 34250, couldbeworse = 34251}, -- dex
}
""", encoding="utf-8")

    contexts = uiMenuCharacterHelpContexts(tmp_path)

    assert contexts == {
        18489: [
            {"kind": "ability", "index": 1, "field": "desc", "source": "UI.MENU"},
        ],
        33954: [
            {"kind": "ability", "index": 1, "field": "worst", "source": "UI.MENU"},
        ],
        18487: [
            {"kind": "ability", "index": 2, "field": "desc", "source": "UI.MENU"},
        ],
        34250: [
            {"kind": "ability", "index": 2, "field": "worst", "source": "UI.MENU"},
        ],
        34251: [
            {"kind": "ability", "index": 2, "field": "couldbeworse", "source": "UI.MENU"},
        ],
    }


def test_ui_reference_contexts_identify_menu_and_engine_only_strings(tmp_path):
    override = tmp_path / "override"
    override.mkdir()
    (override / "UI.MENU").write_text("""
button.text = Infinity_FetchString(19672)
strref = 106637
""", encoding="utf-8")
    engineTable = (
        b"2DA V1.0\r\n-1\r\nStrRef\r\n"
        b"ATTACKED 106819\r\n"
    )
    game = _game(tmp_path, [("ENGINEST", 0x03F4, engineTable)])

    contexts = uiReferenceContexts(game)

    assert contexts == {
        19672: [{"kind": "ui_reference", "source": "UI.MENU", "field": "FetchString", "record": "button.text"}],
        106637: [{"kind": "ui_reference", "source": "UI.MENU", "field": "strref", "record": "UI.MENU"}],
        106819: [{"kind": "ui_reference", "source": "ENGINEST", "field": "StrRef", "record": "ATTACKED"}],
    }


def test_dlg_indexes_only_transition_journal_strrefs_with_journal_kind(tmp_path):
    actionText = b'AddJournalEntry(103,QUEST_DONE)'
    dialogue = bytearray(0xAC + len(actionText))
    dialogue[:8] = b"DLG V1.0"
    pack_into("<IIII", dialogue, 0x08, 1, 0x34, 3, 0x44)
    pack_into("<II", dialogue, 0x28, 0xA4, 1)
    pack_into("<II", dialogue, 0x34 + 0x04, 0, 3)
    pack_into("<II", dialogue, 0x44, 1, 100)
    pack_into("<III", dialogue, 0x64, 1 | (1 << 4) | (1 << 7), 201, 101)
    pack_into("<III", dialogue, 0x84, 1 | (1 << 2) | (1 << 4) | (1 << 8), 202, 102)
    pack_into("<I", dialogue, 0x94 + 0x10, 0)
    pack_into("<II", dialogue, 0xA4, 0xAC, len(actionText))
    dialogue[0xAC:] = actionText
    game = _game(tmp_path, [("QUESTDLG", 0x03F3, bytes(dialogue))])

    contexts = dialogueJournalContexts(game)

    assert contexts[101][0]["kind"] == "journal_note"
    assert contexts[102][0]["kind"] == "quest_solved"
    assert contexts[101][0]["record_index"] == 1
    assert contexts[102][0]["state_index"] == 0
    assert 201 not in contexts
    assert 202 not in contexts
    assert contexts[103][0]["kind"] == "quest_solved"
    assert contexts[103][0]["action_type"] == "QUEST_DONE"
    assert 100 not in contexts


def test_bcs_indexes_journal_actions_using_game_jourtype_ids(tmp_path):
    script = b"SC\nCR\nCO\nCO\nRS\nRE\n100\nAC\n173\n103\n0\n0\n1\n0\nAC\nRE\nRS\nCR\n"
    jourtypes = b"IDS V1.0\r\n0x0000 USER\r\n0x0001 QUEST\r\n0x0002 QUEST_DONE\r\n"
    game = _game(tmp_path, [
        ("QUESTSCR", 0x03EF, script),
        ("JOURTYPE", 0x03F0, jourtypes),
    ])

    contexts = bcsJournalContexts(game)

    assert contexts[103] == [{
        "resref": "QUESTSCR", "kind": "quest_unsolved", "field": "AddJournalEntry",
        "action_index": 0, "journal_type": "QUEST", "journal_type_value": 1,
    }]


def test_are_indexes_only_info_points_with_visible_text(tmp_path):
    area = bytearray(0x120 + 4 * 0xC4)
    area[:8] = b"AREAV1.0"
    pack_into("<H", area, 0x5A, 4)
    pack_into("<I", area, 0x5C, 0x120)
    for index, (regionType, flags, strref) in enumerate(((1, 0, 201), (1, 1 << 7, 202), (2, 0, 203), (1, 0, 0))):
        offset = 0x120 + index * 0xC4
        area[offset:offset + 0x20] = f"REGION{index}".encode("ascii").ljust(0x20, b"\0")
        pack_into("<H", area, offset + 0x20, regionType)
        pack_into("<I", area, offset + 0x60, flags)
        pack_into("<I", area, offset + 0x64, strref)
    game = _game(tmp_path, [("AR0001", 0x03F2, bytes(area))])

    contexts = areaExamineContexts(game)

    assert contexts[201] == [{
        "resref": "AR0001", "kind": "examine", "field": "information_text",
        "record_index": 0, "region_name": "REGION0", "flags": 0,
    }]
    assert 202 not in contexts
    assert 203 not in contexts
    assert 0 not in contexts
