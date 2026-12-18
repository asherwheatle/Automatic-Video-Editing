"""Suggest the start point and the end point of the service content."""

from __future__ import annotations

import numpy as np

from .media import SAMPLE_RATE
from .transcribe import Word

LEAD = 1.0
TAIL = 2.0
WINDOW = 10.0        # seconds of speech to examine
MIN_WORDS = 10       # words in the window, so that single calls are ignored
BELOW_SPEAKER = 14.0  # dB below the usual speech level; room conversation is quieter


def levels(audio: np.ndarray) -> np.ndarray:
    """Level of each 0.1 s in dB."""
    step = SAMPLE_RATE // 10
    blocks = audio[: len(audio) // step * step].reshape(-1, step)
    return 20 * np.log10(np.sqrt((blocks.astype(np.float64) ** 2).mean(axis=1)) + 1e-6)


def suggest_trim(words: list[Word], audio: np.ndarray) -> tuple[float, float]:
    """`audio` must be the original sound, not the levelled sound."""
    duration = len(audio) / SAMPLE_RATE
    if not words:
        return 0.0, duration
    db = levels(audio)
    level = np.array([db[int(w.start * 10): max(int(w.end * 10), int(w.start * 10) + 1)].max(initial=-120.0)
                      for w in words])
    loud = level >= np.median(level) - BELOW_SPEAKER
    clear = [w for w, ok in zip(words, loud) if ok and w.prob >= 0.3]
    if len(clear) < MIN_WORDS:
        return 0.0, duration
    start, end = clear[0].start, clear[-1].end
    for i in range(len(clear) - MIN_WORDS + 1):
        if clear[i + MIN_WORDS - 1].end - clear[i].start <= WINDOW:
            start = clear[i].start
            break
    for i in range(len(clear) - 1, MIN_WORDS - 2, -1):
        if clear[i].end - clear[i - MIN_WORDS + 1].start <= WINDOW:
            end = clear[i].end
            break
    return max(0.0, start - LEAD), min(duration, end + TAIL)
