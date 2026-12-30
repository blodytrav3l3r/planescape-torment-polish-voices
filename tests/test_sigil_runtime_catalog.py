import json
import threading

import pytest
from fastapi.testclient import TestClient

from app import server
from app.sigil_runtime_catalog import (
    load_runtime_catalog,
    parse_runtime_catalog_log,
    runtime_game_fingerprint,
    validate_runtime_catalog_strrefs,
)


def _log(payload: dict, chunk_size: int = 31) -> str:
    raw = json.dumps(payload, separators=(",", ":"))
    chunks = [raw[index : index + chunk_size] for index in range(0, len(raw), chunk_size)]
    rows = ["lua note: SIGIL_RUNTIME_V1_BEGIN"]
    rows.extend(
        f"lua note: SIGIL_RUNTIME_V1_CHUNK|{index}|{len(chunks)}|{chunk}"
        for index, chunk in enumerate(chunks, 1)
    )
    rows.append("lua note: SIGIL_RUNTIME_V1_END")
    return "\n".join(rows)


def _payload() -> dict:
    return {
        "schema_version": 1,
        "quests": [{"index": 1, "title_strref": 111, "state_type": 0, "entries": [{"index": 1, "strref": 112}]}],
        "bestiary": [{"index": 1, "name_strref": 101, "descriptions": [{"field": "desc0", "strref": 102}]}],
        "character_help": [{"kind": "ability", "index": 1, "field": "desc", "strref": 104}],
    }


def test_runtime_catalog_import_reassembles_chunked_export_and_preserves_variants() -> None:
    payload = _payload()
    payload["bestiary"][0]["descriptions"].append({"field": "desc2", "strref": 103})

    result = parse_runtime_catalog_log(_log(payload))

    assert result == payload


def test_runtime_catalog_import_uses_latest_complete_export() -> None:
    payload = _payload()
    log = _log({"schema_version": 1, "quests": [], "bestiary": []}) + "\n" + _log(payload)

    assert parse_runtime_catalog_log(log) == payload


def test_runtime_catalog_import_falls_back_to_previous_export_after_truncated_retry() -> None:
    payload = _payload()
    log = _log(payload) + "\nlua note: SIGIL_RUNTIME_V1_BEGIN\nlua note: SIGIL_RUNTIME_V1_CHUNK|1|2|{\"schema_version\":1"

    assert parse_runtime_catalog_log(log) == payload


@pytest.mark.parametrize(
    "mutate",
    [
        lambda value: value.update(schema_version=2),
        lambda value: value["quests"][0].update(title_strref=16_777_216),
        lambda value: value["bestiary"][0]["descriptions"][0].update(field="text"),
        lambda value: value["quests"].append(value["quests"][0]),
    ],
)
def test_runtime_catalog_import_rejects_unsupported_or_ambiguous_data(mutate) -> None:
    payload = _payload()
    mutate(payload)

    with pytest.raises(ValueError):
        parse_runtime_catalog_log(_log(payload))


def test_runtime_catalog_import_rejects_truncated_export() -> None:
    log = _log(_payload()).replace("SIGIL_RUNTIME_V1_END", "SIGIL_RUNTIME_V1_INCOMPLETE")

    with pytest.raises(ValueError):
        parse_runtime_catalog_log(log)


def test_runtime_catalog_load_requires_matching_game_fingerprint(tmp_path) -> None:
    game_root = tmp_path / "game"
    (game_root / "override").mkdir(parents=True)
    (game_root / "chitin.key").write_bytes(b"key source")
    (game_root / "override" / "UI.MENU").write_bytes(b"menu source")
    catalog_path = tmp_path / "sigil-runtime-catalog.json"
    catalog_path.write_text(
        json.dumps({"game_fingerprint": runtime_game_fingerprint(game_root), "data": _payload()}),
        encoding="utf-8",
    )

    assert load_runtime_catalog(catalog_path, game_root) == _payload()
    (game_root / "override" / "UI.MENU").write_bytes(b"changed menu")
    assert load_runtime_catalog(catalog_path, game_root) is None


def test_runtime_catalog_load_supports_game_without_loose_ui_menu(tmp_path) -> None:
    game_root = tmp_path / "game"
    game_root.mkdir()
    (game_root / "chitin.key").write_bytes(b"key source")
    catalog_path = tmp_path / "sigil-runtime-catalog.json"
    catalog_path.write_text(
        json.dumps({"game_fingerprint": runtime_game_fingerprint(game_root), "data": _payload()}),
        encoding="utf-8",
    )

    assert runtime_game_fingerprint(game_root)["ui_menu_sha256"] is None
    assert load_runtime_catalog(catalog_path, game_root) == _payload()


def test_runtime_catalog_import_rejects_strrefs_outside_current_game_tlk() -> None:
    payload = _payload()
    payload["bestiary"][0]["descriptions"][0]["strref"] = 6

    with pytest.raises(ValueError, match="spoza angielskiego TLK"):
        validate_runtime_catalog_strrefs(payload, game_tlk_count=6)


def test_runtime_catalog_import_rejects_invalid_character_help_reference() -> None:
    payload = _payload()
    payload["character_help"][0]["strref"] = -1

    with pytest.raises(ValueError, match="umiejętności"):
        parse_runtime_catalog_log(_log(payload))


def test_sigil_runtime_import_api_saves_export_and_rebuilds_catalog(monkeypatch, tmp_path) -> None:
    game_root = tmp_path / "game"
    (game_root / "override").mkdir(parents=True)
    (game_root / "chitin.key").write_bytes(b"key source")
    (game_root / "override" / "UI.MENU").write_bytes(b"menu source")
    output = tmp_path / "generated" / "runtime-catalog.json"
    monkeypatch.setattr(server, "SIGIL_SCAN_LOCK", threading.Lock())
    monkeypatch.setattr(server, "GAME_ROOT_AT_START", game_root)
    monkeypatch.setattr(server, "SIGIL_RUNTIME_CATALOG_PATH", output)
    monkeypatch.setattr(server, "read_tlk", lambda _path: [""] * 120)
    monkeypatch.setattr(
        server,
        "_performSigilCatalogRebuild",
        lambda: {"ready": True, "summary": {"quest_strrefs": 2}, "game_root": str(game_root)},
    )

    client = TestClient(server.app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})
    response = client.post("/api/sigil/catalog/runtime-import", json={"log_text": _log(_payload())})

    assert response.status_code == 200, response.text
    assert response.json()["runtime_import"]["quest_entries"] == 1
    assert response.json()["runtime_import"]["character_help_entries"] == 1
    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["game_fingerprint"] == runtime_game_fingerprint(game_root)
    assert document["data"] == _payload()
