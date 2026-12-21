import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from sermon_editor import downloads
from sermon_editor.bible import add_bible, bible_versions, load_bible
from sermon_editor.jobs import Cancelled, Progress

DATA = bytes(range(256)) * 20_000      # 5 MB


class Handler(BaseHTTPRequestHandler):
    stop_after = None       # bytes; imitates a lost connection
    ranges = True

    def do_GET(self):
        start = 0
        if self.ranges and (asked := self.headers.get("Range")):
            start = int(asked.split("=")[1].rstrip("-"))
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(DATA) - start))
        self.end_headers()
        end = len(DATA) if Handler.stop_after is None else min(len(DATA), Handler.stop_after)
        try:
            self.wfile.write(DATA[start:end])
        except OSError:
            pass

    def log_message(self, *args):
        pass


@pytest.fixture
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/file"
    server.shutdown()
    Handler.stop_after, Handler.ranges = None, True


def remote(url, data=DATA):
    return downloads.Remote(url, len(data), hashlib.sha256(data).hexdigest(), "file.bin")


def test_download_continues_after_a_lost_connection(site, tmp_path):
    seen = []
    progress = Progress({"x": 1}, lambda stage, part: seen.append(part))
    progress.start("x")
    Handler.stop_after = 2_000_000
    with pytest.raises(downloads.DownloadError):
        downloads.fetch(remote(site), tmp_path, progress, 0, len(DATA))
    assert (tmp_path / "file.bin.part").stat().st_size == 2_000_000
    Handler.stop_after = None
    file = downloads.fetch(remote(site), tmp_path, progress, 0, len(DATA))
    assert file.read_bytes() == DATA and not (tmp_path / "file.bin.part").exists()
    assert seen[-1] == pytest.approx(1.0) and seen == sorted(seen)


def test_server_without_ranges_sends_the_full_file(site, tmp_path):
    (tmp_path / "file.bin.part").write_bytes(DATA[:1000])
    Handler.ranges = False
    assert downloads.fetch(remote(site), tmp_path, Progress(), 0, 1).read_bytes() == DATA


def test_damaged_download_is_deleted(site, tmp_path):
    bad = downloads.Remote(site, len(DATA), "0" * 64, "file.bin")
    with pytest.raises(downloads.DownloadError, match="damaged"):
        downloads.fetch(bad, tmp_path, Progress(), 0, 1)
    assert list(tmp_path.iterdir()) == []


def test_cancel_stops_the_download(site, tmp_path):
    progress = Progress()
    progress.cancel()
    with pytest.raises(Cancelled):
        downloads.fetch(remote(site), tmp_path, progress, 0, 1)


def test_no_connection_gives_a_clear_message(tmp_path):
    with pytest.raises(downloads.DownloadError, match="internet"):
        downloads.fetch(remote("http://127.0.0.1:9/none"), tmp_path, Progress(), 0, 1)


def test_model_in_the_data_folder_is_used(tmp_path, monkeypatch):
    monkeypatch.setenv("SERMON_EDITOR_DATA", str(tmp_path))
    folder = tmp_path / "models" / "small.en"
    folder.mkdir(parents=True)
    (folder / "complete").write_text("ok")
    assert downloads.model_folder("small.en") == folder


def test_added_bible(tmp_path, monkeypatch):
    monkeypatch.setenv("SERMON_EDITOR_DATA", str(tmp_path))
    lines = (tmp_path / "x.txt")
    bsb = load_bible("bsb")
    lines.write_text("\n".join(f"{v.ref}\tchanged {v.text}" for v in bsb.verses[:1500]), "utf-8")
    add_bible(lines, "abc")
    assert "ABC" in bible_versions() and load_bible("abc").verses[0].text.startswith("changed")
    with pytest.raises(ValueError, match="short name"):
        add_bible(lines, "a b")
    lines.write_text("John 3:16 no tab\n", "utf-8")
    with pytest.raises(ValueError, match="format"):
        add_bible(lines, "bad")
    lines.write_text("\n".join(f"Jn 3:{n}\ttext" for n in range(1, 1500)), "utf-8")
    with pytest.raises(ValueError, match="Unknown book names: Jn"):
        add_bible(lines, "bad")
