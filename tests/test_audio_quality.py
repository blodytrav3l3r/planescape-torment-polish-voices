import io

import numpy as np
import pytest
import soundfile as sf

from app.audio_quality import analyze_audio, compare_transcripts


def test_transcript_comparison_ignores_punctuation_and_case_but_keeps_polish_diacritics():
    result = compare_transcripts("Ty! Cóż, wymowa jest niewyraźna.", "ty cóż wymowa jest niewyraźna")

    assert result["wer"] == 0
    assert result["cer"] == 0
    assert result["missing_words"] == []


def test_transcript_comparison_normalizes_unicode_composition_without_removing_diacritics():
    result = compare_transcripts("książę", "ksia\u0328z\u0307e\u0328")

    assert result["wer"] == 0


def test_transcript_comparison_reports_mispronounced_and_repeated_words():
    result = compare_transcripts("Ty! Cóż wymowa jest niewyraźna.", "Tai kusz wymowa wymowa jest wyraźna")

    assert result["wer"] == pytest.approx(4 / 5)
    assert result["missing_words"]
    assert result["extra_words"]
    assert result["substitutions"]
    assert result["repeated_words"] == ["wymowa"]


def test_audio_analysis_reports_duration_clipping_and_silence():
    samples = np.zeros(16000, dtype=np.float32)
    samples[1600:14400] = 0.2
    samples[8000] = 1.0
    buffer = io.BytesIO()
    sf.write(buffer, samples, 16000, format="WAV", subtype="PCM_16")

    result = analyze_audio(buffer.getvalue())

    assert result["duration_seconds"] == pytest.approx(1.0)
    assert result["sample_rate"] == 16000
    assert result["clipped_sample_ratio"] > 0
    assert result["leading_silence_seconds"] == pytest.approx(0.1, abs=0.01)
    assert result["trailing_silence_seconds"] == pytest.approx(0.1, abs=0.01)


def test_audio_analysis_rejects_malformed_input():
    with pytest.raises(ValueError, match="audio"):
        analyze_audio(b"not audio")


def test_audio_analysis_does_not_cancel_opposite_phase_stereo_channels():
    channel = np.full(16000, 0.2, dtype=np.float32)
    stereo = np.column_stack((channel, -channel))
    buffer = io.BytesIO()
    sf.write(buffer, stereo, 16000, format="WAV", subtype="PCM_16")

    result = analyze_audio(buffer.getvalue())

    assert result["peak_amplitude"] == pytest.approx(0.2, abs=0.001)
    assert "sygnał jest bardzo cichy" not in result["warnings"]


def test_audio_analysis_rejects_unsupported_sample_rate():
    buffer = io.BytesIO()
    sf.write(buffer, np.full(8000, 0.1, dtype=np.float32), 96000, format="WAV", subtype="PCM_16")

    with pytest.raises(ValueError, match="parametry"):
        analyze_audio(buffer.getvalue())
