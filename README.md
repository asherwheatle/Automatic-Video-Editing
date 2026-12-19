# Automatic-Video-Editing
web app for automated sermon editing. 

The full design is in [SPECIFICATION.md](SPECIFICATION.md). The test results are in [docs/PHASE0.md](docs/PHASE0.md), [docs/PHASE1.md](docs/PHASE1.md), [docs/PHASE2.md](docs/PHASE2.md) and [docs/PHASE3.md](docs/PHASE3.md).

## Status

Phase 3 is complete: the application has a user interface. An installer (Phase 4) does not exist yet.

## Use

Install [uv](https://docs.astral.sh/uv/). Then run these commands in this folder:

```
uv sync --extra gpu        # with an NVIDIA card; otherwise: uv sync
uv run --no-sync sermon-editor
```

The browser opens the application. Keep the command window open while you use it. To stop, press Ctrl+C.

1. Click **Choose video** and select the recording.
2. Type the sermon title. Click **Analyze**.
3. Examine the start, the end and the verses. Orange verses need a check.
4. Click **Export**. The video goes to `Videos/Sermons`. You can change this folder in **Settings**.

The application accepts connections from this computer only. It never changes the recording.

Keyboard: Space plays or stops. The arrow keys move 5 seconds. Ctrl+Z is undo, and Ctrl+Y is redo.

## Commands without the user interface

```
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

To use your own logo, backgrounds, music or text, open **Settings**. If you change the music, type its credit too.
The supplied files are in `assets/template`. `textAt` in `template.json` is the time when the text appears. The licenses are in [assets/LICENSES.md](assets/LICENSES.md).

To change the moving backgrounds, edit and run `tools/make_template.py`.

## Change the user interface

The source is in `web`. It is necessary to have [Node](https://nodejs.org) only for this. Run `npm install` one time.
Then run `npm run build` in `web`. It writes the result to `sermon_editor/static`. Commit this folder too.

## Bible text

The Berean Standard Bible (`data/bibles/bsb.txt`) is in the public domain.

To use the NIV, put your licensed file at `data/bibles/private/niv.txt` and select NIV before the analysis.
Each line has the reference, a tab and the text: `John 3:16<TAB>text`. Book names must agree with `bsb.txt`.
Git ignores the `private` folder. Do not add NIV text to this repository.
