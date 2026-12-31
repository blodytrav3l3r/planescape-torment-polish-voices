"""Pronunciation rule and TTS text preview routes."""

from __future__ import annotations

import uuid
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import APIRouter, Body, HTTPException, Query


@dataclass(frozen=True)
class PronunciationRouterDependencies:
    lexicon_lookup: Callable[[str], list[str]]
    lexicon_source: str
    lexicon_license: str
    state_snapshot: Callable[[], dict[str, Any]]
    update_state: Callable[[Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]]
    job_lock: Callable[[], AbstractContextManager[None]]
    valid_profile_id: Callable[[str], bool]
    narrator_profile_id: Callable[[], str]
    pronunciation_preview: Callable[[str], dict[str, Any]]
    strip_inline_voice_styles: Callable[[str], str]
    speech_text_for_speaker: Callable[[str, str, dict[str, Any]], str]
    clean_target_tts_text: Callable[[str], str]


@dataclass(frozen=True)
class PronunciationRouteHandlers:
    dependencies: PronunciationRouterDependencies

    def lookup_lexicon(self, term: str = Query(..., min_length=1, max_length=120)) -> dict[str, Any]:
        dependencies = self.dependencies
        return {
            "term": term,
            "pronunciations": dependencies.lexicon_lookup(term),
            "source": dependencies.lexicon_source,
            "license": dependencies.lexicon_license,
        }

    def list_rules(self, speaker_id: str | None = None) -> dict[str, Any]:
        dependencies = self.dependencies
        rules = dependencies.state_snapshot().get("pronunciation_rules", [])
        if speaker_id is None:
            return {"rules": rules}
        if not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        return {"rules": [rule for rule in rules if rule.get("speaker_id") in (None, speaker_id)]}

    def create_rule(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        dependencies = self.dependencies
        term = payload.get("term")
        spoken_as = payload.get("spoken_as")
        speaker_id = payload.get("speaker_id") or None
        if not isinstance(term, str) or not term.strip() or len(term.strip()) > 120 or "\n" in term:
            raise HTTPException(status_code=400, detail="Wpisz frazę do 120 znaków w jednym wierszu.")
        if not isinstance(spoken_as, str) or not spoken_as.strip() or len(spoken_as.strip()) > 160 or "\n" in spoken_as:
            raise HTTPException(status_code=400, detail="Wpisz zapis wymowy do 160 znaków w jednym wierszu.")
        if any(character in term + spoken_as for character in "<>[]"):
            raise HTTPException(status_code=400, detail="Reguła nie może zawierać znaczników ani nawiasów sterujących.")
        if speaker_id and not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        rule = {
            "id": uuid.uuid4().hex, "term": term.strip(), "spoken_as": spoken_as.strip(),
            "speaker_id": speaker_id, "enabled": True,
        }
        with dependencies.job_lock():
            def append_rule(current: dict[str, Any]) -> dict[str, Any]:
                rules = current.get("pronunciation_rules", [])
                if len(rules) >= 500:
                    raise HTTPException(status_code=409, detail="Osiągnięto limit 500 reguł wymowy.")
                return {**current, "pronunciation_rules": [*rules, rule]}

            dependencies.update_state(append_rule)
        return rule

    def delete_rule(self, rule_id: str) -> dict[str, Any]:
        dependencies = self.dependencies
        with dependencies.job_lock():
            found = any(
                item.get("id") == rule_id
                for item in dependencies.state_snapshot().get("pronunciation_rules", [])
            )
            if not found:
                raise HTTPException(status_code=404, detail="Nie znaleziono reguły wymowy.")
            dependencies.update_state(lambda current: {
                **current,
                "pronunciation_rules": [
                    item for item in current.get("pronunciation_rules", []) if item.get("id") != rule_id
                ],
            })
        return {"deleted": rule_id}

    def get_tts_preview(self, line_id: str) -> dict[str, Any]:
        return self.dependencies.pronunciation_preview(line_id)

    def preview_text(self, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        dependencies = self.dependencies
        text = payload.get("text")
        speaker_id = payload.get("speaker_id", dependencies.narrator_profile_id())
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            raise HTTPException(status_code=400, detail="Wpisz tekst do podglądu (maksymalnie 4000 znaków).")
        if not isinstance(speaker_id, str) or not dependencies.valid_profile_id(speaker_id):
            raise HTTPException(status_code=404, detail="Nie znaleziono postaci.")
        state = dependencies.state_snapshot()
        plain_text = dependencies.strip_inline_voice_styles(text)
        speech_text = dependencies.speech_text_for_speaker(plain_text, speaker_id, state)
        return {
            "source_text": text,
            "speech_text": dependencies.clean_target_tts_text(speech_text),
            "speaker_id": speaker_id,
        }


def create_pronunciation_router(
    dependencies: PronunciationRouterDependencies,
) -> tuple[APIRouter, PronunciationRouteHandlers]:
    handlers = PronunciationRouteHandlers(dependencies)
    router = APIRouter()
    router.add_api_route("/api/polish-lexicon", handlers.lookup_lexicon, methods=["GET"], name="lookup_polish_lexicon")
    router.add_api_route("/api/pronunciation-rules", handlers.list_rules, methods=["GET"], name="list_pronunciation_rules")
    router.add_api_route("/api/pronunciation-rules", handlers.create_rule, methods=["POST"], status_code=201, name="create_pronunciation_rule")
    router.add_api_route("/api/pronunciation-rules/{rule_id}", handlers.delete_rule, methods=["DELETE"], name="delete_pronunciation_rule")
    router.add_api_route("/api/dialogues/{line_id}/tts-preview", handlers.get_tts_preview, methods=["GET"], name="get_tts_text_preview")
    router.add_api_route("/api/pronunciation-preview", handlers.preview_text, methods=["POST"], name="preview_pronunciation_text")
    return router, handlers
