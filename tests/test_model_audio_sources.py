import json
from fastapi.testclient import TestClient
from pathlib import Path
import pytest

from app import server


def _empty_nameless_readiness(*_args, **_kwargs):
    return {
        "total": 0, "included": 0, "missing_audio": 0, "missing_audio_strrefs": [],
        "ready": True, "blockers": [],
    }


def test_legacy_library_is_counted_and_packaged_for_its_assigned_engine(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    monkeypatch.setattr(server, "nameless_package_readiness", _empty_nameless_readiness)
    monkeypatch.setattr(server, "STATE", {
        **server.state_snapshot(), "tts_engine": "drama3-q3",
        "legacy_audio_engine": "voxcpm2", "approved_ids": [],
        "legacy_approved_ids": [line["id"]],
    })
    path = server.generated_path(line)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"legacy audio")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    models = client.get("/api/audio/model-versions").json()["models"]
    assert models["voxcpm2"]["saved"] == 1
    assert models["voxcpm2"]["approved"] == 1
    assert models["drama3-q3"]["saved"] == 0
    playback = client.get(f"/api/dialogues/{line['id']}/model-audio/voxcpm2")
    assert playback.content == b"legacy audio"
    assert client.get(f"/api/dialogues/{line['id']}/model-audio/drama3-q3").status_code == 404
    readiness = client.get("/api/package/readiness", params={"audio_source": "voxcpm2"}).json()
    assert readiness["missing_audio"] == 0
    other = client.get("/api/package/readiness", params={"audio_source": "drama3-q3"}).json()
    assert other["missing_audio"] == 1


def test_package_rejects_unknown_audio_source():
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.get("/api/package/readiness", params={"audio_source": "../other"})
    assert response.status_code == 400
    response = client.post("/api/package/build", json={"audio_source": "../other"}, headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 400


def test_package_requires_audio_from_selected_model(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    monkeypatch.setattr(server, "nameless_package_readiness", _empty_nameless_readiness)
    path = server.generated_path(line)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"legacy audio")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.get("/api/package/readiness", params={"audio_source": "omnivoice"})
    assert response.status_code == 200
    assert response.json()["missing_audio"] == 1
    assert response.json()["ready"] is False

@pytest.mark.parametrize("use_version", [False, True])
def test_selected_model_archive_survives_other_model_and_exports(monkeypatch, tmp_path, use_version):
    import json
    import threading
    import time
    import zipfile

    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "VOICE_CANDIDATE_DIR", tmp_path / "candidates")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "approved_ids": []})
    state = server.state_snapshot()
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    origin = {"Origin": "http://127.0.0.1:8765"}
    versions = {}
    for engine, content in (("voxcpm2", b"vox audio"), ("omnivoice", b"omni audio")):
        engine_state = {**state, "tts_engine": engine}
        monkeypatch.setattr(server, "STATE", engine_state)
        candidate = server.save_audio_candidate(line, content, {"engine_id": engine}, engine_state)
        versions[engine] = candidate["id"]
        response = client.post(f"/api/dialogues/{line['id']}/audio-candidates/{candidate['id']}/promote", headers=origin)
        assert response.status_code == 200, response.text

    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    monkeypatch.setattr(server, "nameless_package_readiness", _empty_nameless_readiness)
    monkeypatch.setattr(server, "sigil_catalog_read_aloud_candidate_refs", lambda *_args: set())
    monkeypatch.setattr(server, "package_nameless_selection", lambda state: ({}, []))
    weidu = tmp_path / "weidu.exe"
    weidu.write_bytes(b"test")
    launcher = tmp_path / "launcher.exe"
    launcher.write_bytes(b"test")
    monkeypatch.setattr(server, "WEIDU_EXE", weidu)
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", launcher)
    monkeypatch.setattr(server, "PACKAGE_DIR", tmp_path / "packages")
    monkeypatch.setattr(server, "PACKAGE_JOBS", {})
    monkeypatch.setattr(server, "convert_game_audio", lambda source, destination: destination.write_bytes(source.read_bytes()))
    monkeypatch.setattr(server, "start_package_worker", lambda job: threading.Thread(target=server.build_package_archive, args=(job,), daemon=True).start())
    if use_version:
        newer = tmp_path / "newer.wav"
        newer.write_bytes(b"new vox audio")
        server.archive_model_audio(line, "voxcpm2", newer, "signature", line["polish_text"], "c" * 32)
    source = f"voxcpm2:{versions['voxcpm2']}" if use_version else "voxcpm2"
    response = client.post("/api/package/build", json={"version": "0.9.9", "audio_source": source}, headers=origin)
    assert response.status_code == 200, response.text
    for _ in range(200):
        result = server.package_build_status(response.json()["job_id"])
        if result["state"] in {"completed", "failed"}:
            break
        time.sleep(0.02)
    assert result["state"] == "completed", result
    archive = tmp_path / "packages" / result["download_url"].rsplit("/", 1)[-1]
    with zipfile.ZipFile(archive) as package:
        audio_name = next(name for name in package.namelist() if name.endswith(".WAV"))
        assert package.read(audio_name) == b"vox audio"
        manifest = json.loads(package.read("PST_PL_Voices/release-manifest.json"))
        assert manifest["audio_source"] == source

def test_model_audio_list_and_playback_are_separate(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    source = tmp_path / "source.wav"
    source.write_bytes(b"voice bytes")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"])
    response = client.get(f"/api/dialogues/{line['id']}/model-audio")
    assert response.status_code == 200
    assert [item["engine"] for item in response.json()["recordings"]] == ["voxcpm2"]
    playback = client.get(f"/api/dialogues/{line['id']}/model-audio/voxcpm2")
    assert playback.content == b"voice bytes"
    assert client.get(f"/api/dialogues/{line['id']}/model-audio/omnivoice").status_code == 404


def test_read_audio_marker_returns_an_independent_copy_by_default(monkeypatch, tmp_path):
    import json

    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    marker_path = server.audio_text_marker_path(line)
    marker_path.parent.mkdir(parents=True)
    marker_path.write_text(json.dumps({"audio_storage": {"active_file": line["id"] + ".wav"}}), encoding="utf-8")
    server._read_audio_marker_cached.cache_clear()

    first = server.read_audio_marker(line)
    first["audio_storage"]["active_file"] = "mutated.wav"
    second = server.read_audio_marker(line)

    assert second["audio_storage"]["active_file"] == line["id"] + ".wav"


def test_read_audio_marker_parses_utf8_bytes_without_text_decoding(monkeypatch, tmp_path):
    import json

    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    marker_path = server.audio_text_marker_path(line)
    marker_path.parent.mkdir(parents=True)
    marker_path.write_text(json.dumps({"note": "zażółć"}, ensure_ascii=False), encoding="utf-8")
    server._read_audio_marker_cached.cache_clear()
    original_read_text = Path.read_text

    def reject_marker_text(path, *args, **kwargs):
        if path == marker_path:
            raise AssertionError("marker JSON should be parsed from bytes")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", reject_marker_text)

    marker = server.read_audio_marker(line)

    assert marker["note"] == "zażółć"


def test_model_audio_catalog_does_not_probe_every_line_for_legacy_records(monkeypatch, tmp_path):
    import copy

    line = server.LINE_BY_ID["dakkon-audio"]
    other_lines = [
        {**copy.deepcopy(line), "id": f"catalog-test-{index}"}
        for index in range(100)
    ]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", [line, *other_lines])
    monkeypatch.setattr(server, "STATE", {
        **server.state_snapshot(), "legacy_audio_engine": "voxcpm2", "legacy_approved_ids": [],
    })
    for candidate in other_lines:
        legacy = server.generated_path(candidate)
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_bytes(b"legacy audio")
    source = tmp_path / "source.wav"
    source.write_bytes(b"model audio")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"])

    original = server.read_model_audio
    probes = []

    def track_probe(candidate, engine, version=None, model_root=None):
        probes.append(candidate["id"])
        return original(candidate, engine, version, model_root)

    monkeypatch.setattr(server, "read_model_audio", track_probe)
    original_marker_read = server.read_audio_marker_from_inventory
    marker_copy_flags = []

    def track_marker_read(candidate, inventory, *, copy_result=True):
        marker_copy_flags.append(copy_result)
        return original_marker_read(candidate, inventory, copy_result=copy_result)

    monkeypatch.setattr(server, "read_audio_marker_from_inventory", track_marker_read)
    catalog = server.scan_model_audio_catalog()

    assert catalog["voxcpm2"]["saved"] == 101
    assert probes == []
    assert marker_copy_flags == [False] * 100


def test_model_audio_catalog_scans_model_audio_in_batches(monkeypatch, tmp_path):
    audio_root = tmp_path / "audio"
    records_dir = audio_root / "_models" / "voxcpm2" / "companions" / "dakkon"
    records_dir.mkdir(parents=True)
    record_count = 40
    for index in range(record_count):
        version = f"{index + 1:032x}"
        filename = f"catalog-{index}.{version}.wav"
        (records_dir / filename).write_bytes(b"audio")
        record = {
            "version": version,
            "filename": filename,
            "approved": index % 2 == 0,
            "created_at": index,
        }
        for record_path in (
            records_dir / f"catalog-{index}.json",
            records_dir / f"catalog-{index}.run-{version}.json",
        ):
            record_path.write_text(json.dumps(record), encoding="utf-8")

    monkeypatch.setattr(server, "GENERATED_DIR", audio_root)
    monkeypatch.setattr(server, "STATE", {
        **server.state_snapshot(), "legacy_audio_engine": None, "legacy_approved_ids": [],
    })
    monkeypatch.setattr(server, "MODEL_AUDIO_CATALOG_CACHE", None)
    original_is_file = Path.is_file
    audio_file_probes = []

    def track_audio_file_probe(path):
        if path.suffix == ".wav" and str(path).startswith(str(audio_root)):
            audio_file_probes.append(path)
        return original_is_file(path)

    monkeypatch.setattr(Path, "is_file", track_audio_file_probe)
    response = TestClient(server.app, base_url="http://127.0.0.1:8765").get("/api/audio/model-versions")

    assert response.status_code == 200
    model = response.json()["models"]["voxcpm2"]
    assert model["saved"] == record_count
    assert model["approved"] == (record_count + 1) // 2
    assert len(model["versions"]) == record_count
    assert audio_file_probes == []


def test_model_audio_versions_include_nameless_generated_and_approved_counts(monkeypatch, tmp_path):
    engine = "drama3-w4a8"
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "MODEL_AUDIO_CATALOG_CACHE", None)
    monkeypatch.setattr(server, "scan_model_audio_catalog", lambda: {
        engine: {"label": "Drama 3 · W4A8 · PyTorch", "saved": 12, "approved": 9, "versions": []},
    })
    monkeypatch.setattr(server, "STATE", {
        **server.state_snapshot(),
        "nameless_responses": {
            "1": [{"engine": engine, "approved": True}],
            "2": [{"engine": engine, "approved": False}],
            "3": [{"engine": "voxcpm2", "approved": True}],
        },
    })

    response = TestClient(server.app, base_url="http://127.0.0.1:8765").get("/api/audio/model-versions")

    assert response.status_code == 200
    model = response.json()["models"][engine]
    assert model["nameless_generated"] == 2
    assert model["nameless_approved"] == 1


def test_model_audio_catalog_logs_unreadable_directories(monkeypatch, tmp_path, caplog):
    audio_root = tmp_path / "audio"
    unreadable_directory = audio_root / "_models" / "voxcpm2" / "companions" / "dakkon"
    unreadable_directory.mkdir(parents=True)
    monkeypatch.setattr(server, "GENERATED_DIR", audio_root)
    monkeypatch.setattr(server, "STATE", {
        **server.state_snapshot(), "legacy_audio_engine": None, "legacy_approved_ids": [],
    })
    monkeypatch.setattr(server, "MODEL_AUDIO_CATALOG_CACHE", None)
    original_scandir = server.os.scandir

    def deny_directory(path):
        if Path(path) == unreadable_directory:
            raise PermissionError("test permission denied")
        return original_scandir(path)

    monkeypatch.setattr(server.os, "scandir", deny_directory)
    response = TestClient(server.app, base_url="http://127.0.0.1:8765").get("/api/audio/model-versions")

    assert response.status_code == 200
    assert "Nie udało się odczytać katalogu modelowych nagrań" in caplog.text


def test_audio_status_index_reads_only_existing_model_records(monkeypatch, tmp_path):
    import copy

    line = server.LINE_BY_ID["dakkon-audio"]
    other_lines = [
        {**copy.deepcopy(line), "id": f"status-test-{index}"}
        for index in range(100)
    ]
    lines = [line, *other_lines]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", lines)
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "tts_engine": "voxcpm2"})
    source = tmp_path / "source.wav"
    source.write_bytes(b"model audio")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"])

    original = server.read_model_audio
    probes = []

    def track_probe(candidate, engine, version=None, model_root=None):
        probes.append(candidate["id"])
        return original(candidate, engine, version, model_root)

    monkeypatch.setattr(server, "read_model_audio", track_probe)
    statuses = server.project_audio_status_index(server.state_snapshot(), lines)

    assert statuses[line["id"]]["saved"] is True
    assert sum(status["saved"] for status in statuses.values()) == 1
    assert sum(status["saved"] for status in statuses.values()) == 1
    assert probes == []
    monkeypatch.setattr(
        server, "selected_model_records_for_lines",
        lambda *_args, **_kwargs: pytest.fail("cached status must not scan model records"),
    )
    cached_statuses = server.project_audio_status_index(server.state_snapshot(), lines)
    assert cached_statuses == statuses


def test_model_record_lookup_for_small_page_avoids_archive_scan(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    source = tmp_path / "source.wav"
    source.write_bytes(b"model audio")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"])
    monkeypatch.setattr(
        server.Path, "rglob",
        lambda *_args, **_kwargs: pytest.fail("small page must not scan the model archive"),
    )

    records = server.selected_model_records_for_lines([line], "voxcpm2")

    assert records[line["id"]][1].read_bytes() == b"model audio"


def test_model_record_lookup_without_archive_skips_storage_root_resolution(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(
        server, "model_audio_storage_root",
        lambda: pytest.fail("missing model archive should not resolve its storage root"),
    )

    assert server.selected_model_records_for_lines([line], "voxcpm2") == {}


def test_large_model_record_inventory_resolves_storage_root_once(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    source = tmp_path / "source.wav"
    source.write_bytes(b"model audio")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"])
    lines = [
        line if index == 0 else {**line, "id": f"unmatched-{index}"}
        for index in range(server.MODEL_AUDIO_INVENTORY_LINE_THRESHOLD + 1)
    ]
    original_resolver = server.model_audio_storage_root
    calls = []

    def counted_resolver():
        calls.append(None)
        return original_resolver()

    monkeypatch.setattr(server, "model_audio_storage_root", counted_resolver)

    records = server.selected_model_records_for_lines(lines, "voxcpm2")

    assert set(records) == {line["id"]}
    assert records[line["id"]][1].read_bytes() == b"model audio"
    assert len(calls) == 1


def test_large_model_record_inventory_reuses_records_and_invalidates_after_write(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "MODEL_AUDIO_RECORD_CACHE", None, raising=False)
    source = tmp_path / "source.wav"
    source.write_bytes(b"model audio")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"])
    record_path = server.model_audio_record_path(line, "voxcpm2")
    lines = [
        line if index == 0 else {**line, "id": f"unmatched-{index}"}
        for index in range(server.MODEL_AUDIO_INVENTORY_LINE_THRESHOLD + 1)
    ]
    original_json_loads = server.json.loads
    parsed_records = []

    def tracked_json_loads(content, *args, **kwargs):
        if isinstance(content, bytes) and b'"filename"' in content:
            parsed_records.append(content)
        return original_json_loads(content, *args, **kwargs)

    monkeypatch.setattr(server.json, "loads", tracked_json_loads)
    first = server.selected_model_records_for_lines(lines, "voxcpm2")
    assert first[line["id"]][0]["approved"] is False
    assert len(parsed_records) == 1

    second = server.selected_model_records_for_lines(lines, "voxcpm2")
    assert second == first
    assert len(parsed_records) == 1

    server.write_model_audio_record(record_path, {**first[line["id"]][0], "approved": True})
    third = server.selected_model_records_for_lines(lines, "voxcpm2")
    assert third[line["id"]][0]["approved"] is True
    assert len(parsed_records) == 2

    before_external_write = record_path.stat()
    external_record = record_path.read_bytes().replace(b'"approved": true', b'"approved": null')
    assert external_record != record_path.read_bytes()
    assert len(external_record) == before_external_write.st_size
    record_path.write_bytes(external_record)
    server.os.utime(record_path, ns=(before_external_write.st_atime_ns, before_external_write.st_mtime_ns))
    fourth = server.selected_model_records_for_lines(lines, "voxcpm2")
    assert fourth[line["id"]][0]["approved"] is None
    assert len(parsed_records) == 3


def test_large_model_record_inventory_reports_progress_for_missing_records(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    (server.model_audio_storage_root() / "voxcpm2" / line["group_id"] / line["speaker_id"]).mkdir(parents=True)
    lines = [
        line if index == 0 else {**line, "id": f"unmatched-{index}"}
        for index in range(server.MODEL_AUDIO_INVENTORY_LINE_THRESHOLD + 200)
    ]
    progress = []

    records = server.selected_model_records_for_lines(
        lines, "voxcpm2", progress_callback=lambda completed, total: progress.append((completed, total)),
    )

    assert records == {}
    assert any(0 < completed < total for completed, total in progress)
    assert progress[-1] == (len(lines), len(lines))


def test_indexed_active_audio_keeps_marker_and_recovered_variant_precedence(monkeypatch, tmp_path):
    import os

    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    canonical = server.generated_path(line)
    canonical.parent.mkdir(parents=True)
    canonical.write_bytes(b"canonical")
    listed_variant = canonical.with_name("dakkon-audio.variant-0123456789ab.ogg")
    listed_variant.write_bytes(b"listed")
    recovered_variant = canonical.with_name("dakkon-audio.variant-abcdef123456.flac")
    recovered_variant.write_bytes(b"recovered")
    os.utime(listed_variant, (100, 100))
    os.utime(recovered_variant, (200, 200))
    inventory = server.generated_audio_file_inventory([line])

    listed = server.active_generated_path_from_inventory(
        line,
        {"audio_storage": {"active_file": "missing.wav", "variants": [{"filename": listed_variant.name}]}},
        inventory,
    )
    canonical_result = server.active_generated_path_from_inventory(line, {}, inventory)
    selected_active = server.active_generated_path_from_inventory(
        line, {"audio_storage": {"active_file": listed_variant.name, "variants": []}}, inventory,
    )

    assert listed == listed_variant
    assert canonical_result == canonical
    assert selected_active == listed_variant
    canonical.unlink()
    fallback_inventory = server.generated_audio_file_inventory([line])
    assert server.active_generated_path_from_inventory(line, {}, fallback_inventory) == recovered_variant

    race_inventory = server.generated_audio_file_inventory([line])
    recovered_variant.unlink()
    listed_fallback = server.active_generated_path_from_inventory(
        line,
        {"audio_storage": {"active_file": recovered_variant.name, "variants": [{"filename": listed_variant.name}]}},
        race_inventory,
    )
    assert listed_fallback == listed_variant


def test_status_index_reads_markers_from_inventory(monkeypatch, tmp_path):
    import copy

    line = server.LINE_BY_ID["dakkon-audio"]
    lines = [
        line,
        *[
            {**copy.deepcopy(line), "id": f"marker-inventory-{index}"}
            for index in range(server.MODEL_AUDIO_INVENTORY_LINE_THRESHOLD)
        ],
    ]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", lines)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_CACHE", None)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_REVISION", server.PROJECT_AUDIO_STATUS_REVISION + 1)
    audio = server.generated_path(line)
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"audio")
    server.write_audio_marker(line, {"audio_storage": {"active_file": audio.name}})
    monkeypatch.setattr(
        server, "read_audio_marker",
        lambda *_args, **_kwargs: pytest.fail("status index should use marker metadata inventory"),
    )

    statuses = server.project_audio_status_index(server.state_snapshot(), lines)

    assert statuses[line["id"]]["saved"] is True


def test_selected_model_status_skips_unusable_legacy_audio_scan(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    state = {
        **server.state_snapshot(),
        "tts_engine": "drama3-q4",
        "legacy_audio_engine": "voxcpm2",
    }
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_CACHE", None)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_REVISION", server.PROJECT_AUDIO_STATUS_REVISION + 1)
    monkeypatch.setattr(server, "selected_model_records_for_lines", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(
        server, "line_voice_segments",
        lambda *_args, **_kwargs: pytest.fail("lines without selected model audio need no TTS segmentation"),
    )
    monkeypatch.setattr(
        server, "profile_signature_snapshot",
        lambda *_args, **_kwargs: pytest.fail("lines without selected model audio need no profile signatures"),
    )
    monkeypatch.setattr(
        server, "read_audio_marker",
        lambda *_args, **_kwargs: pytest.fail("inactive legacy markers must not be read"),
    )
    monkeypatch.setattr(
        server, "generated_audio_marker_inventory",
        lambda *_args, **_kwargs: pytest.fail("inactive legacy markers must not be scanned"),
    )
    monkeypatch.setattr(
        server, "generated_audio_file_inventory",
        lambda *_args, **_kwargs: pytest.fail("inactive legacy audio must not be scanned"),
    )

    statuses = server.project_audio_status_index(state, [line])

    assert statuses[line["id"]] == {"saved": False, "current": False, "approved": False}


def test_small_status_page_uses_direct_file_lookups(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_CACHE", None)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_REVISION", server.PROJECT_AUDIO_STATUS_REVISION + 1)
    audio = server.generated_path(line)
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"audio")
    monkeypatch.setattr(
        server, "generated_audio_file_inventory",
        lambda *_args, **_kwargs: pytest.fail("small page must avoid directory inventory"),
    )
    monkeypatch.setattr(
        server, "generated_audio_marker_inventory",
        lambda *_args, **_kwargs: pytest.fail("small page must avoid marker inventory"),
    )

    statuses = server.project_audio_status_index(server.state_snapshot(), [line])

    assert statuses[line["id"]]["saved"] is True


def test_large_status_index_trusts_verified_audio_inventory(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "MODEL_AUDIO_INVENTORY_LINE_THRESHOLD", 0)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_CACHE", None)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_REVISION", server.PROJECT_AUDIO_STATUS_REVISION + 1)
    audio = server.generated_path(line)
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"audio")
    calls = []
    audio_existence_checks = []
    original = server.active_generated_path_from_inventory
    original_is_file = type(audio).is_file

    def track_audio_existence(path):
        if path == audio:
            audio_existence_checks.append(None)
        return original_is_file(path)

    def track_inventory_lookup(*args, **kwargs):
        calls.append(kwargs.get("verify_current_files"))
        return original(*args, **kwargs)

    monkeypatch.setattr(server, "active_generated_path_from_inventory", track_inventory_lookup)
    monkeypatch.setattr(type(audio), "is_file", track_audio_existence)

    statuses = server.project_audio_status_index(server.state_snapshot(), [line])

    assert statuses[line["id"]]["saved"] is True
    assert calls == [False]
    assert audio_existence_checks == []


@pytest.mark.skipif(
    server.os.path.normcase("A") != server.os.path.normcase("a"),
    reason="case-insensitive marker path behavior is specific to Windows",
)
def test_marker_inventory_matches_windows_case_semantics(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    marker_path = server.audio_text_marker_path(line)
    marker_path.parent.mkdir(parents=True)
    marker_path.write_text('{"model_audio": true}', encoding="utf-8")
    monkeypatch.setattr(
        server, "audio_text_marker_path",
        lambda candidate: marker_path.with_name(marker_path.name.upper()),
    )

    inventory = server.generated_audio_marker_inventory([line])
    marker = server.read_audio_marker_from_inventory(line, inventory)

    assert marker["model_audio"] is True


def test_warm_marker_cache_preserves_inventory_marker_values(monkeypatch, tmp_path):
    source_line = server.LINE_BY_ID["dakkon-audio"]
    lines = [
        {**source_line, "id": f"marker-warm-{index}"}
        for index in range(3)
    ]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    for index, line in enumerate(lines):
        marker_path = server.audio_text_marker_path(line)
        marker_path.parent.mkdir(parents=True, exist_ok=True)
        marker_path.write_text(json.dumps({"index": index}), encoding="utf-8")
    inventory = server.generated_audio_marker_inventory(lines)
    server._read_audio_marker_cached.cache_clear()
    monkeypatch.setattr(server, "AUDIO_MARKER_WARMUP_SIGNATURE", None, raising=False)

    try:
        for index in range(len(lines)):
            server._read_audio_marker_cached(str(tmp_path / f"unrelated-{index}.json"), index, index, 1, index)
        first_directory, first_markers = next(iter(inventory.items()))
        first_filename = next(iter(first_markers))
        server._warm_audio_marker_cache({first_directory: {first_filename: first_markers[first_filename]}})
        server._warm_audio_marker_cache(inventory)

        cache_hits_before_reads = server._read_audio_marker_cached.cache_info().hits
        markers = [server.read_audio_marker_from_inventory(line, inventory) for line in lines]
        cache_hits_after_reads = server._read_audio_marker_cached.cache_info().hits
    finally:
        server._read_audio_marker_cached.cache_clear()

    assert markers == [{"index": 0}, {"index": 1}, {"index": 2}]
    assert cache_hits_after_reads - cache_hits_before_reads == len(lines)


def test_large_marker_warmup_reads_every_marker(monkeypatch, tmp_path):
    source_line = server.LINE_BY_ID["dakkon-audio"]
    lines = [
        {**source_line, "id": f"marker-batch-{index}"}
        for index in range(server.AUDIO_MARKER_WARMUP_PARALLEL_THRESHOLD)
    ]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "AUDIO_MARKER_WARMUP_SIGNATURE", None)
    server._read_audio_marker_cached.cache_clear()
    for index, line in enumerate(lines):
        marker_path = server.audio_text_marker_path(line)
        marker_path.parent.mkdir(parents=True, exist_ok=True)
        marker_path.write_text(json.dumps({"index": index}), encoding="utf-8")
    inventory = server.generated_audio_marker_inventory(lines)

    server._warm_audio_marker_cache(inventory)
    markers = [server.read_audio_marker_from_inventory(line, inventory) for line in lines]

    assert markers == [{"index": index} for index in range(len(lines))]


def test_project_status_index_reads_inventory_markers_without_copying(monkeypatch, tmp_path):
    source_line = server.LINE_BY_ID["dakkon-audio"]
    lines = [{**source_line, "id": f"marker-copy-{index}"} for index in range(65)]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_CACHE", None)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_REVISION", server.PROJECT_AUDIO_STATUS_REVISION + 1)
    monkeypatch.setattr(server, "profile_signature_snapshot", lambda *_args, **_kwargs: {})
    read_marker = server.read_audio_marker_from_inventory
    copy_flags = []

    def track_read(line, inventory, *, copy_result=True):
        copy_flags.append(copy_result)
        return read_marker(line, inventory, copy_result=copy_result)

    monkeypatch.setattr(server, "read_audio_marker_from_inventory", track_read)
    state = {**server.state_snapshot(), "tts_engine": "voxcpm2", "legacy_audio_engine": "voxcpm2"}

    statuses = server.project_audio_status_index(state, lines)

    assert len(statuses) == len(lines)
    assert copy_flags == [False] * len(lines)


def test_concurrent_status_requests_share_one_model_record_scan(monkeypatch, tmp_path):
    import copy
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    source_line = server.LINE_BY_ID["dakkon-audio"]
    lines = [
        {**copy.deepcopy(source_line), "id": f"concurrent-status-{index}"}
        for index in range(server.MODEL_AUDIO_INVENTORY_LINE_THRESHOLD + 1)
    ]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", lines)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_CACHE", None)
    monkeypatch.setattr(server, "PROJECT_AUDIO_STATUS_REVISION", server.PROJECT_AUDIO_STATUS_REVISION + 1)
    state = {**server.state_snapshot(), "tts_engine": "voxcpm2"}
    original = server.selected_model_records_for_lines
    calls = []
    calls_lock = threading.Lock()
    start = threading.Barrier(2)

    def track_scan(lines, engine):
        with calls_lock:
            calls.append(tuple(item["id"] for item in lines))
        time.sleep(0.1)
        return original(lines, engine)

    monkeypatch.setattr(server, "selected_model_records_for_lines", track_scan)

    def build_status():
        start.wait()
        return server.project_audio_status_index(state, lines)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _index: build_status(), range(2)))

    assert results[0] == results[1]
    assert len(calls) == 1

def test_approved_model_audio_cannot_ship_changed_text(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    source = tmp_path / "source.wav"
    source.write_bytes(b"old speech")
    server.archive_model_audio(line, "voxcpm2", source, "old-signature", line["polish_text"])
    record_path = server.model_audio_record_path(line, "voxcpm2")
    import json
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record_path.write_text(json.dumps({**record, "approved": True}), encoding="utf-8")
    state = {**server.state_snapshot(), "package_audio_source": "voxcpm2",
             "polish_text_overrides": {str(line["strref"]): "Nowy tekst."}}
    assert not server.audio_ready_for_package(line, state)


def test_generation_keeps_each_engine_recording(monkeypatch, tmp_path):
    import time
    import numpy as np

    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "approved_ids": []})
    profile = {"transcript": "Hello.", "controls": {"mode": "controlled"}}
    reference = tmp_path / "reference.wav"
    reference.write_bytes(b"reference")
    monkeypatch.setattr(server, "profile_reference", lambda *args: (profile, reference, "Hello."))
    monkeypatch.setattr(server, "hifi_prompt_reference", lambda *args: (None, None))
    monkeypatch.setattr(server, "engine_generation_options", lambda *args, **kwargs: {})
    monkeypatch.setattr(server, "segment_token_text", lambda *args: "test")

    class Model:
        sample_rate = 24000

        def __init__(self, engine):
            self.engine_id = engine

        def count_tokens(self, text):
            return 1

    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    for engine, value in (("voxcpm2", 0.1), ("omnivoice", 0.2), ("drama3-q4", 0.3)):
        monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "tts_engine": engine})
        monkeypatch.setattr(server, "load_selected_engine", lambda: Model(engine))
        monkeypatch.setattr(server, "tracked_generate", lambda *args, **kwargs: np.full(2400, value, dtype=np.float32))
        result = client.post("/api/generation", json={"ids": [line["id"]]}, headers={"Origin": "http://127.0.0.1:8765"})
        assert result.status_code == 200, result.text
        for _ in range(200):
            job = server.generation_status(result.json()["job_id"])
            if job["state"] in server.TERMINAL_GENERATION_STATES:
                break
            time.sleep(0.02)
        assert job["state"] == "completed", job
    recordings = client.get(f"/api/dialogues/{line['id']}/model-audio").json()["recordings"]
    assert {item["engine"] for item in recordings} == {"voxcpm2", "omnivoice", "drama3-q4"}
    assert client.get(recordings[0]["audio_url"]).content != client.get(recordings[1]["audio_url"]).content

def test_summary_counts_follow_selected_engine_and_keep_approvals(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "canonical_package_lines", lambda: [line])
    source = tmp_path / "source.wav"
    source.write_bytes(b"vox")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"])
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    counts = client.get("/api/summary?engine=voxcpm2").json()
    assert counts["model_audio_counts"]["voxcpm2"]["saved"] == 1
    assert counts["model_audio_counts"]["omnivoice"]["saved"] == 0

def test_versioned_exports_keep_earlier_run_and_approval(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "nameless_package_readiness", _empty_nameless_readiness)
    source = tmp_path / "source.wav"
    source.write_bytes(b"first")
    first = "a" * 32
    second = "b" * 32
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"], first)
    source.write_bytes(b"second")
    server.archive_model_audio(line, "voxcpm2", source, "signature", line["polish_text"], second)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    versions = client.get("/api/audio/model-versions").json()["models"]["voxcpm2"]["versions"]
    assert {item["id"] for item in versions} == {first, second}
    response = client.get("/api/dialogues/dakkon-audio/model-audio/voxcpm2", params={"version": first})
    assert response.content == b"first"
    readiness = client.get("/api/package/readiness", params={"audio_source": "voxcpm2:" + first})
    assert readiness.status_code == 200
    assert client.get("/api/package/readiness", params={"audio_source": "voxcpm2:../bad"}).status_code == 400

def test_switching_engine_restores_its_own_approval_and_preview(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "STATE", {**server.state_snapshot(), "tts_engine": "voxcpm2", "approved_ids": []})
    source = tmp_path / "source.wav"
    source.write_bytes(b"vox")
    version = "a" * 32
    server.archive_model_audio(line, "voxcpm2", source, "sig", line["polish_text"], version)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    origin = {"Origin": "http://127.0.0.1:8765"}
    assert client.put(f"/api/dialogues/{line['id']}/model-audio/voxcpm2/review",
                      json={"version": version, "approved": True}, headers=origin).status_code == 200
    assert client.put("/api/model/engine", json={"engine_id": "omnivoice"}, headers=origin).status_code == 200
    assert client.get("/api/summary").json()["approved"] == 0
    assert client.put("/api/model/engine", json={"engine_id": "voxcpm2"}, headers=origin).status_code == 200
    assert client.get("/api/summary").json()["approved"] == 1
    assert client.get(f"/api/media/generated/{line['id']}").content == b"vox"


def test_gzip_middleware_preserves_generated_audio_and_byte_ranges(monkeypatch, tmp_path):
    line = server.LINE_BY_ID["dakkon-audio"]
    monkeypatch.setattr(server, "GENERATED_DIR", tmp_path / "audio")
    monkeypatch.setattr(server, "LINES", [line])
    monkeypatch.setattr(server, "STATE", {
        **server.state_snapshot(), "tts_engine": "voxcpm2", "approved_ids": [],
    })
    audio = b"RIFF" + bytes(range(256)) * 512
    audio_path = server.generated_path(line)
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(audio)
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")

    full_audio = client.get(
        f"/api/media/generated/{line['id']}",
        headers={"Accept-Encoding": "gzip"},
    )
    assert full_audio.status_code == 200
    assert full_audio.headers["content-type"].startswith("audio/wav")
    assert "content-encoding" not in full_audio.headers
    assert full_audio.content == audio

    partial_audio = client.get(
        f"/api/media/generated/{line['id']}",
        headers={"Accept-Encoding": "gzip", "Range": "bytes=4-15"},
    )
    assert partial_audio.status_code == 206
    assert "content-encoding" not in partial_audio.headers
    assert partial_audio.headers["content-range"] == f"bytes 4-15/{len(audio)}"
    assert partial_audio.headers["content-length"] == "12"
    assert partial_audio.content == audio[4:16]
