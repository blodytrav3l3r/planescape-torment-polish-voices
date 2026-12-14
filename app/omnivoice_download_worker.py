"""Download a pinned OmniVoice snapshot and emit shared byte progress events."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from app.model_downloads import download_hub_repository
from app.omnivoice_model import OMNIVOICE_REPOSITORY, OMNIVOICE_REVISION


def emit(payload: dict[str, object]) -> None:
    print(json.dumps(payload, ensure_ascii=False), flush=True)


def main() -> int:
    destination = os.environ["PST_OMNIVOICE_MODEL_DIR"]
    download_hub_repository(
        OMNIVOICE_REPOSITORY,
        Path(destination),
        emit,
        threading.Event(),
        revision=OMNIVOICE_REVISION,
        destination=Path(destination),
    )
    emit({"stage": "complete", "percent": 100, "message": "Pobrano wszystkie pliki OmniVoice."})
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        emit({"stage": "error", "error": str(error)})
        raise
