"""Download a pinned model snapshot and emit machine-readable progress on stdout."""

from __future__ import annotations

import json
import os
import sys

from huggingface_hub import hf_hub_download, list_repo_files
from tqdm.auto import tqdm

from app.omnivoice_model import OMNIVOICE_REPOSITORY, OMNIVOICE_REVISION


def emit(payload: dict[str, object]) -> None:
    print(json.dumps(payload, ensure_ascii=False), flush=True)


def main() -> int:
    destination = os.environ["PST_OMNIVOICE_MODEL_DIR"]
    files = list_repo_files(OMNIVOICE_REPOSITORY, revision=OMNIVOICE_REVISION)
    if not files:
        raise RuntimeError("Oficjalne repozytorium OmniVoice nie zwróciło listy plików.")
    completed = 0
    total_files = len(files)
    for filename in files:
        emit({"stage": "downloading", "file": filename, "completed_files": completed, "total_files": total_files})

        class Progress(tqdm):
            def __init__(self, *args, **kwargs):
                kwargs["file"] = sys.stderr
                super().__init__(*args, **kwargs)

            def update(self, n=1):
                result = super().update(n)
                percent = round((completed + (self.n / self.total if self.total else 0)) / total_files * 100)
                emit({"stage": "downloading", "file": filename, "completed_files": completed, "total_files": total_files, "percent": min(99, percent)})
                return result

        hf_hub_download(
            repo_id=OMNIVOICE_REPOSITORY,
            filename=filename,
            revision=OMNIVOICE_REVISION,
            local_dir=destination,
            tqdm_class=Progress,
        )
        completed += 1
    emit({"stage": "complete", "completed_files": completed, "total_files": total_files, "percent": 100})
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        emit({"stage": "error", "error": str(error)})
        raise
