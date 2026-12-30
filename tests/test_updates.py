import pytest
from fastapi.testclient import TestClient

from sermon_editor import __version__, server, updates


@pytest.fixture
def github(monkeypatch):
    """A fake GitHub. Set `answers` to what the next requests give."""
    monkeypatch.setattr(updates, "_next", 0.0)
    monkeypatch.setattr(updates, "_latest", None)
    asked = {"answers": [], "count": 0}

    def fetch():
        asked["count"] += 1
        return asked["answers"].pop(0) if asked["answers"] else None

    monkeypatch.setattr(updates, "fetch_latest", fetch)
    return asked


@pytest.mark.parametrize("latest,current,result", [
    ("v0.4.1", "0.4.0", True), ("0.10.0", "0.9.9", True), ("v1.0", "0.4.0", True),
    ("v0.4.0", "0.4.0", False), ("v0.3.9", "0.4.0", False), ("nightly", "0.4.0", False),
])
def test_newer(latest, current, result):
    assert updates.newer(latest, current) is result


def test_update_is_shown_and_github_is_not_asked_each_time(github):
    url = f"{updates.RELEASES}/tag/v99.0.0"
    github["answers"] = [{"version": "99.0.0", "url": url}]
    assert updates.check() == {"version": __version__, "update": {"version": "99.0.0", "url": url}}
    assert updates.check()["update"]["version"] == "99.0.0"
    assert github["count"] == 1


def test_no_update_without_the_internet_or_for_the_same_version(github):
    assert updates.check()["update"] is None
    updates._next = 0.0
    github["answers"] = [{"version": __version__, "url": updates.RELEASES}]
    assert updates.check()["update"] is None


def test_update_endpoint(github, tmp_path, monkeypatch):
    monkeypatch.setenv("SERMON_EDITOR_DATA", str(tmp_path))
    github["answers"] = [{"version": "99.0.0", "url": updates.RELEASES}]
    token = "t" * 40
    with TestClient(server.create_app(token), base_url="http://127.0.0.1:8765",
                    cookies={server.COOKIE: token}) as c:
        assert c.get("/api/update").json()["update"]["version"] == "99.0.0"
