# Phase 3 Results

Date: 2026-12-19. Same computer as Phase 0.

## New functions

- **Start page:** select a recording, and see all videos with their status.
- **Analysis page:** title with a picture of the intro, Bible version, progress, remaining time and **Cancel**.
- **Review page:** preview video with captions, timeline, trim points, verse list, passages without captions, and transcript. It saves each change automatically. It has undo and redo.
- **Export window:** the user must confirm the start and the end. Then it shows the progress, the remaining time and **Cancel**. An export never replaces a file.
- **Settings page:** church name, outro text, logo, backgrounds, music, credit, noise reduction, Bible version and output folder.
- **Protection:** the server accepts connections from this computer only. It refuses requests from other websites and requests without the session token.

The browser asks for the progress each 0.8 seconds. A WebSocket is not necessary, thus the specification changed.

## Test of the procedure

We did the procedure in Section 4 with the 55-minute recording `12880001.MP4`, in Microsoft Edge. A script controlled the browser.
It gave the path of the recording directly. We tested the file dialog separately: it opens in front, and **Cancel** works.

| Check | Result |
|---|---|
| Readings found | 6 of 6. No incorrect captions. |
| Edit the text, reference and trim points. Add and delete a verse. Undo and redo. | Correct |
| Change the project in a second window | The old page cannot replace the newer data |
| Cancel an export | No files stay |
| Full export | 14 minutes, 55:09 long, 2.6 GB |
| Sound of the exported video | -16.1 LUFS, peak -2.4 dB |
| Captions | The exported picture agrees with the preview |

The automatic tests pass: 66 of 66.

## Not tested

- A person who uses the application for the first time
- macOS, Firefox and Safari
- A computer without an NVIDIA card
- Own music, logo or backgrounds in a full export from the user interface
- NIV text

## Next

Phase 4: an installer, the model download and operation on a computer without a GPU.
