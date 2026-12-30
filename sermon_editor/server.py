"""Local web server. It accepts connections from this computer only."""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import pipeline, updates
from . import __version__
from .bible import add_bible, bible_versions, find_verses, load_bible
from .captions import FONT_DIR, timed_captions
from .dialog import KINDS, choose
from .downloads import get_gpu_libraries, gpu_download_size, gpu_libraries
from .jobs import Job, JobRunner
from .media import MediaError, load_wav, probe
from .render import preview
from .settings import data_dir, load_settings, session_token, update
from .titles import fit_title, load_template
from .transcribe import gpu_available
from .trim import levels

STATIC = Path(__file__).resolve().parent / "static"
COOKIE = "sermon_editor"
OWN_FILES = ("project.json", "stages.json", "transcript.json", "speech.wav", "original.wav", "sound.flac", "preview.mp4")


class CaptionData(BaseModel):
    ref: str = Field(pattern=r"^.+ \d+:\d+(-\d+)?$", max_length=60)
    text: str = Field(max_length=3000)
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(ge=0, allow_inf_nan=False)


class PassageData(BaseModel):
    id: str = Field(max_length=40)
    ref: str = Field(max_length=60)
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(ge=0, allow_inf_nan=False)
    confidence: float = 1.0
    needsReview: bool = False
    captions: list[CaptionData]


class TrimData(BaseModel):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(ge=0, allow_inf_nan=False)
    confirmed: bool


class Changes(BaseModel):
    """The browser sends its revision. If another page saved a newer one, the server refuses the changes."""

    revision: int
    title: str | None = Field(None, max_length=300)
    trim: TrimData | None = None
    passages: list[PassageData] | None = None
    suggestions: list[PassageData] | None = None


class NewProject(BaseModel):
    path: str | None = None


class BibleData(BaseModel):
    version: str = Field(max_length=10)


class AnalyzeData(BaseModel):
    title: str = Field("", max_length=300)
    bible: str = "BSB"


def safe_name(title: str) -> str:
    """A file name that is correct on Windows and macOS."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "", title).strip(" .")[:120].strip(" .")
    return f"{name}_" if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", name) else name or "Sermon"


def free_output(folder: Path, title: str) -> Path:
    """An export never replaces a file. It adds a number to the name."""
    for n in range(1, 1000):
        file = folder / f"{safe_name(title)}{'' if n == 1 else f' ({n})'}.mp4"
        if not file.exists() and not file.with_suffix(".txt").exists():
            return file
    raise ValueError("There are too many videos with this title.")


def reveal(path: Path) -> None:
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{path}"')      # explorer needs this exact form
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])


def create_app(token: str | None = None, on_quit=None) -> FastAPI:
    app = FastAPI(title="Sermon editor", docs_url=None, redoc_url=None, openapi_url=None)
    token = token or session_token()
    runner, lock, dialog = JobRunner(), threading.Lock(), threading.Lock()
    active: dict[str, Job] = {}         # the last job of each project

    @app.middleware("http")
    async def protect(request: Request, call_next):
        """Other websites must not control the application or read the sermons."""
        host = urlsplit(f"//{request.headers.get('host', '')}")
        if host.hostname not in ("127.0.0.1", "localhost"):
            return JSONResponse({"detail": "Incorrect host."}, 403)
        origin = request.headers.get("origin")
        if origin and origin != f"http://{request.headers['host']}":
            return JSONResponse({"detail": "Incorrect origin."}, 403)
        given = request.query_params.get("token", "")
        if request.url.path == "/" and secrets.compare_digest(given.encode(), token.encode()):
            response = RedirectResponse("/", 303)
            response.set_cookie(COOKIE, token, max_age=31_536_000, httponly=True, samesite="strict")
            return response
        if request.url.path.startswith("/api/") and request.url.path != "/api/hello" and not secrets.compare_digest(
                request.cookies.get(COOKIE, "").encode(), token.encode()):
            return JSONResponse({"detail": "Start the application again to open this page."}, 401)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path == "/":
            response.headers["Cache-Control"] = "no-cache"
        return response

    async def user_error(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 400)

    for kind in (ValueError, OSError, MediaError):
        app.add_exception_handler(kind, user_error)

    def folder_of(project_id: str) -> Path:
        folder = data_dir() / project_id
        if folder.parent != data_dir() or project_id in ("", ".", "..") or not (folder / "project.json").is_file():
            raise HTTPException(404, "The project does not exist.")
        return folder

    def read(folder: Path) -> dict:
        project = pipeline.load_json(folder / "project.json")
        if not project:
            raise HTTPException(500, "The project file is damaged.")
        return project

    def view(folder: Path) -> dict:
        project = read(folder)
        job = active.get(folder.name)
        source = Path(project["source"]["path"])
        ready = project.get("schemaVersion") == pipeline.SCHEMA and "passages" in project \
            and (folder / "preview.mp4").is_file() and not (job and job.kind == "analyze" and job.state in ("queued", "running"))
        return {**project, "id": folder.name, "ready": ready, "fileName": source.name,
                "sourceExists": source.is_file(), "job": job_view(job)}

    def job_view(job: Job | None) -> dict | None:
        if not job:
            return None
        out = job.status()
        if job.state == "done" and job.kind == "export":
            out["output"] = str(job.result.video)
        return out

    def busy(project_id: str) -> bool:
        job = active.get(project_id)
        return bool(job and job.state in ("queued", "running"))

    @app.get("/api/hello")
    def hello() -> dict:
        return {"app": "sermon-editor"}

    @app.get("/api/projects")
    def projects() -> list[dict]:
        files = sorted(data_dir().glob("*/project.json"), key=lambda f: f.stat().st_mtime, reverse=True)
        out = []
        for file in files:
            p = pipeline.load_json(file)
            if not p.get("source", {}).get("path"):
                continue
            v = view(file.parent)
            out.append({k: v.get(k) for k in ("id", "title", "fileName", "sourceExists", "ready", "job")}
                       | {"duration": v["source"].get("duration"), "changed": file.stat().st_mtime})
        return out

    @app.post("/api/pick/{kind}")
    def pick(kind: str) -> dict:
        if kind not in KINDS:
            raise HTTPException(404, "Unknown kind of file.")
        if not dialog.acquire(blocking=False):
            raise HTTPException(409, "A file dialog is already open. It is possibly behind this window.")
        try:
            path = choose(kind)
        finally:
            dialog.release()
        return {"path": str(path) if path else None}

    @app.post("/api/projects")
    def new_project(data: NewProject) -> dict:
        path = Path(data.path) if data.path else None
        if not path:
            found = pick("video")["path"]
            if not found:
                return {"id": None}
            path = Path(found)
        path = path.resolve()
        info = probe(path)
        folder = pipeline.project_folder(path, data_dir())
        if not (folder / "project.json").exists():
            folder.mkdir(parents=True, exist_ok=True)
            pipeline.save_json(folder / "project.json", {
                "schemaVersion": pipeline.SCHEMA, "revision": 0, "title": "", "bibleVersion": load_settings().bible,
                "source": {"path": str(path), "duration": info.duration, "fps": info.fps}})
        return {"id": folder.name}

    @app.get("/api/projects/{project_id}")
    def project(project_id: str) -> dict:
        return view(folder_of(project_id))

    @app.patch("/api/projects/{project_id}")
    def change(project_id: str, data: Changes) -> dict:
        folder = folder_of(project_id)
        with lock:
            current = read(folder)
            if busy(project_id) and active[project_id].kind == "analyze":
                raise HTTPException(409, "Wait until the analysis is complete.")
            if data.revision != current.get("revision", 0):
                raise HTTPException(409, "The project was changed in a different window. Load the page again.")
            new = data.model_dump(exclude_none=True, exclude={"revision"})
            if data.trim and not data.trim.start < data.trim.end:
                raise ValueError("The end must be after the start.")
            for p in [*(data.passages or []), *(data.suggestions or [])]:
                if any(c.end <= c.start for c in p.captions):
                    raise ValueError(f"{p.ref}: the end time must be after the start time.")
            current |= new
            if "passages" in new or "suggestions" in new:
                current["edited"] = True
            current["revision"] = data.revision + 1
            if "passages" in current:
                current["quotation"] = pipeline.quotation(current, pipeline.load_words(folder))
            pipeline.save_json(folder / "project.json", current)
        return {"revision": current["revision"], "quotation": current.get("quotation")}

    @app.delete("/api/projects/{project_id}")
    def delete(project_id: str) -> dict:
        """Delete only the files that this application made. The recording is in a different folder."""
        folder = folder_of(project_id)
        if busy(project_id):
            raise HTTPException(409, "Stop the job first.")
        for name in OWN_FILES:
            (folder / name).unlink(missing_ok=True)
        if not any(folder.iterdir()):
            folder.rmdir()
        active.pop(project_id, None)
        return {}

    @app.post("/api/projects/{project_id}/analyze")
    def analyze(project_id: str, data: AnalyzeData) -> dict:
        folder = folder_of(project_id)
        if data.bible.upper() not in bible_versions():
            raise ValueError(f"There is no Bible file for {data.bible}.")
        with lock:
            if busy(project_id):
                raise HTTPException(409, "A job for this project is already in progress.")
            current = read(folder)
            source = Path(current["source"]["path"])
            if not source.is_file():
                raise ValueError(f"The video is not available: {source}")
            if data.title:
                fit_title(data.title)
                current["title"] = data.title
                pipeline.save_json(folder / "project.json", current)
            settings = pipeline.Settings(bible=data.bible, preview=True)
            active[project_id] = runner.add(
                "analyze", lambda progress: pipeline.analyze(source, folder, settings, progress))
        return job_view(active[project_id])

    @app.post("/api/projects/{project_id}/export")
    def export(project_id: str) -> dict:
        folder, user = folder_of(project_id), load_settings()
        user.check()
        with lock:
            if busy(project_id):
                raise HTTPException(409, "A job for this project is already in progress.")
            current = read(folder)
            fit_title(current.get("title", ""))
            if not Path(current["source"]["path"]).is_file():
                raise ValueError(f"The video is not available: {current['source']['path']}")

            def work(progress):
                # Select the name when the job starts. A job before this one can use the same title.
                output = free_output(user.output_folder(), current["title"])
                return pipeline.export(folder / "project.json", output, progress=progress, user=user)

            active[project_id] = runner.add("export", work)
        return job_view(active[project_id])

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str) -> dict:
        if job_id not in runner.jobs:
            raise HTTPException(404, "The job does not exist.")
        return job_view(runner.jobs[job_id])

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel(job_id: str) -> dict:
        job(job_id)
        runner.cancel(job_id)
        return {}

    @app.post("/api/jobs/{job_id}/reveal")
    def show_file(job_id: str) -> dict:
        output = Path(job(job_id).get("output", ""))
        if not output.is_file():
            raise ValueError("The video is not in its folder now.")
        reveal(output)
        return {}

    @app.get("/api/projects/{project_id}/preview")
    def preview_video(project_id: str) -> FileResponse:
        file = folder_of(project_id) / "preview.mp4"
        if not file.is_file():
            raise HTTPException(404, "There is no preview.")
        return FileResponse(file, media_type="video/mp4")

    @app.get("/api/projects/{project_id}/transcript")
    def transcript(project_id: str) -> dict:
        """The words, and the sound level of each second (0 to 1) for the timeline."""
        folder = folder_of(project_id)
        db = levels(load_wav(folder / "original.wav"))
        second = db[: len(db) // 10 * 10].reshape(-1, 10).max(axis=1)
        low, high = (float(v) for v in (second.min(), second.max())) if len(second) else (0.0, 1.0)
        return {"words": [[w.text, w.start, w.end] for w in pipeline.load_words(folder)],
                "levels": [round((float(v) - low) / ((high - low) or 1), 2) for v in second]}

    @app.get("/api/projects/{project_id}/captions")
    def captions(project_id: str, ref: str, start: float = Query(ge=0), end: float | None = None) -> dict:
        """Bible text for a reference that the user typed."""
        bible = load_bible(read(folder_of(project_id))["bibleVersion"])
        verses = find_verses(bible, ref)
        made = [asdict(c) for c in timed_captions(verses, start, end)]
        name = verses[0].ref + (f"-{verses[-1].number}" if len(verses) > 1 else "")
        return {"ref": name, "start": made[0]["start"], "end": made[-1]["end"], "captions": made}

    @app.get("/api/title.png")
    def title_picture(title: str) -> Response:
        user = load_settings()
        user.check()
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp, "title.png")
            preview(file, load_template(title, asdict(user)))
            return Response(file.read_bytes(), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/system")
    def system() -> dict:
        """The computer: is there an NVIDIA card, and are its libraries ready?"""
        card = sys.platform != "darwin" and gpu_available()
        ready = bool(card and gpu_libraries())
        job = active.get("")
        return {"version": __version__, "gpu": "ready" if ready else "available" if card else "none",
                "gpuSize": gpu_download_size(), "dataFolder": str(data_dir()), "job": job_view(job)}

    @app.get("/api/update")
    def update_available() -> dict:
        """A newer version on GitHub, if there is one. Without the internet, there is no update."""
        return updates.check()

    @app.post("/api/gpu")
    def gpu() -> dict:
        """Download the NVIDIA libraries, so that the analysis can use the card."""
        if os.name != "nt":
            raise ValueError("This is necessary only on Windows.")
        with lock:
            if busy(""):
                raise HTTPException(409, "The download is already in progress.")
            active[""] = runner.add("gpu", get_gpu_libraries)
        return job_view(active[""])

    @app.post("/api/bibles")
    def new_bible(data: BibleData) -> dict:
        """Add a Bible file, for example a licensed NIV text."""
        path = choose("bible")
        if not path:
            return {"versions": bible_versions(), "added": None}
        bible = add_bible(path, data.version)
        return {"versions": bible_versions(), "added": data.version.strip().upper(),
                "verses": len(bible.verses)}

    @app.post("/api/quit")
    def quit_app() -> dict:
        if any(job.state in ("queued", "running") for job in runner.jobs.values()):
            raise HTTPException(409, "Wait until the work is complete, or cancel it first.")
        if on_quit:
            threading.Timer(0.3, on_quit).start()
        return {}

    @app.get("/api/settings")
    def settings() -> dict:
        user = load_settings()
        return {"settings": asdict(user), "versions": bible_versions(), "outputFolder": str(user.output_folder())}

    @app.patch("/api/settings")
    def change_settings(data: dict) -> dict:
        with lock:
            new = update(load_settings(), data)
            new.check()
            if new.bible not in bible_versions():
                raise ValueError(f"There is no Bible file for {new.bible}.")
            pipeline.save_json(data_dir() / "settings.json", asdict(new))
        return settings()

    app.mount("/fonts", StaticFiles(directory=FONT_DIR))
    app.mount("/", StaticFiles(directory=STATIC, html=True, check_dir=False))
    return app


def _running(port: int) -> bool:
    import urllib.request

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/hello", timeout=1) as answer:
            return json.load(answer).get("app") == "sermon-editor"
    except (OSError, ValueError):
        return False


def serve(port: int = 8765, open_browser: bool = True) -> None:
    import socket
    import webbrowser

    import uvicorn

    token = session_token()
    port_file = data_dir() / "port.txt"

    def show(number: int) -> None:
        address = f"http://127.0.0.1:{number}/?token={token}"
        if open_browser:
            webbrowser.open(address)
        else:
            print(address, flush=True)

    # A second start opens the browser for the application that is already running.
    known = port_file.read_text().strip() if port_file.is_file() else ""
    for number in dict.fromkeys([int(known) if known.isdigit() else port, port]):
        if _running(number):
            print("The application is already running.")
            return show(number)
    with socket.socket() as test:
        try:
            test.bind(("127.0.0.1", port))
        except OSError:         # a different program uses the port
            test.close()
            with socket.socket() as free:
                free.bind(("127.0.0.1", 0))
                port = free.getsockname()[1]
    port_file.write_text(str(port))
    server = uvicorn.Server(uvicorn.Config(None, host="127.0.0.1", port=port, log_level="warning",
                                           log_config=None))
    server.config.app = create_app(token, on_quit=lambda: setattr(server, "should_exit", True))
    threading.Thread(target=lambda: (time.sleep(1), show(port)), daemon=True).start()
    print(f"Sermon editor: http://127.0.0.1:{port}  Press Ctrl+C to stop.", flush=True)
    try:
        server.run()
    finally:
        if port_file.is_file() and port_file.read_text().strip() == str(port):
            port_file.unlink()
