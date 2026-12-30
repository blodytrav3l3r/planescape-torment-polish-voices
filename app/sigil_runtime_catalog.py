"""Validate runtime quest and bestiary exports emitted by PST:EE Forever."""

from __future__ import annotations

import json
import hashlib
import re
from pathlib import Path
from typing import Any

_BEGIN = "SIGIL_RUNTIME_V1_BEGIN"
_END = "SIGIL_RUNTIME_V1_END"
_CHUNK = re.compile(r"SIGIL_RUNTIME_V1_CHUNK\|(\d+)\|(\d+)\|([^\r\n]*)")
_DESCRIPTION_FIELD = re.compile(r"desc(?:\d+)?\Z")
_MAX_STRREF = 0xFFFFFF


def parse_runtime_catalog_log(log_text: str) -> dict[str, Any]:
    """Return the latest complete runtime export from a PST:EE Forever log."""
    if not isinstance(log_text, str):
        raise ValueError("Log katalogu runtime musi być tekstem.")
    begin_positions = [match.start() for match in re.finditer(re.escape(_BEGIN), log_text)]
    last_error: ValueError | None = None
    for begin in reversed(begin_positions):
        end = log_text.find(_END, begin + len(_BEGIN))
        if end < 0:
            continue
        try:
            return _parse_runtime_export_block(log_text[begin + len(_BEGIN):end])
        except ValueError as error:
            last_error = error
    if last_error:
        raise last_error
    raise ValueError("Nie znaleziono kompletnego eksportu Sigil runtime w logu gry.")


def _parse_runtime_export_block(block: str) -> dict[str, Any]:
    chunk_rows = _CHUNK.findall(block)
    if not chunk_rows:
        raise ValueError("Eksport Sigil runtime nie zawiera danych.")
    chunk_count = int(chunk_rows[0][1])
    if chunk_count < 1 or chunk_count > 10000:
        raise ValueError("Eksport Sigil runtime deklaruje nieprawidłową liczbę części.")
    chunks: dict[int, str] = {}
    for index_text, total_text, content in chunk_rows:
        index, total = int(index_text), int(total_text)
        if total != chunk_count or index < 1 or index > chunk_count or index in chunks:
            raise ValueError("Eksport Sigil runtime ma niespójny indeks części.")
        chunks[index] = content
    if set(chunks) != set(range(1, chunk_count + 1)):
        raise ValueError("Eksport Sigil runtime jest niekompletny.")

    try:
        payload = json.loads("".join(chunks[index] for index in range(1, chunk_count + 1)))
    except json.JSONDecodeError as error:
        raise ValueError("Dane eksportu Sigil runtime nie są prawidłowym JSON-em.") from error
    _validate_payload(payload)
    return payload


def runtime_game_fingerprint(game_root: Path) -> dict[str, str | None]:
    """Fingerprint the game key and loose UI menu when the install exposes one."""
    resolved_root = game_root.expanduser().resolve()
    ui_menu_path = resolved_root / "override" / "UI.MENU"
    return {
        "chitin_key_sha256": _sha256_file(resolved_root / "chitin.key"),
        "ui_menu_sha256": _sha256_file(ui_menu_path) if ui_menu_path.is_file() else None,
    }


def load_runtime_catalog(path: Path, game_root: Path) -> dict[str, Any] | None:
    """Load a previously imported export only when it matches the configured game files."""
    if not path.is_file():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("Nie można odczytać zaimportowanego katalogu runtime Sigil.") from error
    if not isinstance(document, dict) or document.get("game_fingerprint") != runtime_game_fingerprint(game_root):
        return None
    payload = document.get("data")
    _validate_payload(payload)
    return payload


def validate_runtime_catalog_strrefs(payload: dict[str, Any], game_tlk_count: int) -> None:
    refs = [quest["title_strref"] for quest in payload["quests"] if quest["title_strref"] is not None]
    refs.extend(entry["strref"] for quest in payload["quests"] for entry in quest["entries"])
    refs.extend(creature["name_strref"] for creature in payload["bestiary"] if creature["name_strref"] is not None)
    refs.extend(description["strref"] for creature in payload["bestiary"] for description in creature["descriptions"])
    refs.extend(row["strref"] for row in payload.get("character_help", []))
    if any(strref >= game_tlk_count for strref in refs):
        raise ValueError("Eksport zawiera STRREF spoza angielskiego TLK tej instalacji gry.")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as error:
        raise ValueError(f"Nie można odczytać pliku gry: {path.name}.") from error
    return digest.hexdigest()


def _validate_payload(payload: Any) -> None:
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ValueError("Nieobsługiwana wersja eksportu Sigil runtime.")
    quests = payload.get("quests")
    bestiary = payload.get("bestiary")
    if not isinstance(quests, list) or not isinstance(bestiary, list):
        raise ValueError("Eksport Sigil runtime musi zawierać listy zadań i bestiariusza.")
    _validate_quests(quests)
    _validate_bestiary(bestiary)
    _validate_character_help(payload.get("character_help", []))


def _validate_character_help(rows: Any) -> None:
    if not isinstance(rows, list):
        raise ValueError("Eksport Sigil runtime ma nieprawidłową listę opisów umiejętności.")
    seen: set[tuple[str, int, str]] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Opis umiejętności w eksporcie ma nieprawidłowy format.")
        kind, field = row.get("kind"), row.get("field")
        if kind not in {"ability", "proficiency", "thief_skill"} or not isinstance(field, str) or not field:
            raise ValueError("Opis umiejętności w eksporcie ma nieprawidłowy typ lub pole.")
        index = _positive_index(row.get("index"), "opisu umiejętności")
        identity = (kind, index, field)
        if identity in seen:
            raise ValueError("Eksport zawiera powtórzony opis umiejętności.")
        seen.add(identity)
        _required_strref(row.get("strref"), "opisu umiejętności")


def _validate_quests(quests: list[Any]) -> None:
    seen_quests: set[int] = set()
    for quest in quests:
        if not isinstance(quest, dict):
            raise ValueError("Wpis zadania w eksporcie ma nieprawidłowy format.")
        index = _positive_index(quest.get("index"), "zadania")
        if index in seen_quests:
            raise ValueError("Eksport zawiera powtórzony indeks zadania.")
        seen_quests.add(index)
        _optional_strref(quest.get("title_strref"), "tytułu zadania")
        _optional_integer(quest.get("state_type"), "stanu zadania")
        entries = quest.get("entries")
        if not isinstance(entries, list):
            raise ValueError("Zadanie nie zawiera prawidłowej listy wpisów.")
        seen_entries: set[int] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("Wpis zadania ma nieprawidłowy format.")
            entry_index = _positive_index(entry.get("index"), "wpisu zadania")
            if entry_index in seen_entries:
                raise ValueError("Zadanie zawiera powtórzony indeks wpisu.")
            seen_entries.add(entry_index)
            _required_strref(entry.get("strref"), "tekstu zadania")


def _validate_bestiary(bestiary: list[Any]) -> None:
    seen_creatures: set[int] = set()
    for creature in bestiary:
        if not isinstance(creature, dict):
            raise ValueError("Wpis bestiariusza w eksporcie ma nieprawidłowy format.")
        index = _positive_index(creature.get("index"), "bestiariusza")
        if index in seen_creatures:
            raise ValueError("Eksport zawiera powtórzony indeks bestiariusza.")
        seen_creatures.add(index)
        _optional_strref(creature.get("name_strref"), "nazwy bestiariusza")
        descriptions = creature.get("descriptions")
        if not isinstance(descriptions, list):
            raise ValueError("Wpis bestiariusza nie zawiera prawidłowej listy opisów.")
        seen_fields: set[str] = set()
        for description in descriptions:
            if not isinstance(description, dict):
                raise ValueError("Opis bestiariusza ma nieprawidłowy format.")
            field = description.get("field")
            if not isinstance(field, str) or not _DESCRIPTION_FIELD.fullmatch(field) or field in seen_fields:
                raise ValueError("Eksport zawiera nieprawidłowe lub powtórzone pole opisu bestiariusza.")
            seen_fields.add(field)
            _required_strref(description.get("strref"), "opisu bestiariusza")


def _positive_index(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"Nieprawidłowy indeks {label} w eksporcie.")
    return value


def _optional_integer(value: Any, label: str) -> None:
    if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
        raise ValueError(f"Nieprawidłowa wartość {label} w eksporcie.")


def _required_strref(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= _MAX_STRREF:
        raise ValueError(f"Nieprawidłowy STRREF {label} w eksporcie.")
    return value


def _optional_strref(value: Any, label: str) -> None:
    if value is not None:
        _required_strref(value, label)
