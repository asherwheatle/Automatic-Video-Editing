"""Is there a newer version on the Releases page of GitHub?"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.request

from . import __version__

RELEASES = "https://github.com/asherwheatle/Automatic-Video-Editing/releases"
LATEST = "https://api.github.com/repos/asherwheatle/Automatic-Video-Editing/releases/latest"
CHECK_EVERY = 6 * 3600       # seconds
RETRY = 15 * 60

_lock = threading.Lock()
_next = 0.0
_latest: dict | None = None


def parse_version(text: str) -> tuple[int, ...] | None:
    """`v0.4.1` or `0.4.1` gives (0, 4, 1). Other text gives None."""
    found = re.fullmatch(r"v?(\d+(?:\.\d+)*)", text.strip())
    return tuple(int(n) for n in found[1].split(".")) if found else None


def newer(latest: str, current: str = __version__) -> bool:
    a, b = parse_version(latest), parse_version(current)
    return bool(a and b and a > b)


def fetch_latest(timeout: float = 5.0) -> dict | None:
    """The newest published release (not a draft or a pre-release), or None without the internet."""
    request = urllib.request.Request(LATEST, headers={
        "Accept": "application/vnd.github+json", "User-Agent": f"sermon-editor/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            data = json.load(answer)
    except (OSError, ValueError):
        return None
    tag = data.get("tag_name", "")
    if not isinstance(tag, str) or not parse_version(tag):
        return None
    url = data.get("html_url", "")
    if not isinstance(url, str) or not url.startswith(RELEASES):
        url = RELEASES
    return {"version": tag.lstrip("v"), "url": url}


def check() -> dict:
    """The current version and, if there is one, the newer version. GitHub is asked at most every 6 hours."""
    global _next, _latest
    with _lock:
        if time.monotonic() >= _next:
            found = fetch_latest()
            _latest = found or _latest
            # Without the internet, ask again soon.
            _next = time.monotonic() + (CHECK_EVERY if found else RETRY)
        latest = _latest
    update = latest if latest and newer(latest["version"]) else None
    return {"version": __version__, "update": update}
