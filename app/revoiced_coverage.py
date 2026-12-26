"""Compare PST Revoiced entries with the project's English and Polish dialogue data."""

from __future__ import annotations

import unicodedata
from collections import defaultdict
from typing import Any

from scripts.build_dialogue_manifest import has_polish_text


def normalized_text(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKC", value or "").casefold()
    return "".join(character for character in normalized if character.isalnum())


def project_coverage(source_text: str, project_variants: list[dict[str, Any]]) -> str:
    if not project_variants:
        return "missing"
    source_key = normalized_text(source_text)
    matches = [normalized_text(item.get("english_text")) == source_key for item in project_variants]
    if all(matches):
        return "matched"
    if any(matches):
        return "mixed"
    return "text_differs"


def english_compatibility(source_text: str, game_text: str | None, coverage: str) -> str:
    source_matches_game = normalized_text(source_text) == normalized_text(game_text) if game_text else None
    if source_matches_game is None:
        return {
            "missing": "missing_project_entry_game_unknown",
            "matched": "project_matches_game_unknown",
            "mixed": "mixed_project_game_unknown",
            "text_differs": "project_differs_game_unknown",
        }.get(coverage, "game_text_unknown")
    if coverage == "missing":
        return "matches_game_missing_project_entry" if source_matches_game else "source_and_game_differ_missing_project_entry"
    if coverage == "matched":
        return "matches_game_and_project" if source_matches_game else "source_matches_project_game_differs"
    if coverage == "mixed":
        return "matches_game_mixed_project_variants" if source_matches_game else "source_matches_mixed_project_game_differs"
    return "matches_game_text_differs_project" if source_matches_game else "game_and_source_differ"


def build_coverage_report(
    revoiced_rows: list[dict[str, Any]],
    project_lines: list[dict[str, Any]],
    english_strings: list[str],
    polish_strings: list[str],
    dialogue_resources: dict[int, list[str]],
) -> dict[str, Any]:
    project_by_strref: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for line in project_lines:
        project_by_strref[int(line["strref"])].append(line)

    source_refs = {int(row["strref"]) for row in revoiced_rows}
    rows = [
        _revoiced_item(row, project_by_strref, english_strings, polish_strings, dialogue_resources)
        for row in revoiced_rows
    ]
    rows.extend(
        _project_only_item(strref, variants, english_strings)
        for strref, variants in project_by_strref.items()
        if strref not in source_refs
    )
    rows.sort(key=lambda item: (item["strref"], item["source"] != "revoiced"))
    summary = _summary(revoiced_rows, project_lines, project_by_strref, rows)
    return {"summary": summary, "items": rows}


def _revoiced_item(
    source: dict[str, Any],
    project_by_strref: dict[int, list[dict[str, Any]]],
    english_strings: list[str],
    polish_strings: list[str],
    dialogue_resources: dict[int, list[str]],
) -> dict[str, Any]:
    strref = int(source["strref"])
    project_variants = project_by_strref.get(strref, [])
    game_text = english_strings[strref] if strref < len(english_strings) else ""
    polish_text = polish_strings[strref] if strref < len(polish_strings) else ""
    coverage = project_coverage(str(source.get("english_text", "")), project_variants)
    refs = dialogue_resources.get(strref, [])
    scope = "dialogue" if refs else "read_aloud_candidate"
    return {
        "source": "revoiced",
        "strref": strref,
        "resref": source.get("resref"),
        "source_english_text": source.get("english_text", ""),
        "game_english_text": game_text,
        "matches_game_tlk": normalized_text(source.get("english_text")) == normalized_text(game_text) if game_text else None,
        "polish_text": polish_text,
        "scope": scope,
        "read_aloud_category": "unclassified" if scope == "read_aloud_candidate" else None,
        "dialog_resources": refs,
        "project_coverage": coverage,
        "english_compatibility": english_compatibility(str(source.get("english_text", "")), game_text, coverage),
        "polish_text_status": "available" if has_polish_text(polish_text) else "missing",
        "project_line_ids": [item.get("id") for item in project_variants],
        "project_variants": [
            {
                "id": item.get("id"),
                "speaker_id": item.get("speaker_id"),
                "english_text": item.get("english_text", ""),
                "polish_text": item.get("polish_text", ""),
            }
            for item in project_variants
        ],
    }


def _project_only_item(
    strref: int,
    variants: list[dict[str, Any]],
    english_strings: list[str],
) -> dict[str, Any]:
    first = variants[0]
    dialogue_refs = sorted({
        resource
        for line in variants
        for resource in line.get("game_dialog_resources", [])
    })
    return {
        "source": "project_only",
        "strref": strref,
        "resref": first.get("resref"),
        "source_english_text": "",
        "game_english_text": english_strings[strref] if strref < len(english_strings) else "",
        "matches_game_tlk": (
            normalized_text(first.get("english_text")) == normalized_text(english_strings[strref])
            if strref < len(english_strings) and english_strings[strref]
            else None
        ),
        "polish_text": first.get("polish_text", ""),
        "scope": "dialogue" if dialogue_refs else "unclassified",
        "read_aloud_category": None,
        "dialog_resources": dialogue_refs,
        "project_coverage": "project_only",
        "english_compatibility": "project_only",
        "polish_text_status": "available" if any(has_polish_text(str(line.get("polish_text", ""))) for line in variants) else "missing",
        "project_line_ids": [line.get("id") for line in variants],
        "project_variants": [
            {
                "id": line.get("id"),
                "speaker_id": line.get("speaker_id"),
                "english_text": line.get("english_text", ""),
                "polish_text": line.get("polish_text", ""),
            }
            for line in variants
        ],
    }


def _summary(
    revoiced_rows: list[dict[str, Any]],
    project_lines: list[dict[str, Any]],
    project_by_strref: dict[int, list[dict[str, Any]]],
    rows: list[dict[str, Any]],
) -> dict[str, int]:
    revoiced_refs = {int(row["strref"]) for row in revoiced_rows}
    project_refs = set(project_by_strref)
    revoiced_items = [item for item in rows if item["source"] == "revoiced"]
    shared = [item for item in revoiced_items if item["project_coverage"] != "missing"]
    source_only = [item for item in revoiced_items if item["project_coverage"] == "missing"]
    source_only_dialogue = [item for item in source_only if item["scope"] == "dialogue"]
    source_only_read_aloud = [item for item in source_only if item["scope"] == "read_aloud_candidate"]
    return {
        "revoiced_lines": len(revoiced_rows),
        "project_lines": len(project_lines),
        "shared_strrefs": len(revoiced_refs & project_refs),
        "revoiced_only_strrefs": len(revoiced_refs - project_refs),
        "project_only_strrefs": len(project_refs - revoiced_refs),
        "english_text_matches": sum(item["project_coverage"] == "matched" for item in shared),
        "english_text_differs": sum(item["project_coverage"] == "text_differs" for item in shared),
        "english_text_mixed": sum(item["project_coverage"] == "mixed" for item in shared),
        "source_matches_game_tlk": sum(item.get("matches_game_tlk") is True for item in revoiced_items),
        "source_differs_from_game_tlk": sum(item.get("matches_game_tlk") is False for item in revoiced_items),
        "source_only_dialogue_strrefs": len(source_only_dialogue),
        "source_only_dialogue_with_polish_text": sum(item["polish_text_status"] == "available" for item in source_only_dialogue),
        "source_only_read_aloud_candidates": len(source_only_read_aloud),
        "source_only_read_aloud_with_polish_text": sum(item["polish_text_status"] == "available" for item in source_only_read_aloud),
        "source_only_with_polish_text": sum(
            item["project_coverage"] == "missing" and item["polish_text_status"] == "available"
            for item in revoiced_items
        ),
    }
