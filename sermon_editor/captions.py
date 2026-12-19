"""Change passages into timed captions and an ASS subtitle file."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from .bible import Verse, tokens
from .transcribe import Word
from .verses import Passage

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

BEFORE = 1.3        # show before the first word (the editor of the example used this value)
AFTER = 2.0         # hide after the last word
PAUSE = 5.0         # a longer pause hides the caption
PAUSE_HOLD = 3.0    # time to hold the caption at a pause
MIN_SHOW = 2.5
MAX_LINES = 3
SPOKEN_WORDS = 2.5  # words in one second, when the speech does not give the time

# Values from the edited example, in a 1920x1080 picture.
BOX = (93, 702, 1824, 1044)
PAD = 32
REF_SIZE = 44
TEXT_SIZE = 36
LINE = 60          # distance between lines


@dataclass(frozen=True)
class Caption:
    ref: str
    text: str
    start: float
    end: float


@lru_cache
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / "DMSans-Regular.ttf"), size)


def font_scale() -> float:
    """libass uses the line height of the font for its size. Pillow uses the em size."""
    return sum(_font(1000).getmetrics()) / 1000


def wrap(text: str) -> list[str]:
    width = BOX[2] - BOX[0] - 2 * PAD
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and _font(TEXT_SIZE).getlength(trial) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return [*lines, line] if line else lines


@dataclass
class _Item:
    word: str
    verse: int
    time: tuple[float, float] | None


def _items(passage: Passage, words: list[Word]) -> list[_Item]:
    """Bible words in order, with the time of each word that the speech contains."""
    out = []
    for m in passage.matches:
        spoken = dict(m.pairs)
        n = 0
        for display in m.verse.text.split():
            times = []
            for _ in tokens(display):
                if n in spoken:
                    times.append(words[spoken[n]])
                n += 1
            out.append(_Item(display, m.verse.number,
                             (times[0].start, times[-1].end) if times else None))
    return out


def _parts(items: list[_Item]) -> list[list[_Item]]:
    """Divide at the end of a sentence, then at other punctuation, then at a word."""
    def fits(part: list[_Item]) -> bool:
        return len(wrap(" ".join(i.word for i in part))) <= MAX_LINES

    out, rest = [], items
    while rest:
        if fits(rest):
            out.append(rest)
            break
        limit = 1
        while limit < len(rest) and fits(rest[: limit + 1]):
            limit += 1
        cut = limit
        for pattern, least in ((r"[.?!][\"'\u201d\u2019)]*$", 0.4), (r"[,;:\u2014][\"'\u201d\u2019)]*$", 0.4)):
            ends = [n for n in range(1, limit + 1) if re.search(pattern, rest[n - 1].word) and n >= limit * least]
            if ends:
                cut = ends[-1]
                break
        out.append(rest[:cut])
        rest = rest[cut:]
    return out


def _label(passage: Passage, part: list[_Item]) -> str:
    v = passage.matches[0].verse
    a, b = part[0].verse, part[-1].verse
    return f"{v.book} {v.chapter}:{a}" + (f"-{b}" if b != a else "")


def caption_passage(passage: Passage, words: list[Word]) -> list[Caption]:
    out: list[Caption] = []
    for part in _parts(_items(passage, words)):
        times = [i.time for i in part if i.time]
        if not times:
            continue
        text = " ".join(i.word for i in part)
        begin, last = times[0]
        for start, end in [*times[1:], (float("inf"), 0.0)]:
            if start - last > PAUSE:
                hold = AFTER if start == float("inf") else PAUSE_HOLD
                out.append(Caption(_label(passage, part), text, max(0.0, begin - BEFORE),
                                   max(last + hold, begin - BEFORE + MIN_SHOW)))
                begin = start
            last = max(last, end) if start != float("inf") else last
    return arrange(out)


def arrange(captions: list[Caption]) -> list[Caption]:
    """Two captions must not be on the screen together. Close small gaps between parts."""
    out = sorted(captions, key=lambda c: c.start)
    for n in range(len(out) - 1):
        a, b = out[n], out[n + 1]
        if a.end > b.start or b.start - a.end < 1.5:
            out[n] = replace(a, end=b.start)
    return [c for c in out if c.end - c.start > 0.5]


def build_captions(passages: list[Passage], words: list[Word]) -> list[Caption]:
    return arrange([c for p in passages for c in caption_passage(p, words)])


def timed_captions(verses: list[Verse], start: float, end: float | None = None) -> list[Caption]:
    """Captions for a typed reference. The speech does not give the times, so they are estimates."""
    items = [_Item(word, v.number, None) for v in verses for word in v.text.split()]
    parts = _parts(items)
    length = end - start if end and end - start >= MIN_SHOW * len(parts) else \
        max(MIN_SHOW * len(parts), len(items) / SPOKEN_WORDS)
    out, at = [], start
    for part in parts:
        a, b = part[0].verse, part[-1].verse
        stop = at + length * len(part) / len(items)
        out.append(Caption(f"{verses[0].book} {verses[0].chapter}:{a}" + (f"-{b}" if b != a else ""),
                           " ".join(i.word for i in part), round(at, 2), round(stop, 2)))
        at = stop
    return out


def split_long(caption: Caption) -> list[Caption]:
    """Divide a text that the user made too long for the box."""
    if len(wrap(caption.text)) <= MAX_LINES:
        return [caption]
    parts = _parts([_Item(word, 0, None) for word in caption.text.split()])
    total, at, out = sum(len(p) for p in parts), caption.start, []
    for part in parts:
        stop = at + (caption.end - caption.start) * len(part) / total
        out.append(replace(caption, text=" ".join(i.word for i in part), start=at, end=stop))
        at = stop
    return out


def ass_time(seconds: float) -> str:
    cs = max(0, round(seconds * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def safe(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def to_ass(captions: list[Caption], offset: float = 0.0) -> str:
    """`offset` is the trim start. The caption times refer to the raw file."""
    x1, y1, x2, y2 = BOX
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Box,DM Sans,20,&H26000000,&H0,&H0,&H0,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: Verse,DM Sans,{{size}},&H00FFFFFF,&H0,&H0,&H0,0,0,0,0,100,100,0,0,1,0,0,4,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    scale = font_scale()
    lines = [head.replace("{size}", str(round(TEXT_SIZE * scale)))]
    groups: list[list[float]] = []
    for c in captions:
        if groups and abs(groups[-1][1] - c.start) < 0.01:
            groups[-1][1] = c.end
        else:
            groups.append([c.start, c.end])
    for a, b in groups:
        lines.append(f"Dialogue: 0,{ass_time(a - offset)},{ass_time(b - offset)},Box,,0,0,0,,"
                     f"{{\\pos({x1},{y1})\\fad(300,300)\\p1}}m 0 0 l {x2 - x1} 0 {x2 - x1} {y2 - y1} 0 {y2 - y1}\n")
    for c in captions:
        rows = [f"{{\\fs{round(REF_SIZE * scale)}\\b1}}{safe(c.ref)}", *map(safe, wrap(c.text))]
        top = (y1 + y2) / 2 - LINE * (len(rows) - 1) / 2
        for n, row in enumerate(rows):
            lines.append(f"Dialogue: 1,{ass_time(c.start - offset)},{ass_time(c.end - offset)},Verse,,0,0,0,,"
                         f"{{\\pos({x1 + PAD},{top + LINE * n:.0f})\\fad(300,300)}}{row}\n")
    return "".join(lines)
