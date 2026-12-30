import struct

import pytest

from scripts.prune_weidu_tlk_refs import prune_string_sets, tlk_string_count


def test_prunes_only_string_sets_outside_tlk_range_and_preserves_line_endings():
    source = "STRING_SET 106855 @106855\r\nSTRING_SET 106856 @106856\r\nCOPY ~audio~ ~override~\r\n"

    result, removed = prune_string_sets(source, 106856)

    assert result == "STRING_SET 106855 @106855\r\nCOPY ~audio~ ~override~\r\n"
    assert removed == (106856,)


def test_keeps_tra_entries_and_non_string_set_lines():
    source = "LOAD_TRA ~voices.tra~\nSTRING_SET 5 @5\n"

    result, removed = prune_string_sets(source, 6)

    assert result == source
    assert removed == ()


def test_reads_valid_tlk_string_count(tmp_path):
    path = tmp_path / "dialog.tlk"
    path.write_bytes(struct.pack("<8sHII", b"TLK V1  ", 0, 2, 70) + bytes(52))

    assert tlk_string_count(path) == 2


@pytest.mark.parametrize("data", [b"", b"NOPE" + bytes(70), struct.pack("<8sHII", b"TLK V1  ", 0, 2, 18) + bytes(2)])
def test_rejects_malformed_tlk(tmp_path, data):
    path = tmp_path / "dialog.tlk"
    path.write_bytes(data)

    with pytest.raises(ValueError):
        tlk_string_count(path)
