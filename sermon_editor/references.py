"""Find spoken Bible references in a transcript."""

from __future__ import annotations

import re
from dataclasses import dataclass

BOOKS = [
    "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy", "Joshua", "Judges", "Ruth",
    "1 Samuel", "2 Samuel", "1 Kings", "2 Kings", "1 Chronicles", "2 Chronicles", "Ezra",
    "Nehemiah", "Esther", "Job", "Psalm", "Proverbs", "Ecclesiastes", "Song of Solomon", "Isaiah",
    "Jeremiah", "Lamentations", "Ezekiel", "Daniel", "Hosea", "Joel", "Amos", "Obadiah", "Jonah",
    "Micah", "Nahum", "Habakkuk", "Zephaniah", "Haggai", "Zechariah", "Malachi", "Matthew", "Mark",
    "Luke", "John", "Acts", "Romans", "1 Corinthians", "2 Corinthians", "Galatians", "Ephesians",
    "Philippians", "Colossians", "1 Thessalonians", "2 Thessalonians", "1 Timothy", "2 Timothy",
    "Titus", "Philemon", "Hebrews", "James", "1 Peter", "2 Peter", "1 John", "2 John", "3 John",
    "Jude", "Revelation",
]
_ALIASES = {"psalms": "Psalm", "proverb": "Proverbs", "song of songs": "Song of Solomon",
            "revelations": "Revelation", "roman": "Romans", "philippian": "Philippians"}
# These names are not used for persons or usual words, so the name alone sets the book.
_CLEAR = {"Genesis", "Exodus", "Leviticus", "Deuteronomy", "Psalm", "Proverbs", "Ecclesiastes",
          "Isaiah", "Lamentations", "Romans", "1 Corinthians", "2 Corinthians", "Galatians",
          "Ephesians", "Philippians", "Colossians", "1 Thessalonians", "2 Thessalonians", "Hebrews",
          "Revelation"}

_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
          "fifteen sixteen seventeen eighteen nineteen").split()
_TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_ORDINAL = {"first": "1", "second": "2", "third": "3", "1st": "1", "2nd": "2", "3rd": "3",
            "one": "1", "two": "2", "three": "3", "1": "1", "2": "2", "3": "3"}

_name: dict[str, str] = {}
for _b in BOOKS:
    if _b[0].isdigit():
        for _spoken, _digit in _ORDINAL.items():
            if _digit == _b[0]:
                _name[f"{_spoken} {_b[2:].lower()}"] = _b
    else:
        _name[_b.lower()] = _b
_name.update(_ALIASES)

_number_words = "|".join([rf"(?:{'|'.join(_TENS)})(?:[ -](?:{'|'.join(_UNITS[1:10])}))?", *reversed(_UNITS)])
_NUM = rf"(?:\d{{1,3}}(?!\d)|\b(?:{_number_words})\b)"
_BOOK = "|".join(sorted(map(re.escape, _name), key=len, reverse=True))
_FULL = re.compile(
    rf"\b(?P<book>{_BOOK})\b[,.]?"
    rf"(?:\s+(?:chapters?\s+)?(?P<ch>{_NUM})"
    rf"(?:[:.,]?\s*(?:(?:and\s+)?(?:in\s+)?(?:verses?|versus)\s+)?(?P<v>{_NUM})"
    rf"(?:\s*(?:-|\u2013|to|through|and|,)\s*(?:verse\s+)?(?P<v2>{_NUM}))?)?)?",
    re.I,
)
_VERSE = re.compile(
    rf"\b(?:verses?|versus|(?:go|going) back to)\s+(?P<v>{_NUM})(?:\s*(?:-|\u2013|to|through|and|,)\s*(?:verse\s+)?(?P<v2>{_NUM}))?", re.I)
_CHAPTER = re.compile(
    rf"\bchapter\s+(?P<ch>{_NUM})(?:[:.,]?\s*(?:(?:and\s+)?(?:in\s+)?verses?\s+)?(?P<v>{_NUM}))?", re.I)


@dataclass(frozen=True)
class Mention:
    """A spoken reference. `word` is the index of its first word in the transcript."""

    word: int
    end_word: int
    book: str
    chapter: int | None
    verse: int | None
    verse_end: int | None = None
    # For a `verse 5` without a book: other chapters that the pastor possibly means.
    others: tuple[tuple[str, int | None], ...] = ()

    @property
    def places(self) -> tuple[tuple[str, int | None], ...]:
        return ((self.book, self.chapter), *self.others)

    @property
    def ref(self) -> str:
        out = self.book
        if self.chapter:
            out += f" {self.chapter}"
        if self.verse:
            out += f"{':' if self.chapter else ' verse '}{self.verse}"
            if self.verse_end:
                out += f"-{self.verse_end}"
        return out


def number(text: str | None) -> int | None:
    if not text:
        return None
    if text.isdigit():
        return int(text)
    total = 0
    for part in re.split(r"[ -]", text.lower()):
        total += _TENS[part] if part in _TENS else _UNITS.index(part)
    return total


def find_mentions(words: list[str]) -> list[Mention]:
    """Return all references. A `verse 5` uses the last known book and chapter."""
    text, starts = "", []
    for w in words:
        starts.append(len(text))
        text += w + " "

    def index(pos: int) -> int:
        lo, hi = 0, len(starts)
        while lo < hi:
            mid = (lo + hi) // 2
            lo, hi = (mid + 1, hi) if starts[mid] <= pos else (lo, mid)
        return max(0, lo - 1)

    found: list[tuple[int, int, str, re.Match]] = []
    for m in _FULL.finditer(text):
        book = _name[re.sub(r"\s+", " ", m["book"].lower())]
        if m["ch"] or book in _CLEAR:
            found.append((m.start(), m.end(), book, m))
    taken = [(a, b) for a, b, _, _ in found]
    for pattern in (_CHAPTER, _VERSE):
        for m in pattern.finditer(text):
            if not any(a < m.end() and m.start() < b for a, b in taken):
                found.append((m.start(), m.end(), "", m))
                taken.append((m.start(), m.end()))

    out: list[Mention] = []
    book: str | None = None
    chapter: int | None = None
    recent: list[tuple[str, int | None]] = []
    for start, end, name, m in sorted(found, key=lambda f: f[0]):
        groups = m.groupdict()
        if name:
            if groups.get("ch") or name != book:
                chapter = number(groups.get("ch"))
            book = name
        elif groups.get("ch"):
            chapter = number(groups["ch"])
        if book is None:
            continue
        verse, last = number(groups.get("v")), number(groups.get("v2"))
        if last is not None and (verse is None or not verse < last <= verse + 60):
            last = None
        place = (book, chapter)
        others = () if name else tuple(p for p in recent if p != place)[:3]
        recent = [place, *(p for p in recent if p != place)]
        out.append(Mention(index(start), index(end - 1), book, chapter, verse, last, others))
    return out
