from __future__ import annotations

import gzip
import io
import subprocess
import sys
import tarfile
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
    actual_commit = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True,
    ).stdout.strip()
    if actual_commit != commit:
        raise RuntimeError(f"Expected source commit {commit}, found {actual_commit}.")
    listing = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "--cached", "-z", "--", *SOURCE_PATHS],
        check=True, capture_output=True,
    ).stdout
    files = {path.decode("utf-8") for path in listing.split(b"\0") if path}
    files.add("src/core/runtime_mode.h")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as raw_output:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw_output, compresslevel=9, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as archive:
                for relative in sorted(files):
                    source_path = repo / relative
                    if not source_path.is_file():
                        raise RuntimeError(f"Source file is missing: {relative}.")
                    data = source_path.read_bytes()
                    info = tarfile.TarInfo(relative.replace("\\", "/"))
                    info.size = len(data)
                    info.mode = 0o644
                    info.mtime = 0
                    archive.addfile(info, io.BytesIO(data))
    if not destination.is_file() or destination.stat().st_size == 0:
        destination.unlink(missing_ok=True)
        raise RuntimeError("Source archive is empty.")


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
