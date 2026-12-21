"""Files that the application downloads one time: the speech models and the NVIDIA libraries.

After the download, the application operates offline. Each file has a known size and SHA-256 value.
An interrupted download continues from where it stopped.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import shutil
import sys
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .jobs import Progress
from .settings import data_dir

AGENT = {"User-Agent": "sermon-editor"}
CHUNK = 1 << 20


@dataclass(frozen=True)
class Remote:
    url: str
    size: int
    sha256: str
    name: str


# Fixed versions. A new version on the internet does not change the results without a test.
MODELS = {
    "large-v3-turbo": ("mobiuslabsgmbh/faster-whisper-large-v3-turbo", "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"),
    "small.en": ("Systran/faster-whisper-small.en", "d1d751a5f8271d482d14ca55d9e2deeebbae577f"),
}
MODEL_SIZE = {"large-v3-turbo": 1_622_000_000, "small.en": 486_000_000}

_PYPI = "https://files.pythonhosted.org/packages"
GPU_WHEELS = [
    Remote(f"{_PYPI}/20/e2/fc9a0e985249d873150276d5afb02e39a66817fedbf1a385724393e505ed/"
           "nvidia_cublas_cu12-12.9.2.10-py3-none-win_amd64.whl",
           553_162_896, "623f43027d40d44ceadf0043f002bd25cf353e8f13ce90b9a87057019f560661", "cublas.whl"),
]
# Only these files of the libraries are necessary. The others are large and not used.
GPU_FILES = ("cublas64_12.dll", "cublasLt64_12.dll")


class DownloadError(OSError):
    pass


def _open(url: str, start: int = 0):
    headers = {**AGENT, **({"Range": f"bytes={start}-"} if start else {})}
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60)
    except (urllib.error.URLError, TimeoutError) as error:
        raise DownloadError("The download failed. Make sure that the computer is connected to the internet, "
                            f"then try again. ({error})") from error


def fetch(remote: Remote, folder: Path, progress: Progress, done: int, total: int) -> Path:
    """Download one file. `done` and `total` are the bytes of all the files, for the progress."""
    file, part = folder / remote.name, folder / f"{remote.name}.part"
    if file.is_file() and file.stat().st_size == remote.size:
        return file
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    have = part.stat().st_size if part.is_file() else 0
    if have > remote.size:
        have = 0
    if have:
        with part.open("rb") as old:
            while block := old.read(CHUNK):
                digest.update(block)
    if shutil.disk_usage(folder).free < remote.size - have + 500_000_000:
        raise DownloadError(f"There is not sufficient disk space. {(remote.size - have) / 1e9:.1f} GB is necessary.")
    with _open(remote.url, have) as answer:
        if have and answer.status != 206:       # the server sends the full file
            have, digest = 0, hashlib.sha256()
        with part.open("ab" if have else "wb") as out:
            try:
                while block := answer.read(CHUNK):
                    out.write(block)
                    digest.update(block)
                    have += len(block)
                    progress.update((done + have) / total)
            except (OSError, http.client.HTTPException) as error:
                raise DownloadError(f"The download stopped. Try again: it continues from {have / 1e6:.0f} MB. "
                                    f"({error})") from error
    if have < remote.size:      # the connection closed early
        raise DownloadError(f"The download stopped. Try again: it continues from {have / 1e6:.0f} MB.")
    if have != remote.size or digest.hexdigest() != remote.sha256:
        part.unlink(missing_ok=True)
        raise DownloadError(f"The downloaded file {remote.name} is damaged. Try again.")
    part.replace(file)
    return file


# Speech models

def model_folder(name: str) -> Path | None:
    """The folder of a complete model, or None."""
    folder = data_dir() / "models" / name
    if (folder / "complete").is_file():
        return folder
    if not getattr(sys, "frozen", False) and name in MODELS:
        from huggingface_hub.constants import HF_HUB_CACHE

        # A developer computer can have the model in the usual cache.
        repo, revision = MODELS[name]
        cached = Path(HF_HUB_CACHE, f"models--{repo.replace('/', '--')}", "snapshots", revision)
        if (cached / "model.bin").is_file():
            return cached
    return None


def model_files(name: str) -> list[Remote]:
    repo, revision = MODELS[name]
    with _open(f"https://huggingface.co/api/models/{repo}/tree/{revision}") as answer:
        listed = json.load(answer)
    files = []
    for item in listed:
        if item["path"] in (".gitattributes", "README.md"):
            continue
        sha = item.get("lfs", {}).get("oid")
        files.append(Remote(f"https://huggingface.co/{repo}/resolve/{revision}/{item['path']}",
                            item["size"], sha or "", item["path"]))
    return files


def get_model(name: str, progress: Progress) -> Path:
    """Return the folder of the model. Download it if necessary."""
    if found := model_folder(name):
        return found
    if name not in MODELS:
        return Path(name)       # a folder that the user supplied
    folder = data_dir() / "models" / name
    files = model_files(name)
    total, done = sum(f.size for f in files), 0
    for remote in files:
        if not remote.sha256:       # small files without a published SHA-256: check only the size
            _small(remote, folder)
        else:
            fetch(remote, folder, progress, done, total)
        done += remote.size
        progress.update(done / total)
    (folder / "complete").write_text("ok", "utf-8")
    return folder


def _small(remote: Remote, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with _open(remote.url) as answer:
        data = answer.read()
    if len(data) != remote.size:
        raise DownloadError(f"The downloaded file {remote.name} is damaged. Try again.")
    (folder / remote.name).write_bytes(data)


# NVIDIA libraries

def gpu_folder() -> Path:
    return data_dir() / "gpu"


def gpu_libraries() -> list[Path]:
    """Folders with the NVIDIA libraries, from the download or from the Python packages."""
    folders = [gpu_folder()] if (gpu_folder() / "complete").is_file() else []
    if os.name == "nt" and not getattr(sys, "frozen", False):
        import site

        for root in site.getsitepackages():
            folders += Path(root, "nvidia").glob("*/bin")
    return folders


def gpu_download_size() -> int:
    return sum(w.size for w in GPU_WHEELS)


def get_gpu_libraries(progress: Progress) -> Path:
    folder = gpu_folder()
    if (folder / "complete").is_file():
        return folder
    total, done = gpu_download_size(), 0
    for wheel in GPU_WHEELS:
        file = fetch(wheel, folder / "download", progress, done, total)
        done += wheel.size
        with zipfile.ZipFile(file) as package:
            for item in package.namelist():
                name = item.rsplit("/", 1)[-1]
                if item.endswith(".dll") and "/bin/" in item and (not GPU_FILES or name in GPU_FILES):
                    progress.check()
                    with package.open(item) as src, (folder / name).open("wb") as dst:
                        shutil.copyfileobj(src, dst, CHUNK)
        file.unlink()
    shutil.rmtree(folder / "download", ignore_errors=True)
    (folder / "complete").write_text("ok", "utf-8")
    return folder
