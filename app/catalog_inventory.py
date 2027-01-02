"""Read-only inventory of game and mod sources for the Sigil catalogue."""

from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import tempfile
import tomllib
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
from typing import Any

from app.game_voice_mapping import CRE, CRE_FILE, DLG, DLG_FILE, _archive_names, _entries
from app.revoiced_coverage import normalized_text
from app.player_responses import dialogue_choices
from app.sigil_sources import (
    areaExamineContexts,
    areaActorContexts,
    bcsJournalContexts,
    dialogueJournalContexts,
    itemDescriptionContexts,
    gameNpcRoster,
    spellDescriptionContexts,
    uiMenuCharacterHelpContexts,
    uiReferenceContexts,
)
from app.sigil_runtime_catalog import load_runtime_catalog
from scripts.build_dialogue_manifest import (
    configured_path,
    display_name,
    has_polish_text,
    load_dialog_resources,
    load_config,
    index_dlg_resources,
    load_speaker_groups,
    parse_tra,
    read_bif_name,
    read_tlk,
    write_text_atomically,
)


INVENTORY_SCHEMA_VERSION = 1
ENGLISH_LANGUAGE = "en_US"
BIOGRAPHY_STRREFS = {
    38787: "Nameless One",
    39423: "Morte",
    39424: "Annah",
    39425: "Dak'kon",
    39426: "Fall-From-Grace",
    39427: "Ignus",
    39428: "Nordom",
    39429: "Vhailor",
}
VERIFIED_UNLINKED_ITEM_NAME_STRREFS = {30}
_NON_GAME_DIALOGUE_RESOURCES = frozenset({"DTEST", "ROBTEST"})
_NON_SPEECH_NAME_EXCLUSIONS = frozenset({
    "yes", "no", "okay", "ok", "hello", "hi", "hey", "goodbye", "farewell", "leave",
    "enough", "please", "thanks", "thank you", "sorry", "huh", "what", "who", "why",
    "how", "stop", "wait", "run", "help", "silence", "right", "well", "indeed", "maybe",
})
_ITEM_DESCRIPTION_TERMS = re.compile(
    r"\b(?:hammer|sledgehammer|lockpick|lockpicks|dagger|stiletto|pendant|amulet|potion|"
    r"bandages|bracelet|lens of|sword|axe|mace|wand|shield|scroll|boots|gloves|ring|cheese|"
    r"leather straps?|straps?|copper piece|coin|receipt|quill pen|loan documents?|document|entropic blade|dread bond)\b",
    re.IGNORECASE,
)
_TRANSLATABLE_CATEGORIES = frozenset({
    "npc_dialogue", "player_response", "item_description", "spell", "journal", "quest", "examine",
    "biography", "bestiary", "character_help", "ui_reference", "unclassified", "mod_only", "en2_only", "other",
})


def _readConfig(configPath: Path | None) -> tuple[dict[str, Any], Path]:
    if configPath is None:
        return load_config()
    resolvedPath = configPath.expanduser().resolve()
    with resolvedPath.open("rb") as handle:
        return tomllib.load(handle), resolvedPath.parent


def _resolveSourcePaths(config: dict[str, Any], configDir: Path) -> dict[str, Any]:
    gameRoot = configured_path(config, "game", "root", configDir, "../game")
    language = str(config.get("game", {}).get("language", "pl_PL"))
    englishRoot = configured_path(config, "source_mod", "english_root", configDir, "../EN")
    en2Root = configured_path(config, "source_mod", "revoiced_root", configDir, "../EN2/PST_Revoiced")
    return {
        "gameRoot": gameRoot,
        "englishTlk": gameRoot / "lang" / ENGLISH_LANGUAGE / "dialog.tlk",
        "gameKey": gameRoot / "chitin.key",
        "projectTlk": gameRoot / "lang" / language / "dialog.tlk",
        "enModRoot": englishRoot / "PST_AI_Voices",
        "enTraRoot": englishRoot / "PST_AI_Voices" / "tra" / ENGLISH_LANGUAGE,
        "enTp2": englishRoot / "setup-PST_AI_Voices.tp2",
        "en2Root": en2Root,
        "en2Tra": en2Root / "tra" / "voices.tra",
        "manifest": configured_path(config, "paths", "manifest", configDir, "../manifests/generated/dialogues.json"),
        "runtimeCatalog": configured_path(config, "paths", "sigil_runtime_catalog", configDir, "../manifests/generated/sigil-runtime-catalog.json"),
        "generatedRoot": configured_path(config, "paths", "generated_audio", configDir, "../generated/audio"),
        "language": language,
    }


def _validateSourcePaths(paths: dict[str, Any]) -> None:
    requiredFiles = {
        "game English TLK": paths["englishTlk"],
        "project language TLK": paths["projectTlk"],
        "game KEY index": paths["gameKey"],
        "game CRE archive": paths["gameRoot"] / CRE_FILE,
        "EN TP2": paths["enTp2"],
        "EN2 voices TRA": paths["en2Tra"],
        "dialogue manifest": paths["manifest"],
    }
    missing = [label for label, path in requiredFiles.items() if not path.is_file()] + (
        [] if paths["enTraRoot"].is_dir() else ["EN voice TRA directory"]
    )
    if missing:
        raise FileNotFoundError("Brak wymaganych źródeł katalogu: " + ", ".join(missing))


def _fileFingerprint(path: Path) -> dict[str, Any]:
    metadata = path.stat()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"sha256": digest, "size_bytes": metadata.st_size}


def _collectionFingerprint(paths: list[Path]) -> dict[str, Any]:
    digestInput = b"".join(
        path.name.casefold().encode("utf-8") + b"\0"
        + bytes.fromhex(_fileFingerprint(path)["sha256"]) + b"\0"
        for path in paths
    )
    return {"files": len(paths), "sha256": hashlib.sha256(digestInput).hexdigest()}


def _relativeAudioPath(path: Path, audioRoot: Path) -> str:
    return path.relative_to(audioRoot).as_posix().casefold()


def _audioCandidateSignature(path: Path) -> tuple[int, bytes]:
    size = path.stat().st_size
    with path.open("rb") as handle:
        first = handle.read(4096)
        if size > 4096:
            handle.seek(max(0, size - 4096))
        last = handle.read(4096)
    return size, hashlib.sha256(first + last).digest()


def _audioInventory(audioRoot: Path, expectedPaths: set[str]) -> dict[str, Any]:
    files = sorted(
        (path for path in audioRoot.rglob("*") if path.is_file()),
        key=lambda item: item.as_posix().casefold(),
    ) if audioRoot.is_dir() else []
    actualPaths = {_relativeAudioPath(path, audioRoot) for path in files}
    duplicateGroups, duplicateFileCount = _duplicateAudioGroups(files, audioRoot)
    return {
        "files": len(files),
        "expected_paths": len(expectedPaths),
        "expected_paths_found": len(expectedPaths & actualPaths),
        "expected_paths_missing": len(expectedPaths - actualPaths),
        "files_without_matching_source": len(actualPaths - expectedPaths),
        "identical_content_groups": len(duplicateGroups),
        "duplicate_files_by_sha256": duplicateFileCount,
        "duplicate_groups": duplicateGroups,
        "metadata_fingerprint": _directoryMetadataFingerprint(files, audioRoot),
    }


def _duplicateAudioGroups(files: list[Path], audioRoot: Path) -> tuple[list[dict[str, Any]], int]:
    sizeGroups = (
        list(group)
        for _, group in groupby(sorted(files, key=lambda path: path.stat().st_size), key=lambda path: path.stat().st_size)
    )
    candidateGroups = [
        [path for _, path in group]
        for sameSizePaths in sizeGroups if len(sameSizePaths) > 1
        for _, group in groupby(
            sorted(
                ((_audioCandidateSignature(path), path) for path in sameSizePaths),
                key=lambda item: (item[0], item[1].as_posix().casefold()),
            ),
            key=lambda item: item[0],
        )
    ]
    exactGroups = [
        {contentHash: [path for _, path in group] for contentHash, group in groupby(
            sorted(
                ((hashlib.sha256(path.read_bytes()).hexdigest(), path) for path in candidatePaths),
                key=lambda item: (item[0], item[1].as_posix().casefold()),
            ),
            key=lambda item: item[0],
        )}
        for candidatePaths in candidateGroups if len(candidatePaths) > 1
    ]
    duplicatePathsByHash = {
        contentHash: duplicatePaths
        for groups in exactGroups
        for contentHash, duplicatePaths in groups.items()
        if len(duplicatePaths) > 1
    }
    duplicateGroups = [
        {"sha256": contentHash, "paths": sorted(_relativeAudioPath(path, audioRoot) for path in duplicatePaths)}
        for contentHash, duplicatePaths in duplicatePathsByHash.items()
    ]
    duplicateFileCount = sum(len(duplicatePaths) - 1 for duplicatePaths in duplicatePathsByHash.values())
    return duplicateGroups, duplicateFileCount


def _directoryMetadataFingerprint(paths: list[Path], root: Path) -> str:
    digestInput = b"".join(
        _relativeAudioPath(path, root).encode("utf-8") + b"\0"
        + str(path.stat().st_size).encode("ascii") + b"\0"
        + str(path.stat().st_mtime_ns).encode("ascii") + b"\0"
        for path in paths
    )
    return hashlib.sha256(digestInput).hexdigest()


def _sourceCounts(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = Counter(int(row["strref"]) for row in rows)
    return {
        "unique": len(counts),
        "repeated_strrefs": sum(count > 1 for count in counts.values()),
        "extra_rows": sum(count - 1 for count in counts.values() if count > 1),
    }


def _expectedEnAudioPaths(rows: list[dict[str, Any]], groupByFile: dict[str, str]) -> set[str]:
    return {
        f"{groupId}/{row['resref']}.wav".casefold()
        for row in rows
        if row.get("resref")
        and (groupId := groupByFile.get(str(row.get("tra_file", "")).casefold()))
    }


def _expectedEn2AudioPaths(rows: list[dict[str, Any]]) -> set[str]:
    return {f"{row['resref']}.wav".casefold() for row in rows if row.get("resref")}


def _gameTextIndex(englishStrings: list[str]) -> dict[str, list[int]]:
    keyedRefs = sorted(
        [(normalized_text(text), strref) for strref, text in enumerate(englishStrings)
         if len(normalized_text(text)) >= 5],
        key=lambda item: (item[0], item[1]),
    )
    return {
        textKey: [strref for _, strref in groupedRefs]
        for textKey, groupedRefs in groupby(keyedRefs, key=lambda item: item[0])
    }


def _loadEnRows(traPaths: list[Path], audioRoot: Path, groupByFile: dict[str, str]) -> list[dict[str, Any]]:
    return [
        {
            **row,
            "tra_file": traPath.name,
            "speaker_id": traPath.stem.removesuffix("_voices").lower(),
            "group_id": groupByFile.get(traPath.name.casefold()),
            "source_audio": _enAudioReference(row, audioRoot, groupByFile.get(traPath.name.casefold())),
        }
        for traPath in traPaths
        for row in parse_tra(traPath)
    ]


def _enAudioReference(row: dict[str, Any], audioRoot: Path, groupId: str | None) -> dict[str, Any]:
    resref = row.get("resref")
    audioPath = f"{groupId}/{resref}.WAV" if groupId and resref else None
    return {
        "relative_path": audioPath,
        "exists": bool(audioPath and (audioRoot / audioPath).is_file()),
    }


def _loadEn2Rows(traPath: Path, audioRoot: Path) -> list[dict[str, Any]]:
    return [
        {
            **row,
            "source_audio": _en2AudioReference(row, audioRoot),
        }
        for row in parse_tra(traPath)
    ]


def _en2AudioReference(row: dict[str, Any], audioRoot: Path) -> dict[str, Any]:
    resref = row.get("resref")
    audioPath = f"{resref}.WAV" if resref else None
    return {
        "relative_path": audioPath,
        "exists": bool(audioPath and (audioRoot / audioPath).is_file()),
    }


def _en2ReadAloudAudioIndex(audioRoot: Path) -> dict[int, str]:
    audioByStrref: dict[int, str] = {}
    try:
        with os.scandir(audioRoot) as entries:
            for entry in entries:
                match = re.fullmatch(r"VT(\d+)\.WAV", entry.name, re.IGNORECASE)
                if match is None or not entry.is_file(follow_symlinks=False):
                    continue
                audioByStrref[int(match.group(1))] = entry.name
    except OSError:
        return {}
    return audioByStrref


def _projectAudioIndex(manifest: dict[str, Any], generatedRoot: Path) -> tuple[dict[int, list[str]], dict[str, str]]:
    rows = manifest.get("lines", [])
    lineIdsByStrref = {
        strref: [str(row.get("id") or "") for row in groupedRows]
        for strref, groupedRows in groupby(sorted(rows, key=lambda row: int(row["strref"])), key=lambda row: int(row["strref"]))
    }
    activeByLineId = {
        str(row.get("id") or ""): _hasActiveAudio(
            generatedRoot / str(row.get("group_id") or "") / str(row.get("speaker_id") or "") / f"{str(row.get('id') or '')}.json"
        )
        for row in rows
    }
    return lineIdsByStrref, activeByLineId


def _hasActiveAudio(metadataPath: Path) -> str:
    if not metadataPath.is_file():
        return "metadata_missing"
    try:
        metadata = json.loads(metadataPath.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "metadata_invalid"
    if not isinstance(metadata, dict):
        return "metadata_invalid"
    audioStorage = metadata.get("audio_storage", {})
    activeFile = audioStorage.get("active_file") if isinstance(audioStorage, dict) else None
    if not isinstance(activeFile, str) or not activeFile:
        return "active_audio_missing"
    return "active" if (metadataPath.parent / activeFile).is_file() else "active_audio_missing"


def _candidateMappings(
    source: str,
    rows: list[dict[str, Any]],
    englishStrings: list[str],
    lineIdsByStrref: dict[int, list[str]],
    activeByLineId: dict[str, str],
    projectTextIndex: dict[str, list[dict[str, Any]]],
    otherModTextIndex: dict[str, list[dict[str, Any]]],
    gameTextIndex: dict[str, list[int]],
    gameDialogueResources: dict[int, list[str]],
    gamePlayerResponses: dict[int, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    return [
        _candidateMapping(
            source, row, englishStrings, lineIdsByStrref, activeByLineId,
            projectTextIndex, otherModTextIndex, gameTextIndex, gameDialogueResources, gamePlayerResponses,
        )
        for row in rows
    ]


def _candidateMapping(
    source: str,
    row: dict[str, Any],
    englishStrings: list[str],
    lineIdsByStrref: dict[int, list[str]],
    activeByLineId: dict[str, str],
    projectTextIndex: dict[str, list[dict[str, Any]]],
    otherModTextIndex: dict[str, list[dict[str, Any]]],
    gameTextIndex: dict[str, list[int]],
    gameDialogueResources: dict[int, list[str]],
    gamePlayerResponses: dict[int, list[dict[str, Any]]],
) -> dict[str, Any]:
    strref = int(row["strref"])
    lineIds = lineIdsByStrref.get(strref, [])
    textKey = normalized_text(str(row.get("english_text", "")))
    textCandidates = _mappingTextCandidates(
        strref, textKey, projectTextIndex, otherModTextIndex, gameTextIndex,
    )
    gameTextMatches = (
        strref < len(englishStrings)
        and bool(textKey)
        and textKey == normalized_text(englishStrings[strref])
    )
    return {
        "source": source,
        "strref": strref,
        "resref": row.get("resref"),
        "speaker_id": row.get("speaker_id"),
        "source_audio": row.get("source_audio", {}),
        "game_dialog_resources": gameDialogueResources.get(strref, []),
        "game_player_response_contexts": gamePlayerResponses.get(strref, []),
        "match_kind": "same_strref" if lineIds else "text_only" if textCandidates["project"] else "no_project_strref",
        "game_english_text_matches": gameTextMatches,
        "project_line_ids": lineIds,
        "polish_audio_line_ids": [lineId for lineId in lineIds if activeByLineId.get(lineId) == "active"],
        "text_candidate_project_refs": sorted({int(item["strref"]) for item in textCandidates["project"]}),
        "text_candidate_project_line_ids": sorted({str(item["id"]) for item in textCandidates["project"]}),
        "text_candidate_project_audio_line_ids": sorted({
            str(item["id"]) for item in textCandidates["project"]
            if activeByLineId.get(str(item["id"])) == "active"
        }),
        "text_candidate_other_mod_refs": sorted({int(item["strref"]) for item in textCandidates["other_mod"]}),
        "text_candidate_game_ref_count": len(textCandidates["game"]),
        "text_candidate_game_refs": textCandidates["game"][:100],
    }


def _mappingTextCandidates(
    strref: int,
    textKey: str,
    projectTextIndex: dict[str, list[dict[str, Any]]],
    otherModTextIndex: dict[str, list[dict[str, Any]]],
    gameTextIndex: dict[str, list[int]],
) -> dict[str, list[Any]]:
    return {
        "project": [item for item in projectTextIndex.get(textKey, []) if int(item["strref"]) != strref],
        "other_mod": [item for item in otherModTextIndex.get(textKey, []) if int(item["strref"]) != strref],
        "game": [candidateRef for candidateRef in gameTextIndex.get(textKey, []) if candidateRef != strref],
    } if textKey else {"project": [], "other_mod": [], "game": []}


def _summaryMappings(mappings: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "entries": len(mappings),
        "same_strref_candidates": sum(item["match_kind"] == "same_strref" for item in mappings),
        "text_only_candidates": sum(item["match_kind"] == "text_only" for item in mappings),
        "same_strref_with_polish_audio": sum(bool(item["polish_audio_line_ids"]) for item in mappings),
        "text_candidates_with_polish_audio": sum(bool(item["text_candidate_project_audio_line_ids"]) for item in mappings),
        "other_mod_text_candidate_entries": sum(bool(item["text_candidate_other_mod_refs"]) for item in mappings),
        "game_text_candidate_entries": sum(item["text_candidate_game_ref_count"] > 0 for item in mappings),
        "game_english_text_matches": sum(item["game_english_text_matches"] for item in mappings),
        "no_project_strref": sum(item["match_kind"] == "no_project_strref" for item in mappings),
    }


def _textCandidateIndex(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    keyedRows = sorted(
        [(normalized_text(str(row.get("english_text", ""))), row)
        for row in rows
        if normalized_text(str(row.get("english_text", "")))],
        key=lambda item: (item[0], str(item[1].get("id", item[1].get("strref", "")))),
    )
    return {
        textKey: [row for _, row in groupedRows]
        for textKey, groupedRows in groupby(keyedRows, key=lambda item: item[0])
    }


def _buildSourceData(paths: dict[str, Any]) -> dict[str, Any]:
    englishStrings = read_tlk(paths["englishTlk"])
    projectStrings = read_tlk(paths["projectTlk"])
    gameDialogueResources = load_dialog_resources(paths["gameRoot"])
    gameJournalContexts = dialogueJournalContexts(paths["gameRoot"])
    for strref, contexts in bcsJournalContexts(paths["gameRoot"]).items():
        gameJournalContexts.setdefault(strref, []).extend(contexts)
    gameExamineContexts = areaExamineContexts(paths["gameRoot"])
    gameAreaActorContexts = areaActorContexts(paths["gameRoot"])
    gamePlayerResponses = _gamePlayerResponseContexts(paths["gameRoot"])
    gameItemDescriptions = itemDescriptionContexts(paths["gameRoot"])
    gameSpellDescriptions = spellDescriptionContexts(paths["gameRoot"])
    gameUiReferences = uiReferenceContexts(paths["gameRoot"])
    gameBiographyContexts = biographyContexts(englishStrings, projectStrings)
    gameNpcs = gameNpcRoster(paths["gameRoot"], projectStrings, paths["language"])
    runtimeCatalog = load_runtime_catalog(paths["runtimeCatalog"], paths["gameRoot"])
    gameRuntimeQuestContexts, gameRuntimeBestiaryContexts = runtimeCatalogContexts(runtimeCatalog)
    gameCharacterHelpContexts = mergeCharacterHelpContexts(
        uiMenuCharacterHelpContexts(paths["gameRoot"]), runtimeCharacterHelpContexts(runtimeCatalog),
    )
    gameNpcActorRefs = _gameNpcActorRefs(paths["gameRoot"])
    enTraPaths = sorted(paths["enTraRoot"].glob("*_voices.tra"))
    groupByFile = load_speaker_groups(paths["enTp2"])
    enRows = _loadEnRows(enTraPaths, paths["enModRoot"] / "audio", groupByFile)
    en2Rows = _loadEn2Rows(paths["en2Tra"], paths["en2Root"] / "audio")
    en2ReadAloudAudio = _en2ReadAloudAudioIndex(paths["en2Root"] / "audio")
    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    return {
        "englishStrings": englishStrings,
        "projectStrings": projectStrings,
        "gameDialogueResources": gameDialogueResources,
        "gameJournalContexts": gameJournalContexts,
        "gameExamineContexts": gameExamineContexts,
        "gameAreaActorContexts": gameAreaActorContexts,
        "gamePlayerResponses": gamePlayerResponses,
        "gameItemDescriptions": gameItemDescriptions,
        "gameSpellDescriptions": gameSpellDescriptions,
        "gameUiReferences": gameUiReferences,
        "gameBiographyContexts": gameBiographyContexts,
        "gameNpcs": gameNpcs,
        "gameRuntimeQuestContexts": gameRuntimeQuestContexts,
        "gameRuntimeBestiaryContexts": gameRuntimeBestiaryContexts,
        "gameCharacterHelpContexts": gameCharacterHelpContexts,
        "runtimeCatalog": runtimeCatalog,
        "gameNpcActorRefs": gameNpcActorRefs,
        "gameTextIndex": _gameTextIndex(englishStrings),
        "enTraPaths": enTraPaths,
        "enRows": enRows,
        "en2Rows": en2Rows,
        "en2ReadAloudAudio": en2ReadAloudAudio,
        "manifest": manifest,
    }


def buildCatalogInventory(configPath: Path | None = None) -> dict[str, Any]:
    """Return source counts and candidate mappings without changing project data."""
    inventory, _ = buildCatalogArtifacts(configPath)
    return inventory


def buildCatalogArtifacts(configPath: Path | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build the private text catalogue and its source-audit report."""
    config, configDir = _readConfig(configPath)
    paths = _resolveSourcePaths(config, configDir)
    _validateSourcePaths(paths)
    data = _buildSourceData(paths)
    return _assembleInventory(paths, data), _assembleGameCatalog(paths, data)


def resolveCatalogAudioPath(source: str, relativePath: str, configPath: Path | None = None) -> Path:
    if source not in {"en", "en2"} or not relativePath or len(relativePath) > 512:
        raise ValueError("Nieprawidłowe źródło lub ścieżka audio katalogu.")
    config, configDir = _readConfig(configPath)
    paths = _resolveSourcePaths(config, configDir)
    root = (paths["enModRoot"] if source == "en" else paths["en2Root"]) / "audio"
    relative = Path(relativePath)
    if relative.is_absolute() or relative.drive or ".." in relative.parts:
        raise ValueError("Ścieżka audio wychodzi poza katalog źródłowy.")
    resolvedRoot = root.resolve()
    resolvedAudio = (resolvedRoot / relative).resolve()
    if resolvedAudio.suffix.lower() not in {".wav", ".ogg", ".flac"}:
        raise ValueError("Nieobsługiwany format pliku audio źródłowego.")
    try:
        resolvedAudio.relative_to(resolvedRoot)
    except ValueError as error:
        raise ValueError("Ścieżka audio wychodzi poza katalog źródłowy.") from error
    if not resolvedAudio.is_file():
        raise FileNotFoundError("Nie znaleziono pliku audio źródłowego.")
    return resolvedAudio


def _assembleInventory(paths: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    englishStrings = data["englishStrings"]
    projectStrings = data["projectStrings"]
    enRows = data["enRows"]
    en2Rows = data["en2Rows"]
    manifest = data["manifest"]
    enRefs = {int(row["strref"]) for row in enRows}
    en2Refs = {int(row["strref"]) for row in en2Rows}
    lineIdsByStrref, activeByLineId = _projectAudioIndex(manifest, paths["generatedRoot"])
    projectTextIndex = _textCandidateIndex(manifest.get("lines", []))
    enTextIndex = _textCandidateIndex(enRows)
    en2TextIndex = _textCandidateIndex(en2Rows)
    enMappings = _candidateMappings(
        "en", enRows, englishStrings, lineIdsByStrref, activeByLineId,
        projectTextIndex, en2TextIndex, data["gameTextIndex"],
        data["gameDialogueResources"], data["gamePlayerResponses"],
    )
    en2Mappings = _candidateMappings(
        "en2", en2Rows, englishStrings, lineIdsByStrref, activeByLineId,
        projectTextIndex, enTextIndex, data["gameTextIndex"],
        data["gameDialogueResources"], data["gamePlayerResponses"],
    )
    return _inventoryReport(paths, data, enRefs, en2Refs, enMappings, en2Mappings)


def _inventoryReport(
    paths: dict[str, Any],
    data: dict[str, Any],
    enRefs: set[int],
    en2Refs: set[int],
    enMappings: list[dict[str, Any]],
    en2Mappings: list[dict[str, Any]],
) -> dict[str, Any]:
    fingerprints = _sourceFingerprints(paths, data["enTraPaths"])
    return {
        "schema_version": INVENTORY_SCHEMA_VERSION,
        "sources": {
            "game_languages": _gameLanguageSummary(paths, data, fingerprints),
            "game_dialogue_contexts": _gameDialogueSummary(
                data["gameDialogueResources"], data["gamePlayerResponses"], data["gameNpcActorRefs"],
            ),
            "en_mod": _enModSummary(paths, data),
            "en2_mod": _en2Summary(paths, data, enRefs, en2Refs),
            "project": _projectSummary(paths, data),
            "candidate_mappings": {
                "summary": {"en": _summaryMappings(enMappings), "en2": _summaryMappings(en2Mappings)},
                "items": [*enMappings, *en2Mappings],
            },
            "source_fingerprints": fingerprints,
        },
    }


def _assembleGameCatalog(paths: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    fingerprints = _sourceFingerprints(paths, data["enTraPaths"])
    gameVersion = fingerprints["game_english_tlk"]["sha256"][:16]
    manifestLinesByStrref = _groupRowsByStrref(data["manifest"].get("lines", []))
    enRowsByStrref = _groupRowsByStrref(data["enRows"])
    en2RowsByStrref = _groupRowsByStrref(data["en2Rows"])
    gameNpcs = data.get("gameNpcs", [])
    npcCandidatesByDlg: dict[str, list[dict[str, Any]]] = {}
    for npc in gameNpcs:
        dlg = str(npc.get("dialog_resref", "")).upper()
        if dlg:
            npcCandidatesByDlg.setdefault(dlg, []).append({
                "id": npc["id"], "cre_resref": npc["cre_resref"], "name": npc.get("name", ""),
            })
    for dlg, actorContexts in data.get("gameAreaActorContexts", {}).items():
        if dlg.startswith("CRE:"):
            continue
        for actor in actorContexts:
            creatureResref = str(actor.get("cre_resref", "")).upper()
            npc = next((candidate for candidate in gameNpcs if candidate["cre_resref"] == creatureResref), None)
            if npc:
                candidate = {"id": npc["id"], "cre_resref": creatureResref, "name": npc.get("name", "")}
                existing = npcCandidatesByDlg.setdefault(dlg.upper(), [])
                if all(row.get("id") != candidate["id"] for row in existing):
                    existing.append(candidate)
    catalogData = {
        **data,
        "npcCandidatesByDlg": npcCandidatesByDlg,
        "gameNpcNameContexts": gameNpcNameContexts(gameNpcs, data["englishStrings"], data["projectStrings"]),
    }
    gameTlkEntries = max(len(data["englishStrings"]), len(data["projectStrings"]))
    items = [_gameCatalogItem(
        strref, gameVersion, paths, catalogData, manifestLinesByStrref,
        enRowsByStrref, en2RowsByStrref,
    ) for strref in range(gameTlkEntries)]
    modOnlyRefs = sorted((set(enRowsByStrref) | set(en2RowsByStrref)) - set(range(gameTlkEntries)))
    items.extend(_gameCatalogItem(
        strref, gameVersion, paths, catalogData, manifestLinesByStrref,
        enRowsByStrref, en2RowsByStrref,
    ) for strref in modOnlyRefs)
    _classifyDuplicateItemNames(items)
    _classifyUnclassifiedByText(items)
    manifestLinesById = {
        str(row.get("id")): row for row in data["manifest"].get("lines", [])
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    summary = _gameCatalogSummary(items, manifestLinesById)
    summary["game_tlk_entries"] = gameTlkEntries
    summary["mod_only_strrefs"] = len(modOnlyRefs)
    summary["en2_only_strrefs"] = sum(strref not in enRowsByStrref for strref in modOnlyRefs)
    linkedDlgResrefs = {
        str(context).upper()
        for item in items
        for context in item["contexts"]["npc_dialogues"]
    }
    linkedNpcs = [npc for npc in gameNpcs if str(npc.get("dialog_resref", "")).upper() in linkedDlgResrefs]
    strrefsByDlg: dict[str, set[int]] = {}
    for item in items:
        if not _gameCatalogItemHasUsableText(item):
            continue
        for dlg in item["contexts"]["npc_dialogues"]:
            strrefsByDlg.setdefault(str(dlg).upper(), set()).add(int(item["strref"]))
    gameNpcsWithCounts = [
        npc | {"linked_dialogue_strref_count": len(strrefsByDlg.get(str(npc.get("dialog_resref", "")).upper(), set()))}
        for npc in gameNpcs
    ]
    summary.update({
        "game_npc_cre_records": len(gameNpcs),
        "game_npc_unique_dialogue_resources": len({npc.get("dialog_resref") for npc in gameNpcs if npc.get("dialog_resref")}),
        "game_npc_linked_cre_records": len(linkedNpcs),
        "game_npc_ambiguous_dialogue_resources": sum(
            len(candidates) > 1 for dlg, candidates in npcCandidatesByDlg.items() if dlg in linkedDlgResrefs
        ),
        "game_npc_dialogue_strrefs_with_candidates": sum(
            _gameCatalogItemHasUsableText(item) and bool(item["contexts"].get("npc_owner_candidates"))
            for item in items
        ),
    })
    runtimeCatalog = data.get("runtimeCatalog")
    runtimeQuests = runtimeCatalog.get("quests", []) if isinstance(runtimeCatalog, dict) else []
    runtimeBestiary = runtimeCatalog.get("bestiary", []) if isinstance(runtimeCatalog, dict) else []
    runtimeCharacterHelp = runtimeCatalog.get("character_help", []) if isinstance(runtimeCatalog, dict) else []
    uiMenuCharacterHelp = {
        strref for strref, rows in data.get("gameCharacterHelpContexts", {}).items()
        if any(row.get("source") == "UI.MENU" for row in rows)
    }
    summary.update({
        "runtime_catalog_imported": isinstance(runtimeCatalog, dict),
        "runtime_quest_records": len(runtimeQuests),
        "runtime_quest_entry_count": sum(len(quest.get("entries", [])) for quest in runtimeQuests),
        "runtime_bestiary_records": len(runtimeBestiary),
        "runtime_bestiary_description_count": sum(len(creature.get("descriptions", [])) for creature in runtimeBestiary),
        "runtime_character_help_entry_count": len(runtimeCharacterHelp),
        "ui_menu_character_help_strrefs": len(uiMenuCharacterHelp),
        "are_actor_dialogue_links": sum(
            len(rows) for key, rows in data.get("gameAreaActorContexts", {}).items() if not key.startswith("CRE:")
        ),
        "are_actor_cre_placements": sum(
            len(rows) for key, rows in data.get("gameAreaActorContexts", {}).items() if key.startswith("CRE:")
        ),
    })
    return {
        "schema_version": 1,
        "game_version_fingerprint": gameVersion,
        "project_language": paths["language"],
        "source_fingerprints": fingerprints,
        "summary": summary,
        "game_npcs": gameNpcsWithCounts,
        "items": items,
    }


def _classifyDuplicateItemNames(items: list[dict[str, Any]]) -> None:
    itemNameRefs: dict[str, list[int]] = {}
    for item in items:
        if item.get("categories") != ["item"]:
            continue
        textKey = normalized_text(str(item.get("english_game_text", "")))
        if textKey and textKey != "no text":
            itemNameRefs.setdefault(textKey, []).append(int(item["strref"]))

    for item in items:
        if item.get("categories") != ["unclassified"]:
            continue
        strref = int(item.get("strref", -1))
        textKey = normalized_text(str(item.get("english_game_text", "")))
        matchingRefs = itemNameRefs.get(textKey, [])
        if strref in VERIFIED_UNLINKED_ITEM_NAME_STRREFS:
            matchingRefs = [*matchingRefs, strref]
        if not matchingRefs:
            continue
        item["categories"] = ["item"]
        contexts = item.setdefault("contexts", {})
        contexts["item_name_text_matches"] = sorted(set(matchingRefs))


def _classifyUnclassifiedByText(items: list[dict[str, Any]]) -> None:
    for item in items:
        categories = item.get("categories", [])
        if "unclassified" in categories and len(categories) > 1:
            item["categories"] = [category for category in categories if category != "unclassified"]
    eligibleCategories = {
        "npc_dialogue", "player_response", "item_description", "spell", "journal", "quest", "bestiary",
        "examine", "biography", "character_help",
    }
    textIndex: dict[str, dict[str, set[Any]]] = defaultdict(lambda: {"categories": set(), "strrefs": set()})
    for candidate in items:
        categories = set(candidate.get("categories", [])) & eligibleCategories
        if not categories:
            continue
        strref = int(candidate.get("strref", -1))
        for field in ("english_game_text", "project_language_game_text"):
            text = str(candidate.get(field) or "")
            if field == "project_language_game_text" and not has_polish_text(text):
                continue
            textKey = normalized_text(text)
            if not textKey:
                continue
            textIndex[textKey]["categories"].update(categories)
            textIndex[textKey]["strrefs"].add(strref)

    for item in items:
        if item.get("categories") != ["unclassified"]:
            continue
        keys = {
            normalized_text(str(item.get(field) or ""))
            for field in ("english_game_text", "project_language_game_text")
            if field == "english_game_text" or has_polish_text(str(item.get(field) or ""))
        }
        keys.discard("")
        categories = set().union(*(textIndex[key]["categories"] for key in keys if key in textIndex))
        matchingRefs = set().union(*(textIndex[key]["strrefs"] for key in keys if key in textIndex))
        english = str(item.get("english_game_text") or "")
        polish = str(item.get("project_language_game_text") or "")
        contexts = item.get("contexts", {})
        unownedDialogue = bool(contexts.get("npc_dialogues")) and not contexts.get("npc_owner_candidates") and not contexts.get("area_actor_contexts")
        inferredCategory = (
            "item_description" if _looksLikeItemDescription(english, polish) else
            "bestiary" if _looksLikeBestiaryEntry(english, polish) else
            "ui_reference" if _looksLikeUiLabel(english, polish) else
            "character_name" if _looksLikeNonSpeechName(english, polish) and not unownedDialogue else ""
        )
        if inferredCategory:
            item["categories"] = [inferredCategory]
            item.setdefault("contexts", {})["text_classification"] = {"kind": "text_shape_inference"}
        elif len(categories) == 1 and 0 < len(matchingRefs) <= 4:
            matchedCategory = next(iter(categories))
            if matchedCategory != "quest":
                item["categories"] = [matchedCategory]
                item.setdefault("contexts", {})["text_classification"] = {
                    "kind": "exact_text_match", "strrefs": sorted(matchingRefs),
                }
        elif item.get("text_status") == "project_text_missing_or_placeholder":
            item["categories"] = ["missing_polish"]
            item.setdefault("contexts", {})["text_classification"] = {"kind": "missing_polish_game_text"}
    for item in items:
        categories = item.get("categories", [])
        if (
            item.get("text_status") == "project_text_missing_or_placeholder"
            and _TRANSLATABLE_CATEGORIES.intersection(categories)
            and "missing_polish" not in categories
        ):
            item["categories"] = [*categories, "missing_polish"]


def gameNpcNameContexts(
    gameNpcs: list[dict[str, Any]], englishStrings: list[str], projectStrings: list[str],
) -> dict[int, list[dict[str, str]]]:
    contexts: dict[int, list[dict[str, str]]] = {}
    for npc in gameNpcs:
        try:
            strref = int(npc.get("name_strref", -1))
        except (TypeError, ValueError):
            continue
        if strref <= 0 or strref >= 0xFFFFFF or strref >= max(len(englishStrings), len(projectStrings)):
            continue
        englishText = englishStrings[strref] if strref < len(englishStrings) else ""
        projectText = projectStrings[strref] if strref < len(projectStrings) else ""
        if not englishText.strip() and not projectText.strip():
            continue
        context = {
            "cre_resref": str(npc.get("cre_resref", "")).upper(),
            "character_name": englishText.strip() or projectText.strip(),
            "dialog_resref": str(npc.get("dialog_resref", "")).upper(),
        }
        existing = contexts.get(strref, [])
        if context not in existing:
            contexts[strref] = [*existing, context]
    return contexts


def _groupRowsByStrref(rows: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    sortedRows = sorted(rows, key=lambda row: int(row["strref"]))
    return {
        strref: list(groupedRows)
        for strref, groupedRows in groupby(sortedRows, key=lambda row: int(row["strref"]))
    }


def _gameCatalogItem(
    strref: int,
    gameVersion: str,
    paths: dict[str, Any],
    data: dict[str, Any],
    manifestLinesByStrref: dict[int, list[dict[str, Any]]],
    enRowsByStrref: dict[int, list[dict[str, Any]]],
    en2RowsByStrref: dict[int, list[dict[str, Any]]],
) -> dict[str, Any]:
    englishText = data["englishStrings"][strref] if strref < len(data["englishStrings"]) else ""
    projectText = data["projectStrings"][strref] if strref < len(data["projectStrings"]) else ""
    dialogueResources = [
        str(dialogue) for dialogue in data["gameDialogueResources"].get(strref, [])
        if str(dialogue).strip().upper() not in _NON_GAME_DIALOGUE_RESOURCES
    ]
    npcCandidatesByDlg = data.get("npcCandidatesByDlg", {})
    npcCandidates = sorted(
        {
            str(candidate["id"]): candidate
            for dlg in dialogueResources
            for candidate in npcCandidatesByDlg.get(str(dlg).upper(), [])
        }.values(),
        key=lambda candidate: (str(candidate.get("name", "")).casefold(), candidate["cre_resref"]),
    )
    npcOwnerContexts = [
        {"dialog_resref": str(dlg).upper(), "candidates": npcCandidatesByDlg.get(str(dlg).upper(), [])}
        for dlg in dialogueResources
        if npcCandidatesByDlg.get(str(dlg).upper())
    ]
    areaActorRows = [
        actor
        for dlg in dialogueResources
        for actor in data.get("gameAreaActorContexts", {}).get(str(dlg).upper(), [])
    ]
    areaActorRows.extend(
        actor
        for candidate in npcCandidates
        for actor in data.get("gameAreaActorContexts", {}).get(f"CRE:{candidate['cre_resref']}", [])
    )
    playerContexts = data["gamePlayerResponses"].get(strref, [])
    itemContexts = data["gameItemDescriptions"].get(strref, [])
    spellContexts = data.get("gameSpellDescriptions", {}).get(strref, [])
    journalContexts = data.get("gameJournalContexts", {}).get(strref, [])
    examineContexts = data.get("gameExamineContexts", {}).get(strref, [])
    biographyRows = data.get("gameBiographyContexts", {}).get(strref, [])
    runtimeQuestRows = data.get("gameRuntimeQuestContexts", {}).get(strref, [])
    runtimeBestiaryRows = data.get("gameRuntimeBestiaryContexts", {}).get(strref, [])
    characterHelpRows = data.get("gameCharacterHelpContexts", {}).get(strref, [])
    characterNameRows = data.get("gameNpcNameContexts", {}).get(strref, [])
    uiReferenceRows = data.get("gameUiReferences", {}).get(strref, [])
    enSources = _catalogAudioSources(enRowsByStrref.get(strref, []))
    en2Sources = _catalogAudioSources(en2RowsByStrref.get(strref, []))
    readAloudPath = data.get("en2ReadAloudAudio", {}).get(strref)
    if not enSources and isinstance(readAloudPath, str):
        en2Sources = [*en2Sources, {
            "resref": f"VT{strref}",
            "speaker_id": "narrator",
            "speaker_name": "Narrator",
            "text": englishText,
            "tra_file": "PST_Revoiced/audio",
            "group_id": "read_aloud",
            "audio": {"relative_path": readAloudPath, "exists": True},
        }]
    return {
        "content_id": f"pst-ee:{gameVersion}:{strref}",
        "strref": strref,
        "english_game_text": englishText,
        "project_language_game_text": projectText,
        "text_status": _gameTextStatus(englishText, projectText),
        "categories": _gameTextCategories(
            dialogueResources, playerContexts, itemContexts, spellContexts, journalContexts,
            examineContexts, biographyRows, runtimeQuestRows, runtimeBestiaryRows, characterHelpRows,
            characterNameRows,
            uiReferenceRows,
            englishText, projectText,
            strref >= max(len(data["englishStrings"]), len(data["projectStrings"])),
            bool(enRowsByStrref.get(strref)), bool(en2RowsByStrref.get(strref)),
            bool(npcCandidates or areaActorRows),
        ),
        "contexts": {
            "npc_dialogues": dialogueResources,
            "npc_owner_candidates": npcCandidates,
            "npc_dialogue_owners": npcOwnerContexts,
            "area_actor_contexts": list({
                (row.get("area_resref"), row.get("actor_index"), row.get("cre_resref"), row.get("dialog_resref")): row
                for row in areaActorRows
            }.values()),
            "player_responses": playerContexts,
            "item_descriptions": itemContexts,
            "spell_descriptions": spellContexts,
            "journal_entries": journalContexts,
            "examine_regions": examineContexts,
            "biographies": biographyRows,
            "runtime_quests": runtimeQuestRows,
            "runtime_bestiary": runtimeBestiaryRows,
            "character_help": characterHelpRows,
            "character_names": characterNameRows,
            "ui_references": uiReferenceRows,
        },
        "sources": {
            "en": enSources,
            "en2": en2Sources,
            "project_polish_line_ids": [str(row.get("id", "")) for row in manifestLinesByStrref.get(strref, [])],
        },
        "project_polish_audio_line_ids": _activeProjectLineIds(
            manifestLinesByStrref.get(strref, []), paths["generatedRoot"],
        ),
    }


def _catalogAudioSources(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{
        "resref": row.get("resref"),
        "speaker_id": row.get("speaker_id"),
        "speaker_name": display_name(str(row["speaker_id"])) if row.get("speaker_id") else None,
        "text": str(row.get("english_text") or row.get("text") or ""),
        "tra_file": row.get("tra_file"),
        "group_id": row.get("group_id"),
        "audio": row.get("source_audio", {}),
    } for row in rows]


def _activeProjectLineIds(rows: list[dict[str, Any]], generatedRoot: Path) -> list[str]:
    return [
        str(row.get("id", ""))
        for row in rows
        if _hasActiveAudio(
            generatedRoot / str(row.get("group_id", "")) / str(row.get("speaker_id", "")) / f"{row.get('id', '')}.json"
        ) == "active"
    ]


def _gameTextStatus(englishText: str, projectText: str) -> str:
    if not englishText.strip() and not projectText.strip():
        return "empty"
    if not has_polish_text(projectText):
        return "project_text_missing_or_placeholder"
    return "available"


def _gameTextCategories(
    dialogueResources: list[str], playerContexts: list[dict[str, Any]], itemContexts: list[dict[str, Any]],
    spellContexts: list[dict[str, Any]], journalContexts: list[dict[str, Any]],
    examineContexts: list[dict[str, Any]], biographyRows: list[dict[str, Any]],
    runtimeQuestRows: list[dict[str, Any]], runtimeBestiaryRows: list[dict[str, Any]],
    characterHelpRows: list[dict[str, Any]], characterNameRows: list[dict[str, Any]],
    uiReferenceRows: list[dict[str, Any]],
    englishText: str, projectText: str, sourceOnly: bool = False, hasEnSource: bool = False,
    hasEn2Source: bool = False, hasDialogueSpeakerEvidence: bool = False,
) -> list[str]:
    itemNames = {"name", "identified_name"}
    itemDescriptions = {"description", "identified_description"}
    itemNameOnly = (
        any(row.get("kind") in itemNames for row in itemContexts)
        and not any(row.get("kind") in itemDescriptions for row in itemContexts)
    )
    textIsName = _looksLikeNonSpeechName(englishText, projectText) and not _looksLikeVocalization(englishText, projectText)
    unownedNameLabel = bool(dialogueResources and not hasDialogueSpeakerEvidence and textIsName)
    standaloneItemLabel = itemNameOnly and textIsName and not hasDialogueSpeakerEvidence
    hasPlaceholderText = bool(englishText.strip() or projectText.strip()) and not (
        has_polish_text(englishText) or has_polish_text(projectText)
    )
    placeholderLabel = hasPlaceholderText
    includeNpcDialogue = bool(dialogueResources) and not (unownedNameLabel or standaloneItemLabel or placeholderLabel)
    categories = [
        *(["npc_dialogue"] if includeNpcDialogue else []),
        *(["player_response"] if playerContexts else []),
        *(["item"] if any(row.get("kind") in itemNames for row in itemContexts) else []),
        *(["item_description"] if any(row.get("kind") in itemDescriptions for row in itemContexts) else []),
        *(["spell"] if spellContexts else []),
        *(["journal"] if journalContexts else []),
        *(["quest"] if runtimeQuestRows or any(str(row.get("kind") or "").casefold().startswith("quest") for row in journalContexts) else []),
        *(["examine"] if examineContexts else []),
        *(["biography"] if biographyRows else []),
        *(["bestiary"] if runtimeBestiaryRows else []),
        *(["character_help"] if characterHelpRows else []),
        *(["character_name"] if characterNameRows else []),
    ]
    if not categories:
        if placeholderLabel:
            categories = ["ui_reference"]
        elif unownedNameLabel:
            categories = ["character_name"]
        elif uiReferenceRows:
            categories = ["ui_reference"]
        elif sourceOnly:
            categories = ["en2_only" if hasEn2Source and not hasEnSource else "mod_only"]
        elif _looksLikeItemDescription(englishText, projectText):
            categories = ["item_description"]
        elif _looksLikeBestiaryEntry(englishText, projectText):
            categories = ["bestiary"]
        elif _looksLikeUiLabel(englishText, projectText):
            categories = ["ui_reference"]
        elif _looksLikeNonSpeechName(englishText, projectText):
            categories = ["character_name"]
        else:
            categories = ["other"] if englishText.strip() or projectText.strip() else ["empty"]
    if (
        englishText.strip()
        and not has_polish_text(projectText)
        and _TRANSLATABLE_CATEGORIES.intersection(categories)
    ):
        categories.append("missing_polish")
    return list(dict.fromkeys(categories))


def _looksLikeItemDescription(englishText: str, projectText: str) -> bool:
    text = englishText.strip() or projectText.strip()
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", text.casefold())
    hasItemFields = bool(re.search(r"(?im)^\s*(?:weight|damage|speed|proficiency|special|usable by)\s*:", text))
    hasSpellFields = bool(re.search(r"(?im)^\s*(?:range|duration|area of effect|saving throw)\s*:", text))
    if hasItemFields and len(words) >= 8 and not hasSpellFields:
        return True
    if len(words) < 8 or not _ITEM_DESCRIPTION_TERMS.search(text):
        return False
    if hasSpellFields or re.match(r'^\s*["“].*["”]\s*$', text, re.DOTALL) or re.search(r"\b(?:i|we|us|our)\b", text, re.IGNORECASE):
        return False
    lead = re.split(r"[.!?\n]", text, maxsplit=1)[0]
    if not _ITEM_DESCRIPTION_TERMS.search(lead):
        return False
    return (
        len(re.findall(r"[.!?](?:\s|$)", text)) >= 2
        or bool(re.match(r"(?i)^\s*this is (?:a|an|one of the)\b", text))
        or bool(re.match(r"(?i)^\s*a receipt\b", text))
    )


def _looksLikeBestiaryEntry(englishText: str, projectText: str) -> bool:
    text = englishText.strip() or projectText.strip()
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", text.casefold())
    if len(words) < 18 or len(text) < 100 or re.match(r'^\s*["“].*["”]\s*$', text, re.DOTALL):
        return False
    if re.search(r"(?i)\b(?:this is one of the|small rusty dagger|leather strap|sledgehammer)\b", text):
        return False
    entityTerms = re.compile(
        r"\b(?:creatures?|beasts?|fiends?|undead|monsters?|skeletons?|zombies?|ghouls?|"
        r"rats?|skulls?|modrons?|dabus|dabus|githzerai|githyanki|tieflings?|aasimar|"
        r"baatezu|tanar.?ri|cornugons?|abishai|shadows?|lemures?|nupperibos?|devas?|"
        r"constructs?|wraiths?|mercykillers?|harmonium|godsmen|dustmen|succubus|"
        r"collector(?:s?| king)|lady of pain|ravel puzzlewell|transcendent one|apparitions?|ghosts?|"
        r"drones?|insects?|burning man|sohmiens?|gronk|gehreleths?|vargouilles?|trocopotacas?|"
        r"beetles?|thokolas?|walking dead|dhall|ebb creakknees|pharod wormhair|pharod|annihilator|"
        r"townspeople|lawmen|ravel|vrock|pillar of skulls|mass of heads|avernus)\b",
        re.IGNORECASE,
    )
    return bool(entityTerms.search(text))


def _looksLikeNonSpeechName(englishText: str, projectText: str) -> bool:
    texts = [" ".join(value.strip().split()) for value in (englishText, projectText) if value.strip()]
    if not texts:
        return False
    for text in texts:
        if len(text) > 48 or re.search(r"[.!?;:,\"\\/()\[\]{}<>\d]", text):
            return False
        words = re.findall(r"[A-Za-z]+(?:['-][A-Za-z]+)*", text)
        if not 1 <= len(words) <= 5 or text.casefold() in _NON_SPEECH_NAME_EXCLUSIONS:
            return False
        if not all(word.isupper() or word[0].isupper() or word.casefold() in {"a", "an", "the", "of", "and", "in", "on", "to", "for", "from", "with", "at", "by"} for word in words):
            return False
    return True


def _looksLikeVocalization(englishText: str, projectText: str) -> bool:
    text = (englishText.strip() or projectText.strip()).casefold()
    return bool(re.fullmatch(r"(?:p+o+|o+h+|a+h+|h+m+|m+m+)[.!?]*", text))


def _looksLikeUiLabel(englishText: str, projectText: str) -> bool:
    text = (englishText.strip() or projectText.strip()).strip()
    if re.fullmatch(r"(?:weight|damage|speed|proficiency|special|usable by)\s*:?", text, re.IGNORECASE):
        return True
    return bool(re.search(
        r"(?i)(?:\btest(?:ocles)?\b|henkelmonster|\bplaceholder\b|return to main menu|low on disk space|"
        r"restart the game for these changes|description\.$|no known creatures|"
        r"yet to meet any notable creatures)", text,
    ))


def _gameCatalogSummary(
    items: list[dict[str, Any]], manifestLinesById: dict[str, dict[str, Any]] | None = None,
) -> dict[str, int]:
    visibleItems = [
        item for item in items
        if _gameCatalogItemHasUsableText(item, manifestLinesById)
    ]
    audioCandidates = [
        item for item in visibleItems
        if not _gameCatalogItemIsUnvoicedStandaloneName(item)
    ]
    return {
        "total_strrefs": len(visibleItems),
        "source_total_strrefs": len(items),
        "game_tlk_entries": sum(not ("en2_only" in item["categories"] or "mod_only" in item["categories"]) for item in items),
        "mod_only_strrefs": sum("en2_only" in item["categories"] or "mod_only" in item["categories"] for item in items),
        "en2_only_strrefs": sum("en2_only" in item["categories"] for item in items),
        "npc_dialogue_strrefs": sum("npc_dialogue" in item["categories"] for item in audioCandidates),
        "player_response_strrefs": sum("player_response" in item["categories"] for item in audioCandidates),
        "item_description_strrefs": sum("item_description" in item["categories"] for item in audioCandidates),
        "item_strrefs": sum("item" in item["categories"] for item in visibleItems),
        "item_name_only_strrefs": sum(item.get("categories") == ["item"] for item in visibleItems),
        "spell_strrefs": sum("spell" in item["categories"] for item in audioCandidates),
        "journal_strrefs": sum("journal" in item["categories"] for item in audioCandidates),
        "quest_strrefs": sum("quest" in item["categories"] for item in audioCandidates),
        "examine_strrefs": sum("examine" in item["categories"] for item in audioCandidates),
        "biography_strrefs": sum("biography" in item["categories"] for item in audioCandidates),
        "bestiary_strrefs": sum("bestiary" in item["categories"] for item in audioCandidates),
        "character_help_strrefs": sum("character_help" in item["categories"] for item in audioCandidates),
        "character_name_strrefs": sum("character_name" in item["categories"] for item in visibleItems),
        "ui_reference_strrefs": sum("ui_reference" in item["categories"] for item in visibleItems),
        "unclassified_strrefs": sum("unclassified" in item["categories"] for item in visibleItems),
        "missing_polish_strrefs": sum("missing_polish" in item["categories"] for item in visibleItems),
        "empty_strrefs": sum(item["categories"] == ["empty"] for item in items),
        "strrefs_with_project_polish_audio": sum(bool(item["project_polish_audio_line_ids"]) for item in items),
    }


def _gameCatalogItemIsUnvoicedStandaloneName(item: dict[str, Any]) -> bool:
    rawCategories = item.get("categories") if isinstance(item.get("categories"), list) else []
    categories = {category for category in rawCategories if isinstance(category, str)}
    if not categories.intersection({"spell", "item", "item_description", "character_name"}):
        return False
    contexts = item.get("contexts") if isinstance(item.get("contexts"), dict) else {}
    speechContexts = (
        "npc_dialogues", "player_responses", "journal_entries", "runtime_quests",
        "examine_regions", "biographies", "character_help",
    )
    if any(contexts.get(key) for key in speechContexts):
        return False
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    hasEnglishAudio = any(
        isinstance(source, dict)
        and isinstance(source.get("audio"), dict)
        and source["audio"].get("exists") is True
        for key in ("en", "en2")
        for source in (sources.get(key) if isinstance(sources.get(key), list) else [])
    )
    if hasEnglishAudio:
        return False
    englishText = str(item.get("english_game_text") or "")
    projectText = str(item.get("project_language_game_text") or "")
    spellRows = contexts.get("spell_descriptions") if isinstance(contexts.get("spell_descriptions"), list) else []
    if "spell" in categories and spellRows and all(
        isinstance(row, dict) and row.get("kind") == "spell_name" for row in spellRows
    ):
        return True
    if (
        "spell" in categories
        and not contexts.get("spell_descriptions")
        and len(englishText.strip().split()) == 1
        and len(projectText.strip().split()) == 1
    ):
        return True
    return _looksLikeNonSpeechName(englishText, projectText)


def _gameCatalogItemHasUsableText(
    item: dict[str, Any], manifestLinesById: dict[str, dict[str, Any]] | None = None,
) -> bool:
    textValues = [item.get("english_game_text"), item.get("project_language_game_text")]
    sources = item.get("sources") if isinstance(item.get("sources"), dict) else {}
    for sourceName in ("en", "en2"):
        sourceRows = sources.get(sourceName) if isinstance(sources.get(sourceName), list) else []
        textValues.extend(row.get("text") for row in sourceRows if isinstance(row, dict))
    lineIds = sources.get("project_polish_line_ids") if isinstance(sources.get("project_polish_line_ids"), list) else []
    for lineId in lineIds:
        line = (manifestLinesById or {}).get(str(lineId))
        if isinstance(line, dict):
            textValues.extend((line.get("english_text"), line.get("polish_text"), line.get("text")))
    return any(has_polish_text(str(text or "")) for text in textValues)


def biographyContexts(englishStrings: list[str], projectStrings: list[str]) -> dict[int, list[dict[str, str]]]:
    contexts = {}
    for strref, characterName in BIOGRAPHY_STRREFS.items():
        englishText = englishStrings[strref] if strref < len(englishStrings) else ""
        projectText = projectStrings[strref] if strref < len(projectStrings) else ""
        if not englishText.strip() and not projectText.strip():
            continue
        contexts[strref] = [{
            "kind": "biography",
            "character_name": characterName,
            "field": "characters[].biography",
        }]
    return contexts


def runtimeCatalogContexts(runtimeCatalog: dict[str, Any] | None) -> tuple[dict[int, list[dict[str, Any]]], dict[int, list[dict[str, Any]]]]:
    questContexts: dict[int, list[dict[str, Any]]] = {}
    bestiaryContexts: dict[int, list[dict[str, Any]]] = {}
    if not runtimeCatalog:
        return questContexts, bestiaryContexts
    for quest in runtimeCatalog.get("quests", []):
        questIndex = int(quest["index"])
        titleStrref = quest.get("title_strref")
        if titleStrref is not None:
            questContexts.setdefault(titleStrref, []).append({
                "resref": f"QUEST:{questIndex}", "kind": "quest_title", "field": "quests[].text",
                "quest_index": questIndex, "state_type": quest.get("state_type"),
            })
        for entry in quest["entries"]:
            strref = int(entry["strref"])
            questContexts.setdefault(strref, []).append({
                "resref": f"QUEST:{questIndex}", "kind": "quest_entry", "field": f"quests[].entries[{entry['index']}].id",
                "quest_index": questIndex, "entry_index": int(entry["index"]), "state_type": quest.get("state_type"),
            })
    for creature in runtimeCatalog.get("bestiary", []):
        bestiaryIndex = int(creature["index"])
        nameStrref = creature.get("name_strref")
        if nameStrref is not None:
            bestiaryContexts.setdefault(nameStrref, []).append({
                "resref": f"BESTIARY:{bestiaryIndex}", "kind": "bestiary_name", "field": "bestiary[].name",
                "bestiary_index": bestiaryIndex,
            })
        for description in creature["descriptions"]:
            strref = int(description["strref"])
            bestiaryContexts.setdefault(strref, []).append({
                "resref": f"BESTIARY:{bestiaryIndex}", "kind": "bestiary", "field": description["field"],
                "bestiary_index": bestiaryIndex,
            })
    return questContexts, bestiaryContexts


def mergeCharacterHelpContexts(
    *contextMaps: dict[int, list[dict[str, Any]]],
) -> dict[int, list[dict[str, Any]]]:
    merged: dict[int, list[dict[str, Any]]] = {}
    for contextMap in contextMaps:
        for rawStrref, rows in contextMap.items():
            strref = int(rawStrref)
            existing = merged.get(strref, [])
            identities = {
                (row.get("kind"), row.get("index"), row.get("field")) for row in existing
            }
            additions = [
                dict(row) for row in rows
                if (row.get("kind"), row.get("index"), row.get("field")) not in identities
            ]
            merged = {**merged, strref: [*existing, *additions]}
    return merged


def runtimeCharacterHelpContexts(runtimeCatalog: dict[str, Any] | None) -> dict[int, list[dict[str, Any]]]:
    contexts: dict[int, list[dict[str, Any]]] = {}
    if not runtimeCatalog:
        return contexts
    for row in runtimeCatalog.get("character_help", []):
        strref = int(row["strref"])
        contexts.setdefault(strref, []).append({
            "kind": row["kind"], "index": int(row["index"]), "field": row["field"],
        })
    return contexts


def _gameLanguageSummary(paths: dict[str, Any], data: dict[str, Any], fingerprints: dict[str, Any]) -> dict[str, Any]:
    englishStrings = data["englishStrings"]
    projectStrings = data["projectStrings"]
    pairedCount = min(len(englishStrings), len(projectStrings))
    populatedEntries = sum(
        bool(englishStrings[index].strip()) and has_polish_text(projectStrings[index])
        for index in range(pairedCount)
    )
    return {
        "english_entries": len(englishStrings),
        "project_language": paths["language"],
        "project_language_entries": len(projectStrings),
        "entries_with_english_and_project_text": populatedEntries,
        "source_fingerprints": {
            "english_tlk": fingerprints["game_english_tlk"],
            "project_tlk": fingerprints["game_project_language_tlk"],
        },
    }


def _enModSummary(paths: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    rows = data["enRows"]
    groupsByFile = load_speaker_groups(paths["enTp2"])
    audio = _audioInventory(paths["enModRoot"] / "audio", _expectedEnAudioPaths(rows, groupsByFile))
    return {"tra_files": len(data["enTraPaths"]), **_sourceCounts(rows), "audio": audio}


def _en2Summary(
    paths: dict[str, Any], data: dict[str, Any], enRefs: set[int], en2Refs: set[int],
) -> dict[str, Any]:
    rows = data["en2Rows"]
    gameRefCount = len(data["englishStrings"])
    audio = _audioInventory(paths["en2Root"] / "audio", _expectedEn2AudioPaths(rows))
    return {
        "tra_rows": len(rows),
        **_sourceCounts(rows),
        "strrefs_shared_with_en_mod": len(enRefs & en2Refs),
        "strrefs_not_in_game_tlk": sum(ref >= gameRefCount for ref in en2Refs),
        "audio": audio,
    }


def _projectSummary(paths: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    manifest = data["manifest"]
    return {
        "dialogue_strrefs": len({int(row["strref"]) for row in manifest.get("lines", [])}),
        "polish_audio": _summaryProjectAudio(manifest, paths["generatedRoot"]),
    }


def _gameDialogueSummary(
    resourcesByStrref: dict[int, list[str]],
    playerResponses: dict[int, list[dict[str, Any]]],
    npcActorRefs: set[int],
) -> dict[str, int]:
    resources = {resource for values in resourcesByStrref.values() for resource in values}
    return {
        "strrefs_with_dlg_context": len(resourcesByStrref),
        "unique_dlg_resources": len(resources),
        "context_links": sum(len(values) for values in resourcesByStrref.values()),
        "player_response_strrefs": len(playerResponses),
        "player_response_contexts": sum(len(contexts) for contexts in playerResponses.values()),
        "player_responses_also_in_npc_states": sum(ref in resourcesByStrref for ref in playerResponses),
        "player_responses_also_in_npc_actor_refs": sum(ref in npcActorRefs for ref in playerResponses),
        "player_responses_shared_with_npc": sum(
            ref in resourcesByStrref or ref in npcActorRefs for ref in playerResponses
        ),
    }


def _gamePlayerResponseContexts(gameRoot: Path) -> dict[int, list[dict[str, Any]]]:
    names = _archive_names(gameRoot)
    responseRows = [
        (int(strref), {
            "dialogue": dialogue,
            "state": state,
            "transition": transition,
            "actor_ref": actorRef,
            "condition": condition,
            "target": target,
            "target_state": targetState,
        })
        for dialogue, data in _entries(gameRoot / DLG_FILE, names, DLG)
        if dialogue not in {"DTEST", "ROBTEST"}
        for state, transition, strref, actorRef, condition, target, targetState in dialogue_choices(data)
    ]
    sortedRows = sorted(responseRows, key=lambda item: (item[0], item[1]["dialogue"], item[1]["state"], item[1]["transition"]))
    return {
        strref: [context for _, context in groupedRows]
        for strref, groupedRows in groupby(sortedRows, key=lambda item: item[0])
    }


def _gameNpcActorRefs(gameRoot: Path) -> set[int]:
    names = _archive_names(gameRoot)
    return {
        int(strref)
        for _, data in _entries(gameRoot / CRE_FILE, names, CRE)
        if len(data) >= 0x2D4 and data[:8] == b"CRE V1.0"
        for strref in struct.unpack_from("<100I", data, 0xA4)
    }


def _sourceFingerprints(paths: dict[str, Any], enTraPaths: list[Path]) -> dict[str, Any]:
    dialogueBiffPaths = [
        *_dialogueBiffPaths(paths["gameRoot"], paths["gameKey"]),
        paths["gameRoot"] / CRE_FILE,
    ]
    return {
        "game_english_tlk": _fileFingerprint(paths["englishTlk"]),
        "game_project_language_tlk": _fileFingerprint(paths["projectTlk"]),
        "en_mod_tp2": _fileFingerprint(paths["enTp2"]),
        "en_mod_tra_collection": _collectionFingerprint(enTraPaths),
        "en2_mod_tra": _fileFingerprint(paths["en2Tra"]),
        "sigil_runtime_catalog": _fileFingerprint(paths["runtimeCatalog"]) if paths["runtimeCatalog"].is_file() else None,
        "game_key": _fileFingerprint(paths["gameKey"]),
        "game_dialogue_biffs": _collectionFingerprint(dialogueBiffPaths),
        "game_resource_biffs": _collectionFingerprint(_allBiffPaths(paths["gameRoot"], paths["gameKey"])),
    }


def _allBiffPaths(gameRoot: Path, keyPath: Path) -> list[Path]:
    keyData = keyPath.read_bytes()
    bifCount, _, bifOffset, _ = struct.unpack_from("<IIII", keyData, 8)
    return [
        resolved
        for index in range(bifCount)
        if (resolved := _resolveBiffPath(gameRoot, read_bif_name(keyData, bifOffset, index))).is_file()
    ]


def _dialogueBiffPaths(gameRoot: Path, keyPath: Path) -> list[Path]:
    keyData = keyPath.read_bytes()
    _, resourceCount, biffOffset, resourceOffset = struct.unpack_from("<IIII", keyData, 8)
    resourcesByBiff = index_dlg_resources(keyData, resourceCount, resourceOffset)
    return [
        biffPath
        for biffIndex in sorted(resourcesByBiff)
        if (biffPath := _resolveBiffPath(gameRoot, read_bif_name(keyData, biffOffset, biffIndex))).is_file()
    ]


def _resolveBiffPath(gameRoot: Path, biffName: str) -> Path:
    relative = Path(biffName)
    root = gameRoot.resolve()
    if relative.is_absolute() or relative.drive or ".." in relative.parts:
        raise ValueError("Nieprawidłowa ścieżka archiwum w chitin.key.")
    direct = (root / relative).resolve()
    fallback = (root / "data" / relative.name).resolve()
    if not _isWithinRoot(direct, root) or not _isWithinRoot(fallback, root):
        raise ValueError("Ścieżka archiwum wychodzi poza katalog gry.")
    return direct if direct.is_file() else fallback


def _isWithinRoot(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _summaryProjectAudio(manifest: dict[str, Any], generatedRoot: Path) -> dict[str, int]:
    rows = manifest.get("lines", [])
    lineIdsByStrref, activeByLineId = _projectAudioIndex(manifest, generatedRoot)
    return {
        "manifest_rows": len(rows),
        "active_audio_files_found": sum(status == "active" for status in activeByLineId.values()),
        "rows_without_active_audio": sum(status != "active" for status in activeByLineId.values()),
        "invalid_audio_metadata": sum(status == "metadata_invalid" for status in activeByLineId.values()),
        "missing_active_audio_files": sum(status == "active_audio_missing" for status in activeByLineId.values()),
        "strrefs_with_audio": sum(
            any(activeByLineId.get(lineId) == "active" for lineId in lineIds)
            for lineIds in lineIdsByStrref.values()
        ),
    }


def writeCatalogInventory(report: dict[str, Any], outputPath: Path) -> None:
    write_text_atomically(outputPath, json.dumps(report, ensure_ascii=False, indent=2))


def writeGameCatalog(catalog: dict[str, Any], outputPath: Path) -> None:
    outputPath.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporaryName = tempfile.mkstemp(
        prefix=f".{outputPath.name}.", suffix=".tmp", dir=outputPath.parent,
    )
    temporaryPath = Path(temporaryName)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(catalog, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporaryPath, outputPath)
    finally:
        temporaryPath.unlink(missing_ok=True)
