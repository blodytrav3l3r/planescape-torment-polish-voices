"""Local Polish IPA reference extracted from word2ipa (CC BY-SA 3.0)."""

from functools import lru_cache
from pathlib import Path
from unicodedata import normalize

LEXICON_PATH = Path(__file__).resolve().parents[1] / "resources/pronunciation/polish-ipa.tsv"
SOURCE_URL = "https://github.com/lggruspe/word2ipa/releases/tag/v2023.09.05"
LICENSE = "CC BY-SA 3.0"


@lru_cache(maxsize=1)
def load_lexicon() -> dict[str, tuple[str, ...]]:
    entries: dict[str, tuple[str, ...]] = {}
    with LEXICON_PATH.open(encoding="utf-8") as source:
        for line in source:
            word, ipa = line.rstrip("\n").split("\t", 1)
            entries[word] = (*entries.get(word, ()), ipa)
    return entries


def lookup(term: str) -> tuple[str, ...]:
    return load_lexicon().get(normalize("NFC", term.strip()).casefold(), ())
