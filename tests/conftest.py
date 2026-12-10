import json
import os
import tempfile
import wave
from pathlib import Path


_TEMPORARY_DATA = tempfile.TemporaryDirectory(prefix="voice-studio-tests-")
_TEST_ROOT = Path(_TEMPORARY_DATA.name)
_TEST_MOD_ROOT = _TEST_ROOT / "mod"
_TEST_STATE_PATH = _TEST_ROOT / "studio-state.json"
_TEST_CONFIG_PATH = _TEST_ROOT / "config.toml"
_TEST_TRANSLATIONS_PATH = _TEST_ROOT / "translations.json"
_TEST_RUNTIME_STATS_PATH = _TEST_ROOT / "runtime-stats.json"


def _dialogue_line(line_id, speaker_id, speaker_name, strref, resref, english_text, polish_text, audio_path=None):
    return {
        "id": line_id,
        "speaker_id": speaker_id,
        "speaker_name": speaker_name,
        "group_id": "companions",
        "group_name": "Towarzysze",
        "tra_file": f"{speaker_id}_voices.tra",
        "strref": strref,
        "resref": resref,
        "english_text": english_text,
        "polish_text": polish_text,
        "original_audio": audio_path,
        "polish_text_missing": polish_text in {"", "."},
        "original_audio_missing": bool(resref and not audio_path),
        "has_original_audio": bool(audio_path),
        "game_dialog_resources": [],
        "canonical_for_package": True,
        "canonical_speaker_id": speaker_id,
        "canonical_resref": resref,
        "mapping_conflict": False,
    }


def _write_reference_audio(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = bytes(8000 * 5 * 2)
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8000)
        audio.writeframes(frames)


def _build_test_manifest():
    lines = [_dialogue_line("placeholder-2844", "dakkon", "Dakkon", 2844, "TEST2844", "A placeholder dialogue line.", ".")]
    lines.extend(
        _dialogue_line(f"missing-{index}", "dakkon", "Dakkon", 3000 + index, f"MISS{index:04d}", "A synthetic dialogue line for tests.", "")
        for index in range(77)
    )
    lines.extend([
        _dialogue_line("dakkon-audio", "dakkon", "Dakkon", 4001, "HA106497V", '"Dakkon speaks clearly for the voice sample."', '"Mówię wyraźnie, aby przetestować próbkę głosu."', "voices/dakkon.wav"),
        _dialogue_line("circlez-audio", "circlez", "Circlez", 4002, "VH106513V", '"Circlez speaks clearly for the voice sample."', '"Mówię wyraźnie, aby przetestować próbkę głosu."', "voices/circlez.wav"),
        _dialogue_line("narration", "dakkon", "Dakkon", 4003, "NARRTEST", "A narrator describes a quiet test chamber.", "W pustej sali rozlega się spokojny głos narratora."),
    ])
    characters = [
        {"speaker_id": speaker_id, "speaker_name": name, "group_id": "companions", "group_name": "Towarzysze", "total": sum(line["speaker_id"] == speaker_id for line in lines)}
        for speaker_id, name in (("circlez", "Circlez"), ("dakkon", "Dakkon"))
    ]
    summary = {
        "total_lines": len(lines),
        "characters": len(characters),
        "with_original_audio": sum(line["has_original_audio"] for line in lines),
        "without_resref": sum(line["resref"] is None for line in lines),
        "missing_original_audio": sum(line["original_audio_missing"] for line in lines),
        "missing_polish_text": sum(line["polish_text_missing"] for line in lines),
        "conflicting_strrefs": 0,
        "resolved_conflicting_strrefs": 0,
        "unresolved_conflicting_strrefs": 0,
        "dialogue_strrefs_indexed": len(lines),
        "groups": {"companions": len(lines)},
    }
    return {"schema_version": 1, "source": {"game_language": "en_US", "mod_root": "test-fixture", "tlk_path": "test-fixture"}, "summary": summary, "characters": characters, "lines": lines}


_TEST_MOD_ROOT.mkdir(parents=True, exist_ok=True)
_write_reference_audio(_TEST_MOD_ROOT / "voices" / "dakkon.wav")
_write_reference_audio(_TEST_MOD_ROOT / "voices" / "circlez.wav")
_manifest_path = _TEST_ROOT / "dialogues.json"
_manifest_path.write_text(json.dumps(_build_test_manifest(), ensure_ascii=False), encoding="utf-8")
_TEST_CONFIG_PATH.write_text('[game]\nroot = "test-fixture"\nlanguage = "pl_PL"\n', encoding="utf-8")
os.environ["PST_TEST_CONFIG_PATH"] = str(_TEST_CONFIG_PATH)
os.environ["PST_TEST_MANIFEST"] = str(_manifest_path)
os.environ["PST_TEST_STATE_PATH"] = str(_TEST_STATE_PATH)
os.environ["PST_TEST_TRANSLATIONS_PATH"] = str(_TEST_TRANSLATIONS_PATH)
os.environ["PST_TEST_RUNTIME_STATS_PATH"] = str(_TEST_RUNTIME_STATS_PATH)

from app import server

server.MOD_ROOT = _TEST_MOD_ROOT
