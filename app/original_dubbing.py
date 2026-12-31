"""Locate original Polish game sounds, including StrRefs overwritten by the voice mod."""

import re
import struct
from pathlib import Path

from app.game_resources import run_native
from app.game_voices import ARCHIVE, LANG, _read_clip, _records, _resources

REFERENCE_LOCALES = ("en_US", "fr_FR", "de_DE")


def _sound_index(path: Path) -> tuple[int, dict[int, str]]:
    try:
        native = run_native("tlk-sounds", path.parents[2], path.parent.name)
    except RuntimeError as error:
        raise ValueError(f"Nieprawidłowy plik dialog.tlk ({path.parent.name}).") from error
    if native is not None:
        if (
            not isinstance(native, dict)
            or isinstance(native.get("count"), bool)
            or not isinstance(native.get("count"), int)
            or not isinstance(native.get("links"), dict)
        ):
            raise RuntimeError("Parser Rust zwrócił nieprawidłowy indeks dźwięków TLK.")
        links: dict[int, str] = {}
        for reference, resref in native["links"].items():
            if not isinstance(reference, str) or not reference.isdecimal() or not isinstance(resref, str):
                raise RuntimeError("Parser Rust zwrócił nieprawidłowe przypisanie dźwięku TLK.")
            links[int(reference)] = resref
        return native["count"], links

    data = path.read_bytes()
    if len(data) < 18 or data[:8] != b"TLK V1  ":
        raise ValueError(f"Nieprawidłowy plik dialog.tlk ({path.parent.name}).")
    count, start = struct.unpack_from("<II", data, 10)
    if not 18 + count * 26 <= start <= len(data):
        raise ValueError(f"Nieprawidłowa tabela dialog.tlk ({path.parent.name}).")
    return count, {
        ref: raw.rstrip(b"\0").decode("ascii").upper()
        for ref, (flags, raw) in enumerate(_records(data, 18, count, "<H8s16x"))
        if flags & 2 and raw[0]
    }


def _mod_code(ref: int, code: str) -> bool:
    # TLK holds at most 8 bytes, dropping the V for six-digit StrRefs.
    return bool(re.fullmatch("[A-Z0-9]{2}", code[:2])) and code[2:] == f"{ref:04d}V"[:6]


def _recover(root: Path, count: int, replaced: set[int], voices: dict[str, int]) -> dict[int, str]:
    if not replaced:
        return {}
    # Use only the identifiers, never reference-language text or audio.
    sources = (
        _sound_index(root / "lang" / locale / "dialog.tlk")
        for locale in REFERENCE_LOCALES
        if (root / "lang" / locale / "dialog.tlk").is_file()
    )
    compatible = [index for entries, index in sources if entries == count]
    return {
        ref: next(iter(matches))
        for ref in replaced
        if len(matches := {index[ref] for index in compatible if index.get(ref) in voices}) == 1
    }


def original_sounds(root: Path) -> dict[int, str]:
    """Return original StrRef → ResRef links, without persisting game assets."""
    talk = root / LANG / "dialog.tlk"
    if not all(path.is_file() for path in (talk, root / "chitin.key", root / ARCHIVE)):
        return {}
    voices = _resources(root)
    count, local = _sound_index(talk)
    native = {ref: code for ref, code in local.items() if code in voices}
    replaced = {ref for ref, code in local.items() if code not in voices and _mod_code(ref, code)}
    links = {**native, **_recover(root, count, replaced, voices)}
    # KEY membership alone does not establish that the Polish archive contains a WAVC.
    for code in set(links.values()):
        _read_clip(root, voices[code])
    return links
