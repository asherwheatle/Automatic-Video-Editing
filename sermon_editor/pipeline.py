"""The two long tasks: analyze a recording, and export a project.

Each stage of the analysis is saved. If the application stops, the next analysis continues
from the last completed stage.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from .bible import load_bible
from .captions import Caption, build_captions
from .description import describe
from .jobs import Progress
from .media import MediaError, extract_audio, load_wav, probe
from .quotation import check_quotation
from .render import render
from .titles import load_template
from .transcribe import Word, transcribe
from .trim import suggest_trim
from .verses import Passage, VerseFinder

BYTES_PER_SECOND = 1_300_000    # largest rate of the exported video


def save_json(path: Path, data: object) -> None:
    """Replace the file in one step, so a stop cannot leave half a file."""
    part = path.with_suffix(".part")
    part.write_text(json.dumps(data, indent=1, ensure_ascii=False), "utf-8")
    os.replace(part, path)


def load_json(path: Path) -> dict:
    """Return an empty dict if the file is missing or damaged."""
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def need_space(folder: Path, size: float) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder).free
    if free < size:
        raise MediaError(f"There is not sufficient disk space in {folder}. "
                         f"Necessary: {size / 1e9:.1f} GB. Free: {free / 1e9:.1f} GB.")


def _source_key(src: Path) -> list:
    info = src.stat()
    return [str(src.resolve()), info.st_size, info.st_mtime_ns]


def project_folder(src: Path, root: Path) -> Path:
    """Return the folder of this recording. Two recordings can have the same file name."""
    name = re.sub(r"[^\w -]+", "", src.stem).strip()[:60].strip() or "sermon"
    for n in range(1, 1000):
        folder = root / (name if n == 1 else f"{name} {n}")
        known = load_json(folder / "project.json").get("source", {}).get("path") \
            or (load_json(folder / "stages.json").get("sound") or [None])[0]
        if known in (None, str(src.resolve())):
            return folder
    raise MediaError(f"There are too many projects with the name {name}.")


@dataclass(frozen=True)
class Settings:
    title: str = ""
    bible: str = "bsb"
    device: str = "auto"
    model: str | None = None
    fresh: bool = False     # ignore the saved stages


class Stages:
    """Records which input made each saved file. A file without a record is not used."""

    def __init__(self, folder: Path, fresh: bool):
        self._file = folder / "stages.json"
        self._done = {} if fresh else load_json(self._file)

    def ready(self, name: str, key: list, *files: Path) -> bool:
        return self._done.get(name) == key and all(f.is_file() for f in files)

    def begin(self, name: str) -> None:
        self._done.pop(name, None)
        save_json(self._file, self._done)

    def finish(self, name: str, key: list) -> None:
        self._done[name] = key
        save_json(self._file, self._done)


def analyze(src: Path, out: Path, settings: Settings = Settings(), progress: Progress | None = None) -> Path:
    """Make or update `project.json` in the folder `out` and return its path."""
    progress = progress or Progress()
    info = probe(src)
    out.mkdir(parents=True, exist_ok=True)
    speech, original, sound = out / "speech.wav", out / "original.wav", out / "sound.flac"
    text, file = out / "transcript.json", out / "project.json"

    source = _source_key(src)
    heard = [*source, settings.device, settings.model]
    stages = Stages(out, settings.fresh)
    have_sound = stages.ready("sound", source, speech, original, sound)
    have_text = have_sound and stages.ready("transcript", heard, text)
    progress.plan({**({} if have_sound else {"sound": 15}),
                   **({} if have_text else {"transcript": 100}), "verses": 15})

    if not have_sound:
        progress.start("sound")
        need_space(out, info.duration * 200_000)
        stages.begin("sound")
        extract_audio(src, speech, original, sound, progress)
        stages.finish("sound", source)
    if not have_text:
        progress.start("transcript")
        stages.begin("transcript")
        words, engine = transcribe(load_wav(speech), settings.device, settings.model, progress)
        save_json(text, {"engine": engine, "words": [asdict(w) for w in words]})
        stages.finish("transcript", heard)

    progress.start("verses")
    saved = load_json(text)
    words = [Word(**w) for w in saved["words"]]
    bible = load_bible(settings.bible)
    passages, mentions = VerseFinder(bible).find(words, progress)
    readings = [p for p in passages if p.is_reading]
    captions = [asdict(c) for c in build_captions(readings, words)]
    start, end = suggest_trim(words, load_wav(original))

    def entry(p: Passage) -> dict:
        return {"ref": p.ref, "start": words[p.matches[0].first].start,
                "end": words[p.matches[-1].last].end, "confidence": round(p.coverage, 2),
                "needsReview": p.needs_review}

    old = load_json(file)
    trim = {"start": round(start, 2), "end": round(end, 2), "confirmed": False}
    if old.get("trim", {}).get("confirmed") and old.get("source", {}).get("path") == source[0]:
        trim = old["trim"]      # the user selected these points
    project = {
        "schemaVersion": 1,
        "title": settings.title or old.get("title", ""),
        "source": {"path": source[0], "duration": info.duration, "fps": info.fps,
                   "sound": str(sound.resolve())},
        "engine": saved["engine"], "bibleVersion": bible.name,
        "trim": trim,
        "passages": [entry(p) for p in readings],
        "suggestions": [entry(p) for p in passages if not p.is_reading],
        "mentions": [{"ref": m.ref, "time": words[m.word].start} for m in mentions],
        "captions": captions,
        "quotation": check_quotation(
            captions, sum(trim["start"] <= w.start <= trim["end"] for w in words), bible.name),
    }
    progress.check()
    save_json(file, project)
    return file


@dataclass(frozen=True)
class Exported:
    video: Path
    notes: Path
    length: float


def export(project_file: Path, output: Path, title: str = "", sermon_only: bool = False,
           start: float | None = None, length: float | None = None,
           progress: Progress | None = None) -> Exported:
    """Make the video and the text for its description. `start` and `length` are for a test export."""
    project = json.loads(project_file.read_text("utf-8"))
    title = title or project.get("title", "")
    template = None if sermon_only else load_template(title)
    begin = project["trim"]["start"] if start is None else start
    end = project["trim"]["end"] if length is None else begin + length
    notes = output.with_suffix(".txt")
    if notes.exists():
        raise FileExistsError(f"The output file exists: {notes}")
    need_space(output.parent, (end - begin) * BYTES_PER_SECOND)
    sound = project["source"].get("sound")
    offset = render(Path(project["source"]["path"]), output,
                    [Caption(**c) for c in project["captions"] if c["end"] > begin and c["start"] < end],
                    begin, end, template, Path(sound) if sound else None, progress)
    notes.write_text(describe(project, title, begin, end, offset, template.credits if template else []), "utf-8")
    return Exported(output, notes, end - begin)
