"""FFmpeg helpers: probe, audio extraction and process control."""

from __future__ import annotations

import re
import subprocess
import tempfile
import time
import wave
from dataclasses import dataclass
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from .jobs import Progress

SAMPLE_RATE = 16_000
# The raw recordings are quiet and uneven, so the speech is levelled before transcription.
SPEECH_FILTER = "highpass=f=80,dynaudnorm=f=250:g=15:p=0.9:m=30"


class MediaError(RuntimeError):
    pass


@dataclass(frozen=True)
class MediaInfo:
    duration: float
    width: int
    height: int
    fps: str


def ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def run_ffmpeg(args: list[str], progress: Progress | None = None, seconds: float = 0.0,
               cwd: str | None = None) -> str:
    """Run FFmpeg and return its log. Raise MediaError with the end of the log on failure.

    With `progress`, report the completed part of `seconds`. A cancelled job stops FFmpeg.
    """
    with tempfile.TemporaryFile() as log:       # a pipe could become full and stop FFmpeg
        proc = subprocess.Popen(
            [ffmpeg_exe(), "-hide_banner", "-nostdin", "-nostats", "-progress", "pipe:1", *args],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=log, cwd=cwd)
        try:
            for line in proc.stdout:
                found = re.match(rb"out_time_us=(\d+)", line)
                if progress and found and seconds:
                    progress.update(int(found[1]) / 1e6 / seconds)
                elif progress:
                    progress.check()
            proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
        log.seek(0)
        text = log.read().decode("utf-8", "replace")
    if proc.returncode:
        raise MediaError("FFmpeg failed:\n" + "\n".join(text.splitlines()[-15:]))
    return text


# imageio-ffmpeg does not supply ffprobe, so the FFmpeg log is parsed.
_FPS = {"29.97": "30000/1001", "23.98": "24000/1001", "59.94": "60000/1001"}


def parse_probe(log: str, need_sound: bool = True) -> MediaInfo:
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    video = re.search(r"Stream #.*Video:.*?[ ,](\d{2,5})x(\d{2,5})[ ,\[].*?([\d.]+) fps", log)
    if not duration or not video:
        detail = "\n".join(log.strip().splitlines()[-15:])
        raise MediaError("The file has no readable video stream."
                         + (f"\nFFmpeg said:\n{detail}" if detail else " FFmpeg gave no output."))
    if need_sound and not re.search(r"Stream #.*Audio:", log):
        raise MediaError("The file has no audio stream.")
    h, m, s = duration.groups()
    fps = video[3]
    return MediaInfo(
        int(h) * 3600 + int(m) * 60 + float(s), int(video[1]), int(video[2]), _FPS.get(fps, fps)
    )


def probe_video(path: Path) -> MediaInfo:
    """Probe a file that can be without sound."""
    return probe(path, need_sound=False)


def probe(path: Path, need_sound: bool = True) -> MediaInfo:
    if not path.is_file():
        raise MediaError(f"File not found: {path}")
    for attempt in range(3):
        proc = subprocess.run(
            [ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", str(path)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        try:
            return parse_probe(proc.stderr, need_sound)
        except MediaError:
            # FFmpeg sometimes gives no output when other programs use the file or the computer is busy.
            if attempt == 2 or "Duration:" in proc.stderr:
                raise
            time.sleep(1 + attempt)
    raise AssertionError("unreachable")


def extract_audio(src: Path, speech: Path, original: Path, full: Path,
                  progress: Progress | None = None, seconds: float | None = None) -> None:
    """Read the source one time. Write levelled sound for the model, the original sound,
    and a full-quality copy. The export measures the loudness of the copy, not of the large source.

    `seconds` is the length of the source, if it is known."""
    pcm = ["-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le"]
    run_ffmpeg(
        ["-v", "error", "-y", "-i", str(src), "-filter_complex",
         f"[0:a:0]asplit=3[a][b][c];[a]{SPEECH_FILTER}[s]",
         "-map", "[s]", *pcm, str(speech), "-map", "[b]", *pcm, str(original),
         "-map", "[c]", "-c:a", "flac", "-compression_level", "2", str(full)],
        progress, seconds or probe(src).duration)


def make_preview(src: Path, dst: Path, progress: Progress | None = None, seconds: float | None = None) -> None:
    """A small copy for the browser. Many cameras write sound that a browser cannot play.

    `seconds` is the length of the source, if it is known."""
    args = ["-i", str(src), "-map", "0:v:0", "-map", "0:a:0",
            "-vf", "fps=15,scale=-2:480:flags=fast_bilinear", "-c:v", "libx264", "-preset", "ultrafast",
            "-crf", "28", "-g", "30", "-pix_fmt", "yuv420p", "-af", SPEECH_FILTER,
            "-c:a", "aac", "-b:a", "96k", "-ac", "1", "-ar", "48000", "-movflags", "+faststart", str(dst)]
    seconds = seconds or probe(src).duration
    try:
        run_ffmpeg(["-v", "error", "-y", "-hwaccel", "auto", *args], progress, seconds)
    except MediaError:      # a driver problem must not stop the analysis
        run_ffmpeg(["-v", "error", "-y", *args], progress, seconds)


def load_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        data = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    return data.astype(np.float32) / 32768
