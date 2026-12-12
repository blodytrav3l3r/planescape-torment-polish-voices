"""Protection is keyed by game StrRef, independent of the mod's current ResRef."""
from struct import pack

import pytest

from app.original_dubbing import original_sounds


def write_tlk(root, locale, sounds, count=4):
    path = root / "lang" / locale / "dialog.tlk"
    path.parent.mkdir(parents=True, exist_ok=True)
    records = b"".join(pack("<H8s16x", 2, sounds[i]) if i in sounds else bytes(26) for i in range(count))
    path.write_bytes(pack("<8sHII", b"TLK V1  ", 0, count, 18 + len(records)) + records)


@pytest.fixture
def game(tmp_path):
    path = tmp_path / "lang/pl_PL/data"
    path.mkdir(parents=True)
    filename = b"data/voice.bif\0"
    header = pack("<8sIIII", b"KEY V1  ", 1, 2, 24, 36 + len(filename))
    names = pack("<IIHH", 0, 36, len(filename), 0) + filename
    index = pack("<8sHI8sHI", b"VOICE1", 4, 0, b"VOICE2", 4, 1)
    (tmp_path / "chitin.key").write_bytes(header + names + index)
    clip = b"WAVCV1.0" + bytes(34)
    table = b"".join(pack("<IIIHH", i, 52 + i * len(clip), len(clip), 4, 0) for i in range(2))
    (path / "voice.bif").write_bytes(pack("<8sIII", b"BIFFV1  ", 2, 0, 20) + table + clip * 2)
    return tmp_path


def test_native_sound_takes_precedence_and_no_guesses_for_silent_or_unrelated_rows(game):
    write_tlk(game, "pl_PL", {0: b"voice1", 1: b"MISSING", 2: b"DE0012V"})
    write_tlk(game, "en_US", {i: b"VOICE2" for i in range(4)})
    assert original_sounds(game) == {0: "VOICE1"}


def test_restore_modded_strrefs_from_consistent_localized_indexes_only(game):
    write_tlk(game, "pl_PL", {0: b"AN0000V", 1: b"DE0001V", 2: b"IG0002V"})
    write_tlk(game, "en_US", {0: b"VOICE1", 1: b"VOICE1", 2: b"NOTINKEY"})
    write_tlk(game, "fr_FR", {0: b"VOICE1", 1: b"VOICE2"})
    assert original_sounds(game) == {0: "VOICE1"}


def test_truncated_mod_identifier_and_alternate_locale(game):
    write_tlk(game, "pl_PL", {106513: b"VH106513"}, count=106514)
    write_tlk(game, "en_US", {0: b"VOICE1"})
    write_tlk(game, "de_DE", {106513: b"VOICE2"}, count=106514)
    assert original_sounds(game) == {106513: "VOICE2"}


def test_no_install_and_damaged_required_archive(game):
    assert original_sounds(game) == {}
    write_tlk(game, "pl_PL", {0: b"VOICE1"})
    (game / "lang/pl_PL/data/voice.bif").write_bytes(b"bad")
    with pytest.raises(ValueError):
        original_sounds(game)
