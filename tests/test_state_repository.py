import json
from threading import RLock

from app.state_repository import dialogue_snapshot, rollback_if_unchanged, snapshot, update, write_state_atomically


def test_atomic_writer_keeps_existing_json_shape_and_unicode(tmp_path):
    state_path = tmp_path / "state.json"
    state = {"voice_profiles": {"dakkon": {"transcript": "Głos Bezimiennego"}}, "selected_ids": ["line-1"]}

    write_state_atomically(state_path, state)

    assert json.loads(state_path.read_text(encoding="utf-8")) == state
    assert not state_path.with_suffix(".tmp").exists()


def test_update_and_snapshots_copy_state_while_preserving_dialogue_contract(tmp_path):
    lock = RLock()
    state = {"selected_ids": ["line-1"], "approved_ids": ["line-2"], "voice_profiles": {"dakkon": {"kind": "upload"}}}
    saved = []

    result = update(state, lock, lambda current: {**current, "selected_ids": ["line-2"]}, saved.append)
    general = snapshot(result, lock)
    dialogue = dialogue_snapshot(result, lock, 7)

    assert result["selected_ids"] == ["line-2"]
    assert saved[0] == result
    assert dialogue["selected_ids"] == frozenset({"line-2"})
    assert dialogue["approved_ids"] == frozenset({"line-2"})
    assert dialogue["_cache_revision"] == 7
    general["voice_profiles"]["dakkon"]["kind"] = "changed"
    assert result["voice_profiles"]["dakkon"]["kind"] == "upload"


def test_rollback_restores_only_fields_unchanged_since_the_applied_update():
    lock = RLock()
    state = {
        "voice_profiles": {"dakkon": {"filename": "new.wav"}, "circlez": {"filename": "circlez.wav"}},
        "selected_ids": ["line-1"],
    }
    previous = {"voice_profiles": {"dakkon": {"filename": "old.wav"}}, "selected_ids": []}
    applied = {"voice_profiles": {"dakkon": {"filename": "new.wav"}}, "selected_ids": ["line-1"]}
    saved = []

    rollback_if_unchanged(state, lock, previous, applied, saved.append)

    assert saved == [{
        "voice_profiles": {"dakkon": {"filename": "old.wav"}, "circlez": {"filename": "circlez.wav"}},
        "selected_ids": [],
    }]
