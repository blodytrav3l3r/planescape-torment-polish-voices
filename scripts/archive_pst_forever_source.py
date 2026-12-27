from __future__ import annotations

import gzip
import shutil
import subprocess
import sys
from pathlib import Path

SOURCE_PATHS = (
    "CMakeLists.txt",
    "README.md",
    "COPYING",
    "src",
    "third_party",
    "resources",
    "graphics",
    "sounds",
    "tests",
    "tools",
    "data/lang",
    "data/pst_forever.ini",
)


def archive_source(repo: Path, commit: str, destination: Path) -> None:
    process = subprocess.Popen(
        ["git", "-C", str(repo), "archive", "--format=tar", commit, *SOURCE_PATHS],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if process.stdout is None or process.stderr is None:
        raise RuntimeError("Could not start git archive.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("wb") as raw_output:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw_output, compresslevel=9, mtime=0) as compressed:
                shutil.copyfileobj(process.stdout, compressed, length=1024 * 1024)
        error = process.stderr.read().decode("utf-8", errors="replace").strip()
        if process.wait() != 0:
            raise RuntimeError(error or "git archive failed.")
    except Exception:
        process.kill()
        process.wait()
        destination.unlink(missing_ok=True)
        raise


def main() -> int:
    if len(sys.argv) != 4:
        print("usage: archive_pst_forever_source.py REPOSITORY COMMIT DESTINATION", file=sys.stderr)
        return 2
    try:
        archive_source(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
    except (OSError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
