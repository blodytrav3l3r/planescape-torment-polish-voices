"""Read non-dialogue text references used by the Sigil catalogue."""

from __future__ import annotations

import struct
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.game_resources import native_resource_records

ITM_RESOURCE_TYPE = 0x03ED
SPL_RESOURCE_TYPE = 0x03EE
IDS_RESOURCE_TYPE = 0x03F0
BCS_RESOURCE_TYPE = 0x03EF
TWO_DA_RESOURCE_TYPE = 0x03F4
CRE_RESOURCE_TYPE = 0x03F1
_BCS_TOKEN = re.compile(rb'"[^"]*"|-?\d+|[A-Z]{2}')


def gameNpcRoster(gameRoot: Path, strings: list[str], language: str) -> list[dict[str, Any]]:
    """Read NPC identity and dialogue links from the game's CRE resources."""
    roster = []
    for resref, data in _resourceRecords(gameRoot, CRE_RESOURCE_TYPE, b"CRE V1.0"):
        if len(data) < 0x2D4:
            continue
        nameStrref = struct.unpack_from("<I", data, 0x08)[0]
        dialogueResref = data[0x2CC:0x2D4].split(b"\0", 1)[0].decode("ascii", errors="replace").upper()
        soundRefs = sorted({
            ref for ref in struct.unpack_from("<100I", data, 0xA4)
            if ref not in {0, 0xFFFFFFFF} and ref < len(strings)
        })
        roster.append({
            "id": f"cre:{resref}",
            "cre_resref": resref,
            "name_strref": nameStrref,
            "name": strings[nameStrref].strip() if nameStrref < len(strings) else "",
            "name_language": language,
            "dialog_resref": dialogueResref,
            "voice_sound_strrefs": soundRefs,
        })
    return sorted(roster, key=lambda row: (row["cre_resref"], row["dialog_resref"]))


def itemDescriptionContexts(gameRoot: Path) -> dict[int, list[dict[str, str]]]:
    return _descriptionContexts(
        gameRoot, ITM_RESOURCE_TYPE, b"ITM ",
        (("name", 0x08), ("identified_name", 0x0C),
         ("description", 0x50), ("identified_description", 0x54)),
    )


def spellDescriptionContexts(gameRoot: Path) -> dict[int, list[dict[str, str]]]:
    contexts = _descriptionContexts(
        gameRoot, SPL_RESOURCE_TYPE, b"SPL ",
        (("spell_name", 0x08), ("identified_spell_name", 0x0C),
         ("spell_description", 0x50), ("identified_spell_description", 0x54)),
    )
    for resref, data in _resourceRecords(gameRoot, TWO_DA_RESOURCE_TYPE, b"2DA"):
        if resref.casefold() == "speldesc":
            _addSpellDescriptionTableContexts(contexts, data)
    return {strref: rows for strref, rows in contexts.items()}


def uiMenuCharacterHelpContexts(gameRoot: Path) -> dict[int, list[dict[str, Any]]]:
    """Index fixed ability description strings referenced by the game's UI.MENU."""
    uiMenuPath = gameRoot / "override" / "UI.MENU"
    try:
        text = uiMenuPath.read_text(encoding="utf-8-sig")
    except OSError:
        return {}
    table = re.search(r"(?m)^\s*chargen\.ability\s*=\s*\{\s*$", text)
    if table is None:
        return {}
    contexts: dict[int, list[dict[str, Any]]] = defaultdict(list)
    abilityIndex = 0
    for line in text[table.end():].splitlines():
        sourceLine = line.split("--", 1)[0].strip()
        if sourceLine == "}":
            break
        if not sourceLine.startswith("{") or "}" not in sourceLine:
            continue
        abilityIndex += 1
        for fieldMatch in re.finditer(r"\b([A-Za-z_]\w*)\s*=\s*(-?\d+)\b", sourceLine):
            field, rawStrref = fieldMatch.groups()
            if field in {"roll", "activeSummary"}:
                continue
            strref = int(rawStrref)
            if not 0 < strref <= 0xFFFFFF:
                continue
            contexts[strref].append({
                "kind": "ability", "index": abilityIndex, "field": field, "source": "UI.MENU",
            })
    return dict(contexts)


def uiReferenceContexts(gameRoot: Path) -> dict[int, list[dict[str, str]]]:
    """Index strings explicitly referenced by UI scripts and engine-only tables."""
    contexts: dict[int, list[dict[str, str]]] = defaultdict(list)
    uiMenuPath = gameRoot / "override" / "UI.MENU"
    try:
        uiMenu = uiMenuPath.read_text(encoding="utf-8-sig")
    except OSError:
        uiMenu = ""
    for line in uiMenu.splitlines():
        sourceLine = line.split("--", 1)[0]
        for match in re.finditer(r"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*=\s*Infinity_FetchString\s*\(\s*(\d+)\s*\)", sourceLine, re.IGNORECASE):
            record, rawStrref = match.groups()
            _appendUiReference(contexts, int(rawStrref), "UI.MENU", "FetchString", record)
        for match in re.finditer(r"(?:([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\.)?strref\s*=\s*(\d+)\b", sourceLine, re.IGNORECASE):
            record, rawStrref = match.groups()
            _appendUiReference(contexts, int(rawStrref), "UI.MENU", "strref", record or "UI.MENU")

    tableFields = {
        "enginest": "StrRef", "dmgtypes": "NAME", "efftext": "STRREF",
        "mapname": "STRING", "movidesc": "DESCRIPTION", "savename": "SLOTNAME",
        "scrpdesc": "TITLE", "reptxt": "VALUE",
    }
    for resref, data in _resourceRecords(gameRoot, TWO_DA_RESOURCE_TYPE, b"2DA"):
        fieldName = tableFields.get(resref.casefold())
        if not fieldName:
            continue
        for record, strref in _twoDaStringRefs(data, fieldName):
            _appendUiReference(contexts, strref, resref, fieldName, record)
    return dict(contexts)


def _appendUiReference(
    contexts: dict[int, list[dict[str, str]]], strref: int, source: str, field: str, record: str,
) -> None:
    if not 0 < strref <= 0xFFFFFF:
        return
    context = {"kind": "ui_reference", "source": source, "field": field, "record": record}
    rows = contexts.setdefault(strref, [])
    if context not in rows:
        rows.append(context)


def _twoDaStringRefs(data: bytes, fieldName: str) -> list[tuple[str, int]]:
    lines = data.decode("latin1", errors="replace").splitlines()
    if len(lines) < 4 or lines[0].strip().casefold() != "2da v1.0":
        return []
    columns = lines[2].split()
    columnIndex = next((index for index, name in enumerate(columns) if name.casefold() == fieldName.casefold()), None)
    if columnIndex is None:
        return []
    refs = []
    for line in lines[3:]:
        fields = line.split()
        if not fields or fields[0].startswith(("//", "#")) or columnIndex + 1 >= len(fields):
            continue
        try:
            strref = int(fields[columnIndex + 1], 0)
        except ValueError:
            continue
        if 0 < strref <= 0xFFFFFF:
            refs.append((fields[0].upper(), strref))
    return refs


def _addSpellDescriptionTableContexts(contexts: dict[int, list[dict[str, str]]], data: bytes) -> None:
    lines = data.decode("latin1", errors="replace").splitlines()
    if len(lines) < 4 or lines[0].strip().casefold() != "2da v1.0":
        return
    columns = lines[2].split()
    descriptionIndex = next((index for index, name in enumerate(columns) if name.casefold() == "description"), None)
    if descriptionIndex is None:
        return
    for line in lines[3:]:
        fields = line.split()
        values = fields[1:]
        if not fields or fields[0].startswith(("//", "#")) or descriptionIndex >= len(values):
            continue
        try:
            strref = int(values[descriptionIndex], 0)
        except ValueError:
            continue
        if 0 <= strref <= 0xFFFFFF:
            contexts.setdefault(strref, []).append({
                "resref": fields[0].upper(), "kind": "spell_description", "field": "SPELDESC.DESCRIPTION",
            })


def _descriptionContexts(
    gameRoot: Path, resourceType: int, signature: bytes,
    stringFields: tuple[tuple[str, int], ...],
) -> dict[int, list[dict[str, str]]]:
    contexts: dict[int, list[dict[str, str]]] = defaultdict(list)
    for resref, resourceData in _resourceRecords(gameRoot, resourceType, signature):
        if len(resourceData) < 0x58:
            continue
        for kind, fieldOffset in stringFields:
            strref = struct.unpack_from("<I", resourceData, fieldOffset)[0]
            if strref != 0xFFFFFFFF:
                contexts[strref].append({"resref": resref, "kind": kind})
    return {strref: rows for strref, rows in contexts.items()}


def dialogueJournalContexts(gameRoot: Path) -> dict[int, list[dict[str, Any]]]:
    contexts: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for resref, data in _resourceRecords(gameRoot, 0x03F3, b"DLG V1.0"):
        if len(data) < 0x34:
            continue
        stateCount, stateOffset, transitionCount, transitionOffset = struct.unpack_from("<IIII", data, 0x08)
        actionOffset, actionCount = struct.unpack_from("<II", data, 0x28)
        if not _tableFits(data, stateOffset, stateCount, 0x10) or not _tableFits(data, transitionOffset, transitionCount, 0x20):
            continue
        actionTexts = _dialogueActionTexts(data, actionOffset, actionCount)
        stateByTransition = {
            transitionIndex: stateIndex
            for stateIndex in range(stateCount)
            for firstTransition, count in [struct.unpack_from("<II", data, stateOffset + stateIndex * 0x10 + 0x04)]
            for transitionIndex in range(firstTransition, min(firstTransition + count, transitionCount))
        }
        for transitionIndex in range(transitionCount):
            offset = transitionOffset + transitionIndex * 0x20
            flags, _transitionTextStrref, journalTextStrref = struct.unpack_from("<III", data, offset)
            stateIndex = stateByTransition.get(transitionIndex, -1)
            if flags & (1 << 4) and journalTextStrref not in {0, 0xFFFFFFFF}:
                journalKind = "quest_unsolved" if flags & (1 << 6) else (
                    "journal_note" if flags & (1 << 7) else "quest_solved" if flags & (1 << 8) else "journal_entry"
                )
                contexts[journalTextStrref].append({
                    "resref": resref, "kind": journalKind, "field": "journal_text",
                    "record_index": transitionIndex, "state_index": stateIndex, "flags": flags,
                })
            if flags & (1 << 2):
                actionIndex = struct.unpack_from("<I", data, transitionOffset + transitionIndex * 0x20 + 0x10)[0]
                if actionIndex < len(actionTexts):
                    for actionStrref, actionType in _journalActionRefs(actionTexts[actionIndex]):
                        actionKind = "quest_solved" if actionType.endswith("_DONE") else (
                            "quest_unsolved" if actionType.startswith("QUEST") else "journal_note"
                        )
                        contexts[actionStrref].append({
                            "resref": resref, "kind": actionKind, "field": "AddJournalEntry",
                            "record_index": transitionIndex, "state_index": stateIndex,
                            "action_index": actionIndex, "action_type": actionType, "flags": flags,
                        })
    return {strref: rows for strref, rows in contexts.items()}


def bcsJournalContexts(gameRoot: Path) -> dict[int, list[dict[str, Any]]]:
    contexts: dict[int, list[dict[str, Any]]] = defaultdict(list)
    jourTypes = _jourTypeNames(gameRoot)
    for resref, data in _resourceRecords(gameRoot, BCS_RESOURCE_TYPE, b"SC"):
        for actionIndex, opcode, arguments in _bcsActions(data):
            if opcode != 173 or not arguments:
                continue
            strref = arguments[0]
            if strref in {0, 0xFFFFFFFF}:
                continue
            # BCS numeric action fields are ordered as i1, x, y, i2, i3.
            # AddJournalEntry stores JourType in i2 (the fourth numeric field).
            journalTypeValue = arguments[3] if len(arguments) > 3 else None
            journalType = jourTypes.get(journalTypeValue, str(journalTypeValue or ""))
            normalizedType = journalType.upper()
            kind = "quest_solved" if normalizedType.endswith("_DONE") else (
                "quest_unsolved" if normalizedType.startswith("QUEST") else "journal_note"
            )
            contexts[strref].append({
                "resref": resref, "kind": kind, "field": "AddJournalEntry",
                "action_index": actionIndex, "journal_type": journalType,
                "journal_type_value": journalTypeValue,
            })
    return {strref: rows for strref, rows in contexts.items()}


def _jourTypeNames(gameRoot: Path) -> dict[int, str]:
    for resref, data in _resourceRecords(gameRoot, IDS_RESOURCE_TYPE, b""):
        if resref != "JOURTYPE":
            continue
        values = {}
        for line in data.decode("latin1", errors="replace").splitlines():
            match = re.match(r"^\s*(0x[0-9a-f]+|\d+)\s+([A-Za-z0-9_]+)", line, re.IGNORECASE)
            if match:
                values[int(match.group(1), 0)] = match.group(2)
        return values
    return {}


def _bcsActions(data: bytes) -> list[tuple[int, int, list[int]]]:
    tokens = []
    for match in _BCS_TOKEN.finditer(data):
        token = match.group()
        if token.startswith(b'"'):
            tokens.append(("s", token[1:-1]))
        elif token[:1].isalpha():
            tokens.append(("k", token))
        else:
            tokens.append(("n", int(token)))
    if not tokens or tokens[0] != ("k", b"SC"):
        return []
    actions = []
    tokenIndex = 0
    while tokenIndex + 1 < len(tokens):
        if tokens[tokenIndex] != ("k", b"AC") or tokens[tokenIndex + 1][0] != "n":
            tokenIndex += 1
            continue
        opcode = int(tokens[tokenIndex + 1][1])
        closingIndex = next((
            index for index in range(tokenIndex + 2, len(tokens))
            if tokens[index] == ("k", b"AC")
        ), None)
        if closingIndex is None:
            break
        insideObject = False
        arguments = []
        for tokenType, value in tokens[tokenIndex + 2:closingIndex]:
            if tokenType == "k" and value == b"OB":
                insideObject = not insideObject
            elif tokenType == "n" and not insideObject:
                arguments.append(int(value))
        actions.append((len(actions), opcode, arguments))
        tokenIndex = closingIndex + 1
    return actions


def areaExamineContexts(gameRoot: Path) -> dict[int, list[dict[str, Any]]]:
    contexts: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for resref, data in _resourceRecords(gameRoot, 0x03F2, b"AREAV1.0"):
        if len(data) < 0xE8:
            continue
        regionCount = struct.unpack_from("<H", data, 0x5A)[0]
        regionOffset = struct.unpack_from("<I", data, 0x5C)[0]
        if not _tableFits(data, regionOffset, regionCount, 0xC4):
            continue
        for regionIndex in range(regionCount):
            offset = regionOffset + regionIndex * 0xC4
            regionType = struct.unpack_from("<H", data, offset + 0x20)[0]
            flags = struct.unpack_from("<I", data, offset + 0x60)[0]
            strref = struct.unpack_from("<I", data, offset + 0x64)[0]
            if regionType != 1 or flags & (1 << 7) or strref in {0, 0xFFFFFFFF}:
                continue
            regionName = data[offset:offset + 0x20].split(b"\0", 1)[0].decode("ascii", errors="replace")
            contexts[strref].append({
                "resref": resref, "kind": "examine", "field": "information_text",
                "record_index": regionIndex, "region_name": regionName, "flags": flags,
            })
    return {strref: rows for strref, rows in contexts.items()}


def areaActorContexts(gameRoot: Path) -> dict[str, list[dict[str, Any]]]:
    """Link placed ARE actors to their CRE and optional area-specific DLG."""
    contexts: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for areaResref, data in _resourceRecords(gameRoot, 0x03F2, b"AREAV1.0"):
        if len(data) < 0x5A:
            continue
        actorOffset = struct.unpack_from("<I", data, 0x54)[0]
        actorCount = struct.unpack_from("<H", data, 0x58)[0]
        if not _tableFits(data, actorOffset, actorCount, 0x110):
            continue
        for actorIndex in range(actorCount):
            offset = actorOffset + actorIndex * 0x110
            creatureResref = data[offset + 0x80:offset + 0x88].split(b"\0", 1)[0].decode("ascii", errors="replace").upper()
            dialogueResref = data[offset + 0x48:offset + 0x50].split(b"\0", 1)[0].decode("ascii", errors="replace").upper()
            actorName = data[offset:offset + 0x20].split(b"\0", 1)[0].decode("latin1", errors="replace")
            if not creatureResref and not dialogueResref:
                continue
            context = {
                "area_resref": areaResref,
                "actor_index": actorIndex,
                "actor_name": actorName,
                "cre_resref": creatureResref,
                "dialog_resref": dialogueResref,
            }
            if dialogueResref:
                contexts[dialogueResref].append(context)
            if creatureResref:
                contexts[f"CRE:{creatureResref}"].append(context)
    return {key: rows for key, rows in contexts.items()}


def _resourceRecords(gameRoot: Path, resourceType: int, signature: bytes) -> list[tuple[str, bytes]]:
    native_records = native_resource_records(gameRoot, resourceType, signature)
    if native_records is not None:
        return native_records
    keyData = (gameRoot / "chitin.key").read_bytes()
    if len(keyData) < 24 or keyData[:8] != b"KEY V1  ":
        raise ValueError("Nieprawidłowy plik chitin.key.")
    bifCount, resourceCount, bifOffset, resourceOffset = struct.unpack_from("<IIII", keyData, 8)
    if bifOffset + bifCount * 12 > len(keyData) or resourceOffset + resourceCount * 14 > len(keyData):
        raise ValueError("Niepełna tabela zasobów w chitin.key.")
    bifPaths = [
        _resolveBifPath(gameRoot, keyData, bifOffset + index * 12)
        for index in range(bifCount)
    ]
    resourcesByBif: dict[int, list[tuple[str, int]]] = defaultdict(list)
    for index in range(resourceCount):
        offset = resourceOffset + index * 14
        if offset + 14 > len(keyData):
            raise ValueError("Niepełna tabela zasobów w chitin.key.")
        resourceName = keyData[offset:offset + 8].split(b"\0", 1)[0].decode("ascii", errors="replace").upper()
        keyResourceType = struct.unpack_from("<H", keyData, offset + 8)[0]
        locator = struct.unpack_from("<I", keyData, offset + 10)[0]
        if keyResourceType == resourceType:
            resourcesByBif[locator >> 20].append((resourceName, locator & 0x3FFF))
    records: list[tuple[str, bytes]] = []
    for bifIndex, resources in resourcesByBif.items():
        if bifIndex >= len(bifPaths) or not bifPaths[bifIndex].is_file():
            continue
        bifData = bifPaths[bifIndex].read_bytes()
        if len(bifData) < 20 or bifData[:8] != b"BIFFV1  ":
            continue
        fileCount, _, entriesOffset = struct.unpack_from("<III", bifData, 8)
        entries = _bifEntries(bifData, fileCount, entriesOffset, resourceType)
        for resref, resourceIndex in resources:
            entry = entries.get(resourceIndex)
            if not entry:
                continue
            dataOffset, dataSize = entry
            resourceData = bifData[dataOffset:dataOffset + dataSize]
            if resourceData[:len(signature)] == signature:
                records.append((resref, resourceData))
    return records


def _tableFits(data: bytes, offset: int, count: int, entrySize: int) -> bool:
    return offset >= 0 and count >= 0 and offset + count * entrySize <= len(data)


def _dialogueActionTexts(data: bytes, offset: int, count: int) -> list[str]:
    if not _tableFits(data, offset, count, 8):
        return []
    actions = []
    for actionIndex in range(count):
        textOffset, textLength = struct.unpack_from("<II", data, offset + actionIndex * 8)
        if textOffset + textLength > len(data):
            actions.append("")
            continue
        actions.append(data[textOffset:textOffset + textLength].decode("latin1", errors="replace"))
    return actions


def _journalActionRefs(actionText: str) -> list[tuple[int, str]]:
    return [
        (int(match.group(1)), match.group(2).upper())
        for match in re.finditer(
            r"\bAddJournalEntry\s*\(\s*(\d+)\s*,\s*([A-Za-z0-9_]+)", actionText, re.IGNORECASE,
        )
    ]


def _resolveBifPath(gameRoot: Path, keyData: bytes, entryOffset: int) -> Path:
    if entryOffset < 0 or entryOffset + 12 > len(keyData):
        raise ValueError("Niepełna tabela archiwów w chitin.key.")
    _, nameOffset, nameLength, _ = struct.unpack_from("<IIHH", keyData, entryOffset)
    if nameOffset + nameLength > len(keyData):
        raise ValueError("Nieprawidłowa nazwa archiwum w chitin.key.")
    relative = keyData[nameOffset:nameOffset + nameLength].rstrip(b"\0").decode("ascii", errors="replace")
    archivePath = Path(relative)
    root = gameRoot.resolve()
    if archivePath.is_absolute() or archivePath.drive or ".." in archivePath.parts:
        raise ValueError("Nieprawidłowa ścieżka archiwum w chitin.key.")
    direct = (root / archivePath).resolve()
    fallback = (root / "data" / archivePath.name).resolve()
    if not _isWithinRoot(direct, root) or not _isWithinRoot(fallback, root):
        raise ValueError("Ścieżka archiwum wychodzi poza katalog gry.")
    return direct if direct.is_file() else fallback


def _isWithinRoot(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _bifEntries(
    bifData: bytes, fileCount: int, entriesOffset: int, resourceType: int,
) -> dict[int, tuple[int, int]]:
    entries: dict[int, tuple[int, int]] = {}
    for index in range(fileCount):
        offset = entriesOffset + index * 16
        if offset + 16 > len(bifData):
            raise ValueError("Niepełna tabela BIFF.")
        locator, dataOffset, dataSize, entryType, _ = struct.unpack_from("<IIIHH", bifData, offset)
        if entryType == resourceType and dataOffset + dataSize <= len(bifData):
            entries[locator & 0x3FFF] = (dataOffset, dataSize)
    return entries
