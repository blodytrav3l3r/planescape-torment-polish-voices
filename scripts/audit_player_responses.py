"""Export player dialogue transitions from the installed PST:EE resources."""
import argparse
import csv
import struct
import tomllib
from collections import defaultdict
from pathlib import Path

from app.game_voice_mapping import DLG, DLG_FILE, _archive_names, _entries
from app.game_voices import _records, _resources
from scripts.build_dialogue_manifest import read_tlk


def collect_responses(root: Path) -> dict:
    pl = read_tlk(root / "lang/pl_PL/dialog.tlk")
    en = read_tlk(root / "lang/en_US/dialog.tlk")
    pl_tlk = (root / "lang/pl_PL/dialog.tlk").read_bytes()
    en_tlk = (root / "lang/en_US/dialog.tlk").read_bytes()
    voices = _resources(root)
    responses = defaultdict(list)
    actor_refs = set()
    for name, data in _entries(root / DLG_FILE, _archive_names(root), DLG):
        if len(data) < 56 or data[:8] != b"DLG V1.0":
            continue
        states, state_offset, transitions, transition_offset = struct.unpack_from("<IIII", data, 8)
        table = list(_records(data, transition_offset, transitions, "<II24x"))
        for state, (actor_ref, first, count, _) in enumerate(_records(data, state_offset, states, "<IIII")):
            actor_refs.add(actor_ref)
            if first + count > transitions:
                continue
            for flags, ref in table[first:first + count]:
                if flags & 1 and ref < min(len(pl), len(en)):
                    responses[ref].append((name, state))
    def sound(tlk, ref):
        offset = 18 + ref * 26
        flags, raw = struct.unpack_from("<H8s", tlk, offset)
        return raw.rstrip(b"\0").decode("ascii").upper() if flags & 2 else ""
    return {
        ref: {
            "strref": ref, "polski": pl[ref], "english": en[ref],
            "dlg": ";".join(sorted({name for name, _ in uses})),
            "state_contexts": ";".join(f"{name}:{state}" for name, state in sorted(set(uses))),
            "occurrences": len(uses), "also_actor_state": ref in actor_refs,
            "pl_sound": sound(pl_tlk, ref), "en_sound": sound(en_tlk, ref),
            "pl_voice_bif": bool(sound(pl_tlk, ref) in voices),
        }
        for ref, uses in responses.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path)
    parser.add_argument("--output", type=Path, default=Path("generated/player-responses"))
    args = parser.parse_args()
    with Path("config/local.toml").open("rb") as stream:
        config = tomllib.load(stream)
    root = args.game_root or Path(config["game"]["root"])
    rows = collect_responses(root)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "player-responses.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(next(iter(rows.values())).keys()) if rows else ["strref"])
        writer.writeheader()
        for ref in sorted(rows):
            writer.writerow(rows[ref])
    print(f"StrRef: {len(rows)}; CSV: {args.output / 'player-responses.csv'}")


if __name__ == "__main__":
    main()
