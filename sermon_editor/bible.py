"""Bible text: loading, word normalising and lookup."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "bibles"

_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_LINE = re.compile(r"^(.+?) (\d+):(\d+)\t(.*)$")


def stem(word: str) -> str:
    """Small, predictable stemmer. Both sides use it, so it must only be consistent."""
    word = word.split("'")[0]
    for suffix, minimum in (("ing", 4), ("ed", 4), ("es", 4), ("s", 3), ("e", 4)):
        if word.endswith(suffix) and not word.endswith("ss") and len(word) - len(suffix) >= minimum:
            return word[: -len(suffix)]
    return word


def tokens(text: str) -> list[str]:
    return [stem(w) for w in _WORD.findall(text.lower().replace("\u2019", "'"))]


@dataclass(frozen=True)
class Verse:
    index: int
    book: str
    chapter: int
    number: int
    text: str

    @property
    def ref(self) -> str:
        return f"{self.book} {self.chapter}:{self.number}"


class Bible:
    def __init__(self, name: str, verses: list[Verse]):
        if not verses:
            raise ValueError(f"The Bible file for {name} has no verses.")
        self.name = name
        self.verses = verses
        self.by_ref = {(v.book, v.chapter, v.number): v for v in verses}
        self.chapters: dict[tuple[str, int], list[Verse]] = {}
        for v in verses:
            self.chapters.setdefault((v.book, v.chapter), []).append(v)
        self.books = list(dict.fromkeys(v.book for v in verses))

    @classmethod
    def load(cls, path: Path) -> Bible:
        """Read lines in the form `John 3:16<TAB>text`. Other lines are ignored."""
        verses: list[Verse] = []
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            m = _LINE.match(line)
            if m and m[4].strip():
                verses.append(Verse(len(verses), m[1], int(m[2]), int(m[3]), m[4].strip()))
        return cls(path.stem.upper(), verses)

    @cached_property
    def tokens(self) -> list[list[str]]:
        return [tokens(v.text) for v in self.verses]

    @cached_property
    def weight(self) -> dict[str, float]:
        """Rare words have more weight than common words. Range: 0 to 1."""
        count = Counter(t for verse in self.tokens for t in set(verse))
        top = math.log(len(self.verses))
        return {t: max(0.05, math.log(len(self.verses) / c) / top) for t, c in count.items()}


def load_bible(version: str = "bsb") -> Bible:
    for path in (DATA / "private" / f"{version.lower()}.txt", DATA / f"{version.lower()}.txt"):
        if path.is_file():
            return Bible.load(path)
    raise FileNotFoundError(f"No Bible file for {version}. Put {version.lower()}.txt in {DATA / 'private'}")
