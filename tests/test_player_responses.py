from app import catalog_inventory, player_responses
from app.game_voice_mapping import DLG_FILE


def _dialogue_entries(path, names, resource_type):
    del names
    return [("DTEST", b"test dialogue"), ("REALDLG", b"game dialogue")] if path.name == DLG_FILE.name else []


def _one_choice(_data):
    return [(0, 0, 42, 0, "", "", 0)]


def test_test_dialogue_is_not_catalogued_as_nameless_response(monkeypatch, tmp_path):
    player_responses.response_catalog.cache_clear()
    monkeypatch.setattr(player_responses, "_archive_names", lambda _root: {})
    monkeypatch.setattr(player_responses, "_entries", _dialogue_entries)
    monkeypatch.setattr(player_responses, "dialogue_choices", _one_choice)
    monkeypatch.setattr(
        player_responses, "read_tlk",
        lambda path: [""] * 42 + (["Polski tekst"] if "pl_PL" in str(path) else ["English text"]),
    )

    result = player_responses.response_catalog(tmp_path, ())

    assert list(result) == [42]
    assert [context["dialogue"] for context in result[42]["contexts"]] == ["REALDLG"]
    player_responses.response_catalog.cache_clear()


def test_placeholder_text_is_not_catalogued_as_a_spoken_player_response(monkeypatch, tmp_path):
    player_responses.response_catalog.cache_clear()
    monkeypatch.setattr(player_responses, "_archive_names", lambda _root: {})
    monkeypatch.setattr(player_responses, "_entries", _dialogue_entries)
    monkeypatch.setattr(player_responses, "dialogue_choices", _one_choice)
    monkeypatch.setattr(
        player_responses,
        "read_tlk",
        lambda path: [""] * 42 + (["."] if "pl_PL" in str(path) else ["[no text]"]),
    )

    result = player_responses.response_catalog(tmp_path, ())

    assert result == {}
    player_responses.response_catalog.cache_clear()


def test_test_dialogue_is_not_counted_as_player_response_in_sigil_inventory(monkeypatch, tmp_path):
    monkeypatch.setattr(catalog_inventory, "_archive_names", lambda _root: {})
    monkeypatch.setattr(catalog_inventory, "_entries", _dialogue_entries)
    monkeypatch.setattr(catalog_inventory, "dialogue_choices", _one_choice)

    result = catalog_inventory._gamePlayerResponseContexts(tmp_path)

    assert [context["dialogue"] for context in result[42]] == ["REALDLG"]
