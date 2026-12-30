"""Write a private source inventory and game text catalogue for Sigil."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path = [str(ROOT), *sys.path]

from app.catalog_inventory import buildCatalogArtifacts, writeCatalogInventory, writeGameCatalog


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Porównuje źródła gry, EN, EN2 i polskie audio bez zmiany danych projektu."
    )
    parser.add_argument("--config", type=Path, default=None, help="Lokalna konfiguracja TOML.")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "manifests" / "generated" / "sigil-source-inventory.json",
        help="Docelowy lokalny raport JSON (nie zawiera tekstów dialogów).",
    )
    parser.add_argument(
        "--catalog-output",
        type=Path,
        default=ROOT / "manifests" / "generated" / "sigil-catalog.json",
        help="Docelowy katalog TLK z kontekstami i przypisaniami źródeł.",
    )
    args = parser.parse_args()
    report, catalog = buildCatalogArtifacts(args.config)
    outputPath = args.output.expanduser().resolve()
    catalogOutputPath = args.catalog_output.expanduser().resolve()
    writeCatalogInventory(report, outputPath)
    writeGameCatalog(catalog, catalogOutputPath)
    print(json.dumps(_consoleSummary(report, outputPath, catalogOutputPath, catalog), ensure_ascii=False, indent=2))


def _consoleSummary(
    report: dict[str, Any], outputPath: Path, catalogOutputPath: Path, catalog: dict[str, Any],
) -> dict[str, Any]:
    sources = report["sources"]
    return {
        "output": str(outputPath),
        "catalog_output": str(catalogOutputPath),
        "catalog_summary": catalog["summary"],
        "game_languages": sources["game_languages"],
        "game_dialogue_contexts": sources["game_dialogue_contexts"],
        "en_mod": {"tra_files": sources["en_mod"]["tra_files"], **sources["en_mod"]["audio"]},
        "en2_mod": {
            "tra_rows": sources["en2_mod"]["tra_rows"],
            "unique": sources["en2_mod"]["unique"],
            "repeated_strrefs": sources["en2_mod"]["repeated_strrefs"],
            "strrefs_shared_with_en_mod": sources["en2_mod"]["strrefs_shared_with_en_mod"],
            "strrefs_not_in_game_tlk": sources["en2_mod"]["strrefs_not_in_game_tlk"],
            "audio": _audioSummary(sources["en2_mod"]["audio"]),
        },
        "project": sources["project"],
        "candidate_mappings": sources["candidate_mappings"]["summary"],
    }


def _audioSummary(audio: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in audio.items() if key != "duplicate_groups"}


if __name__ == "__main__":
    main()
