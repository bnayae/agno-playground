# Lesson videos

Each lesson video is built from files in this folder. Design: [the learning site spec](../docs/superpowers/specs/2026-12-23-learning-site-design.md), "Video pipeline".

**Status:** the script format, the captions, the timeline and the checks work. Recording (`make video-takes`) and rendering (`make videos`) are not built yet.

| Command | What it does |
| --- | --- |
| `make videos-test` | Unit tests and type check of the scripts. Needs no cluster. |
| `make videos-check L=m1` | Measure a rendered video: length, size, format, sound, captions. Needs ffmpeg. |

## The script

`<lesson>/script.md` holds one `##` heading per scene. A list of fields follows, then the text that the voice reads.

| Field | Used by | Value |
| --- | --- | --- |
| `kind` | every scene | `concept`, `terminal`, `browser` or `code` |
| `take` | `terminal`, `browser` | The name of a screen recording. Scenes in a row with the same take continue it. |
| `drawing` | `concept` | The name of a drawing in `<lesson>/composition/` |
| `sample` | `code` | `<tag>:<path>#L<a>-L<b>` |
| `cut` | `terminal`, `browser`, may repeat | `14.0-96.0 About a minute later`: these seconds of the take become a card with this text |
| `mark` | may repeat | `x,y,width,height @ 2.0-6.0`: a box on screen, in pixels, during these seconds of the scene |

The voice sets the length of a scene. A take that is too short holds its last frame. A take that is too long stops the build: add a `cut` or more text.

## Voice

`voice.env` sets one Kokoro voice and one speed for all videos. Spoken text is cached in `.build/voice/`, so only changed scenes are spoken again. A name that Kokoro says wrong gets a spoken form in `scripts/voice.ts`. The captions keep the real name.

## Install

Homebrew, npm and `uv` are needed first. The Python packages go into `videos/.venv`, so the repo's own environment does not change.

```bash
brew install ffmpeg vhs
cd videos
npm ci
npx --no-install hyperframes browser ensure     # the browser that renders
npx --no-install playwright install chromium    # the browser that records
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

The first spoken sentence also downloads the Kokoro voice model, about 350 MB.

| Tool | Version | Licence |
| --- | --- | --- |
| ffmpeg | 9.1 | GPL-3.0-or-later (Homebrew build) |
| VHS | 2.0.1 | MIT |
| HyperFrames | 0.10.77 | Apache-2.0 |
| Playwright | 1.66.1 | Apache-2.0 |
| `kokoro-onnx`, `soundfile` | 0.7.0, 0.14.0 | MIT, BSD-3-Clause |
| `phonemizer` (needed by `kokoro-onnx`) | 3.6.0 | GPL-3.0-or-later |
| Kokoro-82M model | v1.0 | Apache-2.0 |

These tools run on your machine only. Nothing of them is published with a video.

## What we measured

On 2026-12-27, on an Apple silicon Mac:

- **Voice.** Kokoro spoke 9 seconds of text in about 5 seconds. A second run gave the same sound data.
- **Render.** Two local renders of a 10 second test with `--no-browser-gpu` gave the same file, byte for byte. Each took 20 to 30 seconds.
- **Clips.** HyperFrames places recorded clips from an offset, next to a voice file. A clip that ends early holds its last frame.
- **Terminal.** VHS records H.264 at 1920x1080. It wrote 25 frames per second although the tape asked for 30. It needed no other program.
- **Browser.** Playwright's `.mp4` was too short: 2.8 seconds for a 4 second recording. Its `.webm` had steady 25 frames per second, so browser takes use `.webm`.
