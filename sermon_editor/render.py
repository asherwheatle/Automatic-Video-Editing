"""Export: intro, trimmed sermon with captions and sound, and outro, in one encode."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from fractions import Fraction
from pathlib import Path

from .captions import FONT_DIR, Caption, to_ass
from .jobs import Progress
from .media import MediaError, probe, probe_video, run_ffmpeg
from .titles import Part, Template, part_ass

# The AAC encoder adds approximately 1 dB to the peaks. The result must be -1.5 dBTP or less.
LOUDNESS = "I=-16:TP=-3:LRA=11"
# The noise filter delays the sound by 25 ms. The atrim filter removes the delay.
STEREO = "aformat=sample_rates=48000:channel_layouts=stereo"
DENOISE = "afftdn=nr=8:nf=-45,atrim=start=0.025,asetpts=PTS-STARTPTS"
COMPRESS = "acompressor=threshold=-32dB:ratio=3:attack=15:release=250"
FADE = 0.7
MUSIC_LEVEL = -18.0     # LUFS. A little less than the speech.
MUSIC_PEAK = -3.0
MUSIC_FADE = 1.2
FIT = ("scale=1920:1080:force_original_aspect_ratio=decrease:out_color_matrix=bt709:out_range=tv,"
       "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1")
FINISH = "format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"
# At 192k, the AAC encoder of FFmpeg made a 2.5 dB peak in one frame of the raw sample.
AAC = ["-c:a", "aac", "-b:a", "256k"]
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "10M", "-bufsize", "20M"]


def measure_loudness(src: Path, start: float, end: float, filters: str = "",
                     progress: Progress | None = None) -> dict[str, str]:
    chain = f"{filters + ',' if filters else ''}loudnorm={LOUDNESS}:print_format=json"
    log = run_ffmpeg(["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(src),
                      "-map", "0:a:0", "-vn", "-af", chain, "-f", "null", "-"], progress, end - start)
    found = re.search(r"\{[^{}]*input_i[^{}]*\}", log)
    if not found:
        raise MediaError("FFmpeg did not report the loudness.")
    return json.loads(found[0])


def sound_filter(src: Path, start: float, end: float, progress: Progress | None = None,
                 denoise: bool = True) -> str:
    """`src` can be the saved copy of the sound. It has the same times as the video."""
    clean = ",".join([STEREO, "highpass=f=80", *([DENOISE] if denoise else []), COMPRESS])
    m = measure_loudness(src, start, end, clean, progress)
    return (f"{clean},loudnorm={LOUDNESS}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
            f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
            f":offset={m['target_offset']},aresample=48000"
            f",afade=t=in:d={FADE},afade=t=out:st={end - start - FADE:.3f}:d={FADE}")


def _exact(length: float) -> str:
    """Make the sound as long as the picture, so the next part starts at the correct time."""
    return f"{STEREO},apad=whole_dur={length:.6f},atrim=end={length:.6f}"


def _music(part: Part, length: float) -> str:
    m = measure_loudness(part.music, 0, length)
    gain = min(MUSIC_LEVEL - float(m["input_i"]), MUSIC_PEAK - float(m["input_tp"]))
    return (f"volume={gain:.2f}dB,aresample=48000,"
            f"afade=t=out:st={length - MUSIC_FADE:.3f}:d={MUSIC_FADE},{_exact(length)}")


def _title_picture(video: int, logo: int, part: Part, length: float, ass: str, fps: str, out: str) -> str:
    """Put the logo and the text on a moving background. In YUV, the overlay shows a light box around the logo."""
    top, height = part.logo
    return (f"[{video}:v:0]{FIT},fps={fps},format=gbrp[{out}b];"
            f"[{logo}:v:0]scale=-2:{height}:flags=lanczos,format=gbrap,"
            f"fade=t=in:st={part.text_at}:d=0.45:alpha=1[{out}l];"
            f"[{out}b][{out}l]overlay=(W-w)/2:{top}:shortest=1:format=gbrp,"
            f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,ass={ass}:fontsdir=fonts,"
            f"fade=t=in:d=0.3,fade=t=out:st={length - FADE:.3f}:d={FADE},{FINISH}[{out}]")


def _run(args: list[str], dst: Path, files: dict[str, str],
         progress: Progress | None = None, seconds: float = 0.0) -> None:
    """Run FFmpeg in a temporary folder, so the filters do not contain a Windows path.

    Write to a temporary name. An existing output file is not replaced.
    """
    if dst.exists():
        raise FileExistsError(f"The output file exists: {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.resolve().with_suffix(".part" + dst.suffix)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in files.items():
                Path(tmp, name).write_text(text, encoding="utf-8")
            shutil.copytree(FONT_DIR, Path(tmp, "fonts"))
            run_ffmpeg(["-v", "error", "-y", *args, str(part)], progress, seconds, cwd=tmp)
    except BaseException:       # also a cancelled job
        part.unlink(missing_ok=True)
        raise
    part.rename(dst)


def _title_inputs(part: Part, logo: Path, length: float, fps: str) -> list[str]:
    return ["-t", f"{length:.3f}", "-i", str(part.video.resolve()),
            "-loop", "1", "-framerate", fps, "-t", f"{length:.3f}", "-i", str(logo.resolve())]


def preview(dst: Path, template: Template) -> None:
    """Write a picture of the intro with the title."""
    part = template.intro
    length = probe_video(part.video).duration
    graph = _title_picture(0, 1, part, length, "intro.ass", "30", "v")
    _run([*_title_inputs(part, template.logo, length, "30"), "-filter_complex", graph, "-map", "[v]",
          "-ss", f"{(part.text_at + length) / 2:.3f}", "-frames:v", "1"],
         dst, {"intro.ass": part_ass(part, length)})


def render(src: Path, dst: Path, captions: list[Caption], start: float, end: float,
           template: Template | None = None, sound: Path | None = None,
           progress: Progress | None = None, denoise: bool = True) -> float:
    """Write `dst` and return the time at which the sermon starts in it.

    The source file is only read. Without a template there is no intro and no outro.
    """
    if dst.exists():
        raise FileExistsError(f"The output file exists: {dst}")
    info = probe(src)
    start, end = max(0.0, start), min(end, info.duration)
    # A whole number of frames keeps the sound and the picture of the next part together.
    rate = Fraction(info.fps)
    length = float(int((end - start) * rate) / rate)
    if length <= 2 * FADE:
        raise ValueError("The selected part of the video is too short.")

    progress = progress or Progress()
    progress.plan({"loudness": 15, "video": 85})
    progress.start("loudness")
    voice = sound_filter(sound if sound and sound.is_file() else src, start, start + length, progress, denoise)
    files = {"captions.ass": to_ass(captions, start)}
    inputs = ["-ss", f"{start:.3f}", "-t", f"{length:.6f}", "-i", str(src.resolve())]
    graph = [f"[0:v:0]{FIT},fps={info.fps},ass=captions.ass:fontsdir=fonts,"
             f"fade=t=in:d={FADE},fade=t=out:st={length - FADE:.3f}:d={FADE},{FINISH}[mainv]",
             f"[0:a:0]{voice},{_exact(length)}[maina]"]
    order, offset, total = ["main"], 0.0, length

    if template:
        for n, (name, part) in enumerate((("intro", template.intro), ("outro", template.outro))):
            seconds = float(int(probe_video(part.video).duration * rate) / rate)
            video = 1 + 3 * n
            inputs += [*_title_inputs(part, template.logo, seconds, info.fps), "-i", str(part.music.resolve())]
            files[f"{name}.ass"] = part_ass(part, seconds)
            graph += [_title_picture(video, video + 1, part, seconds, f"{name}.ass", info.fps, f"{name}v"),
                      f"[{video + 2}:a:0]{_music(part, seconds)}[{name}a]"]
            total += seconds
            if name == "intro":
                offset = seconds
        order = ["intro", "main", "outro"]

    graph.append("".join(f"[{p}v][{p}a]" for p in order) + f"concat=n={len(order)}:v=1:a=1[v][a]")
    progress.start("video")
    _run([*inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", "-r", info.fps, *X264,
          "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
          *AAC, "-movflags", "+faststart"], dst, files, progress, total)
    return offset
