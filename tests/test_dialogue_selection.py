from fastapi import HTTPException
import pytest

from app.dialogue_selection import validated_dialogue_selection_filters


def test_validated_dialogue_selection_filters_normalizes_empty_choices():
    result = validated_dialogue_selection_filters({"speaker_id": "morte", "group_id": "", "q": "  blade  "}, {"morte"})

    assert result["speaker_id"] == "morte"
    assert result["group_id"] == ""
    assert result["q"] == "  blade  "
    assert result["audio_status"] is None
    assert result["dubbing"] is None
    assert result["voice_structure"] is None


@pytest.mark.parametrize(
    ("payload", "character_ids", "status_code"),
    [
        ({"speaker_id": "missing"}, {"morte"}, 404),
        ({"group_id": "unknown"}, {"morte"}, 400),
        ({"audio_status": "broken"}, {"morte"}, 400),
        ({"dubbing": "broken"}, {"morte"}, 400),
        ({"voice_structure": "broken"}, {"morte"}, 400),
        ({"hide_polish_audio": "yes"}, {"morte"}, 400),
    ],
)
def test_validated_dialogue_selection_filters_rejects_invalid_values(payload, character_ids, status_code):
    with pytest.raises(HTTPException) as error:
        validated_dialogue_selection_filters(payload, character_ids)

    assert error.value.status_code == status_code
