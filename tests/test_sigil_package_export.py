import pytest

from app import server


def test_pst_forever_runtime_readiness_requires_voice_only_mode(monkeypatch, tmp_path):
    runtime_root = tmp_path / "runtime"
    (runtime_root / "pst_forever").mkdir(parents=True)
    (runtime_root / "override").mkdir()
    (runtime_root / "THIRD_PARTY_LICENSES").mkdir()
    for relative in (
        "version.dll",
        "pst_forever.dll",
        "override/PFVOICE.BAM",
        "THIRD_PARTY_LICENSES/PST-EE-Forever-GPL-2.0-or-later.txt",
        "THIRD_PARTY_LICENSES/PST-EE-Forever-SOURCE.txt",
        "THIRD_PARTY_LICENSES/PST-EE-Forever-source.tar.gz",
        "THIRD_PARTY_LICENSES/NOTICE.txt",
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
        "english_game_text": "A dustman badge.",
        "project_language_game_text": "Opis przedmiotu po polsku.",
        "categories": ["item_description"],
        "contexts": {"item_descriptions": [{"kind": "description"}]},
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


def test_sigil_catalog_package_includes_approved_unlinked_tlk_text_audio(monkeypatch, tmp_path):
    sample_id = "b" * 32
    audio_root = tmp_path / "voices" / "narrator"
    audio_root.mkdir(parents=True)
    audio_path = audio_root / f"{sample_id}.wav"
    audio_path.write_bytes(b"unlinked TLK audio")
    text = "Ta liczba opisuje twoją całkowitą zdolność obrony."
    content_id = "pst-ee:0123456789abcdef:18493"
    item = {
        "strref": 18493,
        "content_id": content_id,
        "english_game_text": "This number represents your overall defense.",
        "project_language_game_text": text,
        "categories": ["other"],
        "contexts": {},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    state = {
        "voice_samples": {"narrator": [{
            "id": sample_id,
            "purpose": "sigil-catalog-polish",
            "sigil_catalog_strref": 18493,
            "sigil_catalog_content_id": content_id,
            "text_sha256": server.text_hash(text),
            "approved": True,
        }]},
        "sigil_active_catalog_samples": {content_id: sample_id},
    }
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "voices")
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [item]})
    monkeypatch.setattr(server, "nameless_rows", lambda: {})

    selected = server.sigil_catalog_package_audio_selection(state, [], [])

    assert len(selected) == 1
    assert selected[0]["strref"] == 18493
    assert selected[0]["resref"] == "VT18493"
    assert selected[0]["source"] == audio_path


def test_sigil_catalog_package_uses_latest_approved_current_sample_when_none_is_active(monkeypatch, tmp_path):
    audio_root = tmp_path / "voices" / "narrator"
    audio_root.mkdir(parents=True)
    older_id = "1" * 32
    newest_id = "2" * 32
    (audio_root / f"{older_id}.wav").write_bytes(b"older approved audio")
    newest_path = audio_root / f"{newest_id}.wav"
    newest_path.write_bytes(b"new approved audio")
    content_id = "pst-ee:0123456789abcdef:7008"
    text = "Kolejny opis przedmiotu."
    item = {
        "strref": 7008,
        "content_id": content_id,
        "english_game_text": "Another item description.",
        "project_language_game_text": text,
        "categories": ["item_description"],
        "contexts": {"item_descriptions": [{"kind": "description"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    samples = [{
        "id": older_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 7008,
        "sigil_catalog_content_id": content_id, "text_sha256": server.text_hash(text),
        "approved": True, "created_at": "2026-12-01T10:00:00",
    }, {
        "id": newest_id, "purpose": "sigil-catalog-polish", "sigil_catalog_strref": 7008,
        "sigil_catalog_content_id": content_id, "text_sha256": server.text_hash(text),
        "approved": True, "created_at": "2026-12-02T10:00:00",
    }]
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "voices")
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [item]})
    monkeypatch.setattr(server, "nameless_rows", lambda: {})

    selected = server.sigil_catalog_package_audio_selection({"voice_samples": {"narrator": samples}}, [], [])

    assert len(selected) == 1
    assert selected[0]["sample_id"] == newest_id
    assert selected[0]["source"] == newest_path


def test_sigil_catalog_package_selection_includes_en2_and_omits_dialogue_and_unapproved_entries(monkeypatch, tmp_path):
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
        (7105, ["journal"], {"en": [], "en2": []}, True),
    ):
        sample_id = f"{strref:032x}"
        content_id = f"pst-ee:{strref:016x}:{strref}"
        text = f"Opis {strref}."
        (audio_root / f"{sample_id}.wav").write_bytes(b"sigil audio")
        items.append({
            "strref": strref,
            "content_id": content_id,
            "english_game_text": f"English text {strref}.",
            "project_language_game_text": text,
            "categories": categories,
            "contexts": {
                "item_descriptions": [{"kind": "description"}] if "item_description" in categories else [],
            },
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
        {
            "voice_samples": {"narrator": samples}, "sigil_active_catalog_samples": active,
            "sigil_categories": {"7105": "player_response"},
        }, [], [],
    )

    assert [item["strref"] for item in selected] == [7101]


def test_sigil_package_readiness_includes_approved_read_aloud_audio_regardless_of_english_source(monkeypatch, tmp_path):
    sample_id = "f" * 32
    audio_root = tmp_path / "voices" / "narrator"
    audio_root.mkdir(parents=True)
    (audio_root / f"{sample_id}.wav").write_bytes(b"approved journal audio")
    strref = 7201
    text = "Wpis do dziennika."
    catalog_item = {
        "strref": strref,
        "content_id": f"pst-ee:{strref:016x}:{strref}",
        "english_game_text": "A journal entry.",
        "project_language_game_text": text,
        "categories": ["journal"],
        "contexts": {"journal_entries": [{"kind": "journal"}]},
        "sources": {"project_polish_line_ids": [], "en": [{"resref": "VV7201"}], "en2": []},
    }
    state = {
        "voice_samples": {"narrator": [{
            "id": sample_id,
            "purpose": "revoiced-polish",
            "revoiced_strref": strref,
            "text": text,
            "approved": True,
            "created_at": "2026-12-30T12:00:00",
        }]},
        "revoiced_categories": {str(strref): "journal"},
        "sigil_active_catalog_samples": {},
    }
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "voices")
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [catalog_item]})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {"items": [{
        "source": "revoiced", "strref": strref, "matches_game_tlk": True,
        "dialog_resources": [], "category": "journal",
    }]})
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [])
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    monkeypatch.setattr(server, "package_installer_blockers", lambda _include: [])
    monkeypatch.setattr(server, "pst_forever_runtime_ready", lambda: True)

    readiness = server.sigil_package_readiness(state, include_weidu_exe=False)

    assert readiness["included"] == 1
    assert readiness["sigil_catalog_read_aloud"] == 1
    assert readiness["ready"] is True


def test_sigil_package_readiness_includes_approved_en2_biography_sample_without_voices_tra_match(monkeypatch, tmp_path):
    sample_id = "9" * 32
    audio_root = tmp_path / "voices" / "narrator"
    audio_root.mkdir(parents=True)
    (audio_root / f"{sample_id}.wav").write_bytes(b"approved biography audio")
    stale_sample_id = "8" * 32
    (audio_root / f"{stale_sample_id}.wav").write_bytes(b"approved but stale biography audio")
    strref = 39423
    text = "Biografia gotowa do odczytu."
    content_id = f"pst-ee:{strref:016x}:{strref}"
    catalog_item = {
        "strref": strref,
        "content_id": content_id,
        "english_game_text": "A biography ready for read aloud.",
        "project_language_game_text": text,
        "categories": ["biography"],
        "contexts": {"biographies": [{"kind": "biography"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": [{
            "group_id": "read_aloud", "resref": f"VT{strref}",
            "audio": {"exists": True},
        }]},
    }
    state = {
        "voice_samples": {"narrator": [{
            "id": sample_id,
            "purpose": "revoiced-polish",
            "revoiced_strref": strref,
            "text": text,
            "approved": True,
            "created_at": "2026-12-30T12:00:00",
        }, {
            "id": stale_sample_id,
            "purpose": "revoiced-polish",
            "revoiced_strref": strref,
            "text": "Nieaktualny tekst biografii.",
            "approved": True,
            "created_at": "2026-12-31T12:00:00",
        }]},
    }
    monkeypatch.setattr(server, "VOICE_SAMPLE_DIR", tmp_path / "voices")
    monkeypatch.setattr(server, "_readSigilCatalog", lambda: {"items": [catalog_item]})
    monkeypatch.setattr(server, "get_revoiced_coverage_report", lambda: {"items": []})
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [])
    monkeypatch.setattr(server, "nameless_rows", lambda: {})
    monkeypatch.setattr(server, "package_installer_blockers", lambda _include: [])
    monkeypatch.setattr(server, "pst_forever_runtime_ready", lambda: True)

    readiness = server.sigil_package_readiness(state, include_weidu_exe=False)
    selected = server.sigil_catalog_package_audio_selection(state, [], [])

    assert readiness["included"] == 1
    assert readiness["sigil_catalog_read_aloud"] == 1
    assert readiness["sigil_catalog_read_aloud_missing"] == 0
    assert readiness["read_aloud_categories"] == [{
        "category": category,
        "candidates": int(category == "biography"),
        "ready": int(category == "biography"),
    } for category in (
        "journal", "quest", "examine", "biography", "bestiary", "character_help", "item", "spell",
    )]
    assert selected[0]["sample_id"] == sample_id
    assert readiness["ready"] is True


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
        "english_game_text": "A complete item description.",
        "project_language_game_text": text,
        "categories": ["item_description"],
        "contexts": {"item_descriptions": [{"kind": "description"}]},
        "sources": {"project_polish_line_ids": [], "en": [], "en2": []},
    }
    missing_item = {
        "strref": 7004,
        "content_id": "pst-ee:0123456789abcdef:7004",
        "english_game_text": "Another description.",
        "project_language_game_text": "Opis kolejnego obiektu.",
        "categories": ["examine"],
        "contexts": {"examine_regions": [{"resref": "AR0001"}]},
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
    assert readiness["sigil_catalog_read_aloud_candidates"] == 3
    assert readiness["sigil_catalog_read_aloud_missing"] == 2
    assert readiness["native_runtime_included"] is True
    assert readiness["ready"] is True
    assert {
        "code": "sigil_catalog_read_aloud_missing",
        "count": 2,
        "message": "Wpisy Sigil bez zaakceptowanego odczytu zostaną pominięte w paczce.",
        "strrefs": [7004, 7005],
    } in readiness["warnings"]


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
        "category": "examine",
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
    tp2 = "\n".join(roots[3])
    assert "STRING_SET 7003 @7003" in tp2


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
    assert "BEGIN ~Odczyt tekstów w grze · Katalog Sigil V2~" in tp2
    assert "companions" not in tp2 and "Bezimiennego" not in tp2
    assert "STRING_SET 7007 @7007" not in tp2
    assert (root / "audio" / "read-aloud" / "VT7007.WAV").is_file()
    assert "@7007 = ~Opis bestiariusza.~ [VT7007]" in (root / "tra" / "pl_PL" / "read-aloud.tra").read_text(encoding="utf-8")
