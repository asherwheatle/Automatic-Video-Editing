"""The two long tasks: analyze a recording, and export a project.

Each stage of the analysis is saved. If the application stops, the next analysis continues
from the last completed stage.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from .bible import load_bible
from .captions import Caption, arrange, caption_passage, split_long
from .description import describe
from .jobs import Progress
from .media import MediaError, MediaInfo, extract_audio, load_wav, make_preview, probe
from .quotation import check_quotation
from .render import render
from .settings import UserSettings
from .titles import load_template
from .downloads import MODEL_SIZE, get_model, model_folder
from .transcribe import Word, engine, transcribe
from .trim import suggest_trim
from .verses import Passage, VerseFinder

SCHEMA = 2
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
    preview: bool = False   # also make the small copy for the review screen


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


def all_captions(project: dict) -> list[Caption]:
    """The captions of all passages, ready for the export."""
    given = [Caption(c["ref"], c["text"], c["start"], c["end"])
             for p in project["passages"] for c in p["captions"] if c["text"].strip()]
    return arrange([part for c in given for part in split_long(c)])


def analyze(src: Path, out: Path, settings: Settings = Settings(), progress: Progress | None = None) -> Path:
    """Make or update `project.json` in the folder `out` and return its path."""
    progress = progress or Progress()
    info = probe(src)
    out.mkdir(parents=True, exist_ok=True)
    stages = Stages(out, settings.fresh)
    source = _source_key(src)
    have_preview = not settings.preview or stages.ready("preview", source, out / "preview.mp4")
    beside = progress.beside()
    with ThreadPoolExecutor(1) as pool:
        small = None
        if not have_preview:
            stages.begin("preview")
            small = pool.submit(make_preview, src, out / "preview.mp4", beside, info.duration)
        try:
            file = _analyze(src, out, settings, progress, stages, info, source, not have_preview)
            if small:
                progress.start("preview")
                while not small.done():
                    progress.update(beside.part)
                    try:
                        small.result(0.5)
                    except TimeoutError:
                        pass
                small.result()
                stages.finish("preview", source)
        except BaseException:
            progress.cancel()       # also stop the preview
            raise
    return file


def _analyze(src: Path, out: Path, settings: Settings, progress: Progress, stages: Stages, info: MediaInfo,
             source: list, need_preview: bool) -> Path:
    speech, original, sound = out / "speech.wav", out / "original.wav", out / "sound.flac"
    text, file = out / "transcript.json", out / "project.json"
    heard = [*source, settings.device, settings.model]
    have_sound = stages.ready("sound", source, speech, original, sound)
    have_text = have_sound and stages.ready("transcript", heard, text)
    model, _ = engine(settings.device, settings.model)
    download = not have_text and model_folder(model) is None and model in MODEL_SIZE
    progress.plan({**({} if have_sound else {"sound": 15}), **({"model": 40} if download else {}),
                   **({} if have_text else {"transcript": 100}),
                   "verses": 15, **({"preview": 120} if need_preview else {})})

    if not have_sound:
        progress.start("sound")
        need_space(out, info.duration * 200_000)
        stages.begin("sound")
        extract_audio(src, speech, original, sound, progress, info.duration)
        stages.finish("sound", source)
    if not have_text:
        progress.start("transcript")
        stages.begin("transcript")

        def get(name: str) -> Path:
            if model_folder(name) or name not in MODEL_SIZE:
                return get_model(name, progress)
            progress.start("model")
            folder = get_model(name, progress)
            progress.start("transcript")
            return folder

        words, used = transcribe(load_wav(speech), settings.device, settings.model, progress, get)
        save_json(text, {"engine": used, "words": [asdict(w) for w in words]})
        stages.finish("transcript", heard)

    progress.start("verses")
    saved = load_json(text)
    words = [Word(**w) for w in saved["words"]]
    bible = load_bible(settings.bible)
    passages, mentions = VerseFinder(bible).find(words, progress)
    start, end = suggest_trim(words, load_wav(original))

    def entry(p: Passage) -> dict:
        return {"id": uuid.uuid4().hex[:8],
                "captions": [{"ref": c.ref, "text": c.text, "start": round(c.start, 2), "end": round(c.end, 2)}
                             for c in caption_passage(p, words)],
                "ref": p.ref, "start": words[p.matches[0].first].start,
                "end": words[p.matches[-1].last].end, "confidence": round(p.coverage, 2),
                "needsReview": p.needs_review}

    old = load_json(file)
    trim = {"start": round(start, 2), "end": round(end, 2), "confirmed": False}
    if old.get("trim", {}).get("confirmed") and old.get("source", {}).get("path") == source[0]:
        trim = old["trim"]      # the user selected these points
    project = {
        "schemaVersion": SCHEMA,
        "revision": old.get("revision", 0) + 1,
        "title": settings.title or old.get("title", ""),
        "source": {"path": source[0], "duration": info.duration, "fps": info.fps,
                   "sound": str(sound.resolve())},
        "engine": saved["engine"], "bibleVersion": bible.name,
        "trim": trim,
        "passages": [entry(p) for p in passages if p.is_reading],
        "suggestions": [entry(p) for p in passages if not p.is_reading],
        "mentions": [{"ref": m.ref, "time": words[m.word].start} for m in mentions],
    }
    project["quotation"] = quotation(project, words)
    progress.check()
    save_json(file, project)
    return file


def quotation(project: dict, words: list[Word]) -> dict:
    trim = project["trim"]
    return check_quotation([asdict(c) for c in all_captions(project)],
                           sum(trim["start"] <= w.start <= trim["end"] for w in words), project["bibleVersion"])


def load_words(folder: Path) -> list[Word]:
    return [Word(**w) for w in load_json(folder / "transcript.json").get("words", [])]


@dataclass(frozen=True)
class Exported:
    video: Path
    notes: Path
    length: float


def export(project_file: Path, output: Path, title: str = "", sermon_only: bool = False,
           start: float | None = None, length: float | None = None,
           progress: Progress | None = None, user: UserSettings = UserSettings()) -> Exported:
    """Make the video and the text for its description. `start` and `length` are for a test export."""
    project = json.loads(project_file.read_text("utf-8"))
    if project.get("schemaVersion") != SCHEMA:
        raise ValueError("The project is from an earlier version. Analyze the video again.")
    title = title or project.get("title", "")
    template = None if sermon_only else load_template(title, asdict(user))
    begin = project["trim"]["start"] if start is None else start
    end = project["trim"]["end"] if length is None else begin + length
    notes = output.with_suffix(".txt")
    if notes.exists():
        raise FileExistsError(f"The output file exists: {notes}")
    need_space(output.parent, (end - begin) * BYTES_PER_SECOND)
    sound = project["source"].get("sound")
    offset = render(Path(project["source"]["path"]), output,
                    [c for c in all_captions(project) if c.end > begin and c.start < end],
                    begin, end, template, Path(sound) if sound else None, progress, user.noiseReduction)
    notes.write_text(describe(project, title, begin, end, offset, template.credits if template else []), "utf-8")
    return Exported(output, notes, end - begin)
