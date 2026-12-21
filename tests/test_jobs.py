import json
import os
import threading
import time

import pytest

from sermon_editor import pipeline
from sermon_editor.jobs import Cancelled, JobRunner, Progress
from sermon_editor.media import MediaError, run_ffmpeg
from sermon_editor.quotation import check_quotation
from sermon_editor.transcribe import Word


def test_progress_never_goes_back():
    runner, seen = JobRunner(), []

    def work(progress):
        progress.plan({"a": 1, "b": 3})
        progress.start("a")
        progress.update(0.5)
        seen.append(job.fraction)
        progress.start("b")
        progress.update(0.5)
        progress.update(0.1)
        seen.append(job.fraction)

    ready = threading.Event()
    job = runner.add("test", lambda p: (ready.wait(5), work(p)))
    ready.set()
    assert job.finished.wait(5) and job.state == "done", job.error
    assert seen == [0.125, 0.625] and job.status()["fraction"] == 1.0


def test_failed_job_does_not_stop_the_next_job():
    runner = JobRunner()
    bad, good = runner.add("bad", lambda p: 1 / 0), runner.add("good", lambda p: 7)
    assert good.finished.wait(5)
    assert bad.state == "failed" and "division" in bad.error
    assert good.state == "done" and good.result == 7


def test_cancel_stops_ffmpeg():
    runner = JobRunner()
    args = ["-re", "-f", "lavfi", "-i", "anullsrc", "-t", "60", "-f", "null", "-"]
    job = runner.add("long", lambda p: run_ffmpeg(args, p, 60))
    waiting = runner.add("waiting", lambda p: 1)
    time.sleep(1)
    runner.cancel(waiting.id)
    runner.cancel(job.id)
    assert job.finished.wait(5) and job.state == "cancelled"
    assert waiting.finished.wait(5) and waiting.state == "cancelled" and waiting.result is None


@pytest.fixture
def recording(tmp_path, monkeypatch):
    """A short file with a transcript from a fake speech model."""
    src = tmp_path / "My sermon.mp4"
    run_ffmpeg(["-f", "lavfi", "-i", "color=s=320x180:r=25:d=40", "-f", "lavfi", "-i", "anoisesrc=a=0.1:d=40",
                "-c:v", "libx264", "-preset", "ultrafast", str(src)])
    text = ("turn with me to John chapter 3 verse 16 it says for God so loved the world that he gave his one and only "
            "Son that everyone who believes in him shall not perish but have eternal life")
    words = [Word(w, 5 + n * 0.4, 5.3 + n * 0.4, 0.9) for n, w in enumerate(text.split())]
    calls = []

    def fake(audio, device, model, progress, get_model=None):
        calls.append(1)
        progress.update(0.5)
        return words, "fake"

    monkeypatch.setattr(pipeline, "transcribe", fake)
    return src, tmp_path / "out", calls


def test_analysis_continues_from_the_saved_stages(recording, monkeypatch):
    src, out, calls = recording
    extracted = []
    real = pipeline.extract_audio
    monkeypatch.setattr(pipeline, "extract_audio", lambda *a: (extracted.append(1), real(*a)))

    # Stop during the transcription. The sound must be saved.
    progress = Progress(report=lambda stage, _: progress.cancel() if stage == "transcript" else None)
    with pytest.raises(Cancelled):
        pipeline.analyze(src, out, progress=progress)
    assert not (out / "project.json").exists()
    project = json.loads(pipeline.analyze(src, out).read_text("utf-8"))
    assert [p["ref"] for p in project["passages"]] == ["John 3:16"]
    assert len(extracted) == 1

    # A complete analysis is not repeated. The title and the trim points of the user stay.
    file, before = out / "project.json", len(calls)
    project["title"], project["trim"] = "Grace", {"start": 1, "end": 30, "confirmed": True}
    pipeline.save_json(file, project)
    again = json.loads(pipeline.analyze(src, out).read_text("utf-8"))
    assert len(calls) == before and len(extracted) == 1
    assert again["title"] == "Grace" and again["trim"]["end"] == 30

    # A different model or a changed recording must not use the old results.
    pipeline.analyze(src, out, pipeline.Settings(model="other"))
    assert len(calls) == before + 1 and len(extracted) == 1
    os.utime(src, (1, 1))
    pipeline.analyze(src, out)
    assert len(extracted) == 2


def test_damaged_record_starts_again(recording):
    src, out, calls = recording
    pipeline.analyze(src, out)
    (out / "stages.json").write_text("{half", "utf-8")
    pipeline.analyze(src, out)
    assert len(calls) == 2


def test_cancelled_export_leaves_no_files(recording, tmp_path):
    src, out, _ = recording
    file = pipeline.analyze(src, out, pipeline.Settings(title="Grace"))
    result = tmp_path / "result.mp4"
    progress = Progress(report=lambda stage, part: progress.cancel() if stage == "video" else None)
    with pytest.raises(Cancelled):
        pipeline.export(file, result, progress=progress)
    assert not list(tmp_path.glob("result*"))


def test_folders_of_files_with_the_same_name(tmp_path):
    a, b = tmp_path / "a" / "s.mp4", tmp_path / "b" / "s.mp4"
    root = tmp_path / "work"
    folder = pipeline.project_folder(a, root)
    folder.mkdir(parents=True)
    pipeline.save_json(folder / "project.json", {"source": {"path": str(a.resolve())}})
    assert pipeline.project_folder(a, root) == folder
    assert pipeline.project_folder(b, root) == root / "s 2"


def test_disk_space(tmp_path):
    with pytest.raises(MediaError, match="disk space"):
        pipeline.need_space(tmp_path, 1e18)


def test_quotation_limits():
    one = [{"ref": "John 3:16-17", "text": "word " * 30}]
    assert check_quotation(one * 3, 1000, "NIV") == {"verses": 2, "part": 0.03, "warning": ""}
    assert "25%" in check_quotation(one, 100, "NIV")["warning"]
    assert check_quotation(one, 100, "BSB")["warning"] == ""
    many = [{"ref": f"Psalm {n}:1-6", "text": f"{n}"} for n in range(1, 101)]
    assert "600 NIV verses" in check_quotation(many, 10**6, "NIV")["warning"]
