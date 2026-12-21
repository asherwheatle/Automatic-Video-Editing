"""File dialog of the operating system. A browser does not give the full path of a file.

On Windows, the server starts this module as a separate process, because the dialog needs its own main thread.
On macOS, the system dialog comes from AppleScript.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

KINDS = {
    "video": ("Select a video", [("Video", "*.mp4 *.mov *.m4v *.mts *.m2ts *.mkv *.avi *.MP4 *.MOV *.MTS")], "public.movie"),
    "music": ("Select a music file", [("Music", "*.mp3 *.m4a *.wav *.flac *.aac *.ogg")], "public.audio"),
    "picture": ("Select a logo", [("Picture", "*.png *.webp *.jpg *.jpeg")], "public.image"),
    "bible": ("Select a Bible text file", [("Text", "*.txt")], "public.plain-text"),
    "folder": ("Select a folder", [], ""),
}


def choose(kind: str) -> Path | None:
    """Show the dialog and wait. Return None if the user cancels it."""
    if sys.platform == "darwin":
        return _choose_mac(kind)
    # The installed application has no Python command. Its program accepts the word "dialog".
    # The window program has no output, so the console program of the same folder shows the dialog.
    command = [str(Path(sys.executable).with_name("sermon-editor.exe")), "dialog", kind] \
        if getattr(sys, "frozen", False) else [sys.executable, "-m", "sermon_editor.dialog", kind]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=1800,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode:
        raise OSError("The file dialog did not open.")
    path = done.stdout.strip()
    return Path(path) if path else None


def _choose_mac(kind: str) -> Path | None:
    title, _, uti = KINDS[kind]
    prompt = title.replace('"', "")
    if kind == "folder":
        script = f'POSIX path of (choose folder with prompt "{prompt}")'
    else:
        script = f'POSIX path of (choose file with prompt "{prompt}" of type {{"{uti}"}})'
    script = f'tell application "System Events" to activate\n{script}'
    done = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=1800)
    if done.returncode:     # the user clicked Cancel
        return None
    path = done.stdout.strip()
    return Path(path) if path else None


def main(kind: str) -> None:
    import tkinter
    from tkinter import filedialog

    title, types, _ = KINDS[kind]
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
    main(sys.argv[1])
