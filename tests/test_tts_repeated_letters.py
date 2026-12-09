import unittest
from pathlib import Path

from app.server import generation_options


class RepeatedLetterSpeechTests(unittest.TestCase):
    def test_stretched_sibilant_keeps_a_separator_before_the_complete_word(self) -> None:
        options = generation_options(
            "Długo ssspałem.",
            {"controls": {"mode": "controlled", "accent": "polish", "pitch": "natural"}},
            Path("reference.wav"),
        )

        self.assertTrue(options["text"].endswith("Długo sss, spałem."))
        self.assertIn("short expressive pause", options["text"])

    def test_ordinary_text_does_not_get_a_repeated_sound_instruction(self) -> None:
        options = generation_options(
            "Długo spałem.",
            {"controls": {"mode": "controlled", "accent": "polish", "pitch": "natural"}},
            Path("reference.wav"),
        )

        self.assertTrue(options["text"].endswith("Długo spałem."))
        self.assertNotIn("flow directly into the following word", options["text"])

    def test_repeated_vowel_keeps_a_separator_before_the_complete_word(self) -> None:
        options = generation_options(
            "aaaale dobrze.",
            {"controls": {"mode": "controlled", "accent": "polish", "pitch": "natural"}},
            Path("reference.wav"),
        )

        self.assertTrue(options["text"].endswith("aaaa, ale dobrze."))

    def test_explicit_separator_marks_a_two_letter_stretched_sound(self) -> None:
        options = generation_options(
            "aa, ale dobrze.",
            {"controls": {"mode": "controlled", "accent": "polish", "pitch": "natural"}},
            Path("reference.wav"),
        )

        self.assertIn("short expressive pause", options["text"])


if __name__ == "__main__":
    unittest.main()
