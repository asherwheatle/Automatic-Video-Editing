"""Find the Bible passages that a person reads aloud.

Two sources are used together: the words of the Bible text and the spoken references.
The text match decides. A reference only decreases the necessary match.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache

from .bible import Bible, Verse, tokens
from .jobs import Progress
from .references import Mention, find_mentions
from .transcribe import Word

# Minimum part of the verse (by word weight) that the speech must contain.
NEED_NONE = 0.60      # no reference
NEED_CHAPTER = 0.45   # the chapter was mentioned recently
NEED_VERSE = 0.35     # the verse was mentioned immediately before, or the next verse is accepted
STRONG = 0.60         # below this value the passage is marked for review
PARTIAL = 0.42        # an announced verse below this value is only a partial quotation
REPEAT = 0.80         # a verse that was read before must agree this well to be a new reading
LONG_VERSE = 15       # matched words that a verse without a reference must have
BAG = 0.28            # fast filter: minimum part of the verse words that occur in the window
MIN_WEIGHT = 1.8      # minimum matched weight, so that usual phrases are not accepted
MIN_DENSITY = 0.35    # minimum part of the spoken words that belongs to the verse
CONTEXT_WORDS = 1500  # approximately 10 minutes of speech
GAP_SECONDS = 60      # a longer gap starts a new passage

# Words that introduce a summary and not a reading. "It says that" can introduce a reading.
_SUMMARY = re.compile(
    r"\b(?:talk(?:s|ed|ing)? about|tells? us|teach(?:es)?|explains?|speaks? (?:of|about)"
    r"|(?<!it )says that|says how)\b", re.I)
_READING = re.compile(
    r"\b(?:it (?:says|reads)|verses? \w+|let's (?:go|read|continue|turn)|keep reading)\b", re.I)


@dataclass
class Match:
    verse: Verse
    pairs: list[tuple[int, int]]  # (verse token, transcript word)
    coverage: float
    weight: float
    density: float
    need: float
    announced: bool = False  # the pastor said the verse number immediately before

    @property
    def first(self) -> int:
        return self.pairs[0][1]

    @property
    def last(self) -> int:
        return self.pairs[-1][1]


@dataclass
class Passage:
    matches: list[Match] = field(default_factory=list)
    needs_review: bool = False
    # False: possibly a summary or a short quotation. It is a suggestion and not a caption.
    is_reading: bool = True

    @property
    def ref(self) -> str:
        a, b = self.matches[0].verse, self.matches[-1].verse
        return a.ref if a == b else f"{a.ref}-{b.number}"

    @property
    def coverage(self) -> float:
        return sum(m.coverage for m in self.matches) / len(self.matches)


def _last(pattern: re.Pattern, text: str) -> int:
    return max((m.start() for m in pattern.finditer(text)), default=-1)


@lru_cache(maxsize=200_000)
def similarity(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if min(len(a), len(b)) < 4 or a[0] != b[0]:
        return 0.0
    return 0.7 if SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.75 else 0.0


def align(verse: list[str], speech: list[str], weight: dict[str, float]) -> list[tuple[int, int]]:
    """Best local alignment. Added speech has a small cost, so short comments are permitted."""
    rows, cols = len(verse), len(speech)
    score = [[0.0] * (cols + 1) for _ in range(rows + 1)]
    back = [[0] * (cols + 1) for _ in range(rows + 1)]
    best, at = 0.0, (0, 0)
    for i in range(1, rows + 1):
        v, above, row, trace = verse[i - 1], score[i - 1], score[i], back[i]
        w = weight.get(v, 1.0)
        for j in range(1, cols + 1):
            value, move = 0.0, 0
            sim = similarity(v, speech[j - 1])
            if sim and above[j - 1] + sim * w + 0.05 > value:
                value, move = above[j - 1] + sim * w + 0.05, 1
            if above[j] - 0.04 > value:
                value, move = above[j] - 0.04, 2
            if row[j - 1] - 0.05 > value:
                value, move = row[j - 1] - 0.05, 3
            row[j], trace[j] = value, move
            if value > best:
                best, at = value, (i, j)
    i, j = at
    pairs = []
    while i and j and back[i][j]:
        move = back[i][j]
        if move == 1:
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif move == 2:
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


class VerseFinder:
    def __init__(self, bible: Bible):
        self.bible = bible
        self.index: dict[tuple[str, str], set[int]] = defaultdict(set)
        w = bible.weight
        for n, verse in enumerate(bible.tokens):
            for pair in self._word_pairs(verse):
                self.index[pair[1]].add(n)
        # Very usual pairs ("the lord") do not help and make the search slow.
        self.index = {k: v for k, v in self.index.items() if len(v) <= 150 and w[k[0]] + w[k[1]] > 0.5}

    @staticmethod
    def _word_pairs(items: list[str]):
        for i, a in enumerate(items):
            for j in (i + 1, i + 2, i + 3):
                if j < len(items):
                    yield i, (a, items[j])

    def find(self, words: list[Word], progress: Progress | None = None) -> tuple[list[Passage], list[Mention]]:
        speech: list[str] = []
        owner: list[int] = []  # transcript word of each token
        for n, word in enumerate(words):
            for t in tokens(word.text):
                speech.append(t)
                owner.append(n)
        mentions = find_mentions([w.text for w in words])
        accepted = self._select(self._candidates(speech, owner, mentions, progress or Progress()))
        passages = self._passages(accepted, words)
        self._fill(passages, words, mentions)
        self._classify(passages, words)
        return passages, self._only_mentioned(mentions, passages)

    # --- candidates -------------------------------------------------------------------------

    def _candidates(self, speech, owner, mentions, progress: Progress) -> list[Match]:
        hits: dict[int, list[int]] = defaultdict(list)
        for pos, pair in self._word_pairs(speech):
            for verse in self.index.get(pair, ()):
                hits[verse].append(pos)

        weight = self.bible.weight
        windows: set[tuple[int, int, int]] = set()
        for n, positions in hits.items():
            size = len(self.bible.tokens[n])
            reach = size * 2 + 12
            start = positions[0]
            group = [start]
            for p in [*positions[1:], 10**9]:
                if p - start > reach:
                    if len(set(group)) >= max(2, size // 8):
                        a, b = max(0, group[0] - size), min(len(speech), group[0] + reach + 12)
                        verse, present = self.bible.tokens[n], set(speech[a:b])
                        if sum(weight[t] for t in verse if t in present) >= \
                                BAG * sum(weight[t] for t in verse):
                            windows.add((n, a, b))
                    start, group = p, []
                group.append(p)

        # After a spoken reference, examine the verses even if the transcript has many errors.
        for m in mentions:
            if not m.verse:
                continue
            begin = bisect_right(owner, m.end_word)
            for (book, chapter), verses in self.bible.chapters.items():
                if not any(book == b and c in (None, chapter) for b, c in m.places):
                    continue
                for v in verses[max(0, m.verse - 2): max(m.verse + 1, m.verse_end or 0)]:
                    windows.add((v.index, begin, min(len(speech), begin + 150)))

        found = []
        spoken = [m.word for m in mentions]
        for count, (n, begin, end) in enumerate(windows):
            if count % 50 == 0:
                progress.update(count / len(windows))
            match = self._match(n, speech, owner, begin, end)
            if match and match.coverage >= NEED_VERSE:
                match.need = self._need(match, mentions, spoken)
                found.append(match)
        return found

    def _match(self, n: int, speech, owner, begin: int, end: int) -> Match | None:
        verse = self.bible.tokens[n]
        weight = self.bible.weight
        pairs = align(verse, speech[begin:end], weight)
        if not pairs:
            return None
        total = sum(weight[t] for t in verse)
        got = sum(weight[verse[i]] * similarity(verse[i], speech[begin + j]) for i, j in pairs)
        span = pairs[-1][1] - pairs[0][1] + 1
        return Match(self.bible.verses[n], [(i, owner[begin + j]) for i, j in pairs],
                     got / total, got, len(pairs) / span, NEED_NONE)

    @staticmethod
    def _need(match: Match, mentions: list[Mention], spoken: list[int]) -> float:
        need = NEED_NONE
        v = match.verse
        # A pastor sometimes gives the reference immediately after the text.
        for m in mentions[: bisect_right(spoken, match.last + 25)]:
            if match.first - m.word > CONTEXT_WORDS:
                continue
            chapters = [c for b, c in m.places if b == v.book]
            if not chapters:
                continue
            near = -3 <= match.first - m.end_word <= 60
            if near and m.verse and m.verse - 1 <= v.number <= (m.verse_end or m.verse) + 1 \
                    and (None in chapters or v.chapter in chapters):
                match.announced = True
                return NEED_VERSE
            if v.chapter in chapters:
                need = min(need, NEED_CHAPTER)
        return need

    # --- selection --------------------------------------------------------------------------

    def _select(self, candidates: list[Match]) -> list[Match]:
        """Accept the best match for each part of the speech."""
        accepted: list[Match] = []
        used: dict[int, int] = {}

        def rank(m: Match) -> float:
            return m.weight * m.coverage * (1 + 2 * (NEED_NONE - m.need))

        def free(m: Match) -> bool:
            taken = sum(1 for _, w in m.pairs if w in used)
            return taken <= 0.3 * len(m.pairs)

        def neighbour(m: Match) -> bool:
            return any(
                a.verse.book == m.verse.book and a.verse.chapter == m.verse.chapter
                and ((a.verse.number == m.verse.number - 1 and -3 <= m.first - a.last <= 80)
                     or (a.verse.number == m.verse.number + 1 and -3 <= a.first - m.last <= 80))
                for a in accepted)

        pending = sorted(candidates, key=rank, reverse=True)
        changed = True
        while changed:
            changed, rest = False, []
            for m in pending:
                beside = neighbour(m)
                need = NEED_VERSE if beside else m.need
                least = MIN_WEIGHT if need == NEED_NONE else MIN_WEIGHT / 2
                if m.coverage >= need and m.weight >= least and m.density >= MIN_DENSITY:
                    if free(m):
                        m.need = need
                        accepted.append(m)
                        used.update((w, 1) for _, w in m.pairs)
                        changed = True
                    continue
                rest.append(m)
            pending = rest
        return sorted(accepted, key=lambda m: m.first)

    @staticmethod
    def _passages(matches: list[Match], words: list[Word]) -> list[Passage]:
        out: list[Passage] = []
        for m in matches:
            if out:
                prev = out[-1].matches[-1]
                step = m.verse.index - prev.verse.index
                gap = words[m.first].start - words[prev.last].end
                if step == 1 and m.verse.chapter == prev.verse.chapter and gap <= GAP_SECONDS:
                    out[-1].matches.append(m)
                    continue
            out.append(Passage([m]))
        return out

    def _fill(self, passages: list[Passage], words: list[Word], mentions: list[Mention]) -> None:
        """Add a verse that did not match but must be there because of the verses near it."""
        for p in passages:
            first = p.matches[0]
            v = first.verse
            for m in mentions:
                if m.verse and m.verse < v.number <= (m.verse_end or 0) and m.chapter == v.chapter \
                        and m.book == v.book and 0 < first.first - m.end_word <= 120:
                    missing = [self.bible.by_ref.get((v.book, v.chapter, n))
                               for n in range(m.verse, v.number)]
                    self._insert(p, 0, missing, m.end_word + 1, first.first - 1)
                    break
        n = 1
        while n < len(passages):
            p, q = passages[n - 1], passages[n]
            a, b = p.matches[-1], q.matches[0]
            if (a.verse.book, a.verse.chapter) == (b.verse.book, b.verse.chapter) \
                    and 2 <= b.verse.number - a.verse.number <= 3 \
                    and words[b.first].start - words[a.last].end <= GAP_SECONDS:
                before = len(p.matches)
                missing = self.bible.verses[a.verse.index + 1: b.verse.index]
                self._insert(p, before, missing, a.last + 1, b.first - 1)
                if len(p.matches) > before:
                    p.matches += q.matches
                    del passages[n]
                    continue
            n += 1

    def _insert(self, p: Passage, at: int, missing: list[Verse | None], a: int, b: int) -> None:
        verses = [v for v in missing if v]
        size = sum(len(self.bible.tokens[v.index]) for v in verses)
        if not verses or b - a + 1 < 0.5 * size:
            return
        new, start = [], a
        for v in verses:
            count = len(self.bible.tokens[v.index])
            end = min(b, start + max(1, round((b - a + 1) * count / size)) - 1)
            pairs = [(round(k * (count - 1) / max(1, end - start)), start + k)
                     for k in range(end - start + 1)]
            new.append(Match(v, pairs, 0.0, 0.0, 1.0, NEED_VERSE))
            start = min(b, end + 1)
        p.matches[at:at] = new

    @staticmethod
    def _classify(passages: list[Passage], words: list[Word]) -> None:
        """Separate readings from summaries and short quotations."""
        done: set[int] = set()
        for p in passages:
            indexes = {m.verse.index for m in p.matches}
            first = p.matches[0].first
            before = " ".join(w.text for w in words[max(0, first - 25): first])
            announced = any(m.announced for m in p.matches)
            cue, summary = _last(_READING, before), _last(_SUMMARY, before)
            # The verses that `_fill` added have no match of their own.
            matched = [m.coverage for m in p.matches if m.coverage > 0]
            if len(p.matches) == 1 and p.matches[0].need == NEED_NONE:
                # Without a reference, a short verse is usually a quotation from memory.
                p.is_reading = p.coverage >= STRONG and len(p.matches[0].pairs) >= LONG_VERSE
            elif summary > cue:
                p.is_reading = p.coverage >= REPEAT and len(p.matches) > 1
            elif indexes <= done:
                p.is_reading = p.coverage >= REPEAT or announced and p.coverage >= (PARTIAL if cue >= 0 else STRONG)
            elif announced or len(p.matches) > 1:
                p.is_reading = p.coverage >= PARTIAL or sum(matched) / len(matched) >= STRONG
            else:
                p.is_reading = p.coverage >= STRONG
            if p.is_reading:
                done |= indexes
            p.needs_review = p.coverage < STRONG or any(m.coverage < 0.45 for m in p.matches) \
                or (len(p.matches) == 1 and p.matches[0].need == NEED_NONE)

    @staticmethod
    def _only_mentioned(mentions: list[Mention], passages: list[Passage]) -> list[Mention]:
        def is_read(m: Mention) -> bool:
            return any(
                x.verse.book == m.book and m.chapter in (None, x.verse.chapter)
                and m.verse in (None, x.verse.number) and abs(x.first - m.word) < 400
                for p in passages for x in p.matches)
        return [m for m in mentions if m.chapter and not is_read(m)]
