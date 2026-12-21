"""Command line: analyze a recording, preview the title and export the video."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from . import pipeline
from .description import clock
from .jobs import Job, JobRunner, Progress
from .media import MediaError
from .render import preview
from .settings import data_dir, load_settings
from .titles import load_template


def run_job(kind: str, work: Callable[[Progress], object]) -> Job:
    """Run one job and show its progress. Ctrl+C cancels it."""
    runner = JobRunner()
    job = runner.add(kind, work)
    live = sys.stderr.isatty()
    try:
        while not job.finished.wait(0.5):
            if live:
                left = job.remaining
                note = "" if left is None else f", approximately {clock(left)} left"
                print(f"\r{job.stage}: {job.fraction:.0%}{note}".ljust(70), end="", file=sys.stderr, flush=True)
    except KeyboardInterrupt:
        runner.cancel(job.id)
        job.finished.wait(30)
    if live:
        print("\r" + " " * 70 + "\r", end="", file=sys.stderr)
    if job.state == "cancelled":
        raise SystemExit("Cancelled. The completed stages are saved.")
    if job.state != "done":
        raise SystemExit(f"Error: {job.error}")
    return job


def start(args: argparse.Namespace) -> None:
    from .server import serve

    serve(args.port, not args.no_browser)


def analyze(args: argparse.Namespace) -> None:
    src: Path = args.video
    out = args.out or pipeline.project_folder(src, data_dir())
    settings = pipeline.Settings(args.title or "", args.bible, args.device, args.model, args.fresh)
    t = time.time()
    file = run_job("analyze", lambda progress: pipeline.analyze(src, out, settings, progress)).result
    project = json.loads(file.read_text("utf-8"))

    print(f"Engine: {project['engine']}. Bible: {project['bibleVersion']}.")
    trim = project["trim"]
    print(f"Trim: {clock(trim['start'])} to {clock(trim['end'])} of {clock(project['source']['duration'])}")
    print("Readings:")
    for p in project["passages"]:
        print(f"  {clock(p['start'])}  {p['ref']:24}{p['confidence']:.2f}{'  check' if p['needsReview'] else ''}")
    print("Suggestions (no caption):", ", ".join(p["ref"] for p in project["suggestions"]) or "none")
    quotation = project["quotation"]
    print(f"Bible text: {quotation['verses']} verses, approximately {quotation['part']:.0%} of the spoken words")
    if quotation["warning"]:
        print("WARNING:", quotation["warning"])
    print(f"Time: {time.time() - t:.0f} s")
    print("Project:", file)


def show_title(args: argparse.Namespace) -> None:
    project = json.loads(args.project.read_text("utf-8"))
    preview(args.output, load_template(args.title or project.get("title", ""), asdict(load_settings())))
    print(args.output)


def export(args: argparse.Namespace) -> None:
    t = time.time()
    done = run_job("export", lambda progress: pipeline.export(
        args.project, args.output, args.title or "", args.sermon_only, args.start, args.length, progress,
        load_settings())).result
    took = time.time() - t
    print(f"{done.video}: {took:.0f} s, {done.length / took:.1f} times real speed")
    print(f"{done.notes}: text for the video description")


def _log_to_file() -> None:
    """A window program has no console. Its messages go to a file in the data folder."""
    if sys.stdout is None or sys.stderr is None:
        log = (data_dir() / "log.txt").open("a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
        print(f"\n{time.strftime('%Y-%m-%d %H:%M:%S')} start", flush=True)


def main() -> None:
    if sys.argv[1:2] == ["dialog"]:         # see dialog.py
        from .dialog import main as dialog

        return dialog(sys.argv[2])
    _log_to_file()
    parser = argparse.ArgumentParser(prog="sermon-editor")
    parser.set_defaults(run=start, port=8765, no_browser=False)
    commands = parser.add_subparsers()
    w = commands.add_parser("start", help="open the application in the browser (the default)")
    w.add_argument("--port", type=int, default=8765)
    w.add_argument("--no-browser", action="store_true")
    w.set_defaults(run=start)
    a = commands.add_parser("analyze", help="find the trim points and the verses")
    a.add_argument("video", type=Path)
    a.add_argument("--title", help="sermon title for the intro")
    a.add_argument("--out", type=Path)
    a.add_argument("--bible", default="bsb")
    a.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    a.add_argument("--model")
    a.add_argument("--fresh", action="store_true")
    a.set_defaults(run=analyze)
    e = commands.add_parser("export", help="make the video from a project file")
    e.add_argument("project", type=Path)
    e.add_argument("output", type=Path)
    e.add_argument("--title", help="use this title, not the title in the project")
    e.add_argument("--sermon-only", action="store_true", help="no intro, outro or music")
    e.add_argument("--start", type=float, help="start in the raw video (seconds)")
    e.add_argument("--length", type=float, help="length of a test export (seconds)")
    e.set_defaults(run=export)
    v = commands.add_parser("preview", help="make a picture of the intro with the title")
    v.add_argument("project", type=Path)
    v.add_argument("output", type=Path, help="PNG file")
    v.add_argument("--title")
    v.set_defaults(run=show_title)
    args = parser.parse_args()
    try:
        args.run(args)
    except (MediaError, OSError, ValueError) as error:
        raise SystemExit(f"Error: {error}")


if __name__ == "__main__":
    main()
