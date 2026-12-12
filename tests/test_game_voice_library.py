from app import server
import pytest


def test_confirmed_voices_rank_before_pagination_and_never_activate(monkeypatch):
    speaker = next(iter(server.CHARACTER_BY_ID))
    original = server.state_snapshot()
    records = [
        ("A", "Anna krzyczy", 5, "cre"), ("B", "Hej", 0.6, "cre"),
        ("C", "Zwykła długa wypowiedź", 5, "dlg"), ("D", "", 4, "prefix"),
        ("E", "Inna postać", 6, "cre"),
    ]
    monkeypatch.setattr(server.game_voices, "catalog", lambda root: [
        {"id": key, "text": text} for key, text, _, _ in records])
    monkeypatch.setattr(server.game_voice_library, "durations", lambda root: {
        key: duration for key, _, duration, _ in records})
    monkeypatch.setattr(server.game_voice_mapping, "assignments", lambda root, characters: {
        key: {"speaker_id": speaker if key != "E" else "other", "speaker_name": "Test", "evidence": evidence}
        for key, _, _, evidence in records})

    page = server.list_game_voices(speaker_id=speaker, scope="confirmed", limit=1)
    assert page["counts"] == {"confirmed": 3, "probable": 1, "all": 5}
    assert page["items"][0]["id"] == "C"
    assert page["items"][0]["recommended"]
    assert server.list_game_voices("krzyczy", speaker_id=speaker)["items"][0]["quality"] == "reaction"
    assert not server.list_game_voices("Hej", speaker_id=speaker)["items"][0]["recommended"]
    assert server.list_game_voices(speaker_id=speaker, scope="probable")["items"][0]["id"] == "D"
    assert server.list_game_voices(speaker_id=speaker, scope="confirmed", offset=1)["total"] == 3
    assert server.state_snapshot() == original


@pytest.mark.parametrize("params", [{"scope":"wrong"}, {"speaker_id":"../bad"}, {"scope":"confirmed"}])
def test_invalid_game_voice_filter(params):
    with pytest.raises(server.HTTPException):
        server.list_game_voices(**params)


def test_recommendations_prefer_speech_over_reactions_and_placeholder_labels():
    from app.game_voice_library import page
    labels = {"A": ".", "B": "Trias Rzuca Czar 1", "C": "Lokalizacja 2", "D": '"To jest kwestia."'}
    items = [{"id": key, "text": label} for key, label in labels.items()]
    owners = {key: {"speaker_id": "trias", "evidence": "cre"} for key in labels}
    result = page(items, owners, dict.fromkeys(labels, 6), "trias", "confirmed", "", 0, 10)
    assert [row["id"] for row in result["items"] if row["recommended"]] == ["D"]
    assert {row["id"]: row["quality"] for row in result["items"]} == {
        "A": "unknown", "B": "reaction", "C": "good", "D": "good"}


def test_game_voice_filters_keep_owner_choices_independent_of_target(monkeypatch):
    labels = {"M1": "Hej", "A1": "Hej", "A2": "Dzień dobry", "B1": "", "X": ""}
    monkeypatch.setattr(server.game_voices, "catalog", lambda root: [
        {"id": key, "text": label} for key, label in labels.items()])
    monkeypatch.setattr(server.game_voice_library, "durations", lambda root: {
        "M1": 1, "A1": 1, "A2": 5, "B1": 6})
    monkeypatch.setattr(server.game_voice_mapping, "assignments", lambda root, characters: {
        "M1": {"speaker_id": "morte", "speaker_name": "Morte", "evidence": "cre"},
        "A1": {"speaker_id": "annah", "speaker_name": "Anna", "evidence": "cre"},
        "A2": {"speaker_id": "annah", "speaker_name": "Anna", "evidence": "dlg"},
        "B1": {"speaker_id": "", "speaker_name": "Bezimienny", "evidence": "prefix"},
    })

    result = server.list_game_voices(owner="Anna", evidence="cre", quality="short", limit=1)
    assert result["owners"] == ["Anna", "Bezimienny", "Morte"]
    assert result["counts"]["all"] == 1
    assert result["items"][0]["speaker_id"] == "annah"
    assert result["items"][0]["id"] == "A1"
    assert server.list_game_voices(owner="Anna", evidence="dlg", quality="short")["total"] == 0
    assert server.list_game_voices(owner="__unknown__")["items"][0]["id"] == "X"
    assert server.list_game_voices(evidence="unknown")["total"] == 1
    assert server.list_game_voices(owner="Bezimienny", quality="unknown")["total"] == 1
    assert server.list_game_voices(owner="", evidence="", quality="")["total"] == 5


@pytest.mark.parametrize("params", [{"evidence": "foo"}, {"quality": "high"}, {"owner": "x" * 501}])
def test_rejects_malformed_game_voice_metadata_filters(params):
    with pytest.raises(server.HTTPException) as error:
        server.list_game_voices(**params)
    assert error.value.status_code == 400


def test_all_voices_prioritize_named_speakers_before_pagination():
    items = [{"id": key, "text": ""} for key in ("X", "P", "M", "A2", "A1")]
    owners = {
        "P": {"speaker_id": "annah", "speaker_name": "Anna", "evidence": "prefix"},
        "M": {"speaker_id": "morte", "speaker_name": "Morte", "evidence": "cre"},
        "A2": {"speaker_id": "annah", "speaker_name": "Anna", "evidence": "cre"},
        "A1": {"speaker_id": "annah", "speaker_name": "Anna", "evidence": "dlg"},
    }
    pages = [server.game_voice_library.page(items, owners, {}, "", "all", "", offset, 2)
             for offset in (0, 2, 4)]
    assert [row["id"] for page in pages for row in page["items"]] == ["A1", "A2", "M", "P", "X"]
