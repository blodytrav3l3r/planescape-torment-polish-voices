from app import server


def test_dialogue_snapshot_freezes_id_membership_and_copies_mutable_profiles(monkeypatch):
    state = {
        **server.state_snapshot(),
        "approved_ids": ["line-a", "line-b"],
        "selected_ids": ["line-b"],
        "voice_profiles": {"speaker": {"transcript": "Original."}},
        "legacy_approved_ids": ["legacy-line"],
    }
    monkeypatch.setattr(server, "STATE", state)

    snapshot = server.dialogue_state_snapshot()
    snapshot["voice_profiles"]["speaker"]["transcript"] = "Changed in snapshot."

    assert snapshot["approved_ids"] == frozenset({"line-a", "line-b"})
    assert snapshot["selected_ids"] == frozenset({"line-b"})
    assert "legacy_approved_ids" not in snapshot
    assert state["voice_profiles"]["speaker"]["transcript"] == "Original."
