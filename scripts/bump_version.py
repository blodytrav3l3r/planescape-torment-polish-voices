"""Increment the project SemVer and stage it as part of the current commit."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


VERSION_PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
CONVENTIONAL_HEADER = re.compile(r"^([a-z][a-z0-9-]*)(?:\([^\r\n)]*\))?(!)?:", re.IGNORECASE)


def next_version(current: str, message: str) -> str:
    match = VERSION_PATTERN.fullmatch(current.strip())
    if not match:
        raise ValueError(f"Nieprawidłowa wersja w pliku VERSION: {current!r}")

    major, minor, patch = (int(value) for value in match.groups())
    header = message.splitlines()[0] if message.splitlines() else ""
    conventional = CONVENTIONAL_HEADER.match(header)
    breaking = bool(conventional and conventional.group(2)) or bool(
        re.search(r"^BREAKING[ -]CHANGE:\s*\S", message, re.IGNORECASE | re.MULTILINE)
    )

    if breaking:
        major, minor, patch = major + 1, 0, 0
    elif conventional and conventional.group(1).lower() == "feat":
        minor, patch = minor + 1, 0
    else:
        patch += 1
    return f"{major}.{minor}.{patch}"


def main(message_path: Path) -> int:
    root = Path(__file__).resolve().parent.parent
    version_path = root / "VERSION"
    try:
        message = message_path.read_text(encoding="utf-8")
        updated = next_version(version_path.read_text(encoding="utf-8"), message)
        version_path.write_text(updated + "\n", encoding="utf-8", newline="\n")
        subprocess.run(["git", "add", "--", "VERSION"], cwd=root, check=True)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Nie udało się zaktualizować wersji projektu: {error}", file=sys.stderr)
        return 1

    print(f"Wersja projektu: {updated}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Użycie: bump_version.py <plik-wiadomości-commita>", file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(main(Path(sys.argv[1])))
