"""Remove WeiDU STRING_SET directives whose StrRefs exceed the target TLK."""

from __future__ import annotations

import argparse
import re
import struct
from pathlib import Path

STRING_SET = re.compile(r"^(\s*STRING_SET\s+)(\d+)(\s+@\d+\s*)$", re.IGNORECASE)


def tlk_string_count(tlk_path: Path) -> int:
    data = tlk_path.read_bytes()
    if len(data) < 18 or data[:8] != b"TLK V1  ":
        raise ValueError(f"Nieprawidłowy plik TLK: {tlk_path}")
    count = struct.unpack_from("<I", data, 10)[0]
    table_end = 18 + count * 26
    if table_end > len(data):
        raise ValueError(f"Niepełna tabela TLK: {tlk_path}")
    return count


def prune_string_sets(tp2_text: str, count: int) -> tuple[str, tuple[int, ...]]:
    if count < 0:
        raise ValueError("Liczba wpisów TLK nie może być ujemna.")
    kept = []
    removed = []
    for line in tp2_text.splitlines(keepends=True):
        match = STRING_SET.fullmatch(line.rstrip("\r\n"))
        if match and int(match.group(2)) >= count:
            removed.append(int(match.group(2)))
            continue
        kept.append(line)
    return "".join(kept), tuple(removed)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tp2", type=Path)
    parser.add_argument("tlk", type=Path)
    args = parser.parse_args()
    text = args.tp2.read_text(encoding="utf-8-sig")
    repaired, removed = prune_string_sets(text, tlk_string_count(args.tlk))
    if removed:
        args.tp2.write_text(repaired, encoding="utf-8", newline="")
    print(f"Usunięto {len(removed)} przypisań poza zakresem TLK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
