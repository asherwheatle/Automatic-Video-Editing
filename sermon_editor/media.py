"""FFmpeg helpers: probe, audio extraction and process control."""

from __future__ import annotations

import re
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path

import imageio_ffmpeg
import numpy as np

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


def run_ffmpeg(args: list[str]) -> str:
    """Run FFmpeg and return its log. Raise MediaError with the end of the log on failure."""
    proc = subprocess.run(
        [ffmpeg_exe(), "-hide_banner", "-nostdin", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode:
        raise MediaError("FFmpeg failed:\n" + "\n".join(proc.stderr.splitlines()[-15:]))
    return proc.stderr


# imageio-ffmpeg does not supply ffprobe, so the FFmpeg log is parsed.
_FPS = {"29.97": "30000/1001", "23.98": "24000/1001", "59.94": "60000/1001"}


def parse_probe(log: str, need_sound: bool = True) -> MediaInfo:
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    video = re.search(r"Stream #.*Video:.*?[ ,](\d{2,5})x(\d{2,5})[ ,\[].*?([\d.]+) fps", log)
    if not duration or not video:
        raise MediaError("The file has no readable video stream.")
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
    proc = subprocess.run(
        [ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return parse_probe(proc.stderr, need_sound)


def extract_audio(src: Path, speech: Path, original: Path, full: Path) -> None:
    """Read the source one time. Write levelled sound for the model, the original sound,
    and a full-quality copy. The export measures the loudness of the copy, not of the large source."""
    pcm = ["-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le"]
    run_ffmpeg(
        ["-v", "error", "-y", "-i", str(src), "-filter_complex",
         f"[0:a:0]asplit=3[a][b][c];[a]{SPEECH_FILTER}[s]",
         "-map", "[s]", *pcm, str(speech), "-map", "[b]", *pcm, str(original),
         "-map", "[c]", "-c:a", "flac", "-compression_level", "2", str(full)]
    )


def load_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        data = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    return data.astype(np.float32) / 32768
