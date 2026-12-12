"""Synthetic PST:EE resources, without game audio."""
from struct import pack

import pytest

from app.game_voice_mapping import assignments


def archive(items):
    head = pack("<8sIII", b"BIFFV1  ", len(items), 0, 20)
    offsets = [20 + 16 * len(items) + sum(len(blob) for _, blob in items[:i]) for i in range(len(items))]
    table = b"".join(pack("<IIIHH", i, offsets[i], len(blob), kind, 0) for i, (kind, blob) in enumerate(items))
    return head + table + b"".join(blob for _, blob in items)


def actor(name, sound):
    return (pack("<8sI", b"CRE V1.0", name) + bytes(152)
            + pack("<100I", sound, *([0xFFFFFFFF] * 99)) + bytes(152) + b"DDIALOG\0")


@pytest.fixture
def game(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "lang/pl_PL").mkdir(parents=True)
    names = [b"data/voice.bif\0", b"data/crefiles.bif\0", b"data/DLGFiles.bif\0"]
    files = b"".join(pack("<IIHH", 0, 60 + sum(map(len, names[:i])), len(s), 0) for i, s in enumerate(names))
    resources = [(b"MRT001", 4, 0), (b"MRT002", 4, 1), (b"MRT003", 4, 2), (b"MRTX04", 4, 3),
                 (b"ACTOR", 1009, 1 << 20), (b"OTHER", 1009, (1 << 20) + 1), (b"DDIALOG", 1011, 2 << 20)]
    key = pack("<8sIIII", b"KEY V1  ", 3, len(resources), 24, 60 + sum(map(len, names)))
    (tmp_path / "chitin.key").write_bytes(key + files + b"".join(names) + b"".join(pack("<8sHI", *r) for r in resources))
    entries = [(1, b"", 0, 5), (1, b"", 5, 11), (2, b"MRT001", 0, 0), (2, b"MRT002", 0, 0)]
    talk = pack("<8sHII", b"TLK V1  ", 0, 4, 122)
    (tmp_path / "lang/pl_PL/dialog.tlk").write_bytes(talk + b"".join(pack("<H8s8xII", *v) for v in entries) + b"MorteBezimienny")
    (tmp_path / "data/crefiles.bif").write_bytes(archive([(1009, actor(0, 2)), (1009, actor(0, 2))]))
    dlg = pack("<8sIII12x", b"DLG V1.0", 1, 16, 3)
    (tmp_path / "data/DLGFiles.bif").write_bytes(archive([(1011, dlg)]))
    return tmp_path


def test_sources_and_prefix_are_distinct(game):
    result = assignments(game, [{"speaker_id": "morte", "speaker_name": "Morte"}])
    assert result["MRT001"] == {"speaker_id": "morte", "speaker_name": "Morte", "evidence": "cre"}
    assert result["MRT002"]["evidence"] == "dlg"
    assert result["MRT003"]["evidence"] == "prefix"
    assert "MRTX04" not in result


def test_changed_shared_dialogue_and_conflicting_prefix_do_not_assign(game):
    assert "MRT003" in assignments(game, [])
    (game / "data/crefiles.bif").write_bytes(archive([(1009, actor(0, 2)), (1009, actor(1, 2))]) + b" ")
    assert not assignments(game, [])


def test_no_wrong_alias_for_nameless_one(game):
    (game / "data/crefiles.bif").write_bytes(archive([(1009, actor(1, 2)), (1009, actor(1, 2))]))
    item = assignments(game, [{"speaker_id": "noname", "speaker_name": "Noname"}])["MRT001"]
    assert item["speaker_name"] == "Bezimienny"
    assert item["speaker_id"] == ""


def test_missing_optional_archives(game):
    (game / "data/crefiles.bif").unlink()
    assert assignments(game, []) == {}
