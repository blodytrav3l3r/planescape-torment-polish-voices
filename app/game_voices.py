"""Read PST:EE Polish voice references directly from KEY, TLK and BIFF."""

import io
import re
import struct
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

from app import game_resources

LANG = Path("lang/pl_PL")
ARCHIVE = LANG / "data/voice.bif"
MAX_PCM = 22050 * 2 * 60
ROOT = Path(__file__).resolve().parents[1]


def _records(data: bytes, start: int, count: int, layout: str):
    end = start + count * struct.calcsize(layout)
    if end > len(data):
        raise ValueError("Niepełna tabela zasobów gry.")
    return struct.iter_unpack(layout, data[start:end])


def _resources(root: Path) -> dict[str, int]:
    data = (root / "chitin.key").read_bytes()
    if len(data) < 24 or data[:8] != b"KEY V1  ":
        raise ValueError("Nieprawidłowy plik chitin.key.")
    files, count, names, records = struct.unpack_from("<4I", data, 8)
    archives = _records(data, names, files, "<IIHH")
    voice = next((
        i for i, (_, pos, length, _) in enumerate(archives)
        if data[pos:pos + length].rstrip(b"\0").replace(b"\\", b"/").lower() == b"data/voice.bif"
    ), None)
    if voice is None:
        raise ValueError("Brak indeksu voice.bif w chitin.key.")
    return {
        name.rstrip(b"\0").decode("ascii").upper(): locator & 0x3FFF
        for name, kind, locator in _records(data, records, count, "<8sHI")
        if kind == 4 and locator >> 20 == voice
    }


def _labels(root: Path) -> dict[str, str]:
    data = (root / LANG / "dialog.tlk").read_bytes()
    if len(data) < 18 or data[:8] != b"TLK V1  ":
        raise ValueError("Nieprawidłowy polski dialog.tlk.")
    count, base = struct.unpack_from("<II", data, 10)
    if not 18 + count * 26 <= base <= len(data):
        raise ValueError("Nieprawidłowa tabela dialog.tlk.")
    # A shorter label often omits narration surrounding the same spoken line.
    candidates = (
        (size, name, base + pos)
        for flags, name, pos, size in _records(data, 18, count, "<H8s8xII")
        if flags & 2 and size and base + pos + size <= len(data)
    )
    return {
        name.rstrip(b"\0").decode("ascii").upper(): data[start:start + size].decode("utf8").strip()
        for size, name, start in sorted(candidates, reverse=True)
    }


def catalog(root: Path) -> list[dict[str, str]]:
    """Include sounds without dialogue labels, such as character reactions."""
    root = root.resolve()
    stamps = tuple(_catalog_file_stamp(path) for path in (
        root / "chitin.key", root / LANG / "dialog.tlk", root / ARCHIVE,
    ))
    return [{"id": name, "text": text} for name, text in _catalog_cached(str(root), stamps)]


def _catalog_file_stamp(path: Path) -> tuple[int, int]:
    metadata = path.stat()
    return metadata.st_size, metadata.st_mtime_ns


@lru_cache(maxsize=2)
def _catalog_cached(root_text: str, stamps: tuple[tuple[int, int], ...]) -> tuple[tuple[str, str], ...]:
    root = Path(root_text)
    rows = game_resources.run_native("catalog", root)
    if rows is not None:
        if not isinstance(rows, list) or any(
            not isinstance(row, dict)
            or not isinstance(row.get("id"), str)
            or not isinstance(row.get("text"), str)
            for row in rows
        ):
            raise RuntimeError("Parser Rust zwrócił nieprawidłowy katalog głosów.")
        return tuple((row["id"], row["text"]) for row in rows)

    labels = _labels(root)
    return tuple((name, labels.get(name, "")) for name in sorted(_resources(root)))


def _read_clip(root: Path, index: int) -> bytes:
    with (root / ARCHIVE).open("rb") as stream:
        header = stream.read(20)
        if len(header) != 20 or header[:8] != b"BIFFV1  ":
            raise ValueError("Nieprawidłowe polskie archiwum voice.bif.")
        count, _, table = struct.unpack_from("<III", header, 8)
        stream.seek(table + 16 * index)
        entry = stream.read(16)
        if index >= count or len(entry) != 16:
            raise ValueError("Brak wpisu w archiwum voice.bif.")
        locator, start, size, kind, _ = struct.unpack("<IIIHH", entry)
        if kind != 4 or locator & 0x3FFF != index or size > MAX_PCM:
            raise ValueError("Niepoprawny wpis audio w voice.bif.")
        stream.seek(start)
        clip = stream.read(size)
        if len(clip) != size or size < 42 or clip[:8] != b"WAVCV1.0":
            raise ValueError("Nieprawidłowy format nagrania WAVC.")
        return clip


def _decode(clip: bytes) -> bytes:
    pcm_size, compressed, offset, channels, bits, rate = struct.unpack_from("<IIIHHH", clip, 8)
    if (offset, channels, bits, rate) != (28, 1, 16, 22050) or compressed != len(clip) - offset:
        raise ValueError("Nieobsługiwane parametry polskiego nagrania WAVC.")
    magic, samples, tracks, hz = struct.unpack_from("<4sIHH", clip, offset)
    if (magic, tracks, hz) != (b"\x97\x28\x03\x01", 1, rate) or not 0 < samples * 2 == pcm_size <= MAX_PCM:
        raise ValueError("Nieprawidłowy nagłówek ACM.")
    command = [
        "ffmpeg", "-v", "error", "-f", "acm", "-i", "pipe:0",
        "-fs", str(MAX_PCM), "-f", "s16le", "pipe:1",
    ]
    try:
        # Retry with zero padding only if the final ACM block was incomplete.
        for padding in (0, 256):
            result = subprocess.run(
                command, input=clip[offset:] + bytes(padding), capture_output=True, check=True,
                timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if len(result.stdout) == pcm_size:
                return result.stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("Nie udało się odczytać głosu. Sprawdź dostępność FFmpeg z obsługą ACM.") from error
    if len(result.stdout) != pcm_size:
        raise RuntimeError("FFmpeg nie odczytał całego nagrania z gry.")
    return result.stdout


def wav(root: Path, resref: str) -> bytes:
    """Return one mono PCM WAV without writing game audio to disk."""
    if not isinstance(resref, str) or not re.fullmatch(r"[a-zA-Z0-9_]{1,8}", resref):
        raise ValueError("Nieprawidłowy identyfikator nagrania z gry.")
    index = _resources(root).get(resref.upper())
    if index is None:
        raise ValueError("Nie znaleziono polskiego nagrania w grze.")
    pcm = _decode(_read_clip(root, index))
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setparams((1, 2, 22050, 0, "NONE", ""))
        stream.writeframes(pcm)
    return output.getvalue()
