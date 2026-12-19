# Phase 1 Results

Date: 2026-12-19. Same computer and raw sample as Phase 0.

**Result: one command makes the complete video from a project file.**

## New functions

- Intro (8 s) with the logo, the church name and the title. The title has one or two lines.
- Outro (8 s) with the logo and "THANK YOU"
- Music on the intro and the outro
- `preview` command: a picture of the intro with the title
- Text file for the video description: title, passages with their times, and credits

## Full export

| Item | Target | Result |
|---|---|---|
| Length | None | 55 min 9 s |
| Loudness | -16 LUFS, plus or minus 1 | -16.1 LUFS |
| Peak (sample peak) | -1.5 dB or less | -2.4 dB |
| Sound and picture difference at 5, 28 and 54 min | 50 ms or less | 17 ms or less |
| Export time (CPU) | None | 10 min 29 s |
| Size | None | 2.6 GB |

In a 30 s test export, the music was 2 to 3 dB quieter than the speech.
Two other full exports took 12 min 11 s and 15 min 52 s. The computer did other work during the slowest one.

## Problems that we found

1. At 192 kbps, the AAC encoder of FFmpeg distorted one moment after the intro (peak -0.5 dB). We use 256 kbps.
2. An overlay in YUV shows a light box around the logo. We use RGB for the intro and the outro.

## Not tested

- A person has not yet listened to the music or the sound quality.
- Other raw sermons, macOS and slower computers
