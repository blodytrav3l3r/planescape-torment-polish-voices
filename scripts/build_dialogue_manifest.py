"""Build a private manifest joining mod audio/text to the installed Polish TLK."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import sys
import tempfile
import tomllib
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CONFIG_PATHS = (ROOT / "config" / "local.toml",)
GROUP_NAMES = {
    "companions": "Towarzysze",
    "key_npcs": "Ważni NPC",
    "side_npcs": "NPC poboczni",
    "minor_npcs": "NPC pomniejsi",
}
DISPLAY_NAMES = {
    "fall_from_grace": "Fall-From-Grace",
    "fhjull": "Fhjull Forked-Tongue",
    "grace": "Fall-From-Grace",
    "mourns_trees": "Mourns-for-Trees",
    "mourns_trees_alt": "Mourns-for-Trees (alt)",
    "mooch": "Mooch",
    "r_kchsr": "Rkchsr",
}
ENTRY_START = re.compile(r"@(\d+)\s*=\s*")
CACHE_SCHEMA_VERSION = 2
RESREF_AFTER_TEXT = re.compile(r"\s*\[([A-Za-z0-9_]{1,16})\]")
LOAD_TRA = re.compile(r"\bLOAD_TRA\s+~([^~]+)~", re.IGNORECASE)
COPY_AUDIO = re.compile(r"\bCOPY\s+~[^~]*?/audio/([^~/]+)~", re.IGNORECASE)
BEGIN_COMPONENT = re.compile(r"^\s*BEGIN\s+@?(\d+)", re.IGNORECASE)
STRING_SET = re.compile(r"\bSTRING_SET\s+#?(\d+)\s+@(\d+)\b", re.IGNORECASE)
PLACEHOLDER_POLISH = re.compile(r"^[\s\[(]*(?:[\W_]+|<\s*no text\s*>|(?:null|empty|blank)(?:[_ ](?:node|mode))?|no text|test|temp(?:orary)?(?:\s+line)?|tbd|todo|n\s*/\s*a|(?:brak(?:\s+(?:polskiego\s+)?audio|\s+nagrania|\s+tekstu)?|bez\s+(?:polskiego\s+)?audio|audio\s+brak|no\s+audio|missing\s+audio|audio\s+missing|missing\s+text)|(?:this\s+is\s+a\s+)?placeholder(?:\s+text)?|)[\s\])!?.,…]*$", re.IGNORECASE)


def load_config() -> tuple[dict[str, Any], Path]:
    test_config_path = os.environ.get("PST_TEST_CONFIG_PATH")
    config_path = Path(test_config_path).expanduser().resolve() if test_config_path else CONFIG_PATHS[0]
    if not config_path.is_file():
        raise FileNotFoundError(
            "Brak lokalnej konfiguracji config/local.toml. Uruchom scripts/run_voice_studio.ps1, "
            "aby podać ścieżkę do instalacji gry i utworzyć plik konfiguracji."
        )
    with config_path.open("rb") as handle:
        config = tomllib.load(handle)
    game_root = config.get("game", {}).get("root")
    if not isinstance(game_root, str) or not game_root.strip():
        raise ValueError(
            f"W {config_path} ustaw [game].root na katalog instalacji Planescape: Torment EE."
        )
    return config, config_path.parent


def configured_path(config: dict[str, Any], section: str, key: str, base: Path, default: str) -> Path:
    raw_path = config.get(section, {}).get(key, default)
    path = Path(raw_path)
    return (base / path).resolve() if not path.is_absolute() else path.resolve()


def manifest_cache_path(output_path: Path) -> Path:
    return output_path.with_name(output_path.name + ".cache.json")


def write_text_atomically(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    finally:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass


def _selected_config_path(config_path: Path | None) -> Path:
    if config_path is not None:
        return config_path.expanduser().resolve()
    environment_path = os.environ.get("PST_TEST_CONFIG_PATH")
    return Path(environment_path).expanduser().resolve() if environment_path else CONFIG_PATHS[0].resolve()


def _read_selected_config(config_path: Path | None) -> tuple[dict[str, Any], Path, Path]:
    selected_path = _selected_config_path(config_path)
    if config_path is None:
        config, config_directory = load_config()
        return config, config_directory, selected_path
    with selected_path.open("rb") as handle:
        return tomllib.load(handle), selected_path.parent, selected_path


def _manifest_source_paths(
    config: dict[str, Any], config_directory: Path, output_path: Path | None,
) -> dict[str, Path | str]:
    game_root = configured_path(config, "game", "root", config_directory, "../game")
    language = config.get("game", {}).get("language", "pl_PL")
    mod_parent = configured_path(config, "source_mod", "english_root", config_directory, "../EN")
    mod_root = mod_parent / "PST_AI_Voices"
    if output_path is None:
        output_path = configured_path(config, "paths", "manifest", config_directory, "../manifests/generated/dialogues.json")
    return {
        "game_root": game_root,
        "language": language,
        "tlk": game_root / "lang" / language / "dialog.tlk",
        "key": game_root / "chitin.key",
        "tp2": mod_parent / "setup-PST_AI_Voices.tp2",
        "tra_root": mod_root / "tra" / "en_US",
        "audio_root": mod_root / "audio",
        "output": output_path.resolve(),
    }


def _hash_structural_inputs(paths: dict[str, Path | str], config_path: Path) -> list[tuple[str, str]]:
    inputs = [config_path, Path(paths["tlk"]), Path(paths["key"]), Path(paths["tp2"])]
    inputs.extend(sorted(Path(paths["tra_root"]).glob("*_voices.tra")))
    return [(str(path.resolve()), hashlib.sha256(path.read_bytes()).hexdigest()) for path in inputs]


def _dialogue_biff_inventory(game_root: Path, key_path: Path) -> list[tuple[str, int | None, int | None]]:
    key_data = key_path.read_bytes()
    bif_count, resource_count, bif_offset, resource_offset = validate_key_tables(key_data)
    resources_by_bif = index_dlg_resources(key_data, resource_count, resource_offset)
    inventory = []
    for bif_index in sorted(resources_by_bif):
        if bif_index >= bif_count:
            raise ValueError("Nieprawidłowy indeks archiwum w chitin.key.")
        bif_name = read_bif_name(key_data, bif_offset, bif_index)
        bif_path = resolve_game_bif_path(game_root, bif_name)
        try:
            metadata = bif_path.stat()
            inventory.append((bif_name.casefold(), metadata.st_size, metadata.st_mtime_ns))
        except OSError:
            inventory.append((bif_name.casefold(), None, None))
    return inventory


def _referenced_audio_presence(tp2_path: Path, tra_root: Path, audio_root: Path) -> list[tuple[str, str, bool]]:
    group_by_file = load_speaker_groups(tp2_path)
    rows = []
    wanted_by_group: dict[str, set[str]] = {}
    for tra_path in sorted(tra_root.glob("*_voices.tra")):
        group_id = group_by_file.get(tra_path.name.lower(), "unknown")
        for row in parse_tra(tra_path):
            resref = row["resref"]
            if resref:
                rows.append((group_id, resref))
                wanted_by_group.setdefault(group_id, set()).add(f"{resref}.WAV")

    existing_by_group = {}
    for group_id, wanted_names in wanted_by_group.items():
        existing_names = set()
        normalized_wanted_names = {os.path.normcase(name) for name in wanted_names}
        try:
            with os.scandir(audio_root / group_id) as entries:
                for entry in entries:
                    normalized_name = os.path.normcase(entry.name)
                    if normalized_name not in normalized_wanted_names:
                        continue
                    try:
                        if entry.is_file(follow_symlinks=True):
                            existing_names.add(normalized_name)
                    except OSError:
                        continue
        except (FileNotFoundError, NotADirectoryError):
            pass
        except OSError:
            existing_names = {
                os.path.normcase(name)
                for name in wanted_names
                if (audio_root / group_id / name).is_file()
            }
        existing_by_group[group_id] = existing_names

    return sorted(
        (group_id, resref, os.path.normcase(f"{resref}.WAV") in existing_by_group.get(group_id, set()))
        for group_id, resref in rows
    )


def manifest_input_fingerprint(config_path: Path | None = None, output_path: Path | None = None) -> str:
    config, config_directory, selected_path = _read_selected_config(config_path)
    paths = _manifest_source_paths(config, config_directory, output_path)

    digest = hashlib.sha256()

    def update(label: str, value: Any) -> None:
        digest.update(label.encode("utf-8"))
        digest.update(b"\0")
        digest.update(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8"))
        digest.update(b"\0")

    update("cache_schema", CACHE_SCHEMA_VERSION)
    update("config_path", str(selected_path))
    update("output_path", str(paths["output"]))
    update("builder_source", hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    update("structural_files", _hash_structural_inputs(paths, selected_path))
    update("dialogue_biffs", _dialogue_biff_inventory(Path(paths["game_root"]), Path(paths["key"])))
    update("referenced_audio_presence", _referenced_audio_presence(
        Path(paths["tp2"]), Path(paths["tra_root"]), Path(paths["audio_root"]),
    ))
    return digest.hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _manifest_cache_hit(cache_path: Path, output_path: Path, report_path: Path, fingerprint: str) -> dict[str, Any] | None:
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        if cache.get("schema") != CACHE_SCHEMA_VERSION or cache.get("fingerprint") != fingerprint:
            return None
        if _sha256_file(output_path) != cache.get("manifest_sha256"):
            return None
        if _sha256_file(report_path) != cache.get("report_sha256"):
            return None
        return cache
    except (OSError, ValueError, AttributeError):
        return None


def build_manifest_if_needed(
    config_path: Path | None = None,
    output_path: Path | None = None,
    *,
    force: bool = False,
) -> dict[str, Any]:
    config, config_directory, selected_path = _read_selected_config(config_path)
    resolved_output = output_path.expanduser().resolve() if output_path else configured_path(
        config, "paths", "manifest", config_directory, "../manifests/generated/dialogues.json"
    )
    report_path = resolved_output.with_name("dialogues-report.json")
    cache_path = manifest_cache_path(resolved_output)
    fingerprint = manifest_input_fingerprint(selected_path, resolved_output)
    cache = None if force else _manifest_cache_hit(cache_path, resolved_output, report_path, fingerprint)
    if cache:
        return {"cached": True, "summary": cache["summary"], "source": cache["source"], "report": str(report_path)}

    manifest, report = build_manifest(selected_path, resolved_output)
    manifest_content = json.dumps(manifest, ensure_ascii=False, indent=2)
    report_content = json.dumps(report, ensure_ascii=False, indent=2)
    cache_content = json.dumps(
        {
            "schema": CACHE_SCHEMA_VERSION,
            "fingerprint": fingerprint,
            "manifest_sha256": hashlib.sha256(manifest_content.encode("utf-8")).hexdigest(),
            "report_sha256": hashlib.sha256(report_content.encode("utf-8")).hexdigest(),
            "summary": manifest["summary"],
            "source": manifest["source"],
        },
        ensure_ascii=False,
        indent=2,
    )
    write_text_atomically(cache_path, cache_content)
    return {"cached": False, "summary": manifest["summary"], "source": manifest["source"], "report": str(report_path)}


def read_tlk(path: Path, encoding: str = "cp1250") -> list[str]:
    data = path.read_bytes()
    if len(data) < 18 or data[:8] != b"TLK V1  ":
        raise ValueError(f"Nieobsługiwany lub uszkodzony plik TLK: {path}")

    count = int.from_bytes(data[10:14], "little")
    text_offset = int.from_bytes(data[14:18], "little")
    entries_end = 18 + count * 26
    if entries_end > len(data) or text_offset > len(data):
        raise ValueError(f"Nieprawidłowe offsety w pliku TLK: {path}")

    strings: list[str] = []
    for index in range(count):
        entry = 18 + index * 26
        relative_offset = int.from_bytes(data[entry + 18 : entry + 22], "little")
        length = int.from_bytes(data[entry + 22 : entry + 26], "little")
        start = text_offset + relative_offset
        end = start + length
        if end > len(data):
            strings.append("")
            continue
        raw_text = data[start:end]
        try:
            text = raw_text.decode("utf-8")
        except UnicodeDecodeError:
            text = raw_text.decode(encoding, errors="replace")
        strings.append(text.rstrip("\x00"))
    return strings


def parse_tra(path: Path) -> list[dict[str, Any]]:
    source = path.read_text(encoding="cp1252", errors="replace")
    rows: list[dict[str, Any]] = []
    cursor = 0
    while match := ENTRY_START.search(source, cursor):
        value_start = match.end()
        while value_start < len(source) and source[value_start].isspace():
            value_start += 1
        if value_start >= len(source) or source[value_start] != "~":
            cursor = match.end()
            continue

        start = value_start + 1
        index = start
        text_parts: list[str] = []
        while index < len(source):
            delimiter = source.find("~", index)
            if delimiter < 0:
                index = len(source)
                break
            text_parts.append(source[index:delimiter])
            if delimiter + 1 < len(source) and source[delimiter + 1] == "~":
                text_parts.append("~")
                index = delimiter + 2
                continue
            index = delimiter
            break

        if index >= len(source):
            raise ValueError(f"Niedomknięty tekst WeiDU w pliku {path}, StrRef {match.group(1)}")

        suffix = RESREF_AFTER_TEXT.match(source, index + 1)
        rows.append(
            {
                "strref": int(match.group(1)),
                "english_text": "".join(text_parts).strip(),
                "resref": suffix.group(1).upper() if suffix else None,
                "ordinal": len(rows),
            }
        )
        cursor = suffix.end() if suffix else index + 1
    return rows


def load_speaker_groups(tp2_path: Path) -> dict[str, str]:
    group_by_file: dict[str, str] = {}
    current_group: str | None = None
    current_component: str | None = None
    for line in tp2_path.read_text(encoding="cp1252", errors="replace").splitlines():
        component = BEGIN_COMPONENT.match(line)
        if component:
            current_component = component.group(1)
            current_group = None
            continue
        audio_group = COPY_AUDIO.search(line)
        if audio_group:
            current_group = audio_group.group(1).lower()
            continue
        load = LOAD_TRA.search(line)
        if load and current_group and current_component:
            group_by_file[Path(load.group(1).replace("\\", "/")).name.lower()] = current_group
    return group_by_file


def load_string_assignments(tp2_path: Path) -> dict[int, list[dict[str, Any]]]:
    assignments: dict[int, list[dict[str, Any]]] = defaultdict(list)
    active_speaker: str | None = None
    order = 0
    for line in tp2_path.read_text(encoding="cp1252", errors="replace").splitlines():
        load = LOAD_TRA.search(line)
        if load:
            name = Path(load.group(1).replace("\\", "/")).name.lower()
            active_speaker = name.removesuffix("_voices.tra").removesuffix(".tra") if name.endswith("_voices.tra") else None
        match = STRING_SET.search(line)
        if match and active_speaker:
            assignments[int(match.group(1))].append({"speaker_id": active_speaker, "order": order})
            order += 1
    return assignments


def load_dialog_resources(game_root: Path) -> dict[int, list[str]]:
    """Index actor-response StrRefs by DLG resource from the installed game KEY/BIFF files."""
    from app.game_resources import run_native

    native = run_native("dialogue-refs", game_root)
    if native is not None:
        if not isinstance(native, dict):
            raise RuntimeError("Parser Rust zwrócił nieprawidłowy indeks dialogów gry.")
        references: dict[int, list[str]] = {}
        for strref, resrefs in native.items():
            if not isinstance(strref, str) or not strref.isdecimal() or not isinstance(resrefs, list):
                raise RuntimeError("Parser Rust zwrócił nieprawidłowy indeks dialogów gry.")
            if any(not isinstance(resref, str) for resref in resrefs):
                raise RuntimeError("Parser Rust zwrócił nieprawidłowy indeks dialogów gry.")
            references[int(strref)] = sorted(set(resrefs))
        return references

    key_path = game_root / "chitin.key"
    data = key_path.read_bytes()
    bif_count, resource_count, bif_offset, resource_offset = validate_key_tables(data)
    bif_names = [read_bif_name(data, bif_offset, index) for index in range(bif_count)]
    resources_by_bif = index_dlg_resources(data, resource_count, resource_offset)
    references: dict[int, set[str]] = defaultdict(set)
    for bif_index, resources in resources_by_bif.items():
        if bif_index >= len(bif_names):
            raise ValueError("Nieprawidłowy indeks archiwum w chitin.key.")
        bif_path = resolve_game_bif_path(game_root, bif_names[bif_index])
        for strref, resref in read_bif_dialog_refs(bif_path, resources):
            references[strref].add(resref)
    return {strref: sorted(resrefs) for strref, resrefs in references.items()}


def read_bif_name(key_data: bytes, bif_offset: int, index: int) -> str:
    entry_offset = bif_offset + index * 12
    if index < 0 or entry_offset < 0 or entry_offset + 12 > len(key_data):
        raise ValueError("Niepełna tabela archiwów w chitin.key.")
    _, name_offset, name_length, _ = struct.unpack_from("<IIHH", key_data, entry_offset)
    if name_offset + name_length > len(key_data):
        raise ValueError("Nieprawidłowa nazwa archiwum w chitin.key.")
    return key_data[name_offset : name_offset + name_length].rstrip(b"\0").decode("ascii", errors="replace")


def validate_key_tables(key_data: bytes) -> tuple[int, int, int, int]:
    if len(key_data) < 24 or key_data[:8] != b"KEY V1  ":
        raise ValueError("Nieobsługiwany lub uszkodzony plik KEY.")
    bif_count, resource_count, bif_offset, resource_offset = struct.unpack_from("<IIII", key_data, 8)
    if bif_offset + bif_count * 12 > len(key_data) or resource_offset + resource_count * 14 > len(key_data):
        raise ValueError("Niepełne tabele w chitin.key.")
    return bif_count, resource_count, bif_offset, resource_offset


def resolve_game_bif_path(game_root: Path, bif_name: str) -> Path:
    relative = Path(bif_name)
    root = game_root.resolve()
    if relative.is_absolute() or relative.drive or ".." in relative.parts:
        raise ValueError("Nieprawidłowa ścieżka archiwum w chitin.key.")
    direct = (root / relative).resolve()
    fallback = (root / "data" / relative.name).resolve()
    try:
        direct.relative_to(root)
        fallback.relative_to(root)
    except ValueError as error:
        raise ValueError("Ścieżka archiwum wychodzi poza katalog gry.") from error
    return direct if direct.is_file() else fallback


def index_dlg_resources(key_data: bytes, count: int, offset: int) -> dict[int, list[tuple[str, int]]]:
    resources_by_bif: dict[int, list[tuple[str, int]]] = defaultdict(list)
    for index in range(count):
        entry = offset + index * 14
        resref = key_data[entry : entry + 8].split(b"\0", 1)[0].decode("ascii", errors="replace").upper()
        resource_type = struct.unpack_from("<H", key_data, entry + 8)[0]
        locator = struct.unpack_from("<I", key_data, entry + 10)[0]
        if resource_type == 0x03F3:
            resources_by_bif[locator >> 20].append((resref, locator & 0x3FFF))
    return resources_by_bif


def read_bif_dialog_refs(bif_path: Path, resources: list[tuple[str, int]]) -> list[tuple[int, str]]:
    bif = bif_path.read_bytes()
    if bif[:8] != b"BIFFV1  ":
        raise ValueError(f"Nieobsługiwany lub uszkodzony plik BIFF: {bif_path}")
    file_count, _, entries_offset = struct.unpack_from("<III", bif, 8)
    entries = index_bif_files(bif, file_count, entries_offset)
    references = []
    for resref, resource_index in resources:
        file_info = entries.get(resource_index)
        if not file_info:
            continue
        offset, size = file_info
        dlg = bif[offset : offset + size]
        if dlg[:8] != b"DLG V1.0":
            continue
        state_count, state_offset = struct.unpack_from("<II", dlg, 8)
        if state_offset + state_count * 16 > len(dlg):
            raise ValueError(f"Nieprawidłowa tabela stanów DLG: {bif_path}/{resref}")
        references.extend(
            (strref, resref)
            for state_index in range(state_count)
            if (strref := struct.unpack_from("<I", dlg, state_offset + state_index * 16)[0]) != 0xFFFFFFFF
        )
    return references


def index_bif_files(bif: bytes, file_count: int, entries_offset: int) -> dict[int, tuple[int, int]]:
    entries: dict[int, tuple[int, int]] = {}
    for entry_index in range(file_count):
        entry = entries_offset + entry_index * 16
        locator, offset, size, resource_type, _ = struct.unpack_from("<IIIHH", bif, entry)
        if resource_type == 0x03F3:
            entries[locator & 0x3FFF] = (offset, size)
    return entries


def has_polish_text(text: str) -> bool:
    return bool(text.strip()) and not PLACEHOLDER_POLISH.fullmatch(text.strip())


def display_name(speaker_id: str) -> str:
    if speaker_id in DISPLAY_NAMES:
        return DISPLAY_NAMES[speaker_id]
    words = speaker_id.replace("_", " ").split()
    return " ".join(word.upper() if word in {"npc", "dmw2"} else word.capitalize() for word in words)


def build_manifest(config_path: Path | None = None, output_path: Path | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    if config_path is None:
        config, config_dir = load_config()
    else:
        selected_config_path = config_path.expanduser().resolve()
        with selected_config_path.open("rb") as handle:
            config = tomllib.load(handle)
        config_dir = selected_config_path.parent
    game_root = configured_path(config, "game", "root", config_dir, "../game")
    language = config.get("game", {}).get("language", "pl_PL")
    mod_parent = configured_path(config, "source_mod", "english_root", config_dir, "../EN")
    mod_root = mod_parent / "PST_AI_Voices"
    tlk_path = game_root / "lang" / language / "dialog.tlk"
    tra_root = mod_root / "tra" / "en_US"
    tp2_path = mod_parent / "setup-PST_AI_Voices.tp2"
    if not tlk_path.is_file():
        raise FileNotFoundError(f"Nie znaleziono polskiej tabeli dialogów: {tlk_path}")
    if not tra_root.is_dir() or not tp2_path.is_file():
        raise FileNotFoundError(
            f"Nie znaleziono źródeł angielskiego moda: {mod_root}. "
            "Wskaż w config/local.toml katalog zawierający setup-PST_AI_Voices.tp2 "
            "oraz PST_AI_Voices/tra/en_US."
        )

    pol_strings = read_tlk(tlk_path)
    group_by_file = load_speaker_groups(tp2_path)
    string_assignments = load_string_assignments(tp2_path)
    dialog_resources = load_dialog_resources(game_root)
    audio_root = mod_root / "audio"
    rows: list[dict[str, Any]] = []
    unassigned_files: list[str] = []

    for tra_path in sorted(tra_root.glob("*_voices.tra")):
        speaker_id = tra_path.stem.removesuffix("_voices").lower()
        group_id = group_by_file.get(tra_path.name.lower())
        if group_id is None:
            unassigned_files.append(tra_path.name)
            group_id = "unknown"
        for item in parse_tra(tra_path):
            strref = item["strref"]
            polish_text = pol_strings[strref] if strref < len(pol_strings) else ""
            resref = item["resref"]
            audio_path = audio_root / group_id / f"{resref}.WAV" if resref else None
            relative_audio = audio_path.relative_to(mod_root).as_posix() if audio_path and audio_path.is_file() else None
            stable_key = f"{tra_path.name}\0{strref}\0{resref or ''}\0{item['ordinal']}"
            line_id = hashlib.sha1(stable_key.encode("utf-8")).hexdigest()[:16]
            rows.append(
                {
                    "id": line_id,
                    "speaker_id": speaker_id,
                    "speaker_name": display_name(speaker_id),
                    "group_id": group_id,
                    "group_name": GROUP_NAMES.get(group_id, "Nieprzypisane"),
                    "tra_file": tra_path.name,
                    "strref": strref,
                    "resref": resref,
                    "english_text": item["english_text"],
                    "polish_text": polish_text,
                    "original_audio": relative_audio,
                    "polish_text_missing": not has_polish_text(polish_text),
                    "original_audio_missing": bool(resref and not relative_audio),
                    "has_original_audio": bool(relative_audio),
                    "game_dialog_resources": dialog_resources.get(strref, []),
                }
            )

    rows_by_strref: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        rows_by_strref[row["strref"]].append(row)
    conflicts = []
    for strref, matching_rows in rows_by_strref.items():
        resrefs = sorted({row["resref"] for row in matching_rows if row["resref"]})
        candidates = string_assignments.get(strref, [])
        selected = candidates[-1] if candidates else None
        selected_row = next(
            (row for row in reversed(matching_rows) if selected and row["speaker_id"] == selected["speaker_id"]),
            matching_rows[-1] if len(resrefs) == 1 else None,
        )
        for row in matching_rows:
            row["canonical_for_package"] = bool(selected_row and row["id"] == selected_row["id"])
            row["canonical_speaker_id"] = selected_row["speaker_id"] if selected_row else None
            row["canonical_resref"] = selected_row["resref"] if selected_row else None
        if len(resrefs) > 1:
            conflict = {
                "strref": strref,
                "resrefs": resrefs,
                "line_ids": [row["id"] for row in matching_rows],
                "game_dialog_resources": dialog_resources.get(strref, []),
                "resolution": {
                    "method": "last_string_set_in_source_tp2",
                    "speaker_id": selected_row["speaker_id"] if selected_row else None,
                    "resref": selected_row["resref"] if selected_row else None,
                    "ordered_speakers": [item["speaker_id"] for item in candidates],
                } if selected_row else None,
            }
            conflicts.append(conflict)
            for row in matching_rows:
                row["mapping_conflict"] = True
        else:
            for row in matching_rows:
                row["mapping_conflict"] = False
                row["canonical_for_package"] = bool(selected_row and row["id"] == selected_row["id"])
                row["canonical_speaker_id"] = selected_row["speaker_id"] if selected_row else None
                row["canonical_resref"] = selected_row["resref"] if selected_row else None

    group_counts = Counter(row["group_id"] for row in rows)
    speaker_counts: dict[str, dict[str, int | str]] = {}
    for row in rows:
        speaker = speaker_counts.setdefault(
            row["speaker_id"],
            {"speaker_id": row["speaker_id"], "speaker_name": row["speaker_name"], "group_id": row["group_id"], "group_name": row["group_name"], "total": 0},
        )
        speaker["total"] = int(speaker["total"]) + 1

    manifest = {
        "schema_version": 2,
        "source": {"game_language": language, "mod_root": str(mod_root), "tlk_path": str(tlk_path)},
        "dialogue_reference_index": {
            str(strref): resources for strref, resources in sorted(dialog_resources.items())
        },
        "summary": {
            "total_lines": len(rows),
            "characters": len(speaker_counts),
            "with_original_audio": sum(row["has_original_audio"] for row in rows),
            "without_resref": sum(row["resref"] is None for row in rows),
            "missing_original_audio": sum(row["original_audio_missing"] for row in rows),
            "missing_polish_text": sum(row["polish_text_missing"] for row in rows),
            "conflicting_strrefs": len(conflicts),
            "resolved_conflicting_strrefs": sum(bool(item["resolution"]) for item in conflicts),
            "unresolved_conflicting_strrefs": sum(not item["resolution"] for item in conflicts),
            "dialogue_strrefs_indexed": len(dialog_resources),
            "groups": dict(group_counts),
        },
        "characters": sorted(speaker_counts.values(), key=lambda item: (str(item["group_name"]), str(item["speaker_name"]).casefold())),
        "lines": rows,
    }
    report = {
        "summary": manifest["summary"],
        "conflicts": conflicts,
        "unassigned_tra_files": unassigned_files,
        "empty_polish_lines": [row["id"] for row in rows if row["polish_text_missing"]],
        "missing_audio_lines": [row["id"] for row in rows if row["original_audio_missing"]],
        "dialogue_conflicts": conflicts,
    }

    if output_path is None:
        output_path = configured_path(config, "paths", "manifest", config_dir, "../manifests/generated/dialogues.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path = output_path.with_name("dialogues-report.json")
    write_text_atomically(output_path, json.dumps(manifest, ensure_ascii=False, indent=2))
    write_text_atomically(report_path, json.dumps(report, ensure_ascii=False, indent=2))
    return manifest, report


def main() -> None:
    parser = argparse.ArgumentParser(description="Buduje lokalny manifest polskich dialogów i referencji audio.")
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--force", action="store_true", help="Wymuś przebudowę manifestu i raportu bez użycia cache.")
    args = parser.parse_args()
    result = build_manifest_if_needed(args.config, args.output, force=args.force)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
