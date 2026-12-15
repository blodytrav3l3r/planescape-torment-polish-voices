"""Generate an isolated full STRREF 706 listening test with local Drama 3 Q3."""
import json
import time
import uuid

import numpy as np
import soundfile as sf

from app import server as studio
from app.drama3_runtime import Drama3Adapter, drama3_model_path, drama3_options


def main():
    state = studio.state_snapshot()
    line = next(item for item in studio.LINE_BY_ID.values() if item['strref'] == 706)
    segments = studio.line_synthesis_segments(line, studio.effective_polish_text(line, state), 'voxcpm2')
    model = Drama3Adapter(studio.ROOT, drama3_model_path(studio.MODEL_ROOT, 'q3'), 'drama3-q3')
    output = studio.ROOT / 'generated/drama3-qa' / ('STRREF-706-q3-full-' + uuid.uuid4().hex[:8])
    output.mkdir(parents=True)
    parts, records, previous = [], [], None
    started = time.perf_counter()
    for index, segment in enumerate(segments):
        speaker = segment.get('speaker_id', studio.NARRATOR_PROFILE_ID)
        profile, reference, _ = studio.profile_reference(speaker, state)
        prompt, transcript = studio.hifi_prompt_reference(speaker, profile, state)
        if speaker == 'deion':
            sample = next(item for item in state['voice_samples']['deion'] if item['id'] == 'f97c648411f844c28321a63f049ea176')
            prompt = studio.VOICE_SAMPLE_DIR / 'deion' / (sample['id'] + '.wav')
            transcript = studio.confirmed_voice_sample_transcript(sample)
        source = prompt or reference
        transcript = transcript or profile.get('transcript', '')
        speech = studio.clean_target_tts_text(studio.speech_text_for_speaker(segment['text'], speaker, state))
        print(f'Segment {index + 1} · {speaker}', flush=True)
        tick = time.perf_counter()
        with studio.synthesis_reference(profile, source) as normalized:
            options = drama3_options(speech, normalized, transcript, {'cpu_expert_layers': 12})
            audio = model.generate(**options)
        if previous is not None and previous != speaker:
            parts.append(np.zeros(round(model.sample_rate * .18), dtype=np.float32))
        parts.append(audio)
        previous = speaker
        records.append({'speaker': speaker, 'text': speech, 'reference': str(source), 'reference_transcript': transcript,
                        'settings': options['options'], 'seconds': round(time.perf_counter() - tick, 2),
                        'audio_seconds': round(len(audio) / model.sample_rate, 2)})
    audio = studio.finish_generated_audio(np.concatenate(parts), model.sample_rate)
    wav = output / 'STRREF-706-Q3-full.wav'
    sf.write(wav, audio, model.sample_rate, subtype='PCM_16')
    manifest = {'strref': 706, 'engine': 'drama3-q3', 'seconds': round(time.perf_counter() - started, 2),
                'audio_seconds': round(len(audio) / model.sample_rate, 2), 'segments': records, 'active_audio_changed': False}
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'COMPLETE {wav} · {manifest["seconds"]} s', flush=True)


if __name__ == '__main__':
    main()
