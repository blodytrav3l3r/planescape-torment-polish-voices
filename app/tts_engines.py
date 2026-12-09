"""Adapters that keep engine-specific TTS APIs out of the dialogue pipeline."""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any


class VoxCPM2Adapter:
    engine_id = "voxcpm2"

    def __init__(self, model: Any) -> None:
        self._model = model
        self.sample_rate = int(model.tts_model.sample_rate)

    def generate(self, **options: Any) -> Any:
        return self._model.generate(**options)

    def count_tokens(self, text: str) -> int:
        return len(self._model.tts_model.text_tokenizer(text))


class ReverbTTSAdapter:
    engine_id = "reverb"

    def __init__(self, model: Any, cache_size: int = 128) -> None:
        self._model = model
        self.sample_rate = int(model.sample_rate)
        self._cache_size = cache_size
        self._voices: OrderedDict[str, Any] = OrderedDict()
        self._lock = threading.Lock()

    def prepare_voice(self, path: Path, transcript: str, language: str) -> Any:
        normalized_transcript = transcript.strip()
        if not normalized_transcript:
            raise ValueError("Reverb wymaga dokładnej transkrypcji próbki referencyjnej.")
        metadata = path.stat()
        cache_key = hashlib.sha256(
            f"{path.resolve()}|{metadata.st_size}|{metadata.st_mtime_ns}|{language}|{normalized_transcript}".encode("utf-8")
        ).hexdigest()
        with self._lock:
            voice = self._voices.get(cache_key)
            if voice is not None:
                self._voices.move_to_end(cache_key)
                return voice
        voice = self._model.voice(str(path), normalized_transcript, language=language)
        with self._lock:
            self._voices[cache_key] = voice
            self._voices.move_to_end(cache_key)
            while len(self._voices) > self._cache_size:
                self._voices.popitem(last=False)
        return voice

    def generate(self, **options: Any) -> Any:
        return self._model.generate(**options)

    def count_tokens(self, text: str) -> int:
        return len(self._model.tokenizer(text, add_special_tokens=False).input_ids)

    def clear_cache(self) -> None:
        with self._lock:
            self._voices.clear()
