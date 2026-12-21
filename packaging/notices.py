"""Write THIRD-PARTY-NOTICES.txt: the licenses of all the parts in the installed application."""

from __future__ import annotations

import importlib.metadata as metadata
import subprocess
from pathlib import Path

# Tools for tests and for the build. They are not in the installed application.
NOT_SHIPPED = {"pytest", "pluggy", "iniconfig", "httpx", "httpcore", "pyinstaller", "pyinstaller-hooks-contrib",
               "altgraph", "pefile", "pywin32-ctypes", "macholib", "packaging", "setuptools", "colorama", "pygments",
               "nvidia-cublas-cu12", "nvidia-cuda-nvrtc-cu12", "sermon-editor"}

FFMPEG = """FFmpeg
------
The application runs FFmpeg as a separate program. This FFmpeg build is licensed under the
GNU General Public License, version 3 (see GPL-3.0 below). Build information:

{version}

Source code: https://ffmpeg.org/download.html (FFmpeg) and the build pages:
https://www.gyan.dev/ffmpeg/builds/ (Windows), https://github.com/imageio/imageio-binaries (other systems).
FFmpeg comes from the imageio-ffmpeg package.
"""


def write(root: Path, out: Path) -> Path:
    import imageio_ffmpeg

    parts = ["Sermon Editor uses these parts. Each part has its own license.\n",
             (root / "LICENSE").read_text("utf-8"),
             "\nFonts, music and pictures: see assets/LICENSES.md and assets/fonts/OFL.txt.\n"]
    version = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-version"], capture_output=True, text=True).stdout
    parts.append(FFMPEG.format(version="\n".join(version.splitlines()[:3])))
    for dist in sorted(metadata.distributions(), key=lambda d: d.metadata["Name"].lower()):
        name = dist.metadata["Name"]
        if name.lower() in NOT_SHIPPED:
            continue
        kind = dist.metadata.get("License-Expression") or dist.metadata.get("License") or ""
        parts.append(f"\n{'=' * 70}\n{name} {dist.version}  {kind[:80]}\n{'=' * 70}\n")
        texts = [f for f in dist.files or [] if any(w in f.name.lower() for w in ("licen", "copying", "notice"))]
        parts += [f.read_text() or "" for f in texts if f.locate().is_file()] or [f"License: {kind}\n"]
    parts.append("\nGPL-3.0\n-------\n" + (root / "packaging" / "GPL-3.0.txt").read_text("utf-8"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), "utf-8")
    return out


if __name__ == "__main__":
    here = Path(__file__).resolve().parent.parent
    print(write(here, here / "build" / "THIRD-PARTY-NOTICES.txt"))
