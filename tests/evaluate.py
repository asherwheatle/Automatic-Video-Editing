"""Compare a project file with the known readings. Use: python tests/evaluate.py PROJECT..."""

import json
import re
import sys
from pathlib import Path

TRUTH = json.loads(Path(__file__).with_name("readings.json").read_text("utf-8"))


def verses(ref):
    place, a, b = re.fullmatch(r"(.+):(\d+)(?:-(\d+))?", ref).groups()
    return {(place, n) for n in range(int(a), int(b or a) + 1)}


def overlap(a, b):
    return min(a["end"], b["end"]) - max(a["start"], b["start"]) > 0


for path in map(Path, sys.argv[1:]):
    project = json.loads(path.read_text("utf-8"))
    name = Path(project["source"]["path"]).stem
    truth = [dict(zip(("ref", "start", "end"), row)) for row in TRUTH[name]]
    captions = sorted((c for p in project["passages"] for c in p["captions"]), key=lambda c: c["start"])
    found, missed, starts, ends = 0, [], [], []
    for t in truth:
        same = [c for c in captions if overlap(c, t) and verses(c["ref"]) & verses(t["ref"])]
        shown = set().union(*(verses(c["ref"]) for c in same)) if same else set()
        if verses(t["ref"]) <= shown:
            found += 1
        else:
            missed.append(t["ref"])
    wrong = [c["ref"] for c in captions
             if not any(overlap(c, t) and verses(c["ref"]) & verses(t["ref"]) for t in truth)]
    # Compare the times of complete passages. The divisions inside a passage are a design choice.
    for p in project["passages"]:
        same = [t for t in truth if overlap(p, t) and verses(p["ref"]) & verses(t["ref"])]
        mine = [c for c in captions if overlap(c, p)]
        if same and mine:
            starts.append(min(c["start"] for c in mine) - same[0]["start"])
            ends.append(max(c["end"] for c in mine) - same[-1]["end"])
    print(f"{name} [{project['engine']}]: readings {found}/{len(truth)}, wrong captions {len(wrong)}/{len(captions)}")
    print("  missed:", missed, " wrong:", wrong)
    print("  start difference (s):", [round(x, 1) for x in starts])
    print("  end difference (s):  ", [round(x, 1) for x in ends])
