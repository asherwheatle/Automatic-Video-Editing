# Phase 0 Results

Date: 2026-12-18. Computer: Windows 11, 16 threads, NVIDIA RTX 5060 laptop GPU (8 GB).

**Result: the method is satisfactory. Continue with Phase 1.**

## Verse detection

| Test | Readings found | Incorrect captions |
|---|---|---|
| Edited example, GPU | 24 of 24 | 0 of 29 |
| Raw sample, GPU | 6 of 6 | 0 of 9 |
| Edited example, no GPU | 23 of 24 | 0 of 26 |
| Raw sample, no GPU | 5 of 6 | 0 of 8 |

- Without a GPU, the application showed each missed reading as a suggestion.
- The 24 readings are the captions that a person made in the edited example.
- For the raw sample, the list of readings comes from its transcript. It is not an independent check.
- **We adjusted the rules with these same two sermons.** The results for new sermons will probably be lower. Test three or more new sermons.
- All tests used the BSB text, but the pastors read from the NIV. The correct NIV text will probably give a better match. This is not tested.

## Caption times

In the edited example, 12 of the 14 comparable passages start 1 s or less from the time that the editor selected (86%, GPU).
The target is 90%. The comparison does not include one passage that the pastor started two times during one caption.
The two other passages start 1.6 s and 3.6 s late. At 3.6 s, the editor showed the caption before the reading started.

## Trim points

| Video | Suggested start | Suggested end |
|---|---|---|
| Raw sample, GPU | 0:07, immediately before the greeting | 55:00, after "Thank you" |
| Raw sample, no GPU | 0:14, part of the greeting is lost | 55:01 |

The user must confirm the trim points.

## Sound and export

| Item | Target | Result |
|---|---|---|
| Loudness | -16 LUFS, plus or minus 1 | -16.1 LUFS |
| True peak | -1.5 dBTP or less | -2.3 dBTP |
| Sound and picture difference | 50 ms or less | 1 ms in a 100 s export |
| Export time (54 min 53 s, CPU) | None | 10 min 54 s |
| Export size | None | 2.6 GB |

The full export used the sound filter before its last correction. It had a constant sound delay of 25 ms, and the difference did not increase during the video by more than one frame.
After the correction, we measured the loudness and peak of the full soundtrack, and the picture difference in a 100 s export.
A person has not yet listened to the sound quality.

## Analysis time

| Step | GPU | No GPU |
|---|---|---|
| Read the sound | 10 to 16 s | Same |
| Transcribe 55 to 60 min | 77 to 104 s | 276 s (60 min) |
| Find the verses | 9 to 20 s | Same |

## Problems that we found

1. The batched mode of the speech library lost up to 20 s of speech. We use the sequential mode.
2. The GPU video encoder needs NVIDIA driver 610 or newer. This computer has 572.97. We use the CPU.
3. The loudness measurement reads the 20 GB file again. This is approximately 2 min of the export time. Phase 1 can use a saved sound file.

## Not in Phase 0

- Intro, outro and music (Phase 1)
- Warning for the NIV limit (Phase 2)
- Review screen (Phase 3)
- Tests on macOS and on a slower computer
