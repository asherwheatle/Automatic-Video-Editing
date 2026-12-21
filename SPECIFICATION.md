# Sermon Video Editor: Specification

Version 1.1, 2026-12-17. This document uses Simplified Technical English.

## 1. Purpose

The application changes one raw sermon recording into one finished video.
It runs on the computer of the user. It is free, and it does not upload the video.

The application does these tasks:

1. It removes the idle time before and after the service content.
2. It adds an intro with the sermon title.
3. It adds an outro.
4. It adds music to the intro and the outro.
5. It shows Bible verses on the screen while a person reads them aloud.
6. It adjusts the sound to a constant level.

The user examines the result on a review screen before the export.

## 2. Scope

### 2.1 Decisions from the user

| Subject | Decision |
|---|---|
| Location | Local web app. It must operate on any usual computer. |
| Cost | Free and local. No paid services. |
| Input | One camera file for each sermon, in English. |
| Title | The user types the title. |
| Verses | Show only the passages that a person reads aloud. |
| Interruptions | Hide the caption after a few seconds. |
| Cuts | Keep greetings, prayers and announcements. |
| Music | Use it in the intro and the outro. The license must permit use in any editor. |
| Review | A short review before export is necessary. |
| Sound | Adjust the level automatically. |
| Bible version | The pastors usually read from the NIV. |
| NIV permission | The user confirmed that NIV use on YouTube is permitted below 25% of the content. |
| Middle cuts | Not necessary. |
| Intro and outro | Make new ones. Do not use the Clipchamp files. |
| Platforms | Windows first, macOS second. |

### 2.2 Not in version 1

- Full subtitles
- Upload to YouTube
- Cuts in the middle of the video
- More than one camera
- Languages other than English
- User accounts or cloud operation

## 3. Data from the sample videos

| Item | Edited example | Raw sample |
|---|---|---|
| Length | 60 min 7 s | 55 min 17 s |
| Picture | 640x360, 30 fps | 1920x1080, 29.97 fps |
| Size | 113 MB | 20.3 GB (49 Mbps) |
| Sound | AAC | PCM, 48 kHz |
| Loudness of a 20-minute sample | -19.1 LUFS | -31.6 LUFS |

Important results:

- The two files show different sermons. They are not a before-and-after pair.
- The raw sound is quiet, and its level changes much (loudness range 17.1 LU).
- The example has 24 verse captions. We can use them as test data.
- One caption in the example has a repeated phrase. Some labels do not agree with the text.
- The intro fades to black at 7.4 s. The sermon starts to appear at 8.2 s.
- The outro animation is approximately 6.5 s long.
- A small speech model on the CPU transcribed the raw sample in 172 s. It made many errors in the verses.
- A 60 s test export of the raw sample with a caption operated at 5.4 times real speed on the CPU (`libx264`, `veryfast`, 8 Mbps). A full sermon is then approximately 10 min. This test did not include the sound filters, intro or outro.
- The same test with the NVIDIA encoder failed on the development computer. The included FFmpeg needs NVIDIA driver 610 or newer. The computer has driver 572.97.

## 4. User procedure

1. Start the application. The browser opens the start page.
2. Click **Choose video**. Select the raw file.
3. Type the sermon title.
4. Select the Bible version.
5. Click **Analyze**. The application shows the progress.
6. Examine the start point, the end point and the verses.
7. Correct the errors.
8. Click **Export**.
9. Open the output folder.

## 5. Architecture

```
Browser (React)  <--HTTP-->  Local server (FastAPI)
                               |-- Job runner (one job at a time)
                               |     probe > proxy + audio > transcribe
                               |     > find verses > find trim points
                               |     > REVIEW > render
                               |-- FFmpeg
                               |-- Speech model (faster-whisper)
                               |-- Bible text (text files)
                               `-- Project folder (JSON + small files)
```

| Part | Selection | Reason |
|---|---|---|
| Server | Python 3.12, FastAPI | The speech tools use Python. |
| User interface | React, TypeScript, Vite | The review screen needs a timeline. |
| Speech to text | faster-whisper with word times | It is free. It operates on a CPU or an NVIDIA GPU. |
| Video | FFmpeg | It is free. It does all the video and sound tasks. |
| Captions | ASS subtitles through libass | It gives exact positions, boxes and fades. |
| Storage | One folder for each project | No database server is necessary. |
| Installation | PyInstaller, Inno Setup (Windows), disk image (macOS) | The user does not install Python or FFmpeg. |

### 5.1 Rules for local operation

- Do not copy the raw file. Keep only its path.
- Open the file dialog from the server. A browser does not give the full path of a file.
- Never change or delete the raw file.
- Make a 480p proxy video for the preview.
- Bind the server to `127.0.0.1` only.
- Examine the `Host` header, the `Origin` header and a session token on each request. This prevents access from other websites.
- Download the speech model one time. After that, the application operates offline.
- Save the result of each stage. If the application stops, continue from the last completed stage.

### 5.2 Computer requirements

| Item | Minimum | Recommended |
|---|---|---|
| System | Windows 10 (64-bit), or macOS 12 on Apple silicon | Windows 11 |
| Memory | 8 GB | 16 GB |
| Processor | 4 threads | 8 threads or more |
| GPU | Not necessary | NVIDIA with 6 GB or more (Windows) |
| Free disk space | 10 GB | 30 GB |

Measured times for a 55-minute sermon (Phase 4):

| Computer | Analysis | Export |
|---|---|---|
| NVIDIA RTX 5060, 16 threads | 1 to 2 min | 11 to 14 min |
| No GPU, 16 threads | 7 min | 11 to 14 min |
| No GPU, 4 threads | 17 min | approximately 30 min (estimate from a 2-minute export) |

The application uses the same speech model with and without a GPU. It finds the same verses.
The installer does not include the speech model (1.6 GB). The first analysis downloads it.
On Windows, the NVIDIA libraries (0.6 GB) are an option in **Settings**. Without them, the application uses the processor.
If the GPU fails, it uses the processor.

## 6. Functions

### 6.1 Input

- Accept MP4 and MOV files.
- Use FFprobe to read the length, frame rate, picture size and audio streams.
- Show a clear error if the file has no audio or is damaged.
- Examine the free disk space before analysis and before export.

### 6.2 Transcription

1. Extract mono sound at 16 kHz.
2. Adjust the loudness before transcription. The raw sound is too quiet.
3. Give the decoded samples directly to the model. The built-in audio loader failed in our test because of a library conflict.
4. Request the start time, end time and confidence of each word.
5. Lock the versions of all libraries.

Phase 0 selected `large-v3-turbo` on a GPU and `small.en` on a CPU.

- Do not use the batched mode of the library. It lost up to 20 s of speech.
- On a CPU, divide the sound at quiet points. Transcribe a maximum of four pieces at the same time.

### 6.3 Verse detection

This is the most difficult function. Use two sources of data together.

**Step A: Find spoken references.** Find phrases such as these:

- "1 Corinthians chapter 1 verse 10"
- "John 8, 35, 36"
- "verse 15" (use the last known book and chapter)

Keep the current book and chapter in memory. A reference is only a hint. In the example, the pastor said Colossians 2:12 but started at 2:11.

**Step B: Find Bible text.** Compare the transcript with the full Bible.

1. Divide the transcript into overlapping groups of approximately 12 words.
2. Use an index of uncommon word groups to find candidate verses.
3. Align the words of the transcript with the words of each candidate. Permit incorrect, missing and added words.
4. Increase the score if a recent reference agrees with the candidate.
5. Join adjacent verses into one passage.

Step B must operate without a reference. In the example, the pastor read Proverbs 12:15 but said only "Proverbs" and "verse 15".

**Step C: Make a decision.**

| Result | Action |
|---|---|
| Strong text match | Add the caption. |
| Weak text match, but the pastor gave the verse number or read more than one verse | Add the caption. Mark it for review. |
| Summary, short quotation or repeated phrase | Do not add a caption. Show it as a suggestion. |
| Reference without a text match | Do not add a caption. Put it in the "Mentioned only" list. |

The limit for a strong match is 60% of the verse, by word weight. The limits for weak matches are in `sermon_editor/verses.py`.

**Step D: Set the times.**

- Show the caption 1.3 s before the first matched word. The edited example has approximately this value.
- Hide the caption 2 s after the last matched word.
- If the pastor stops for more than 5 s, hide the caption 3 s after the last matched word.
- Show the caption again when the reading continues.
- If the pastor reads the passage again later, make a new caption.

Put these values in the settings.

### 6.4 Bible text

| Version | Method |
|---|---|
| BSB, WEB, KJV | Include them in the application. They are in the public domain in the USA. |
| NIV | The user imports a file that they have the right to use. |
| Any version | The user can paste or edit the text on the review screen. |

- Do not include NIV text in the application. The application goes to other computers, and that is distribution.
- Do not copy text from Bible websites.
- If no NIV file is available, find the passages with the BSB. Then the user can paste the NIV text.
- Put the version name after the reference, for example `John 1:14 (NIV)`.
- Put the necessary copyright notice in a text file for the video description.

**NIV limit:** The user confirmed the 25% rule. The written Biblica rule also has a limit of 500 verses. Count the NIV verses in each project. Show a warning if the captions are more than 500 verses or 25% of the spoken words. The 25% calculation is an estimate.

### 6.5 Caption design

The example gives these approximate values for a 1920x1080 picture:

| Item | Value |
|---|---|
| Box position | x 93 to 1824, y 702 to 1044 |
| Box color | Black, approximately 85% opaque |
| Reference | DM Sans Bold (or equivalent), white, approximately 44 px |
| Verse | DM Sans Regular (or equivalent), white, approximately 36 px |
| Alignment | Left |
| Fade | 0.3 s in and out |

- Show a maximum of 3 lines of verse text at one time.
- Divide long passages at the end of a sentence. If that is not possible, divide them at a comma.
- Change to the next part when the pastor reads its first word.
- Show only the verse numbers that are in the current part.
- Do not change the words of the Bible text.

### 6.6 Trim points

The application suggests one start point and one end point.

- Start: 1 s before the first continuous speech into the microphone.
- End: 2 s after the last continuous speech into the microphone.
- Ignore quiet conversation in the room.
- Keep greetings, prayers, announcements and other speakers.
- Fade the picture and sound in and out at these points.

The application cannot always identify an intermission that contains speech. Thus, the user must confirm both points.
Near each point, the review screen shows the transcript. The user can click a sentence to move the point.

In the raw sample, the last speaker finishes at approximately 55 min. Then other persons use the microphone. The default is to keep this part.

### 6.7 Intro and outro

- The new intro and outro are 8 s each. Both files are in `assets/template`.
- Use the church name, the logo and the title in the intro.
- Use the logo and "THANK YOU" in the outro.
- Make the moving backgrounds one time. Save them as video files without text.
- Add the title during the export.
- Use a maximum of two lines for the title. Decrease the font size if the title is long.
- Show a preview of the title before the export.
- Use `assets/gicclogo.png` as the logo. It is 609x554 pixels and transparent. Do not show it higher than 550 pixels.
- Let the user replace the intro, outro, logo and music files in the settings.

Do not use the Clipchamp stock animations.

### 6.8 Music

- The track is "Inspired" by Kevin MacLeod (CC BY 4.0). The intro uses its first 8 s. The outro uses its last chord.
- Adjust the music to -18 LUFS, a little less than the speech.
- For a different track, use CC0 or CC BY. These licenses permit use in any editor and distribution with the application.
- Record the source, license and download date in `assets/LICENSES.md`.
- If the license is CC BY, add the credit to the description file.
- Fade the music out before the sermon starts.
- Fade the music in at the start of the outro.

### 6.9 Sound

1. Remove low-frequency noise with a high-pass filter.
2. Apply light noise reduction. The user can set it to off.
3. Apply compression to decrease the level changes.
4. Apply two-pass loudness adjustment to -16 LUFS.
5. Limit the true peak to -1.5 dBTP.

The raw sample needs approximately 16 dB more level. This also makes room noise louder. Listen to the result in Phase 0.

### 6.10 Review screen

- Video player with the proxy video and caption preview
- Timeline with the trim points and the verse captions
- Verse list, with uncertain items at the top
- Transcript that the user can click to move the video
- "Mentioned only" list with an **Add caption** button

For each verse, the user can change the reference, text, start time and end time. The user can also add or delete a verse.
Save each change automatically. Provide undo and redo.

### 6.11 Export

- Format: MP4, H.264, 1920x1080, the frame rate of the source, AAC sound at 48 kHz
- Encoder: `libx264` is the default. Use a GPU encoder only if a short test export passes at startup.
- Initial target: approximately 8 Mbps. A 55-minute video is then approximately 3.4 GB.
- Convert the intro and outro to the same format before you join them.
- Do the sermon trim, captions and sound in one encode. This prevents quality loss.
- Write to a temporary file. Change its name only after the export is complete.
- Do not replace an existing file without confirmation.
- Show progress, the remaining time and a **Cancel** button.

Outputs: the video, and a text file with the title, passages and credits for the video description.

## 7. Project data

```json
{
  "schemaVersion": 2,
  "revision": 4,
  "source": { "path": "D:/sermons/raw.mp4", "duration": 3317.3, "fps": "30000/1001" },
  "title": "You're a Son or Daughter, Not a Servant",
  "bibleVersion": "BSB",
  "trim": { "start": 0.0, "end": 3317.3, "confirmed": false },
  "passages": [
    {
      "id": "p1", "ref": "John 1:14-17", "start": 247.0, "end": 290.0,
      "confidence": 0.82, "needsReview": false,
      "captions": [{ "ref": "John 1:14", "text": "...", "start": 247.0, "end": 262.0 }]
    }
  ],
  "suggestions": [],
  "mentions": [{ "ref": "Romans 8:15", "time": 1200.0 }]
}
```

`suggestions` has the same format as `passages`. The server increases `revision` at each save. It refuses changes from a page that has an old revision.
All times are in seconds from the start of the raw file. The numbers in this sample are not measured results.

## 8. Local API

| Method | Path | Function |
|---|---|---|
| GET | `/api/projects` | List the projects |
| POST | `/api/projects` | Open the file dialog and make a project |
| GET, PATCH, DELETE | `/api/projects/{id}` | Read, change or remove the project |
| POST | `/api/projects/{id}/analyze` | Start the analysis |
| POST | `/api/projects/{id}/export` | Start the export |
| GET | `/api/projects/{id}/preview` | Play the preview (with HTTP range requests) |
| GET | `/api/projects/{id}/transcript` | Read the words and the sound levels |
| GET | `/api/projects/{id}/captions?ref=` | Make captions for a typed reference |
| GET | `/api/jobs/{id}` | Read the progress. The browser asks each 0.8 seconds. |
| POST | `/api/jobs/{id}/cancel` | Stop a job |
| POST | `/api/jobs/{id}/reveal` | Show the exported video in its folder |
| POST | `/api/pick/{kind}` | Open the file dialog for a setting |
| GET | `/api/title.png?title=` | Draw the intro |
| GET, PATCH | `/api/settings` | Read or change the settings |

## 9. Tests

### 9.1 Verse test data

**Edited example:** Use its sound and its 24 captions. Correct the known caption errors first.

**Raw sample:** The application must find these readings:

| Passage | Approximate time |
|---|---|
| John 1:14-17 | 4:10 |
| John 1:11-13 | 14:00 |
| John 8:31-36 | 28:15 |
| John 8:35-36 (second reading) | 34:00 |
| Romans 8:14-17 | 43:00 |

These times come from a rough transcript. Confirm them by ear.
The application must not add captions for short mentions, such as Galatians 4:7 and Titus 2:11-12.

### 9.2 Acceptance criteria

| Item | Target |
|---|---|
| Readings found | 90% or more |
| Incorrect captions before review | 10% or less |
| Caption start error | 1 s or less for 90% of captions |
| Verse text | Identical to the selected Bible file |
| Loudness | -16 LUFS, plus or minus 1 |
| Sound and picture difference at the end | 50 ms or less |
| User review time | 10 min or less for each sermon |
| Network use after setup | None |

These are targets, not measured results. Two sermons are a small test set. The raw recording of the edited example is not available. Thus, a full before-and-after comparison is not possible. Add three or more raw sermons with different pastors.

## 10. Work phases

| Phase | Work | Complete when |
|---|---|---|
| 0. Prove the risks | Command-line test of transcription, verse detection, sound and render speed | The verse targets are met, or the user accepts the results |
| 1. Render | Trim, intro, outro, music, captions and sound from a project file | A manual project file makes a correct video |
| 2. Analysis | Job runner, saved stages, verse detection and trim points | A raw file makes a project file automatically |
| 3. User interface | Start page, review screen, export page and settings | A person can do the procedure in Section 4 |
| 4. Installation | Installer, model download and CPU operation | It operates on a clean computer without a GPU |

Do Phase 0 first. If verse detection is not satisfactory, the review screen becomes more important.

## 11. Risks

| Risk | Effect | Control |
|---|---|---|
| NIV limits | Too much NIV text in a video | Count the verses and show a warning. Support other versions. |
| GPU encoder failure | The export stops | Use the CPU encoder by default. |
| Quiet or unclear sound | Missed verses | Adjust the sound first. Use a better model. Recommend a direct microphone feed. |
| Different Bible version | Caption and speech disagree | Select the version for each project. Mark weak matches. |
| Slow computer | Long analysis or export | Show the remaining time. Run the job in the background. A smaller model is possible, but it finds fewer verses. |
| Unsigned installer | Windows or macOS shows a warning | Give instructions. A signing certificate usually costs money. |
| Component licenses | Distribution problems | The build writes THIRD-PARTY-NOTICES.txt. FFmpeg is GPL 3: the notices include its license and its source location. |

## 12. Open items for the user

1. Find an NIV text file that you have the right to use. If you do not have one, use the BSB and paste the NIV text during the review.

2. Supply raw sermons from other pastors. The three new sermons have the same pastor.

The results are in `docs/PHASE0.md` to `docs/PHASE4.md`.
