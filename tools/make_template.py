"""Make the moving backgrounds and the music parts in assets/template.

Run this only to change the design:  uv run --no-sync python tools/make_template.py [track.mp3]
The globe lines and the colors come from the logo. The videos contain no text and no logo.
"""

from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from math import cos, pi, radians, sin
from pathlib import Path

from PIL import Image, ImageDraw

from sermon_editor.media import ffmpeg_exe, run_ffmpeg

OUT = Path(__file__).resolve().parent.parent / "assets" / "template"
W, H, FPS = 1920, 1080, 30
SS = 2              # supersampling, for smooth edges
NAVY, BLUE, ORANGE = (6, 26, 51), (47, 127, 184), (238, 75, 12)
CREAM, SAND = (246, 241, 228), (230, 221, 199)


def ease(t: float, a: float, b: float) -> float:
    """Go smoothly from 0 at time `a` to 1 at time `b`."""
    x = min(1.0, max(0.0, (t - a) / (b - a)))
    return x * x * (3 - 2 * x)


def globe(d: ImageDraw.ImageDraw, r: float, turn: float, grow: float, top, bottom, width: float,
          equator: bool = True) -> None:
    """Draw the front meridians and the equator of a globe that turns."""
    cx, cy, r = W / 2 * SS, H / 2 * SS, r * SS
    w = max(1, round(width * SS))
    for n in range(12):
        lon = (n * 30 + turn) % 360 - 180
        if abs(lon) > 90:
            continue
        for sign, color in ((-1, top), (1, bottom)):
            lats = [radians(90 * grow * k / 60) for k in range(61)]
            d.line([(cx + r * sin(radians(lon)) * cos(a), cy + sign * r * sin(a)) for a in lats],
                   fill=color, width=w, joint="curve")
    if equator:
        half = r * grow
        d.line([(cx - half, cy), (cx + half, cy)], fill=top, width=w)


def ring(d: ImageDraw.ImageDraw, x: float, y: float, r: float, width: float, a: float, sweep: float, color) -> None:
    if sweep > 1:
        box = [(x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS]
        d.arc(box, a, a + sweep, fill=color, width=round(width * SS))


def frame(t: float, open_at: float) -> bytes:
    """`open_at` is the time when the light disc covers the picture."""
    img = Image.new("RGB", (W * SS, H * SS), NAVY)
    d = ImageDraw.Draw(img)
    turn = 24 * t
    wipe = ease(t, open_at - 0.75, open_at + 0.25)
    if wipe < 1:
        # A dark globe appears, then comes nearer.
        globe(d, 330 + 900 * wipe, turn * 2, ease(t, 0, open_at - 0.6), ORANGE, BLUE, 12 + 20 * wipe)
    if wipe > 0:
        for lead, color in ((1.16, BLUE), (1.08, ORANGE), (1.0, CREAM)):
            r = 1110 * wipe * lead * SS
            d.ellipse([W / 2 * SS - r, H / 2 * SS - r, W / 2 * SS + r, H / 2 * SS + r], fill=color)
    if wipe >= 1:
        globe(d, 1180, turn / 4, 1, SAND, SAND, 5, equator=False)   # the text is near the equator
        s = ease(t, open_at, open_at + 1.0)
        for n, color in enumerate((NAVY, BLUE, ORANGE)):
            r, drift = 330 - 62 * n, (7 - 3 * n) * (t - open_at)
            ring(d, 0, H, r, 34, 270 - 45 + drift - 135 * (1 - s), 180 * s, color)
            ring(d, W, 0, r, 34, 90 - 45 + drift - 135 * (1 - s), 180 * s, color)
    return img.resize((W, H), Image.Resampling.BOX).tobytes()


def background(name: str, length: float, open_at: float) -> None:
    proc = subprocess.Popen(
        [ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-colorspace", "bt709",
         "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", str(OUT / name)],
        stdin=subprocess.PIPE)
    count = round(length * FPS)
    with ProcessPoolExecutor(6) as pool:
        for data in pool.map(frame, [n / FPS for n in range(count)], [open_at] * count, chunksize=8):
            proc.stdin.write(data)
    proc.stdin.close()
    if proc.wait():
        raise SystemExit("FFmpeg failed.")


def music(track: str) -> None:
    """Times for "Inspired" (120 bpm): the first 4 bars, and 2 bars before the last chord at 270.87 s."""
    for name, start in (("intro-music.m4a", 0.0), ("outro-music.m4a", 266.85)):
        run_ffmpeg(["-v", "error", "-y", "-ss", str(start), "-t", "8", "-i", track, "-vn", "-map_metadata", "-1",
                    "-ar", "48000", "-c:a", "aac", "-b:a", "256k", str(OUT / name)])


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    background("intro.mp4", 8, 2.0)
    background("outro.mp4", 8, 1.0)
    if len(sys.argv) > 1:
        music(sys.argv[1])
