"""Generate a separate STRREF 706 listening test using current project settings."""

import datetime
import json
import uuid

import numpy as np
import soundfile as sf

from app import server as studio
from app.model_storage import huggingface_cache_directory
from app.local_models import validate_hub_cache_root


def main():
    from voxcpm import VoxCPM

    state = studio.state_snapshot()
    if state.get("tts_engine", "voxcpm2") != "voxcpm2":
        raise RuntimeError("Wybierz VoxCPM2 przed testem.")
    if studio.voxcpm2_adapter_selection() is not None:
        raise RuntimeError("Test wymaga uwzględnienia aktywnego adaptera LoRA.")
    cache = validate_hub_cache_root(huggingface_cache_directory(studio.MODEL_ROOT))
    snapshot = studio._validated_hub_snapshot(cache, "openbmb/VoxCPM2", studio.VOXCPM2_REVISION)
    model = studio.VoxCPM2Adapter(VoxCPM.from_pretrained(
        str(snapshot), load_denoiser=False, optimize=False, device="cuda", local_files_only=True,
    ))
    line = next(item for item in studio.LINE_BY_ID.values() if item["strref"] == 706)
    segments = studio.line_synthesis_segments(line, studio.effective_polish_text(line, state), "voxcpm2")
    parts, details, previous = [], [], None
    for segment in segments:
        speaker = segment.get("speaker_id", studio.NARRATOR_PROFILE_ID)
        profile, reference, _ = studio.profile_reference(speaker, state)
        if not profile or not reference:
            raise RuntimeError(f"Brak referencji {speaker}")
        prompt, transcript = studio.hifi_prompt_reference(speaker, profile, state)
        controlled = studio.normalized_voice_controls({}, profile.get("controls"))["mode"] == "controlled"
        instruction = " ".join(filter(None, (
            studio.acting_instruction(studio.applicable_acting_direction(segment, state)) if controlled else "",
            segment.get("inline_instruction", "") if controlled else "",
        )))
        speech = studio.speech_text_for_speaker(segment["text"], speaker, state)
        options = studio.engine_generation_options("voxcpm2", model, speech, profile, reference,
            performance_instruction=instruction, prompt_path=prompt, prompt_transcript=transcript)
        print(f"Generuję segment {len(details) + 1} · {speaker}", flush=True)
        with studio.synthesis_reference(profile, reference) as normalized:
            options = {**options, "reference_wav_path": str(normalized)}
            if options.get("prompt_wav_path") == str(reference):
                options = {**options, "prompt_wav_path": str(normalized)}
            audio = np.asarray(model.generate(**options), dtype=np.float32).reshape(-1)
        if previous is not None and previous != speaker:
            parts.append(np.zeros(round(model.sample_rate * .18), dtype=np.float32))
        parts.append(audio)
        details.append({"speaker": speaker, "text": speech, "reference": str(reference), "hifi": str(prompt) if prompt else None})
        previous = speaker
    combined = studio.finish_generated_audio(np.concatenate(parts), model.sample_rate)
    directory = studio.ROOT / "generated/voxcpm2-qa" / ("STRREF-706-current-" + uuid.uuid4().hex[:8])
    directory.mkdir(parents=True)
    wav = directory / "STRREF-706-current.wav"
    sf.write(wav, combined, model.sample_rate, subtype="PCM_16")
    (directory / "test-manifest.json").write_text(json.dumps({
        "strref": 706, "engine": "voxcpm2", "optimized": False,
        "created": datetime.datetime.now().astimezone().isoformat(),
        "segments": details, "active_audio_changed": False,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"WYNIK {wav} · {len(combined) / model.sample_rate:.2f} s", flush=True)


if __name__ == "__main__":
    main()
