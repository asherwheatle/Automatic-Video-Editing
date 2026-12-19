# Automatic-Video-Editing
web app for automated sermon editing. 

The full design is in [SPECIFICATION.md](SPECIFICATION.md). The test results are in [docs/PHASE0.md](docs/PHASE0.md), [docs/PHASE1.md](docs/PHASE1.md) and [docs/PHASE2.md](docs/PHASE2.md).

## Status

Phase 2 is complete. The commands make a full video: intro with the title, trimmed sermon with verse captions, outro and music.
There is no user interface yet.

## Use

Install [uv](https://docs.astral.sh/uv/). Then run these commands in this folder:

```
uv sync --extra gpu        # with an NVIDIA card; otherwise: uv sync
uv run --no-sync sermon-editor analyze "noneditvideos/12880001.MP4" --title "You're a Son or Daughter, Not a Servant"
uv run --no-sync sermon-editor preview work/12880001/project.json work/title.png
uv run --no-sync sermon-editor export work/12880001/project.json work/result.mp4
```

The first analysis downloads the speech model.
To stop a command, press Ctrl+C. Run `analyze` again to continue from the last completed stage.
To do all the stages again, add `--fresh`. For a short test export, add `--start 1705 --length 60`.
To export without the intro, outro and music, add `--sermon-only`.

The export also makes a `.txt` file with the title, the passages with their times, and the credits.
Copy it into the video description. **The music license requires the music credit.**

To examine the code and the accuracy:

```
uv run --no-sync pytest
uv run --no-sync python tests/evaluate.py work/12880001/project.json
```

## Intro, outro and music

The files are in `assets/template`. To use a different video, track or logo, change the file names in `template.json`.
The church name, the "THANK YOU" text and the credits are in the same file. `textAt` is the time when the text appears.
If you change the music, change its credit too. The licenses are in [assets/LICENSES.md](assets/LICENSES.md).

To change the moving backgrounds, edit and run `tools/make_template.py`.

## Bible text

The Berean Standard Bible (`data/bibles/bsb.txt`) is in the public domain.

To use the NIV, put your licensed file at `data/bibles/private/niv.txt` and add `--bible niv` to the analysis.
Each line has the reference, a tab and the text: `John 3:16<TAB>text`. Book names must agree with `bsb.txt`.
Git ignores the `private` folder. Do not add NIV text to this repository.
