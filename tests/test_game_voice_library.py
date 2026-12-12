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
