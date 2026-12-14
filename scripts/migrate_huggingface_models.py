"""Non-destructive migration of model weights and user voice assets."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.model_storage import huggingface_home, migrate_huggingface_repositories, migrate_managed_model_directory, resolve_models_root
from scripts.build_dialogue_manifest import configured_path, load_config


def main() -> int:
    config, config_dir = load_config()
    models_root = resolve_models_root(ROOT, config, config_dir)
    destination_home = huggingface_home(models_root)
    default_models_root = ROOT / "models"
    legacy_home = ROOT / ".tools" / "huggingface"
    legacy_models_home = default_models_root / "cache" / "huggingface"
    whisper_source = configured_path(config, "paths", "asr_model", config_dir, "../models/asr/whisper-large-v3-turbo")
    whisper_destination = models_root / "asr" / "whisper-large-v3-turbo"
    if legacy_home.resolve() == destination_home.resolve():
        migrated_repositories: list[str] = []
    else:
        try:
            migrated_repositories = migrate_huggingface_repositories((legacy_models_home, legacy_home), destination_home)
        except (OSError, ValueError) as error:
            print(f"Nie udało się przenieść cache modeli do {destination_home}: {error}")
            print("Stary cache pozostaje bez zmian. Popraw kolizję lub uprawnienia i uruchom aplikację ponownie.")
            return 1
    try:
        whisper_migrated = migrate_managed_model_directory(whisper_source, whisper_destination)
    except (OSError, ValueError) as error:
        print(f"Nie udało się umieścić Whispera w {whisper_destination}: {error}")
        print("Pliki źródłowe pozostają bez zmian. Popraw kolizję lub uprawnienia i uruchom aplikację ponownie.")
        return 1
    if not whisper_migrated and whisper_source.exists() and whisper_source.resolve() != whisper_destination.resolve() and whisper_destination.exists():
        print(f"Pominięto Whispera: katalog docelowy już istnieje; źródło pozostaje zachowane.")
    for repository in migrated_repositories:
        print(f"Skopiowano cache {repository} do {destination_home}. Oryginał zachowano.")
    if whisper_migrated:
        print(f"Skopiowano Whispera do {whisper_destination}. Oryginał zachowano.")
    managed_directories = (
        ("OmniVoice", default_models_root / "tts" / "omnivoice", models_root / "tts" / "omnivoice"),
        ("adaptery OmniVoice", default_models_root / "tts" / "omnivoice-adapters", models_root / "tts" / "omnivoice-adapters"),
        ("pliki głosów", default_models_root / "voices", models_root / "voices"),
    )
    copied_managed = []
    for label, source, destination in managed_directories:
        try:
            if migrate_managed_model_directory(source, destination):
                copied_managed.append(label)
            elif source.exists() and source.resolve() != destination.resolve() and destination.exists():
                print(f"Pominięto {label}: katalog docelowy już istnieje; źródło pozostaje zachowane.")
        except (OSError, ValueError) as error:
            print(f"Nie udało się skopiować {label} do {destination}: {error}")
            print("Pliki źródłowe pozostają bez zmian. Popraw kolizję lub uprawnienia i uruchom aplikację ponownie.")
            return 1
    for label in copied_managed:
        print(f"Skopiowano {label} do katalogu modeli. Oryginał zachowano.")
    if not migrated_repositories and not whisper_migrated and not copied_managed:
        print("Brak nowych plików do migracji. Stan i kompletność wag sprawdź w zakładce Modele lokalne.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
