import pytest

from app import server


def test_pst_forever_runtime_readiness_requires_voice_only_mode(monkeypatch, tmp_path):
    runtime_root = tmp_path / "runtime"
    (runtime_root / "pst_forever").mkdir(parents=True)
    (runtime_root / "THIRD_PARTY_LICENSES").mkdir()
    for relative in (
        "version.dll",
        "pst_forever.dll",
        "THIRD_PARTY_LICENSES/PST-EE-Forever-GPL-2.0-or-later.txt",
        "THIRD_PARTY_LICENSES/PST-EE-Forever-SOURCE.txt",
        "THIRD_PARTY_LICENSES/PST-EE-Forever-source.tar.gz",
    ):
        (runtime_root / relative).write_bytes(b"runtime")
    config_path = runtime_root / "pst_forever" / "pst_forever.ini"
    config_path.write_text("[voice]\njournal=1\n", encoding="utf-8")
    monkeypatch.setattr(server, "PST_FOREVER_RUNTIME_DIR", runtime_root)

    assert not server.pst_forever_runtime_ready()
    config_path.write_text("[runtime]\nvoice_only=1\n[voice]\njournal=1\n", encoding="utf-8")
    assert server.pst_forever_runtime_ready()


def test_sigil_catalog_package_selection_includes_only_active_current_approved_read_aloud_audio(monkeypatch, tmp_path):
    sample_id = "a" * 32
    audio_root = tmp_path / "voices" / "narrator"
    audio_root.mkdir(parents=True)
    audio_path = audio_root / f"{sample_id}.wav"
    audio_path.write_bytes(b"sigil audio")
    content_id = "pst-ee:0123456789abcdef:7001"
    item = {
        "strref": 7001,
        "content_id": content_id,
        "project_language_game_text": "Opis przedmiotu po polsku.",
        "categories": ["item_description"],
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    state = {
        "voice_samples": {"narrator": [{
            "id": sample_id,
            "purpose": "sigil-catalog-polish",
            "sigil_catalog_strref": 7001,
            "sigil_catalog_content_id": content_id,
            "text_sha256": server.text_hash(item["project_language_game_text"]),
            "approved": True,
        }]},
        "sigil_active_catalog_samples": {content_id: sample_id},
    }
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "voices")
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [item]})
    monkeypatch.setattr(server, "nameless_rows", lambda: {})

    selected = server.sigil_catalog_package_audio_selection(state, [], [])

    assert selected == [{
        "strref": 7001,
        "resref": "VT7001",
        "category": "item",
        "speaker_id": "narrator",
        "sample_id": sample_id,
        "text": "Opis przedmiotu po polsku.",
        "source": audio_path,
        "source_kind": "sigil_catalog",
    }]


def test_sigil_catalog_package_selection_omits_dialogue_en2_and_unapproved_entries(monkeypatch, tmp_path):
    audio_root = tmp_path / "voices" / "narrator"
    audio_root.mkdir(parents=True)
    items = []
    samples = []
    active = {}
    for strref, categories, sources, approved in (
        (7101, ["item_description"], {"en": [], "en2": [{}]}, True),
        (7102, ["dialogue"], {"en": [], "en2": []}, True),
        (7103, ["item_description"], {"en": [], "en2": []}, False),
        (7104, ["player_response", "item_description"], {"en": [], "en2": []}, True),
    ):
        sample_id = f"{strref:032x}"
        content_id = f"pst-ee:{strref:016x}:{strref}"
        text = f"Opis {strref}."
        (audio_root / f"{sample_id}.wav").write_bytes(b"sigil audio")
        items.append({
            "strref": strref,
            "content_id": content_id,
            "project_language_game_text": text,
            "categories": categories,
            "sources": {"project_polish_line_ids": [], **sources},
        })
        samples.append({
            "id": sample_id,
            "purpose": "sigil-catalog-polish",
            "sigil_catalog_strref": strref,
            "sigil_catalog_content_id": content_id,
            "text_sha256": server.text_hash(text),
            "approved": approved,
        })
        active[content_id] = sample_id
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "voices")
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": items})

    selected = server.sigil_catalog_package_audio_selection(
        {"voice_samples": {"narrator": samples}, "sigil_active_catalog_samples": active}, [], [],
    )

    assert selected == []


def test_sigil_catalog_package_selection_rejects_audio_outside_sample_root(monkeypatch, tmp_path):
    sample_id = "e" * 32
    external_root = tmp_path / "outside" / "narrator"
    external_root.mkdir(parents=True)
    (external_root / f"{sample_id}.wav").write_bytes(b"outside audio")
    voice_root = tmp_path / "voices"
    voice_root.mkdir()
    try:
        (voice_root / "narrator").symlink_to(external_root, target_is_directory=True)
    except OSError:
        pytest.skip("System nie pozwala tworzyć dowiązań katalogów w tym środowisku.")
    content_id = "pst-ee:0123456789abcdef:7104"
    text = "Opis poza katalogiem próbek."
    item = {
        "strref": 7104,
        "content_id": content_id,
        "project_language_game_text": text,
        "categories": ["item_description"],
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    state = {
        "voice_samples": {"narrator": [{
            "id": sample_id,
            "purpose": "sigil-catalog-polish",
            "sigil_catalog_strref": 7104,
            "sigil_catalog_content_id": content_id,
            "text_sha256": server.text_hash(text),
            "approved": True,
        }]},
        "sigil_active_catalog_samples": {content_id: sample_id},
    }
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", voice_root)
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [item]})

    assert server.sigil_catalog_package_audio_selection(state, [], []) == []


def test_package_readiness_reports_sigil_catalog_audio_for_mod_export(monkeypatch, tmp_path):
    sample_id = "b" * 32
    audio_root = tmp_path / "voices" / "narrator"
    audio_root.mkdir(parents=True)
    (audio_root / f"{sample_id}.wav").write_bytes(b"sigil audio")
    content_id = "pst-ee:0123456789abcdef:7002"
    text = "Opis przedmiotu gotowy do eksportu."
    item = {
        "strref": 7002,
        "content_id": content_id,
        "project_language_game_text": text,
        "categories": ["item_description"],
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    missing_item = {
        "strref": 7004,
        "content_id": "pst-ee:0123456789abcdef:7004",
        "project_language_game_text": "Opis kolejnego obiektu.",
        "categories": ["examine"],
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    en2_only_item = {
        "strref": 7005,
        "content_id": "pst-ee:0123456789abcdef:7005",
        "project_language_game_text": "Wpis tylko z EN2.",
        "categories": ["journal"],
        "sources": {"project_polish_line_ids": [], "en": [], "en2": [{}]},
    }
    player_response_item = {
        "strref": 7006,
        "content_id": "pst-ee:0123456789abcdef:7006",
        "project_language_game_text": "Odpowiedź Bezimiennego.",
        "categories": ["player_response", "journal"],
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    state = {
        "voice_samples": {"narrator": [{
            "id": sample_id,
            "purpose": "sigil-catalog-polish",
            "sigil_catalog_strref": 7002,
            "sigil_catalog_content_id": content_id,
            "text_sha256": server.text_hash(text),
            "approved": True,
        }]},
        "sigil_active_catalog_samples": {content_id: sample_id},
    }
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "voices")
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [item, missing_item, en2_only_item, player_response_item]})
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [])
    monkeypatch.setattr(server, "project_audio_status_index", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(server, "excluded_strrefs", lambda _state: set())
    monkeypatch.setattr(server, "package_installer_blockers", lambda _include: [])
    monkeypatch.setattr(server, "revoiced_package_audio_selection", lambda *_args: ([], 0))

    readiness = server.package_readiness(state, include_weidu_exe=False, include_revoiced=True)

    assert readiness["sigil_catalog_included"] == 1
    assert readiness["sigil_catalog_read_aloud"] == 1
    assert readiness["sigil_catalog_read_aloud_candidates"] == 2
    assert readiness["sigil_catalog_read_aloud_missing"] == 1
    assert readiness["native_runtime_included"] is True
    assert readiness["ready"] is False
    assert {
        "code": "sigil_catalog_read_aloud_missing",
        "count": 1,
        "message": "Wygeneruj, zatwierdź i ustaw aktywne audio dla kwalifikujących się tekstów odczytu Sigil.",
    } in readiness["blockers"]


def test_package_read_aloud_category_summary_matches_sigil_ui_categories():
    summary = server.package_read_aloud_category_summary(
        {7001: "journal", 7002: "item", 7003: "examine"},
        [{"strref": 7002, "category": "item"}],
    )

    assert summary == [
        {"category": "journal", "candidates": 1, "ready": 0},
        {"category": "quest", "candidates": 0, "ready": 0},
        {"category": "examine", "candidates": 1, "ready": 0},
        {"category": "biography", "candidates": 0, "ready": 0},
        {"category": "bestiary", "candidates": 0, "ready": 0},
        {"category": "character_help", "candidates": 0, "ready": 0},
        {"category": "item", "candidates": 1, "ready": 1},
        {"category": "spell", "candidates": 0, "ready": 0},
    ]


def test_sigil_catalog_package_sample_builds_read_aloud_component(monkeypatch, tmp_path):
    job_id = "c" * 32
    source = tmp_path / "sample.wav"
    source.write_bytes(b"sigil audio")
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    monkeypatch.setattr(server, "PACKAGE_JOBS", {job_id: {
        "id": job_id, "state": "running", "completed": 0, "events": [], "event_count": 0,
    }})

    def convert(source_path, destination):
        assert source_path == source
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"game audio")

    monkeypatch.setattr(server, "convert_game_audio", convert)
    roots = server.write_package_scaffold(tmp_path / "work", include_weidu_exe=False)
    selected = [{
        "strref": 7003,
        "resref": "VT7003",
        "category": "item",
        "speaker_id": "narrator",
        "sample_id": "d" * 32,
        "text": "Opis do paczki.",
        "source": source,
        "source_kind": "sigil_catalog",
    }]

    server.write_revoiced_package_component(roots, selected, job_id, "PST_PL_Voices")

    audio_path = roots[0] / "read-aloud" / "VT7003.WAV"
    tra_path = roots[1] / "read-aloud.tra"
    assert audio_path.read_bytes() == b"game audio"
    assert "@7003 = ~Opis do paczki.~ [VT7003]" in tra_path.read_text(encoding="utf-8")


def test_sigil_scope_writes_only_its_read_aloud_component(monkeypatch, tmp_path):
    source = tmp_path / "sample.wav"
    source.write_bytes(b"sigil audio")
    monkeypatch.setattr(server, "record_package_job_event", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(server, "stage_pst_forever_runtime", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(server, "PACKAGE_JOBS", {"f" * 32: {"completed": 0}})

    def convert(source_path, destination):
        assert source_path == source
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"game audio")

    monkeypatch.setattr(server, "convert_game_audio", convert)
    work = tmp_path / "work"
    selected = [{
        "strref": 7007, "resref": "VT7007", "category": "bestiary",
        "speaker_id": "narrator", "sample_id": "e" * 32,
        "text": "Opis bestiariusza.", "source": source, "source_kind": "sigil_catalog",
    }]

    server.write_package_sources(work, [], {}, "f" * 32, "1.0.0", False, "sigil", selected)

    root = work / "PST_Sigil_V2"
    tp2 = (work / "setup-PST_Sigil_V2.tp2").read_text(encoding="utf-8")
    assert "BEGIN ~Odczyt tekstów · Sigil V2 / EN2~" in tp2
    assert "companions" not in tp2 and "Bezimiennego" not in tp2
    assert (root / "audio" / "read-aloud" / "VT7007.WAV").is_file()
    assert "@7007 = ~Opis bestiariusza.~ [VT7007]" in (root / "tra" / "pl_PL" / "read-aloud.tra").read_text(encoding="utf-8")
