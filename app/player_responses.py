"""Read player choices from dialogue transitions in the installed game."""
import struct
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.game_resources import run_native
from app.game_voice_mapping import CRE, CRE_FILE, DLG, DLG_FILE, _archive_names, _entries
from app.game_voices import _labels, _records, _resources
from scripts.build_dialogue_manifest import has_polish_text, read_tlk


def dialogue_choices(data: bytes):
    if len(data) < 56 or data[:8] != b"DLG V1.0":
        return []
    states, state_offset, transitions, transition_offset = struct.unpack_from("<IIII", data, 8)
    table = list(_records(data, transition_offset, transitions, "<IIIII8sI"))
    triggers_offset, triggers_count = struct.unpack_from("<II", data, 32)
    def trigger(flags, index):
        if not flags & 2 or index >= triggers_count:
            return ""
        offset, size = struct.unpack_from("<II", data, triggers_offset + index * 8)
        if offset + size > len(data):
            raise ValueError("Nieprawidłowy warunek odpowiedzi DLG.")
        return data[offset:offset + size].decode("cp1252", errors="replace")
    return [(state, first + index, ref, actor, trigger(flags, condition),
             target.rstrip(b"\0").decode("ascii"), target_state)
            for state, (actor, first, count, _) in enumerate(_records(data, state_offset, states, "<IIII"))
            if first + count <= transitions
            for index, (flags, ref, _, condition, _, target, target_state) in enumerate(table[first:first + count]) if flags & 1]


@lru_cache(maxsize=2)
def response_catalog(root: Path, revision: tuple = ()) -> dict[int, dict]:
    pl = read_tlk(root / "lang/pl_PL/dialog.tlk")
    en = read_tlk(root / "lang/en_US/dialog.tlk")
    native = run_native("response-structure", root)
    if native is not None:
        return _response_catalog_from_native(native, pl, en)
    names = _archive_names(root)
    owners = defaultdict(set)
    actor_refs = set()
    for _, data in _entries(root / CRE_FILE, names, CRE):
        if len(data) >= 0x2D4 and data[:8] == b"CRE V1.0":
            dlg = data[0x2CC:0x2D4].rstrip(b"\0").decode("ascii").upper()
            actor = struct.unpack_from("<I", data, 8)[0]
            if actor < len(pl) and dlg:
                owners[dlg].add(pl[actor])
            actor_refs.update(struct.unpack_from("<100I", data, 0xA4))
    choices = defaultdict(list)
    for dlg, data in _entries(root / DLG_FILE, names, DLG):
        if len(data) >= 56 and data[:8] == b"DLG V1.0":
            count, offset = struct.unpack_from("<II", data, 8)
            actor_refs.update(ref for (ref,) in _records(data, offset, count, "<I12x"))
        if dlg in {"DTEST", "ROBTEST"}:
            continue
        for state, transition, ref, actor, condition, target, target_state in dialogue_choices(data):
            if ref < min(len(pl), len(en)) and has_polish_text(pl[ref]) and has_polish_text(en[ref]):
                choices[ref].append({"dialogue": dlg, "state": state, "transition": transition,
                                     "actor_ref": actor, "speakers": sorted(owners.get(dlg, [])),
                                     "condition": condition, "target": target, "target_state": target_state})
    return {ref: {"strref": ref, "polish": pl[ref], "english": en[ref], "contexts": contexts,
                  "shared_with_npc": ref in actor_refs, "has_tokens": "<" in pl[ref] or "<" in en[ref],
                  "uncertain_context": any(not c["speakers"] for c in contexts)}
            for ref, contexts in choices.items()}


def _response_catalog_from_native(native: Any, pl: list[str], en: list[str]) -> dict[int, dict]:
    if (
        not isinstance(native, dict)
        or not isinstance(native.get("cre"), list)
        or not isinstance(native.get("state_refs"), list)
        or not isinstance(native.get("choices"), list)
    ):
        raise RuntimeError("Parser Rust zwrócił nieprawidłową strukturę odpowiedzi DLG.")
    owners = defaultdict(set)
    actor_refs = set()
    for row in native["cre"]:
        if not isinstance(row, list) or len(row) != 3 or not isinstance(row[0], str):
            raise RuntimeError("Parser Rust zwrócił nieprawidłowego aktora CRE.")
        actor_ref, refs = row[1], row[2]
        if actor_ref is not None:
            if isinstance(actor_ref, bool) or not isinstance(actor_ref, int):
                raise RuntimeError("Parser Rust zwrócił nieprawidłowy StrRef aktora CRE.")
            if actor_ref < len(pl) and row[0]:
                owners[row[0]].add(pl[actor_ref])
        if not isinstance(refs, list) or any(isinstance(ref, bool) or not isinstance(ref, int) for ref in refs):
            raise RuntimeError("Parser Rust zwrócił nieprawidłowe StrRef-y głosów CRE.")
        actor_refs.update(refs)

    if any(isinstance(reference, bool) or not isinstance(reference, int) for reference in native["state_refs"]):
        raise RuntimeError("Parser Rust zwrócił nieprawidłowy indeks stanów DLG.")
    actor_refs.update(native["state_refs"])

    choices = defaultdict(list)
    for row in native["choices"]:
        if (
            not isinstance(row, list)
            or len(row) != 8
            or not isinstance(row[0], str)
            or any(isinstance(value, bool) or not isinstance(value, int) for value in (row[1], row[2], row[3], row[4], row[7]))
            or not isinstance(row[5], str)
            or len(row[5]) % 2
            or any(character not in "0123456789abcdefABCDEF" for character in row[5])
            or not isinstance(row[6], str)
        ):
            raise RuntimeError("Parser Rust zwrócił nieprawidłowe przejście DLG.")
        dialogue, state, transition, reference, actor, condition_hex, target, target_state = row
        if reference >= min(len(pl), len(en)) or not has_polish_text(pl[reference]) or not has_polish_text(en[reference]):
            continue
        condition = bytes.fromhex(condition_hex).decode("cp1252", errors="replace")
        choices[reference].append({
            "dialogue": dialogue,
            "state": state,
            "transition": transition,
            "actor_ref": actor,
            "speakers": sorted(owners.get(dialogue, [])),
            "condition": condition,
            "target": target,
            "target_state": target_state,
        })

    return {
        reference: {
            "strref": reference,
            "polish": pl[reference],
            "english": en[reference],
            "contexts": contexts,
            "shared_with_npc": reference in actor_refs,
            "has_tokens": "<" in pl[reference] or "<" in en[reference],
            "uncertain_context": any(not context["speakers"] for context in contexts),
        }
        for reference, contexts in choices.items()
    }


def catalog_for_root(root: Path) -> dict[int, dict]:
    files = (root / "chitin.key", root / CRE_FILE, root / DLG_FILE,
             root / "lang/pl_PL/dialog.tlk", root / "lang/en_US/dialog.tlk")
    revision = tuple((path.stat().st_mtime_ns, path.stat().st_size) for path in files)
    return response_catalog(root.resolve(), revision)


@lru_cache(maxsize=2)
def nameless_samples(root: Path) -> list[dict]:
    native = run_native("nameless-samples", root)
    if native is not None:
        if not isinstance(native, list) or any(
            not isinstance(item, list)
            or len(item) != 3
            or not isinstance(item[0], str)
            or not isinstance(item[1], int)
            or isinstance(item[1], bool)
            or not isinstance(item[2], int)
            or isinstance(item[2], bool)
            for item in native
        ):
            raise RuntimeError("Parser Rust zwrócił nieprawidłowe próbki Bezimiennego.")
        labels = _labels(root)
        return [{"id": code, "slot": slot, "strref": strref, "label": labels.get(code, "")}
                for code, slot, strref in native]

    names = _archive_names(root)
    talk = (root / "lang/pl_PL/dialog.tlk").read_bytes()
    voices = _resources(root)
    labels = _labels(root)
    for name, data in _entries(root / CRE_FILE, names, CRE):
        if name != "CHARBASE" or len(data) < 0x2D4:
            continue
        samples = []
        count = struct.unpack_from("<I", talk, 10)[0]
        for slot, ref in enumerate(struct.unpack_from("<100I", data, 0xA4)):
            if not 0 < ref < count:
                continue
            flags, raw = struct.unpack_from("<H8s", talk, 18 + ref * 26)
            code = raw.rstrip(b"\0").decode("ascii").upper()
            if flags & 2 and code in voices:
                samples.append({"id": code, "slot": slot, "strref": ref, "label": labels.get(code, "")})
        return samples
    return []
