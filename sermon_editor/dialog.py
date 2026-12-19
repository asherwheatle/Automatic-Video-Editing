"""File dialog of the operating system. A browser does not give the full path of a file.

The server starts this module as a separate process, because the dialog needs its own main thread.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

KINDS = {
    "video": ("Select a video", [("Video", "*.mp4 *.mov *.m4v *.mts *.m2ts *.mkv *.avi *.MP4 *.MOV *.MTS")]),
    "music": ("Select a music file", [("Music", "*.mp3 *.m4a *.wav *.flac *.aac *.ogg")]),
    "picture": ("Select a logo", [("Picture", "*.png *.webp *.jpg *.jpeg")]),
    "folder": ("Select a folder", []),
}


def choose(kind: str) -> Path | None:
    """Show the dialog and wait. Return None if the user cancels it."""
    done = subprocess.run([sys.executable, "-m", "sermon_editor.dialog", kind],
                          capture_output=True, text=True, encoding="utf-8", timeout=1800)
    if done.returncode:
        raise OSError("The file dialog did not open.")
    path = done.stdout.strip()
    return Path(path) if path else None


def _main(kind: str) -> None:
    import tkinter
    from tkinter import filedialog

    title, types = KINDS[kind]
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)       # the dialog must appear above the browser
    root.update()
    if kind == "folder":
        path = filedialog.askdirectory(parent=root, title=title)
    else:
        path = filedialog.askopenfilename(parent=root, title=title, filetypes=[*types, ("All files", "*.*")])
    sys.stdout.reconfigure(encoding="utf-8")
    print(path or "")


if __name__ == "__main__":
    _main(sys.argv[1])
