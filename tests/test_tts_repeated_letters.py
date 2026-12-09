import unittest
from pathlib import Path

from app.server import generation_options


class RepeatedLetterSpeechTests(unittest.TestCase):
    def test_repeated_sibilant_prefix_is_removed_from_the_tts_text(self) -> None:
        options = generation_options(
            "Długo ssspałem.",
            {"controls": {"mode": "controlled", "accent": "polish", "pitch": "natural"}},
            Path("reference.wav"),
        )

        self.assertTrue(options["text"].endswith("Długo spałem."))
        self.assertNotIn("sss", options["text"])

    def test_ordinary_text_does_not_get_a_repeated_sound_instruction(self) -> None:
        options = generation_options(
            "Długo spałem.",
            {"controls": {"mode": "controlled", "accent": "polish", "pitch": "natural"}},
            Path("reference.wav"),
        )

        self.assertTrue(options["text"].endswith("Długo spałem."))
        self.assertNotIn("flow directly into the following word", options["text"])

    def test_repeated_vowel_prefix_is_removed_from_the_tts_text(self) -> None:
        options = generation_options(
            "aaaale dobrze.",
            {"controls": {"mode": "controlled", "accent": "polish", "pitch": "natural"}},
            Path("reference.wav"),
        )

        self.assertTrue(options["text"].endswith("ale dobrze."))

    def test_repeated_letters_at_word_end_are_collapsed(self) -> None:
        options = generation_options(
            "Ignussss.",
            {"controls": {"mode": "controlled", "accent": "polish", "pitch": "natural"}},
            Path("reference.wav"),
        )

        self.assertTrue(options["text"].endswith("Ignus."))

    def test_explicit_repeated_marker_and_separator_are_removed(self) -> None:
        options = generation_options(
            "Długo sss, spałem.",
            {"controls": {"mode": "controlled", "accent": "polish", "pitch": "natural"}},
            Path("reference.wav"),
        )

        self.assertTrue(options["text"].endswith("Długo spałem."))

    def test_two_letter_marker_and_separator_are_removed(self) -> None:
        options = generation_options(
            "aa, ale dobrze.",
            {"controls": {"mode": "controlled", "accent": "polish", "pitch": "natural"}},
            Path("reference.wav"),
        )

        self.assertTrue(options["text"].endswith("ale dobrze."))


if __name__ == "__main__":
    unittest.main()
