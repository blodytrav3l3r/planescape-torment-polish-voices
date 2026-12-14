from pathlib import Path

from app.model_storage import huggingface_cache_directory, huggingface_home, migrate_huggingface_repositories, migrate_managed_model_directory, resolve_models_root


def test_models_root_uses_project_configuration_and_huggingface_cache_is_inside_it(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    config = {"paths": {"models": "../shared-models"}}

    root = resolve_models_root(tmp_path, config, config_dir, environ={})

    assert root == (tmp_path / "shared-models").resolve()
    assert huggingface_home(root) == root / "cache" / "huggingface"
    assert huggingface_cache_directory(root, environ={}) == root / "cache" / "huggingface" / "hub"


def test_huggingface_home_can_be_overridden_for_existing_integrations(tmp_path):
    models_root = tmp_path / "models"
    override = tmp_path / "custom-cache"

    assert huggingface_cache_directory(models_root, environ={"HF_HOME": str(override)}) == override / "hub"


def test_models_root_environment_override_takes_precedence(tmp_path):
    configured = tmp_path / "configured"
    override = tmp_path / "external" / "models"

    root = resolve_models_root(tmp_path, {"paths": {"models": str(configured)}}, tmp_path, environ={"PST_MODELS_ROOT": str(override)})

    assert root == override.resolve()


def test_cache_migration_copies_only_known_repositories_and_keeps_source(tmp_path):
    legacy = tmp_path / ".tools" / "huggingface"
    source = legacy / "hub" / "models--openbmb--VoxCPM2"
    (source / "snapshots" / "revision-one").mkdir(parents=True)
    (source / "blobs").mkdir()
    (source / "blobs" / "weights").write_bytes(b"weights")
    (source / "snapshots" / "revision-one" / "config.json").write_text("{}", encoding="utf-8")
    (legacy / "hub" / "datasets--unrelated").mkdir()
    destination_home = tmp_path / "models" / "cache" / "huggingface"

    migrated = migrate_huggingface_repositories(legacy, destination_home)

    destination_repo = destination_home / "hub" / "models--openbmb--VoxCPM2"
    assert migrated == ["openbmb/VoxCPM2"]
    assert (destination_repo / "blobs" / "weights").read_bytes() == b"weights"
    assert source.exists()
    assert not (destination_home / "hub" / "datasets--unrelated").exists()


def test_cache_migration_prefers_complete_repo_over_partial_new_root_cache(tmp_path):
    model_cache = tmp_path / "models" / "cache" / "huggingface" / "hub" / "models--openbmb--VoxCPM2"
    legacy_cache = tmp_path / ".tools" / "huggingface" / "hub" / "models--openbmb--VoxCPM2"
    partial_snapshot = model_cache / "snapshots" / "partial"
    complete_snapshot = legacy_cache / "snapshots" / "complete"
    partial_snapshot.mkdir(parents=True)
    complete_snapshot.mkdir(parents=True)
    (partial_snapshot / "config.json").write_text("{}", encoding="utf-8")
    (complete_snapshot / "config.json").write_text("{}", encoding="utf-8")
    (complete_snapshot / "model.safetensors").write_bytes(b"complete")
    destination_home = tmp_path / "custom-models" / "cache" / "huggingface"

    migrated = migrate_huggingface_repositories((model_cache.parents[1], legacy_cache.parents[1]), destination_home)

    assert migrated == ["openbmb/VoxCPM2"]
    target_snapshot = destination_home / "hub" / "models--openbmb--VoxCPM2" / "snapshots" / "complete"
    assert (target_snapshot / "model.safetensors").read_bytes() == b"complete"
    assert not (destination_home / "hub" / "models--openbmb--VoxCPM2" / "snapshots" / "partial").exists()


def test_cache_migration_rejects_redirected_candidate_before_inspecting_it(monkeypatch, tmp_path):
    import app.local_models as local_models
    import app.model_storage as storage

    managed_home = tmp_path / "models" / "cache" / "huggingface"
    legacy_home = tmp_path / ".tools" / "huggingface"
    managed_repo = managed_home / "hub" / "models--openbmb--VoxCPM2"
    legacy_repo = legacy_home / "hub" / "models--openbmb--VoxCPM2"
    (managed_repo / "snapshots" / "partial").mkdir(parents=True)
    (legacy_repo / "snapshots" / "complete").mkdir(parents=True)
    original_redirect_check = storage._is_unexpected_redirect

    def reject_legacy_repo(path):
        if path == legacy_repo:
            return True
        return original_redirect_check(path)

    def fail_inspection(*args, **kwargs):
        raise AssertionError("Redirected cache must be rejected before inspection")

    monkeypatch.setattr(storage, "_is_unexpected_redirect", reject_legacy_repo)
    monkeypatch.setattr(local_models, "inspect_hub_model", fail_inspection)

    try:
        migrate_huggingface_repositories((managed_home, legacy_home), tmp_path / "destination")
    except ValueError as error:
        assert "Nieprawidłowy katalog cache modelu" in str(error)
    else:
        raise AssertionError("Expected the redirected candidate to be rejected")


def test_cache_migration_keeps_an_existing_model_repository_and_preserves_legacy_source(tmp_path):
    source_home = tmp_path / "legacy"
    destination_home = tmp_path / "models" / "cache" / "huggingface"
    source_repo = source_home / "hub" / "models--openbmb--VoxCPM2"
    destination_repo = destination_home / "hub" / "models--openbmb--VoxCPM2"
    source_repo.mkdir(parents=True)
    destination_repo.mkdir(parents=True)
    (source_repo / "file").write_text("source", encoding="utf-8")
    (destination_repo / "file").write_text("different", encoding="utf-8")

    migrated = migrate_huggingface_repositories(source_home, destination_home)

    assert migrated == []
    assert (source_repo / "file").read_text(encoding="utf-8") == "source"
    assert (destination_repo / "file").read_text(encoding="utf-8") == "different"


def test_cache_migration_repairs_incomplete_destination_and_keeps_backup(tmp_path):
    source_home = tmp_path / "legacy"
    destination_home = tmp_path / "models" / "cache" / "huggingface"
    source_repo = source_home / "hub" / "models--openbmb--VoxCPM2"
    destination_repo = destination_home / "hub" / "models--openbmb--VoxCPM2"
    snapshot = source_repo / "snapshots" / "complete"
    snapshot.mkdir(parents=True)
    (snapshot / "config.json").write_text("{}", encoding="utf-8")
    (snapshot / "model.safetensors").write_bytes(b"complete-model")
    incomplete_snapshot = destination_repo / "snapshots" / "partial"
    incomplete_snapshot.mkdir(parents=True)
    (incomplete_snapshot / "config.json").write_text("{}", encoding="utf-8")
    (destination_repo / "previous-data").write_text("keep", encoding="utf-8")

    migrated = migrate_huggingface_repositories(source_home, destination_home)

    assert migrated == ["openbmb/VoxCPM2"]
    assert (destination_repo / "snapshots" / "complete" / "model.safetensors").read_bytes() == b"complete-model"
    backups = list(destination_repo.parent.glob(".models--openbmb--VoxCPM2.incomplete-backup-*"))
    assert len(backups) == 1
    assert (backups[0] / "previous-data").read_text(encoding="utf-8") == "keep"
    assert source_repo.exists()


def test_cache_migration_restores_incomplete_destination_if_publish_fails(monkeypatch, tmp_path):
    import app.model_storage as storage

    source_home = tmp_path / "legacy"
    destination_home = tmp_path / "models" / "cache" / "huggingface"
    source_repo = source_home / "hub" / "models--openbmb--VoxCPM2"
    destination_repo = destination_home / "hub" / "models--openbmb--VoxCPM2"
    snapshot = source_repo / "snapshots" / "complete"
    snapshot.mkdir(parents=True)
    (snapshot / "config.json").write_text("{}", encoding="utf-8")
    (snapshot / "model.safetensors").write_bytes(b"complete-model")
    incomplete_snapshot = destination_repo / "snapshots" / "partial"
    incomplete_snapshot.mkdir(parents=True)
    (incomplete_snapshot / "config.json").write_text("{}", encoding="utf-8")
    (destination_repo / "previous-data").write_text("keep", encoding="utf-8")
    original_replace = storage.os.replace
    replacements = 0

    def fail_publish(source, destination):
        nonlocal replacements
        replacements += 1
        if replacements == 2:
            raise OSError("simulated publish failure")
        return original_replace(source, destination)

    monkeypatch.setattr(storage.os, "replace", fail_publish)

    try:
        migrate_huggingface_repositories(source_home, destination_home)
    except OSError as error:
        assert "simulated publish failure" in str(error)
    else:
        raise AssertionError("Expected the cache publish to fail")

    assert (destination_repo / "previous-data").read_text(encoding="utf-8") == "keep"
    assert not list(destination_repo.parent.glob(".models--openbmb--VoxCPM2.incomplete-backup-*"))
    assert not (destination_repo.parent / ".models--openbmb--VoxCPM2.migration").exists()
    assert source_repo.exists()


def test_cache_migration_recovers_a_staging_directory_after_interruption(tmp_path):
    source_home = tmp_path / "legacy"
    destination_home = tmp_path / "models" / "cache" / "huggingface"
    source_repo = source_home / "hub" / "models--openbmb--VoxCPM2"
    (source_repo / "blobs").mkdir(parents=True)
    (source_repo / "blobs" / "weights").write_bytes(b"valid")
    staging = destination_home / "hub" / ".models--openbmb--VoxCPM2.migration"
    staging.mkdir(parents=True)
    (staging / "partial").write_bytes(b"partial")

    migrated = migrate_huggingface_repositories(source_home, destination_home)

    assert migrated == ["openbmb/VoxCPM2"]
    assert not staging.exists()
    assert (destination_home / "hub" / "models--openbmb--VoxCPM2" / "blobs" / "weights").read_bytes() == b"valid"


def test_cache_migration_detects_same_size_corruption_in_new_copy(monkeypatch, tmp_path):
    import app.model_storage as storage

    source_home = tmp_path / "legacy"
    destination_home = tmp_path / "models" / "cache" / "huggingface"
    source_repo = source_home / "hub" / "models--openbmb--VoxCPM2"
    (source_repo / "blobs").mkdir(parents=True)
    (source_repo / "blobs" / "weights").write_bytes(b"valid")
    original_copytree = storage.shutil.copytree

    def corrupt_staging_copy(*args, **kwargs):
        result = original_copytree(*args, **kwargs)
        source, destination = Path(args[0]), Path(args[1])
        if source.name == "models--openbmb--VoxCPM2":
            (destination / "blobs" / "weights").write_bytes(b"wrong")
        return result

    monkeypatch.setattr(storage.shutil, "copytree", corrupt_staging_copy)

    try:
        migrate_huggingface_repositories(source_home, destination_home)
    except OSError as error:
        assert "Kontrola kopii" in str(error)
    else:
        raise AssertionError("Expected the migration to detect same-size corruption")

    assert (source_repo / "blobs" / "weights").read_bytes() == b"valid"
    assert not (destination_home / "hub" / "models--openbmb--VoxCPM2").exists()


def test_custom_whisper_path_is_copied_into_model_store_without_deleting_source(tmp_path):
    source = tmp_path / "old-whisper"
    destination = tmp_path / "models" / "asr" / "whisper-large-v3-turbo"
    source.mkdir(parents=True)
    (source / "config.json").write_text("{}", encoding="utf-8")
    (source / "model.safetensors").write_bytes(b"weights")

    migrated = migrate_managed_model_directory(source, destination)

    assert migrated is True
    assert (destination / "config.json").read_text(encoding="utf-8") == "{}"
    assert (destination / "model.safetensors").read_bytes() == b"weights"
    assert source.exists()


def test_custom_whisper_migration_does_not_overwrite_existing_destination(tmp_path):
    source = tmp_path / "old-whisper"
    destination = tmp_path / "models" / "asr" / "whisper-large-v3-turbo"
    source.mkdir(parents=True)
    destination.mkdir(parents=True)
    (source / "model.safetensors").write_bytes(b"source")
    (destination / "model.safetensors").write_bytes(b"destination")

    migrated = migrate_managed_model_directory(source, destination)

    assert migrated is False
    assert (source / "model.safetensors").read_bytes() == b"source"
    assert (destination / "model.safetensors").read_bytes() == b"destination"
