"""Text file for the description of the published video."""

from __future__ import annotations


def clock(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"


BIBLE_CREDITS = {
    "BSB": "Scripture text: Berean Standard Bible (public domain), berean.bible",
}


def describe(project: dict, title: str, start: float, end: float, offset: float, credits: list[str]) -> str:
    """`offset` is the time at which the sermon starts in the finished video."""
    shown = [p for p in project["passages"] if p["end"] > start and p["start"] < end]
    parts = [title]
    if shown:
        parts.append("Scripture:\n" + "\n".join(f"{clock(p['start'] - start + offset)} {p['ref']}" for p in shown))
    version = project["bibleVersion"].upper()
    bible = [BIBLE_CREDITS.get(version, f"Scripture text: {version}")] if shown else []
    return "\n\n".join([*parts, *bible, *credits]) + "\n"
