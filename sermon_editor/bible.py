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


_REFERENCE = re.compile(r"^\s*([1-3]?\s*[A-Za-z][A-Za-z ]*?)\.?\s*(\d+)\s*[:.]\s*(\d+)(?:\s*[-\u2013]\s*(\d+))?\s*$")


# Usual short names that are not the first letters of one book only.
_SHORT = {"psalms": "psalm", "songofsongs": "songofsolomon", "jn": "john", "jhn": "john", "jo": "john",
          "mt": "matthew", "mk": "mark", "mrk": "mark", "lk": "luke", "rm": "romans", "jas": "james", "jms": "james",
          "phil": "philippians", "php": "philippians", "phlm": "philemon", "gn": "genesis", "dt": "deuteronomy",
          "jdg": "judges", "jud": "jude", "ezk": "ezekiel", "hb": "hebrews", "rv": "revelation", "pt": "peter",
          "tm": "timothy", "cr": "chronicles", "sm": "samuel", "kgs": "kings", "ths": "thessalonians"}


def find_verses(bible: Bible, reference: str) -> list[Verse]:
    """Read a reference that a person typed, such as `1 cor 10:23-24`."""
    m = _REFERENCE.match(reference)
    if not m:
        raise ValueError("Type a reference such as John 3:16 or John 3:16-18.")
    typed = re.sub(r"\s+", "", m[1]).lower()
    digit, name = re.match(r"([1-3]?)(.*)", typed).groups()
    typed = digit + _SHORT.get(name, name)
    names = {re.sub(r"\s+", "", b).lower(): b for b in bible.books}
    books = [names[typed]] if typed in names else [b for n, b in names.items() if n.startswith(typed)]
    if len(books) != 1:
        raise ValueError(f"{m[1].strip()} is not a book of the Bible." if not books else
                         f"{m[1].strip()} can be {' or '.join(books[:3])}. Type more letters.")
    first, last = int(m[3]), int(m[4] or m[3])
    if not first <= last < first + 60:
        raise ValueError("The last verse must be after the first verse.")
    verses = [bible.by_ref.get((books[0], int(m[2]), n)) for n in range(first, last + 1)]
    if None in verses:
        raise ValueError(f"{books[0]} {m[2]}:{first + verses.index(None)} is not in the {bible.name}.")
    return verses


def _folders() -> list[Path]:
    """Bible files that the user added come first. They can replace a supplied version."""
    from .settings import data_dir

    return [data_dir() / "bibles", DATA / "private", DATA]


def bible_versions() -> list[str]:
    return sorted({p.stem.upper() for folder in _folders() for p in folder.glob("*.txt")})


def load_bible(version: str = "bsb") -> Bible:
    for folder in _folders():
        if (path := folder / f"{version.lower()}.txt").is_file():
            return Bible.load(path)
    raise FileNotFoundError(f"There is no Bible file for {version.upper()}. Add it in Settings.")


def add_bible(src: Path, version: str) -> Bible:
    """Copy a Bible file that the user selected. Reject a file in an incorrect format."""
    version = version.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{2,10}", version):
        raise ValueError("Type a short name for the version, for example NIV.")
    try:
        bible = Bible.load(src)
    except (ValueError, UnicodeDecodeError):
        bible = None
    supplied = Bible.load(DATA / "bsb.txt")
    if bible is None or len(bible.verses) < 1000:
        raise ValueError("This file is not a Bible in the correct format. Each line must have the reference, "
                         "a tab and the text, for example: John 3:16<TAB>For God so loved the world...")
    unknown = sorted({v.book for v in bible.verses} - set(supplied.books))
    if unknown:
        raise ValueError(f"Unknown book names: {', '.join(unknown[:5])}. Use the same names as the "
                         f"supplied Bible, for example {', '.join(supplied.books[:3])}.")
    from .settings import data_dir

    folder = data_dir() / "bibles"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{version.lower()}.txt").write_bytes(src.read_bytes())
    return bible
