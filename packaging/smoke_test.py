"""Test a built application on a clean computer. It uses only the Python standard library.

    python packaging/smoke_test.py <folder of the built program>

1. Make a short video with synthesized speech that reads John 3:16.
2. Analyze it with the console program. This downloads the speech model.
3. Make sure that the analysis found John 3:16. Export the video.
4. Start the server. Load the start page, then stop the server with its Quit function.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

SPEECH = ("Good morning, church. It is good to see all of you today. Please open your Bibles and turn with me to "
          "John chapter 3, verse 16. It says: For God so loved the world, that he gave his one and only Son, "
          "that whoever believes in him shall not perish but have eternal life. Amen. Let us think about this verse "
          "together. God loved the world. He gave his Son. Thank you.")


def say(text: str, file: Path) -> None:
    if sys.platform == "darwin":
        subprocess.run(["say", "-o", str(file), "--data-format=LEI16@22050", text], check=True)
    else:
        script = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  f"$s.Rate = -1; $s.SetOutputToWaveFile('{file}'); $s.Speak($env:SPEECH); $s.Dispose()")
        subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, env={**os.environ, "SPEECH": text})


def main() -> None:
    app = Path(sys.argv[1]).resolve()
    cli = app / ("sermon-editor.exe" if os.name == "nt" else "sermon-editor")
    # macOS keeps the files of an app in Contents, one level above the programs.
    ffmpeg = next(p for p in (app if os.name == "nt" else app.parent).rglob("ffmpeg*")
                  if p.is_file() and p.stat().st_size > 1_000_000 and os.access(p, os.X_OK))
    work = Path(tempfile.mkdtemp())
    data = Path(os.environ.get("SMOKE_DATA") or work / "data")     # SMOKE_DATA: keep the model for a second test
    env = {**os.environ, "SERMON_EDITOR_DATA": str(data)}
    sound, video = work / "speech.wav", work / "sermon.mp4"
    say(SPEECH, sound)
    subprocess.run([str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30", "-i", str(sound),
                    "-af", "adelay=8000:all=1,apad=pad_dur=8", "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
                    "-c:a", "aac", "-ar", "48000", str(video)], check=True)

    t = time.time()
    done = subprocess.run([str(cli), "analyze", str(video), "--title", "Smoke Test"], env=env,
                          capture_output=True, text=True, encoding="utf-8")
    print(done.stdout, done.stderr, f"analysis: {time.time() - t:.0f} s", sep="\n", flush=True)
    done.check_returncode()
    project = next(data.glob("sermon*/project.json"))
    data = json.loads(project.read_text("utf-8"))
    words = json.loads((project.parent / "transcript.json").read_text("utf-8"))
    print("engine:", data["engine"], "| passages:", [p["ref"] for p in data["passages"]],
          "| suggestions:", [p["ref"] for p in data["suggestions"]])
    found = [p["ref"] for p in data["passages"] + data["suggestions"]]
    assert "John 3:16" in found, f"John 3:16 not found. Heard: {' '.join(w['text'] for w in words['words'])}"

    t = time.time()
    out = work / "out.mp4"
    subprocess.run([str(cli), "export", str(project), str(out)], env=env, check=True)
    info = subprocess.run([str(ffmpeg), "-i", str(out)], capture_output=True, text=True).stderr
    length = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    seconds = int(length[1]) * 3600 + int(length[2]) * 60 + float(length[3])
    print(f"export: {time.time() - t:.0f} s, {out.stat().st_size / 1e6:.1f} MB, {seconds:.1f} s long")
    assert "1920x1080" in info and seconds > 20

    server = subprocess.Popen([str(cli), "start", "--no-browser", "--port", "8799"], env=env,
                              stdout=subprocess.PIPE, text=True)
    try:
        address = ""
        while "token=" not in address:
            address = server.stdout.readline()
            assert address or server.poll() is None, "The server stopped."
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
        page = opener.open(address.strip(), timeout=30).read().decode()
        assert "<div id=\"root\">" in page
        system = json.load(opener.open("http://127.0.0.1:8799/api/system", timeout=30))
        print("system:", system)
        quit_request = urllib.request.Request("http://127.0.0.1:8799/api/quit", data=b"", method="POST")
        opener.open(quit_request, timeout=30)
        server.wait(30)
    finally:
        if server.poll() is None:
            server.kill()
            raise AssertionError("The Quit function did not stop the server.")
    print("Smoke test passed.")


if __name__ == "__main__":
    main()
