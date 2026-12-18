# Automatic-Video-Editing
web app for automated sermon editing. 

The full design is in [SPECIFICATION.md](SPECIFICATION.md). The test results are in [docs/PHASE0.md](docs/PHASE0.md).

## Status

Phase 0 is a command-line test. It does not have a user interface, intro, outro or music.

## Use

Install [uv](https://docs.astral.sh/uv/). Then run these commands in this folder:

```
uv sync --extra gpu        # with an NVIDIA card; otherwise: uv sync
uv run --no-sync sermon-editor analyze "noneditvideos/12880001.MP4"
uv run --no-sync sermon-editor export work/12880001/project.json work/result.mp4
```

The first analysis downloads the speech model. For a short test export, add `--start 1705 --length 60`.

To examine the code and the accuracy:

```
uv run --no-sync pytest
uv run --no-sync python tests/evaluate.py work/12880001/project.json
```

## Bible text

The Berean Standard Bible (`data/bibles/bsb.txt`) is in the public domain.

To use the NIV, put your licensed file at `data/bibles/private/niv.txt` and add `--bible niv` to the analysis.
Each line has the reference, a tab and the text: `John 3:16<TAB>text`. Book names must agree with `bsb.txt`.
Git ignores the `private` folder. Do not add NIV text to this repository.
