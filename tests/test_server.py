import time

import pytest
from fastapi.testclient import TestClient

from sermon_editor import pipeline, server
from sermon_editor.bible import find_verses, load_bible
from sermon_editor.captions import MAX_LINES, Caption, split_long, timed_captions, wrap
from sermon_editor.media import run_ffmpeg
from sermon_editor.transcribe import Word

TOKEN = "t" * 40


@pytest.fixture(scope="module")
def recording(tmp_path_factory):
    src = tmp_path_factory.mktemp("video") / "My sermon.mp4"
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc=s=320x180:r=25:d=40", "-f", "lavfi", "-i", "anoisesrc=a=0.1:d=40",
                "-c:v", "libx264", "-preset", "ultrafast", str(src)])
    return src


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SERMON_EDITOR_DATA", str(tmp_path / "data"))
    text = ("turn with me to John chapter 3 verse 16 it says for God so loved the world that he gave his one and only "
            "Son that everyone who believes in him shall not perish but have eternal life")
    words = [Word(w, 5 + n * 0.4, 5.3 + n * 0.4, 0.9) for n, w in enumerate(text.split())]
    monkeypatch.setattr(pipeline, "transcribe", lambda *a: (words, "fake"))
    with TestClient(server.create_app(TOKEN), base_url="http://127.0.0.1:8765", cookies={server.COOKIE: TOKEN}) as c:
        yield c


def wait(client, job):
    for _ in range(600):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["state"] not in ("queued", "running"):
            return job
        time.sleep(0.1)
    raise AssertionError("The job did not finish.")


def test_protection(client):
    assert client.get("/api/projects").status_code == 200
    assert client.get("/api/projects", headers={"host": "evil.example"}).status_code == 403
    assert client.get("/api/projects", headers={"origin": "http://evil.example"}).status_code == 403
    assert client.post("/api/projects", headers={"origin": "http://127.0.0.1:3000"}, json={}).status_code == 403
    client.cookies.clear()
    assert client.get("/api/projects").status_code == 401
    assert client.get("/?token=wrong", follow_redirects=False).status_code != 303
    assert client.get(f"/?token={TOKEN}", follow_redirects=False).status_code == 303


@pytest.mark.parametrize("name", ["..", "%2e%2e", "..%5c..", "none", "a%2fb"])
def test_project_outside_the_folder(client, name):
    assert client.get(f"/api/projects/{name}/preview").status_code in (404, 405)


def test_complete_procedure(client, recording, tmp_path):
    output = tmp_path / "out"
    output.mkdir()
    assert client.patch("/api/settings", json={"outputFolder": str(output)}).status_code == 200
    pid = client.post("/api/projects", json={"path": str(recording)}).json()["id"]
    assert client.get(f"/api/projects/{pid}").json()["ready"] is False
    job = client.post(f"/api/projects/{pid}/analyze", json={"title": "Grace: Part 1?", "bible": "BSB"}).json()
    assert wait(client, job)["state"] == "done"
    p = client.get(f"/api/projects/{pid}").json()
    assert p["ready"] and [x["ref"] for x in p["passages"]] == ["John 3:16"] and p["title"] == "Grace: Part 1?"

    # The browser needs parts of the video to move in it.
    part = client.get(f"/api/projects/{pid}/preview", headers={"range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100
    assert len(client.get(f"/api/projects/{pid}/transcript").json()["levels"]) >= 39

    # Change a verse. An old page must not replace the change.
    new = client.get(f"/api/projects/{pid}/captions", params={"ref": "1 jn 4:8", "start": 20}).json()
    assert new["ref"] == "1 John 4:8" and new["start"] == 20
    body = {"revision": p["revision"], "trim": {"start": 2, "end": 30, "confirmed": True},
            "passages": [*p["passages"], {"id": "x", **new}]}
    saved = client.patch(f"/api/projects/{pid}", json=body)
    assert saved.status_code == 200 and saved.json()["quotation"]["verses"] == 2
    assert client.patch(f"/api/projects/{pid}", json=body).status_code == 409
    bad = {"revision": saved.json()["revision"], "trim": {"start": 9, "end": 3, "confirmed": True}}
    assert client.patch(f"/api/projects/{pid}", json=bad).status_code == 400

    for name in ("Grace Part 1.mp4", "Grace Part 1 (2).mp4"):       # the second export keeps the first file
        done = wait(client, client.post(f"/api/projects/{pid}/export").json())
        assert done["state"] == "done", done["error"]
        assert (output / name).is_file() and done["output"].endswith(name)
    assert "1 John 4:8" in (output / "Grace Part 1.txt").read_text("utf-8")

    assert client.delete(f"/api/projects/{pid}").status_code == 200
    assert recording.is_file() and client.get("/api/projects").json() == []


def test_errors_for_the_user(client, recording, tmp_path):
    assert "not found" in client.post("/api/projects", json={"path": str(tmp_path / "no.mp4")}).json()["detail"].lower()
    pid = client.post("/api/projects", json={"path": str(recording)}).json()["id"]
    assert client.post(f"/api/projects/{pid}/export").json()["detail"] == "Type the sermon title."
    assert client.patch("/api/settings", json={"logo": "C:/none.png"}).status_code == 400
    assert client.patch("/api/settings", json={"unknown": 1}).status_code == 400


def test_typed_references():
    bible = load_bible()
    ok = {"john 3:16": "John 3:16", "1 cor 10:23-24": "1 Corinthians 10:23", "Ps 23:1": "Psalm 23:1",
          "Psalms 23.1": "Psalm 23:1", "1 Jn 4:8": "1 John 4:8", "Phil 4:6": "Philippians 4:6", "1thess 5:15": "1 Thessalonians 5:15", "Song of Solomon 1:1": "Song of Solomon 1:1"}
    for typed, ref in ok.items():
        assert find_verses(bible, typed)[0].ref == ref
    for typed in ("", "John 3", "John 99:1", "Ph 1:1", "Nobody 1:1", "John 3:18-16", "John 3:36-40"):
        with pytest.raises(ValueError):
            find_verses(bible, typed)


def test_timed_and_long_captions():
    verses = find_verses(load_bible(), "Rom 8:14-17")
    made = timed_captions(verses, 100, 130)
    assert made[0].start == 100 and made[-1].end == pytest.approx(130)
    assert all(a.end == b.start for a, b in zip(made, made[1:]))
    long = Caption("Romans 8:14-17", " ".join(v.text for v in verses), 10, 40)
    parts = split_long(long)
    assert len(parts) > 1 and parts[-1].end == pytest.approx(40)
    assert all(len(wrap(p.text)) <= MAX_LINES for p in parts)
    assert " ".join(p.text for p in parts) == long.text


@pytest.mark.parametrize("title,name", [("A/B: C?", "AB C"), ("...", "Sermon"), ("con", "con_"), ("It's", "It's")])
def test_file_names(title, name):
    assert server.safe_name(title) == name


def test_system_and_quit(tmp_path, monkeypatch):
    monkeypatch.setenv("SERMON_EDITOR_DATA", str(tmp_path))
    stopped = []
    app = server.create_app(TOKEN, on_quit=lambda: stopped.append(1))
    with TestClient(app, base_url="http://127.0.0.1:8765", cookies={server.COOKIE: TOKEN}) as c:
        info = c.get("/api/system").json()
        assert info["gpu"] in ("none", "available", "ready") and info["dataFolder"] == str(tmp_path)
        assert c.post("/api/quit").status_code == 200
        time.sleep(0.6)
        assert stopped == [1]
