import re

import numpy as np
import pytest

from sermon_editor.captions import Caption
from sermon_editor.description import describe
from sermon_editor.media import load_wav, probe, run_ffmpeg
from sermon_editor.render import render
from sermon_editor.titles import fit_title, load_template, part_ass


def test_title_lines():
    assert fit_title("Grace") == (["Grace"], 124)
    lines, _ = fit_title("You're a Son or Daughter, Not a Servant")
    assert lines == ["You're a Son or Daughter,", "Not a Servant"]
    long, size = fit_title("The Word Became Flesh and Made His Dwelling Among Us Full of Grace and Truth")
    assert len(long) == 2 and size < 92


@pytest.mark.parametrize("title", ["", "   ", "word " * 60, "x" * 200])
def test_bad_title(title):
    with pytest.raises(ValueError):
        fit_title(title)


def test_title_cannot_add_ass_commands():
    text = part_ass(load_template(r"{\fs300}Hope\N").intro, 8)
    assert r"\fs300" not in text and r"\N" not in text


def test_description_times():
    project = {"bibleVersion": "bsb", "passages": [
        {"ref": "John 1:14", "start": 110, "end": 120}, {"ref": "John 3:16", "start": 900, "end": 910}]}
    text = describe(project, "Grace", 100, 800, 8, ["Music credit"])
    assert text.startswith("Grace\n") and "0:00:18 John 1:14" in text
    assert "John 3:16" not in text and "Music credit" in text


@pytest.mark.parametrize("fps,layout", [("30000/1001", "mono"), ("25", "stereo")])
def test_parts_and_sync(tmp_path, fps, layout):
    """The source has a white flash and a beep at 5 s. They must stay together after the intro."""
    src, dst, wav = tmp_path / "src.mp4", tmp_path / "it's, a [test].mp4", tmp_path / "out.wav"
    run_ffmpeg(["-f", "lavfi", "-i", f"color=black:s=640x360:r={fps}:d=12",
                "-f", "lavfi", "-i", "anoisesrc=a=0.003:d=12:r=48000",
                "-f", "lavfi", "-i", "sine=f=1000:d=12:r=48000",
                "-filter_complex", "[0]drawbox=c=white:t=fill:enable='between(t,5,5.5)'[v];"
                f"[2]volume='if(between(t,5,5.5),1,0)':eval=frame[b];[1][b]amix,aformat=channel_layouts={layout}[a]",
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-g", "1", str(src)])
    offset = render(src, dst, [Caption("John 3:16", "For God so loved the world", 8, 10)], 2, 11,
                    load_template("Grace"))
    assert offset == pytest.approx(8, abs=0.05)
    assert probe(dst).duration == pytest.approx(8 + 9 + 8, abs=0.15)

    run_ffmpeg(["-i", str(dst), "-vn", "-ac", "1", "-ar", "16000", str(wav)])
    part = load_wav(wav)[int(10 * 16000):int(13 * 16000)]
    beep = 10 + np.argmax(np.abs(part) > 0.4 * np.abs(part).max()) / 16000
    log = run_ffmpeg(["-ss", "10", "-t", "3", "-i", str(dst), "-vf", "signalstats,metadata=print", "-f", "null", "-"])
    times = [float(t) for t in re.findall(r"pts_time:([\d.]+)", log)]
    light = [float(v) for v in re.findall(r"signalstats\.YAVG=([\d.]+)", log)]
    flash = 10 + next(t for t, y in zip(times, light) if y > 128)
    assert flash == pytest.approx(offset + 3, abs=0.05)
    assert beep == pytest.approx(flash, abs=0.05)

    with pytest.raises(FileExistsError):
        render(src, dst, [], 2, 11)
