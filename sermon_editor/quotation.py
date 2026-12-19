"""Count the Bible text in the captions and compare it with the permitted quantity."""

from __future__ import annotations

import re

PUBLIC_DOMAIN = {"BSB", "KJV", "ASV", "WEB"}
MAX_VERSES = 500
MAX_PART = 0.25


def check_quotation(captions: list[dict], spoken_words: int, version: str) -> dict:
    """The part is an estimate: words in the captions divided by the words that are spoken.

    A caption that appears again after a pause counts one time.
    """
    shown = {(c["ref"], c["text"]) for c in captions}
    verses = set()
    for ref, _ in shown:
        place, first, last = re.fullmatch(r"(.+):(\d+)(?:-(\d+))?", ref).groups()
        verses |= {(place, n) for n in range(int(first), int(last or first) + 1)}
    words = sum(len(text.split()) for _, text in shown)
    part = words / spoken_words if spoken_words else 0.0
    warning = ""
    if version.upper() not in PUBLIC_DOMAIN:
        if len(verses) > MAX_VERSES:
            warning = f"The captions show {len(verses)} {version} verses. The limit is {MAX_VERSES}."
        elif part > MAX_PART:
            warning = (f"The {version} captions are approximately {part:.0%} of the spoken words. "
                       f"The limit is {MAX_PART:.0%}.")
    return {"verses": len(verses), "part": round(part, 3), "warning": warning}
