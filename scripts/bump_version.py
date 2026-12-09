"""Increment the project patch version and stage it with the current commit."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


VERSION_PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def next_version(current: str) -> str:
    match = VERSION_PATTERN.fullmatch(current.strip())
    if not match:
        raise ValueError(f"Nieprawidłowa wersja w pliku VERSION: {current!r}")

    major, minor, patch = (int(value) for value in match.groups())
    return f"{major}.{minor}.{patch + 1}"


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    version_path = root / "VERSION"
    try:
        updated = next_version(version_path.read_text(encoding="utf-8"))
        version_path.write_text(updated + "\n", encoding="utf-8", newline="\n")
        subprocess.run(["git", "add", "--", "VERSION"], cwd=root, check=True)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Nie udało się zaktualizować wersji projektu: {error}", file=sys.stderr)
        return 1

    print(f"Wersja projektu: {updated}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 1:
        print("Ten skrypt jest uruchamiany przez hook pre-commit.", file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(main())
