"""Persistence and snapshot operations for the studio state document."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from threading import RLock
from typing import Any, Callable

STATE_LOCK = RLock()


class StateRepository:
    """Own the synchronization and cache revision for the shared state document."""

    def __init__(self) -> None:
        self.lock = STATE_LOCK
        self.revision = 0

    def advance_revision(self) -> int:
        self.revision += 1
        return self.revision


def write_state_atomically(path: Path, state: dict[str, Any]) -> None:
    """Write the existing JSON format and replace the destination atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(".tmp")
    temporary_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary_path.replace(path)


def snapshot(state: dict[str, Any], lock: RLock) -> dict[str, Any]:
    with lock:
        return copy.deepcopy(state)


def dialogue_snapshot(
    state: dict[str, Any], lock: RLock, revision: int, *, exclude_nameless_state: bool = False,
) -> dict[str, Any]:
    omitted = {"legacy_approved_ids", "approved_ids", "selected_ids"}
    if exclude_nameless_state:
        omitted.update({
            "nameless_responses", "nameless_response_overrides", "nameless_voice_assignments",
            "nameless_directions", "nameless_text_overrides",
        })
    with lock:
        result = {key: copy.deepcopy(value) for key, value in state.items() if key not in omitted}
        result["approved_ids"] = frozenset(state["approved_ids"])
        result["selected_ids"] = frozenset(state["selected_ids"])
        if exclude_nameless_state:
            result["legacy_approved_ids"] = frozenset(state.get("legacy_approved_ids", ()))
        result["_cache_revision"] = revision
        return result


def update(
    state: dict[str, Any], lock: RLock, transform: Callable[[dict[str, Any]], dict[str, Any]],
    save: Callable[[dict[str, Any]], None],
) -> dict[str, Any]:
    with lock:
        new_state = transform(copy.deepcopy(state))
        save(new_state)
        return copy.deepcopy(new_state)


def rollback_if_unchanged(
    state: dict[str, Any], lock: RLock, previous: dict[str, Any], applied: dict[str, Any],
    save: Callable[[dict[str, Any]], None],
) -> None:
    missing = object()

    def restore(previous_value: Any, applied_value: Any, current_value: Any) -> Any:
        if previous_value == applied_value:
            return current_value
        if isinstance(previous_value, dict) or isinstance(applied_value, dict):
            previous_map = previous_value if isinstance(previous_value, dict) else {}
            applied_map = applied_value if isinstance(applied_value, dict) else {}
            current_map = current_value if isinstance(current_value, dict) else {}
            restored = current_map.copy()
            for entry_key in set(previous_map) | set(applied_map):
                entry_previous = previous_map.get(entry_key, missing)
                entry_applied = applied_map.get(entry_key, missing)
                entry_current = current_map.get(entry_key, missing)
                entry_restored = restore(entry_previous, entry_applied, entry_current)
                if entry_restored is missing:
                    restored.pop(entry_key, None)
                else:
                    restored[entry_key] = entry_restored
            return restored
        return previous_value if current_value == applied_value else current_value

    with lock:
        current = copy.deepcopy(state)
        next_state = restore(previous, applied, current)
        if next_state != current:
            save(next_state)
