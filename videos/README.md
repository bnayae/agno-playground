# Lesson videos

Each lesson video is built from files in this folder. Design: [the learning site spec](../docs/superpowers/specs/2026-12-23-learning-site-design.md), "Video pipeline".

**Status:** all ten videos build: the overview and lessons 0 to 8. The owner approved lesson 1, the pilot. The other nine wait for the owner's check.

| Command | What it does |
| --- | --- |
| `make videos-test` | Unit tests and type check of the scripts. Needs no cluster. |
| `make video-takes L=m1` | Record the screen takes that are missing or out of date. Needs the cluster. Stop `make ports` first: it uses the same port. |
| `scripts/video-takes.sh m1 ask` | Record one take again. |
| `make videos L=m1` | Build the video and its captions in `out/`. Needs the takes, not the cluster. |
| `node videos/scripts/build.ts m1 --drawings` | Preview: only the scenes that need no take. |
| `make videos-check L=m1` | Measure a rendered video: length, size, format, frame rate, sound, captions. Needs ffmpeg. |
| `make docs-videos` | Copy the videos in `out/` into the site, so that the lesson pages show them. It skips the videos that you did not build. |

## The script

`<lesson>/script.md` holds one `##` heading per scene. A list of fields follows, then the text that the voice reads.

| Field | Used by | Value |
| --- | --- | --- |
| `kind` | every scene | `concept`, `terminal`, `browser` or `code` |
| `take` | `terminal`, `browser` | The name of a screen recording. Scenes in a row with the same take continue it. |
| `drawing` | `concept` | The name of a drawing in `<lesson>/composition/` |
| `sample` | `code` | `<tag>:<path>#L<a>-L<b>` |
| `cut` | `terminal`, `browser`, may repeat | `14.0-96.0 About a minute later`: these seconds of the take become a card with this text. `still A few minutes later`: the build finds the longest wait in the take and cuts it. Use seconds when the command prints in parts, because then there are several waits. Check these seconds after a new recording. |
| `focus` | `code`, may repeat | `12-16 @ The instructions say`: highlight these lines when the voice reaches this phrase |
| `mark` | may repeat | `x,y,width,height @ Then you see`: a box on screen, in pixels, from this phrase until the next `mark` |

A drawing is an HTML fragment. A part with `data-cue="a phrase"` appears when the voice reaches that phrase of the narration. Colours, type and layouts for all videos are in `theme/theme.css`.

The voice sets the length of a scene. A take that is too short holds its last frame. A take that is too long stops the build: add a `cut` or more text.

## Takes

`<lesson>/takes/` holds one source file per take. The recordings go to `.takes/`, which is not in git.

- **Terminal:** a VHS tape, `<take>.tape`. It starts with `Source videos/theme/terminal.tape`, which sets the look and a prompt without names or paths. VHS ignores most settings after that line. The tape has its own timing: `Sleep` lines wait for the voice.
- **Browser:** a Playwright script, `<take>.ts`. It calls `record` from `scripts/browser.ts`. The actions follow the voice: `await at('a phrase')` waits until the voice reaches that phrase. One browser take belongs to one scene and is as long as its narration. Every take uses a new browser profile. `scripts/aspire.ts`, `dashboard.ts` and `prompt.ts` open pages, spans and long texts of the dashboard, and `forms.ts` fills the forms of the demo.

A tape that needs the id of an evaluation later runs `source videos/theme/keep.sh <lesson>` in its hidden part. `make evaluate` then also saves its output, and `$(kept_run)` in a tape or `keptRunId` from `scripts/dashboard.ts` in a browser take gives the id.

A take is out of date when its source file or the shared files change, or when a terminal take before it was recorded again. A browser take is also out of date when its narration or the voice changes. `make video-takes` records all of these again, in the order of the script. Do not send other questions to the agent in between: the browser takes show the newest run.

The answer of the model differs from run to run, and so does its time. The Mac must not sleep during a long recording: start it with `caffeinate -i`. Do not render at the same time, because then the models are too slow and the browser does not start in time.

Some takes need a step by hand first:

- **m4 `rate` and m5 `note`** open the feedback form of the evaluation that m3 `evaluate` recorded. Approve that run with `make review` first. When you record m3 `evaluate` again, record these two again as well: the build does not see this link.
- **m7 `eval-runs` and `judge`** show the case from "Trace one case" in [lesson 7](../site/src/content/docs/lessons/7-evals.mdx). Run its command after `make evals`. Without it, `judge` finds no trace and stops.

After a recording, look at the frames before you build: check that the text fits the narration, that each `mark` surrounds the right lines, and that no personal details show. Look at the first second of a `mark` in a browser take, too: the page can still be loading. Then use a later phrase.

## Voice

`voice.env` sets one Kokoro voice and one speed for all videos. Spoken text is cached in `.build/voice/`, so only changed scenes are spoken again. A name that Kokoro says wrong gets a spoken form in `scripts/voice.ts`. The captions keep the real name.

## Install

Homebrew, npm and `uv` are needed first. The Python packages go into `videos/.venv`, so the repo's own environment does not change.

```bash
brew install ffmpeg vhs
cd videos
npm ci
export HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1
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
- **Browser size.** The recording ignores `deviceScaleFactor`. The browser flag `--force-device-scale-factor` gives sharp, larger text at 1920x1080.
- **Pilot.** Lesson 1 is 5 minutes long and about 16 MB. All its takes need about 3 minutes to record, and one render needs about 3 minutes.

On 2026-12-28:

- **All ten.** Together they are 42 minutes long and 122 MB. The overview takes 2 minutes, each lesson 4 to 5 minutes.
- **Finding a wait.** `freezedetect` at `-60dB` does not see a typed command, and at `-80dB` it splits one wait into parts. The build reads both: the first gives the wait, the second the end of the typing.
