# Phase 4 Results

Date: 2026-12-21. Same computer as Phase 0, and clean GitHub computers without a GPU.

## New functions

- **Installers:** a Windows installer (126 MB) and a macOS disk image for Apple silicon (129 MB).
  GitHub builds and tests them at each push. A version tag publishes them as a draft release.
- **Windows installer:** installs for the current user. Administrator permission is not necessary.
  It makes a Start menu shortcut and, as an option, a desktop shortcut. The uninstaller asks before it deletes the projects and the downloaded files.
- **Speech model download:** the first analysis downloads the model (1.6 GB) and shows the progress.
  An interrupted download continues from where it stopped. The application examines the SHA-256 value of each large file.
- **NVIDIA libraries:** a download in **Settings** (0.55 GB). Only 2 files of the NVIDIA packages are necessary, not 2 GB.
- **Bible files:** **Settings** can add a Bible text file, for example a licensed NIV text. The application examines the format first.
- **Quit** button on the start page. The program has no console window. Its messages go to `log.txt` in the data folder.
- **Data folder:** `%LOCALAPPDATA%\Sermon Editor` on Windows, `~/Library/Application Support/Sermon Editor` on macOS.
- **License notices:** the build writes `THIRD-PARTY-NOTICES.txt` with the licenses of all the parts.

## Speech model without a GPU

Before Phase 4, the application used a smaller model without a GPU. It found fewer verses.
On a processor, the large model takes only 2 times longer. Thus the application now uses the large model on all computers.

| Test (55-minute sermon, no GPU) | Time | Readings found | Incorrect captions |
|---|---|---|---|
| Small model, 16 threads | 4 min | 5 of 6 | 0 |
| Large model, 16 threads | 7 min | 6 of 6 | 0 |
| Large model, 4 threads | 17 min | 6 of 6 | 0 |
| Large model, GPU (installed program) | 1.3 min | 6 of 6 | 0 |

- The times include the sound, the speech, the verses and the preview video.
- We imitated a 4-thread computer: the processes could use only 4 of the 16 threads. A real slow computer can be slower.
- Largest memory use with 4 threads: 3.7 GB.
- Export with 4 threads: 64 s for a 2-minute part. A full sermon then takes approximately 30 minutes. We did not export a full sermon with 4 threads.

## Tests of the installers

| Test | Windows | macOS |
|---|---|---|
| Unit tests (74) | Pass | Pass |
| Clean computer without a GPU: install, analyze speech that reads John 3:16, export, start, quit | Pass | Pass |
| Install, start without a console, Settings, file dialog, Quit, uninstall on this computer | Pass | Not done |
| NVIDIA libraries: download in the installed program, then analysis on the GPU | Pass | Not applicable |

The GitHub test uses synthesized speech, because the repository has no sermon recordings.

## Not tested

- A real macOS computer. The GitHub test does not use the file dialog, the browser or the Dock.
- A real slow computer, and a computer with 8 GB of memory
- Intel Macs. The build is only for Apple silicon. An Intel version is not built.
- The warning of Windows SmartScreen for a downloaded installer. Instructions are in the release notes.

## Before the first release

1. Merge this branch.
2. Push the tag `v0.4.0` (see `packaging/README.md`). GitHub makes a draft release.
3. Install from the draft on a second computer, if possible one without an NVIDIA card. Then publish the release.
