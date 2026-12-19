"""Export: trim, captions, sound and encode in one pass."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .captions import FONT_DIR, Caption, to_ass
from .media import MediaError, ffmpeg_exe, probe, run_ffmpeg

# The AAC encoder adds approximately 1 dB to the peaks. The result must be -1.5 dBTP or less.
LOUDNESS = "I=-16:TP=-3:LRA=11"
# The noise filter delays the sound by 25 ms. The atrim filter removes the delay.
CLEAN = ("highpass=f=80,afftdn=nr=8:nf=-45,atrim=start=0.025,asetpts=PTS-STARTPTS,"
         "acompressor=threshold=-32dB:ratio=3:attack=15:release=250")
FADE = 0.7
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "10M", "-bufsize", "20M"]


def measure_loudness(src: Path, start: float, end: float, filters: str = "") -> dict[str, str]:
    chain = f"{filters + ',' if filters else ''}loudnorm={LOUDNESS}:print_format=json"
    log = run_ffmpeg(["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(src),
                      "-map", "0:a:0", "-vn", "-af", chain, "-f", "null", "-"])
    found = re.search(r"\{[^{}]*input_i[^{}]*\}", log)
    if not found:
        raise MediaError("FFmpeg did not report the loudness.")
    return json.loads(found[0])


def sound_filter(src: Path, start: float, end: float) -> str:
    m = measure_loudness(src, start, end, CLEAN)
    return (f"{CLEAN},loudnorm={LOUDNESS}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
            f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
            f":offset={m['target_offset']},aresample=48000"
            f",afade=t=in:d={FADE},afade=t=out:st={end - start - FADE:.3f}:d={FADE}")


def render(src: Path, dst: Path, captions: list[Caption], start: float, end: float) -> None:
    """Write `dst`. The source file is only read. An existing output file is not replaced."""
    if dst.exists():
        raise FileExistsError(f"The output file exists: {dst}")
    info = probe(src)
    start, end = max(0.0, start), min(end, info.duration)
    length = end - start
    if length <= 2 * FADE:
        raise ValueError("The selected part of the video is too short.")

    sound = sound_filter(src, start, end)
    picture = ("scale=1920:1080:force_original_aspect_ratio=decrease,"
               "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,"
               "ass=captions.ass:fontsdir=fonts,"
               f"fade=t=in:d={FADE},fade=t=out:st={length - FADE:.3f}:d={FADE}")

    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.resolve().with_suffix(".part.mp4")
    # FFmpeg runs in this folder, so the filter does not contain a Windows path.
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "captions.ass").write_text(to_ass(captions, start), encoding="utf-8")
        shutil.copytree(FONT_DIR, Path(tmp, "fonts"))
        proc = subprocess.run(
            [ffmpeg_exe(), "-hide_banner", "-nostdin", "-v", "error", "-y",
             "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(src.resolve()),
             "-map", "0:v:0", "-map", "0:a:0", "-vf", picture, "-af", sound,
             "-r", info.fps, *X264, "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(part)],
            cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode:
        part.unlink(missing_ok=True)
        raise MediaError("The export failed:\n" + "\n".join(proc.stderr.splitlines()[-15:]))
    part.rename(dst)
