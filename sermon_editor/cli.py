"""Command line: analyze a recording, preview the title and export the video."""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path

from .bible import load_bible
from .captions import Caption, build_captions
from .description import clock, describe as describe_video
from .media import MediaError, extract_audio, load_wav, probe
from .render import preview, render
from .titles import load_template
from .transcribe import Word, transcribe
from .trim import suggest_trim
from .verses import VerseFinder


def analyze(args: argparse.Namespace) -> None:
    src: Path = args.video
    info = probe(src)
    out = args.out or Path("work") / src.stem
    out.mkdir(parents=True, exist_ok=True)
    speech, original, text = out / "speech.wav", out / "original.wav", out / "transcript.json"
    sound = out / "sound.flac"
    steps = {}

    # Each stage is saved. Use --fresh to ignore the saved results.
    if args.fresh or not (speech.exists() and original.exists() and sound.exists()):
        t = time.time()
        extract_audio(src, speech, original, sound)
        steps["sound"] = time.time() - t
    if args.fresh or not text.exists():
        t = time.time()
        words, engine = transcribe(load_wav(speech), args.device, args.model)
        text.write_text(json.dumps({"engine": engine, "words": [asdict(w) for w in words]}), "utf-8")
        steps["transcript"] = time.time() - t
    saved = json.loads(text.read_text("utf-8"))
    words = [Word(**w) for w in saved["words"]]

    t = time.time()
    bible = load_bible(args.bible)
    passages, mentions = VerseFinder(bible).find(words)
    readings = [p for p in passages if p.is_reading]
    captions = build_captions(readings, words)
    start, end = suggest_trim(words, load_wav(original))
    steps["verses"] = time.time() - t

    def describe(p):
        return {"ref": p.ref, "start": words[p.matches[0].first].start,
                "end": words[p.matches[-1].last].end, "confidence": round(p.coverage, 2),
                "needsReview": p.needs_review}

    file = out / "project.json"
    old = json.loads(file.read_text("utf-8")) if file.exists() else {}
    project = {
        "schemaVersion": 1,
        "title": args.title or old.get("title", ""),
        "source": {"path": str(src.resolve()), "duration": info.duration, "fps": info.fps,
                   "sound": str(sound.resolve())},
        "engine": saved["engine"], "bibleVersion": bible.name,
        "trim": {"start": round(start, 2), "end": round(end, 2), "confirmed": False},
        "passages": [describe(p) for p in readings],
        "suggestions": [describe(p) for p in passages if not p.is_reading],
        "mentions": [{"ref": m.ref, "time": words[m.word].start} for m in mentions],
        "captions": [asdict(c) for c in captions],
    }
    file.write_text(json.dumps(project, indent=2, ensure_ascii=False), "utf-8")

    print(f"Engine: {saved['engine']}. Bible: {bible.name}.")
    print(f"Trim: {clock(start)} to {clock(end)} of {clock(info.duration)}")
    print("Readings:")
    for p in project["passages"]:
        print(f"  {clock(p['start'])}  {p['ref']:24}{p['confidence']:.2f}{'  check' if p['needsReview'] else ''}")
    print("Suggestions (no caption):", ", ".join(p["ref"] for p in project["suggestions"]) or "none")
    print("Time:", ", ".join(f"{k} {v:.0f} s" for k, v in steps.items()))
    print("Project:", file)


def show_title(args: argparse.Namespace) -> None:
    project = json.loads(args.project.read_text("utf-8"))
    preview(args.output, load_template(args.title or project.get("title", "")))
    print(args.output)


def export(args: argparse.Namespace) -> None:
    project = json.loads(args.project.read_text("utf-8"))
    title = args.title or project.get("title", "")
    template = None if args.sermon_only else load_template(title)
    start = project["trim"]["start"] if args.start is None else args.start
    end = project["trim"]["end"] if args.length is None else start + args.length
    notes = args.output.with_suffix(".txt")
    if notes.exists():
        raise FileExistsError(f"The output file exists: {notes}")
    sound = project["source"].get("sound")
    t = time.time()
    offset = render(Path(project["source"]["path"]), args.output,
                    [Caption(**c) for c in project["captions"] if c["end"] > start and c["start"] < end],
                    start, end, template, Path(sound) if sound else None)
    took = time.time() - t
    notes.write_text(describe_video(project, title, start, end, offset, template.credits if template else []), "utf-8")
    print(f"{args.output}: {took:.0f} s, {(end - start) / took:.1f} times real speed")
    print(f"{notes}: text for the video description")


def main() -> None:
    parser = argparse.ArgumentParser(prog="sermon-editor")
    commands = parser.add_subparsers(required=True)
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
