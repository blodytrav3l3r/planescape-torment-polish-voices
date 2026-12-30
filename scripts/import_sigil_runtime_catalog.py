"""Import the latest Sigil runtime export from a PST:EE Forever log."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path = [str(ROOT), *sys.path]

from app.sigil_runtime_catalog import parse_runtime_catalog_log, runtime_game_fingerprint, validate_runtime_catalog_strrefs
from scripts.build_dialogue_manifest import configured_path, load_config, read_tlk, write_text_atomically


def main() -> None:
    parser = argparse.ArgumentParser(description="Importuje questy i bestiariusz wyeksportowane z runtime PST:EE.")
    parser.add_argument("--input", type=Path, required=True, help="Log pst_forever.log z kompletnym eksportem Sigil.")
    parser.add_argument("--config", type=Path, default=None, help="Lokalna konfiguracja TOML.")
    parser.add_argument("--game-root", type=Path, default=None, help="Nadpisuje katalog gry z konfiguracji.")
    parser.add_argument("--output", type=Path, default=None, help="Plik indeksu runtime; domyślnie paths.sigil_runtime_catalog.")
    args = parser.parse_args()
    config, config_dir = _read_config(args.config)
    game_root = args.game_root.expanduser().resolve() if args.game_root else configured_path(
        config, "game", "root", config_dir, "../game",
    )
    english_tlk = game_root / "lang" / "en_US" / "dialog.tlk"
    data = parse_runtime_catalog_log(args.input.expanduser().read_text(encoding="utf-8", errors="replace"))
    validate_runtime_catalog_strrefs(data, len(read_tlk(english_tlk)))
    output = args.output.expanduser().resolve() if args.output else configured_path(
        config, "paths", "sigil_runtime_catalog", config_dir, "../manifests/generated/sigil-runtime-catalog.json",
    )
    document = {"game_fingerprint": runtime_game_fingerprint(game_root), "data": data}
    write_text_atomically(output, json.dumps(document, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({
        "output": str(output),
        "quests": len(data["quests"]),
        "quest_entries": sum(len(quest["entries"]) for quest in data["quests"]),
        "bestiary_entries": len(data["bestiary"]),
        "bestiary_descriptions": sum(len(creature["descriptions"]) for creature in data["bestiary"]),
        "character_help_entries": len(data.get("character_help", [])),
    }, ensure_ascii=False, indent=2))


def _read_config(config_path: Path | None) -> tuple[dict[str, Any], Path]:
    if config_path is None:
        return load_config()
    import tomllib

    resolved = config_path.expanduser().resolve()
    with resolved.open("rb") as handle:
        return tomllib.load(handle), resolved.parent


if __name__ == "__main__":
    main()
