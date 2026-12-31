"""Resolve original Polish voices from PST:EE CRE V1.0 sound slots and DLG states."""
import re
import struct
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from app.game_resources import run_native
from app.game_voices import LANG, _records, _resources

CRE = 1009
DLG = 1011
CRE_FILE = Path("data/crefiles.bif")
DLG_FILE = Path("data/DLGFiles.bif")
EN_TLK = Path("lang/en_US/dialog.tlk")
# Project speaker IDs come from the English mod. Its "noname" is a zombie.
PROJECT_IDS = {
    "Anna": "annah", "Dak'kon": "dakkon", "Nie-Sława": "grace", "Vhailor": "vhail",
    "Ravela": "ravel", "Fhjull Rozdwojony Język": "fhjull", "Strahan Runeshadow": "strahan",
    "Istota Wiekuista": "trans", "Deionarra": "deion",
}


def _resref(raw: bytes) -> str:
    return raw.rstrip(b"\0").decode("ascii").upper()


def _archive_names(root: Path) -> dict[tuple[int, int], str]:
    key = (root / "chitin.key").read_bytes()
    files, count, names, records = struct.unpack_from("<4I", key, 8)
    paths = {CRE_FILE.as_posix().lower(): CRE, DLG_FILE.as_posix().lower(): DLG}
    archives = {
        index: paths.get(key[pos:pos + length].rstrip(b"\0").decode("ascii").replace("\\", "/").lower())
        for index, (_, pos, length, _) in enumerate(_records(key, names, files, "<IIHH"))
    }
    return {
        (kind, locator & 0x3FFF): _resref(name)
        for name, kind, locator in _records(key, records, count, "<8sHI")
        if kind in (CRE, DLG) and archives.get(locator >> 20) == kind
    }


def _entries(path: Path, names: dict, expected: int):
    data = path.read_bytes()
    if len(data) < 20 or data[:8] != b"BIFFV1  ":
        raise ValueError(f"Niepoprawne archiwum {path.name}.")
    count, _, start = struct.unpack_from("<III", data, 8)
    for locator, pos, size, kind, _ in _records(data, start, count, "<IIIHH"):
        name = names.get((kind, locator & 0x3FFF))
        if kind == expected and name and pos + size <= len(data):
            yield name, data[pos:pos + size]


def _dialogue_links(root: Path, names: dict, dialogues: dict, sounds: dict):
    for name, data in _entries(root / DLG_FILE, names, DLG):
        if name not in dialogues or len(data) < 16 or data[:8] != b"DLG V1.0":
            continue
        count, start = struct.unpack_from("<II", data, 8)
        # Actor states only. Transition strings are player responses.
        for (ref,) in _records(data, start, count, "<I12x"):
            if ref in sounds:
                for actor in dialogues[name]:
                    yield sounds[ref], actor, "dlg"


def _restored_dialogue_sounds(root: Path, talk: bytes, count: int, voices: set[str]) -> dict[int, str]:
    # The voice mod substitutes a code containing the exact StrRef, e.g. DE0706V.
    # Consult only the original sound identifier, never the English text or audio.
    if not (root / EN_TLK).is_file():
        return {}
    source = (root / EN_TLK).read_bytes()
    if len(source) < 18 or source[:8] != b"TLK V1  ":
        return {}
    entries, base = struct.unpack_from("<II", source, 10)
    if entries != count or not 18 + count * 26 <= base <= len(source):
        return {}
    return {
        i: original for i, (flags, raw) in enumerate(_records(source, 18, count, "<H8s16x"))
        if flags & 2 and (original := _resref(raw)) in voices
        and (talk[18 + i * 26] & 2)
        and (local := _resref(talk[20 + i * 26:28 + i * 26])) not in voices
        and re.fullmatch(r"[A-Z]{2}", local[:2]) and local[2:] == f"{i:04d}V"
    }


def _links(root: Path, voices: set[str]):
    native = run_native("voice-links", root)
    if native is not None:
        if not isinstance(native, list) or any(
            not isinstance(item, list)
            or len(item) != 3
            or any(not isinstance(value, str) for value in item)
            for item in native
        ):
            raise RuntimeError("Parser Rust zwrócił nieprawidłowe przypisania głosów do postaci.")
        yield from ((voice, actor, evidence) for voice, actor, evidence in native)
        return

    talk = (root / LANG / "dialog.tlk").read_bytes()
    if len(talk) < 18 or talk[:8] != b"TLK V1  ":
        raise ValueError("Niepoprawny polski dialog.tlk.")
    count, base = struct.unpack_from("<II", talk, 10)
    sounds = {
        i: _resref(raw) for i, (flags, raw) in enumerate(_records(talk, 18, count, "<H8s16x"))
        if flags & 2 and _resref(raw) in voices
    }
    names = _archive_names(root)
    dialogues = defaultdict(set)
    for _, data in _entries(root / CRE_FILE, names, CRE):
        if len(data) < 0x2D4 or data[:8] != b"CRE V1.0":
            continue
        ref = struct.unpack_from("<I", data, 8)[0]
        if ref >= count:
            continue
        pos, size = struct.unpack_from("<II", talk, 36 + ref * 26)
        actor = talk[base + pos:base + pos + size].decode("utf8").strip()
        if not actor:
            continue
        dialogues[_resref(data[0x2CC:0x2D4])].add(actor)
        for sound in struct.unpack_from("<100I", data, 0xA4):
            if sound in sounds:
                yield sounds[sound], actor, "cre"
    if (root / DLG_FILE).is_file():
        restored = _restored_dialogue_sounds(root, talk, count, voices)
        yield from _dialogue_links(root, names, dialogues, {**restored, **sounds})


def _prefix(voice: str) -> str:
    match = re.fullmatch(r"([A-Z]{3})[0-9]{3}[A-Z]{0,2}", voice)
    return match[1] if match else ""


@lru_cache(maxsize=2)
def _owners(root: Path, revision: tuple) -> tuple:
    voices = set(_resources(root))
    owners = defaultdict(set)
    sources = defaultdict(set)
    families = defaultdict(set)
    for voice, actor, evidence in _links(root, voices):
        owners[voice].add(actor)
        sources[voice].add(evidence)
        families[_prefix(voice)].add(voice)
    # Require two distinct confirmed clips and veto any conflicting actor.
    candidates = {
        prefix: set.union(*(owners[voice] for voice in clips))
        for prefix, clips in families.items() if prefix and len(clips) >= 2
    }
    return tuple(
        (voice, next(iter(actors)), "cre" if "cre" in sources[voice] else "dlg" if sources[voice] else "prefix")
        for voice in sorted(voices)
        if len(actors := owners.get(voice, candidates.get(_prefix(voice), ()))) == 1
    )


def assignments(root: Path, characters: list[dict]) -> dict[str, dict]:
    """Keep Polish game names even if the project has no corresponding speaker."""
    if not (root / CRE_FILE).is_file():
        return {}
    files = (root / "chitin.key", root / LANG / "dialog.tlk", root / CRE_FILE, root / DLG_FILE, root / EN_TLK)
    revision = tuple((stat.st_mtime_ns, stat.st_size) for file in files if file.is_file() for stat in [file.stat()])
    ids = {c["speaker_id"] for c in characters}
    return {
        voice: {"speaker_name": actor, "speaker_id": speaker if speaker in ids else "", "evidence": evidence}
        for voice, actor, evidence in _owners(root, revision)
        for speaker in [PROJECT_IDS.get(actor, actor.casefold())]
    }
