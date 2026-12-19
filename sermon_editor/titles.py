"""Intro and outro: template files, title layout and text animation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from .captions import FONT_DIR, ass_time, font_scale, safe
from .media import MediaError

TEMPLATE_DIR = FONT_DIR.parent / "template"

TITLE_WIDTH = 1440              # keeps the title clear of the arcs in the corners
TITLE_MAX, TITLE_MIN = 124, 60
TITLE_ONE_LINE = 92             # a smaller title looks better on two lines
NAVY, RUST = "&H00331A06", "&H000A3CC2"     # ASS colors are BGR


@dataclass(frozen=True)
class Part:
    video: Path
    music: Path
    text_at: float
    texts: tuple[tuple[str, int, int, bool, str], ...]  # text, y, size, bold, color
    logo: tuple[int, int]                                # top, height


@dataclass(frozen=True)
class Template:
    logo: Path
    intro: Part
    outro: Part
    credits: list[str]


@lru_cache
def _bold(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / "DMSans-Bold.ttf"), size)


def fit_title(title: str) -> tuple[list[str], int]:
    """Return one or two lines and the largest font size that fits."""
    words = title.split()
    if not words:
        raise ValueError("Type the sermon title.")
    splits = [[" ".join(words[:n]), " ".join(words[n:])] for n in range(1, len(words))]

    def width(lines: list[str]) -> float:
        return max(_bold(100).getlength(line) for line in lines)

    one = [" ".join(words)]
    size = int(min(TITLE_MAX, 100 * TITLE_WIDTH / width(one)))
    if size >= TITLE_ONE_LINE or not splits:
        lines = one
    else:
        # A line break after punctuation reads better, if the title does not become much smaller.
        lines = min(splits, key=lambda two: width(two) * (0.8 if two[0][-1] in ",;:.?!-\u2013\u2014" else 1))
        size = int(min(TITLE_MAX, 100 * TITLE_WIDTH / width(lines)))
    if size < TITLE_MIN:
        raise ValueError("The title is too long for two lines. Use a shorter title.")
    return lines, size


def load_template(title: str, changes: dict | None = None, folder: Path = TEMPLATE_DIR) -> Template:
    """`changes` comes from the settings of the user. An empty value keeps the supplied file or text."""
    data = json.loads((folder / "template.json").read_text("utf-8"))
    given = {k: v for k, v in (changes or {}).items() if v}
    data["church"] = given.get("church", data["church"])
    data["logo"] = given.get("logo", data["logo"])
    data["outro"]["text"] = given.get("closing", data["outro"]["text"])
    for part in ("intro", "outro"):
        data[part]["video"] = given.get(f"{part}Video", data[part]["video"])
        data[part]["music"] = given.get(f"{part}Music", data[part]["music"])
    if "introMusic" in given or "outroMusic" in given:
        data["credits"] = []        # the supplied credit is for the supplied music
    if "credits" in given:
        data["credits"] = [given["credits"]]
    lines, size = fit_title(title)
    step = round(size * 1.12)
    middle = 745
    rows = [(line, round(middle + step * (n - (len(lines) - 1) / 2)), size, True, NAVY)
            for n, line in enumerate(lines)]
    intro, outro = data["intro"], data["outro"]
    template = Template(
        folder / data["logo"],
        Part(folder / intro["video"], folder / intro["music"], intro["textAt"],
             ((data["church"], 520, 46, False, RUST), *rows), (130, 320)),
        Part(folder / outro["video"], folder / outro["music"], outro["textAt"],
             ((outro["text"], 735, 120, True, NAVY), (data["church"], 850, 46, False, RUST)), (200, 420)),
        data["credits"],
    )
    for file in (template.logo, *(f for p in (template.intro, template.outro) for f in (p.video, p.music))):
        if not file.is_file():
            raise MediaError(f"A template file is missing: {file}")
    return template


def part_ass(part: Part, length: float) -> str:
    """Each line appears a short time after the line above it."""
    out = ["[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n"
           "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, Bold, BorderStyle, Outline, Shadow, "
           "Alignment, Encoding\nStyle: T,DM Sans,20,&H0,0,1,0,0,5,1\n\n"
           "[Events]\nFormat: Layer, Start, End, Style, Text\n"]
    for n, (text, y, size, bold, color) in enumerate(part.texts):
        start = part.text_at + 0.15 * (n + 1)
        out.append(f"Dialogue: 0,{ass_time(start)},{ass_time(length + 1)},T,"
                   f"{{\\move(960,{y + 36},960,{y},0,450)\\fad(450,0)\\fs{round(size * font_scale())}"
                   f"\\b{int(bold)}\\c{color}&}}{safe(text)}\n")
    return "".join(out)
