"""Settings of the user and the folder for the application data."""

from __future__ import annotations

import json
import os
import secrets
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALLED = getattr(sys, "frozen", False)


def _user_folder() -> Path:
    """The usual folder for application data on this system."""
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Sermon Editor"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Sermon Editor"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "sermon-editor"


def data_dir() -> Path:
    """Projects, settings, models and logs. A developer copy uses the `work` folder."""
    folder = Path(os.environ.get("SERMON_EDITOR_DATA") or (_user_folder() if INSTALLED else ROOT / "work"))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@dataclass(frozen=True)
class UserSettings:
    """An empty value means the supplied file or text."""

    church: str = ""
    closing: str = ""
    logo: str = ""
    introVideo: str = ""
    outroVideo: str = ""
    introMusic: str = ""
    outroMusic: str = ""
    credits: str = ""
    noiseReduction: bool = True
    bible: str = "BSB"
    outputFolder: str = ""

    def output_folder(self) -> Path:
        return Path(self.outputFolder) if self.outputFolder else Path.home() / "Videos" / "Sermons"

    def check(self) -> None:
        for name in ("logo", "introVideo", "outroVideo", "introMusic", "outroMusic"):
            value = getattr(self, name)
            if value and not Path(value).is_file():
                raise ValueError(f"The file does not exist: {value}")


def load_settings() -> UserSettings:
    try:
        data = json.loads((data_dir() / "settings.json").read_text("utf-8"))
    except (OSError, ValueError):
        data = {}
    return update(UserSettings(), data, strict=False)


def update(old: UserSettings, changes: dict, strict: bool = True) -> UserSettings:
    """Return new settings. Reject unknown names and incorrect types."""
    types = {f.name: type(getattr(UserSettings(), f.name)) for f in fields(UserSettings)}
    good = {k: v for k, v in changes.items() if k in types and type(v) is types[k]}
    if strict and len(good) != len(changes):
        raise ValueError(f"Incorrect setting: {', '.join(changes.keys() - good.keys())}")
    return UserSettings(**{**asdict(old), **good})


def session_token() -> str:
    """The token stays the same, so that an open browser page continues to operate after a restart."""
    file = data_dir() / "session.txt"
    try:
        token = file.read_text("utf-8").strip()
    except OSError:
        token = ""
    if len(token) < 32:
        token = secrets.token_urlsafe(32)
        file.write_text(token, "utf-8")
    return token
