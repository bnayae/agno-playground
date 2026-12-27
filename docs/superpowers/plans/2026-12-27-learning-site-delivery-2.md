# Learning Site, Delivery 2 (Video Pipeline and Pilot) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One command, `make videos L=m1`, builds the lesson 1 tutorial video with voice and captions from files in the repo plus cached screen takes, and the owner approves the result.

**Architecture:** `videos/m1/script.md` holds the scenes and the narration. Small TypeScript scripts, run by Node directly, turn it into cached voice files, a timeline, a captions file and a self-contained HyperFrames project, then render and measure it. Capture (VHS, Playwright) is a separate stage that needs the cluster. Render needs files only.

**Tech Stack:** Node 26, TypeScript through Node's type stripping, `node:test`, HyperFrames 0.10.77, Kokoro through `kokoro-onnx`, VHS 2.0.1, Playwright 1.66.1, ffmpeg 9, bash, make.

**Spec:** `docs/superpowers/specs/2026-12-23-learning-site-design.md`, sections "Video pipeline" to "Layout and commands". This plan covers delivery 2 only.

**Not in this plan:** the other nine videos, the upload to a GitHub Release and the embedding in the site. They are delivery 3. Its plan is written after the owner approves the pilot, because the pilot fixes the script format, the look and the voice.

## Global Constraints

- **The subject is Agno, not the demo.** Same shape as the lesson: what Agno gives you, the run, the path, the technique.
- **Narration:** English, CEFR B2, one idea per scene, terms from `docs/GLOSSARY.md`. It says what kind of answer appears, never its exact words. No music.
- **Every Agno claim has a source:** this repo's code, `docs/design.md`, or docs.agno.com for agno 3.3.4.
- **Length:** aim for 6 minutes, never more than 9. **Size:** 60 MB or less. **Format:** H.264, 1920x1080, 30 fps, with a separate WebVTT file.
- **No change under `src/`, `deploy/` or `tests/`.** A bug found on the way is reported, not fixed here.
- **No personal details in a take:** no user name, home path, host name, git identity, or account name, email or avatar.
- **No large binaries in git.** `videos/.takes/`, `videos/.build/`, `videos/out/`, `videos/node_modules/` and `videos/.venv/` are git-ignored.
- **Installs need the owner's yes, one by one** (Task 4). Tasks 1 to 3 install nothing. Never run `npx hyperframes` before Task 4: that is an install too.
- **No accounts and no telemetry in the pipeline.** Every HyperFrames call sets `HYPERFRAMES_NO_TELEMETRY=1` and `HYPERFRAMES_NO_UPDATE_CHECK=1`. Never run `hyperframes auth` or `hyperframes publish`, and use no hosted voice.
- **The repo's own `.venv` stays untouched.** Kokoro lives in `videos/.venv`, and `HYPERFRAMES_PYTHON` points at it.
- **Type safety:** `strict`, `noUncheckedIndexedAccess`, `erasableSyntaxOnly`. No `any`, no `as` casts, no `// @ts-ignore`. Read `ffprobe` values as plain text (`-of default=nw=1:nk=1`), not as untyped JSON.
- **Cluster work** goes through `scripts/preflight.sh`. If a run fails twice for a machine reason (OOM kill, timeout), stop and report.
- **Publishing is not part of this plan.** No push, release or Pages action without the owner's yes.

## Review Focus

- A take is older than its tape: the render stops and names the take, it does not use old footage (Task 3).
- The narration of a scene is longer than its take: the last frame holds. Shorter: the build stops and names the scene, so the end of a take is never lost in silence (Task 3).
- `L` is missing, or names no folder under `videos/`: usage text and exit 1, nothing written (Task 3).
- Narration holds `<`, `&` or `-->`: captions and HTML stay valid (Task 2).
- A cut range lies outside its take: the build stops and names the scene (Task 3).

## Decisions made here

- **What "the same result" means.** Two renders are equal when `ffmpeg -f framemd5` gives the same hashes for all decoded video and audio frames. File bytes can differ in metadata.
- **Local render, not `--docker`.** HyperFrames promises identical output for `--docker`, but that needs Docker's memory next to the cluster. Task 4 tests local renders with `--no-browser-gpu`. If two of them differ, the fallback is `--docker`.
- **Voice files are cached** by a hash of voice, speed and text. An unchanged scene is never spoken again.
- **Each build is self-contained.** The build copies composition, takes and voice into `videos/.build/<lesson>/`. HyperFrames reads nothing outside that folder.
- **Captions come from the script and the measured voice lengths.** No transcription model.

## File Structure

| File | Responsibility |
| --- | --- |
| `videos/README.md` | How to install, capture, render and check |
| `videos/package.json`, `package-lock.json` | Pinned `hyperframes` and `playwright` (Task 4) |
| `videos/requirements.txt` | Pinned `kokoro-onnx` and `soundfile` (Task 4) |
| `videos/voice.env` | `VOICE` and `SPEED`, one choice for all videos (Task 5) |
| `videos/scripts/script.ts` | Parse `script.md` into scenes |
| `videos/scripts/captions.ts` | Scenes and timings to WebVTT |
| `videos/scripts/timeline.ts` | Voice lengths, take lengths and cuts to a timeline |
| `videos/scripts/takes.ts` | Decide whether a take is missing, stale or fresh |
| `videos/scripts/check.ts` | Measure a rendered video |
| `videos/scripts/voice.ts` | Speak scenes with Kokoro, with the cache |
| `videos/scripts/compose.ts` | Timeline to the HyperFrames project |
| `videos/scripts/build.ts` | The steps of `make videos` in order |
| `videos/theme/` | Colours, type and scene layouts shared by all videos |
| `videos/m1/script.md` | Scenes and narration of lesson 1 |
| `videos/m1/takes/` | VHS tapes and Playwright scripts of lesson 1 |
| `videos/m1/composition/` | Concept drawings of lesson 1 |
| `scripts/video-takes.sh` | Capture stage: preflight, ports, tapes, browser scripts |

## Script Format

One `##` heading per scene. The heading is the scene id. A list of fields follows, then the narration.

```markdown
# Lesson 1: An agent, its tools and its model

## ask-the-agent
- kind: terminal
- take: ask
- cut: 14.0-96.0 About a minute later
- mark: 80,420,900,60 @ 2.0-6.0

Now ask the agent yourself. The reply shows the model, the tool call and the answer.
```

- `kind`: `concept`, `terminal`, `browser` or `code`. Required.
- `take`: required for `terminal` and `browser`. The file is `videos/.takes/<lesson>/<take>.mp4`.
- `drawing`: required for `concept`. The file is `videos/<lesson>/composition/<drawing>.html`.
- `sample`: required for `code`. Form `<tag>:<path>#L<a>-L<b>`, the same form as the site's samples.
- `cut`: optional, may repeat. Seconds in the take, then the text of the card that replaces them.
- `mark`: optional, may repeat. `x,y,width,height` in video pixels, then seconds in the scene.

---

### Task 1: Script parser and the lesson 1 script

**Files:**

- Create: `videos/scripts/script.ts`, `videos/scripts/script.test.ts`, `videos/scripts/tsconfig.json`, `videos/m1/script.md`
- Modify: `.gitignore`

**Interfaces:**

- Produces:

```ts
export type Cut = { from: number; to: number; card: string };
export type Mark = { x: number; y: number; width: number; height: number; from: number; to: number };
type Base = { id: string; narration: string; cuts: Cut[]; marks: Mark[] };
export type Scene =
  | (Base & { kind: 'terminal' | 'browser'; take: string })
  | (Base & { kind: 'concept'; drawing: string })
  | (Base & { kind: 'code'; sample: string });
export type Script = { title: string; scenes: Scene[] };
export function parseScript(markdown: string): Script; // throws Error('<scene id>: <problem>')
```

- [ ] **Step 1: Write the failing tests** in `script.test.ts`:
  - the example in "Script Format" parses to one `terminal` scene with `take: 'ask'`, one cut `{ from: 14, to: 96, card: 'About a minute later' }` and one mark
  - two scenes with the id `intro` throw `/^intro: id appears twice/`
  - a `terminal` scene without `take` throws `/^ask: terminal scene needs "take"/`
  - an unknown field `foo` throws `/unknown field "foo"/`
  - a scene without narration throws `/no narration/`
  - a cut `96-14` throws `/cut ends before it starts/`
- [ ] **Step 2: Run** `node --test "videos/scripts/*.test.ts"`. Expected: FAIL, module not found.
- [ ] **Step 3: Implement `parseScript`.** `tsconfig.json` copies the options of `site/scripts/tsconfig.json` and adds `"typeRoots": ["../../site/node_modules/@types"]`, so no install is needed.
- [ ] **Step 4: Run** the tests and `site/node_modules/.bin/tsc -p videos/scripts`. Expected: both pass.
- [ ] **Step 5: Write `videos/m1/script.md`** from `site/src/content/docs/lessons/1-agent.mdx`. 750 to 900 words of narration, which is about 6 minutes at 140 words a minute. Scenes in this order:

| Scene id | Kind | Shows |
| --- | --- | --- |
| `what-agno-gives` | concept | Agent = model + instructions + tools |
| `ports-and-smoke` | terminal, take `smoke` | `make ports` is running; `make smoke` prints `PASS smoke` |
| `ask-the-agent` | terminal, take `ask` | The `curl` of step 3: model, tool call, answer |
| `check-the-answer` | terminal, take `ask` | Compare the tool result with the answer |
| `open-the-trace` | browser, take `trace` | Aspire, Traces, the `Market_Analyst.arun` row |
| `first-model-call` | browser, take `trace` | What Agno sends to the model |
| `tool-call` | browser, take `trace` | The `price_trend` span |
| `second-model-call` | browser, take `trace` | Agno sends everything again |
| `path` | concept | The four spans as one path |
| `agent-is-settings` | code | `m1:src/agno_demo/analysts/market.py#L12-L32` |
| `agentos-serves-it` | code | `m1:src/agno_demo/app.py#L11-L19` |
| `control-plane` | browser, take `control-plane` | The same run in os.agno.com |
| `use-it-yourself` | concept | The docstring is part of the prompt; keep tool results short |

- [ ] **Step 6: Fact check.** A reviewer agent that did not write the script compares each Agno claim with the code, `docs/design.md` and the lesson page. Remove a claim with no source.
- [ ] **Step 7: Ignore the generated folders.** Add the five paths from "Global Constraints" to `.gitignore`.
- [ ] **Step 8: Commit** with `feat: script format for the videos, and the script of lesson 1`.

### Task 2: Captions

**Files:** Create `videos/scripts/captions.ts`, `videos/scripts/captions.test.ts`

**Interfaces:**

- Produces:

```ts
export type SpokenScene = { narration: string; start: number; voiceSeconds: number };
export function toVtt(scenes: readonly SpokenScene[]): string;
```

- [ ] **Step 1: Write the failing tests:**
  - output starts with `WEBVTT\n\n`; times look like `00:01:05.250`
  - a cue has at most 2 lines of 42 characters
  - cues of one scene split its `voiceSeconds` by character count, do not overlap, and the last one ends at `start + voiceSeconds`
  - the cue texts, joined with spaces, equal the narration
  - `a < b & c --> d` becomes `a &lt; b &amp; c --&gt; d`
- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement `toVtt`.** Break at sentence ends first, then at spaces.
- [ ] **Step 4: Run** the tests and the type check. Expected: PASS.
- [ ] **Step 5: Commit** with `feat: captions from the narration`.

### Task 3: Timeline, take freshness, checks and make targets

**Files:**

- Create: `videos/scripts/timeline.ts`, `takes.ts`, `check.ts` and a `.test.ts` for each; `videos/README.md`
- Modify: `Makefile`

**Interfaces:**

- Consumes: `Scene`, `Cut` from Task 1.
- Produces:

```ts
export type Segment =
  | { type: 'take'; at: number; seconds: number; mediaStart: number }
  | { type: 'card'; at: number; seconds: number; text: string }
  | { type: 'hold'; at: number; seconds: number; mediaTime: number };
export type TimedScene = { scene: Scene; start: number; seconds: number; voiceSeconds: number; segments: Segment[] };
export function buildTimeline(
  scenes: readonly Scene[],
  voiceSeconds: ReadonlyMap<string, number>, // by scene id
  takeSeconds: ReadonlyMap<string, number>, // by take name
): TimedScene[];

export type TakeState = 'fresh' | 'stale' | 'missing';
export function takeState(sourceHash: string, recordedHash: string | undefined, fileExists: boolean): TakeState;

export type Measured = {
  seconds: number; bytes: number; codec: string; width: number; height: number;
  hasAudio: boolean; longestSilence: number; captionsEnd: number; voiceEnd: number;
};
export function videoProblems(m: Measured): string[];
```

- [ ] **Step 1: Write the failing tests for `buildTimeline`:**
  - a scene lasts `voiceSeconds + 0.6`, and scenes follow each other without a gap
  - a cut becomes a `card` segment of 1.5 s between two `take` segments
  - a take shorter than the scene ends in a `hold` segment on its last frame
  - a take that is longer than its scene after the cuts throws `/^<id>: take is .* s longer than the narration/`
  - a cut past the end of the take throws `/^<id>: cut .* is outside the take/`
  - scenes in a row that use the same take continue where the scene before stopped; only the last of them is held to the length rule
- [ ] **Step 2: Write the failing tests for `takeState` and `videoProblems`:**
  - no file: `missing`; a different or absent hash: `stale`; an equal hash: `fresh`
  - a good video gives `[]`; each of these gives one problem: 541 s, 60 MB + 1 byte (1 MB = 1,000,000 bytes), codec `av1`, 1280x720, no audio, a silence of 3.1 s, captions that end more than 0.5 s before the voice
- [ ] **Step 3: Run** the tests. Expected: FAIL.
- [ ] **Step 4: Implement the three modules.** `check.ts` measures with `ffprobe` and `ffmpeg -af silencedetect=noise=-50dB:d=3`, and prints `PASS <name>` or `FAIL <name>: <reason>` like the repo's other checks. The hash of a take covers its tape or script file and is kept in `videos/.takes/<lesson>/<take>.sha256`.
- [ ] **Step 5: Add the make targets:** `video-takes` (starts with `preflight`), `videos`, `videos-check`, and `videos-test` (unit tests and type check). The first three require `L` and stop with `usage: make <target> L=<lesson>` when `videos/$(L)/script.md` does not exist.
- [ ] **Step 6: Run** `make videos-test`, then `make videos` and `make videos L=nope`. Expected: tests pass; both others print the usage and exit non-zero.
- [ ] **Step 7: Commit** with `feat: timeline and checks for the videos`.

### Task 4: Installs and the proof of the tools (owner gate)

**Files:** Create `videos/package.json`, `videos/package-lock.json`, `videos/requirements.txt`; modify `videos/README.md`

- [ ] **Step 1: Get the owner's yes for each install.** Licences below were read on 2026-12-27 from each tool's repo, Homebrew or PyPI.

| Install | Command | Licence |
| --- | --- | --- |
| ffmpeg 9.1 | `brew install ffmpeg` | GPL-3.0-or-later |
| VHS 2.0.1 | `brew install vhs` | MIT |
| HyperFrames 0.10.77 | `npm ci` in `videos/` | Apache-2.0 |
| Chrome for HyperFrames | HyperFrames downloads it | read in Step 2 |
| Playwright 1.66.1 | `npm ci` in `videos/` | Apache-2.0 |
| Chromium for Playwright | `npx playwright install chromium` in `videos/` | read in Step 2 |
| `kokoro-onnx` 0.7.0, `soundfile` 0.14.0 | `uv pip install` into `videos/.venv` | MIT, BSD-3-Clause |
| Kokoro model and voices, about 340 MB | first `hyperframes tts` | Apache-2.0 |

  `kokoro-onnx` depends on `phonemizer` and `espeakng-loader`. The phonemizer family and eSpeak NG are GPL-3.0. They run locally as build tools and nothing of them is published. Tell the owner, because the spec rejected Piper partly for its GPL licence.

- [ ] **Step 2: Install what was approved**, with exact versions, and write the commands into `videos/README.md`. Read the licences marked "read in Step 2" before the download.
- [ ] **Step 3: Prove five things** with throwaway files in the session scratchpad, and write each result into `videos/README.md` under "What we measured":
  1. Kokoro speaks one paragraph on this Mac: time taken, and that a second run gives the same audio hash.
  2. HyperFrames places one recorded `.mp4` clip with an offset (`data-media-start`) next to a voice file.
  3. Two local renders of that 10 s project with `--no-browser-gpu` have equal `framemd5` output.
  4. VHS records `echo hello` to `.mp4` with a fixed prompt. Note whether it asks for any other program.
  5. Playwright's `page.screencast.start({ path, size: { width: 1920, height: 1080 } })` records a local page. HyperFrames accepts the AV1 `.mp4`; if not, use `.webm`.
- [ ] **Step 4: Apply the fallbacks where a proof fails.** Proof 2: render concept scenes alone and join with ffmpeg. Proof 3: `--docker`. Proof 5: `recordVideo`. If proof 1 fails, stop and ask the owner.
- [ ] **Step 5: Commit** with `build: pinned tools for the videos`.

### Task 5: Voice (owner gate)

**Files:** Create `videos/scripts/voice.ts`, `voice.test.ts`, `videos/voice.env`

**Interfaces:**

- Produces:

```ts
export type VoiceSettings = { voice: string; speed: number };
export function voiceKey(text: string, settings: VoiceSettings): string; // sha256 hex
export function speak(text: string, settings: VoiceSettings, cacheDir: string): string; // path of the wav
```

- [ ] **Step 1: Write the failing tests:** `voiceKey` changes with text, voice and speed, and is equal for equal input; `speak` returns the cached path without starting a process when the file exists.
- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement.** `speak` runs `hyperframes tts --text-file <file> --voice <v> --speed <s> --output <tmp>` and renames the result into the cache only on success. The cache is `videos/.build/voice/`.
- [ ] **Step 4: Make three samples** of the first scene: `af_heart`, `am_michael`, `bf_emma`. Check how each says Agno, AgentOS, Ollama and qwen3. If a word is wrong, use a spoken form for the voice only; captions keep the real spelling.
- [ ] **Step 5: Owner gate.** Give the owner the full paths of the three files. Write the choice to `videos/voice.env`.
- [ ] **Step 6: Commit** with `feat: local voice for the videos`.

### Task 6: Composition and the look

**Files:** Create `videos/scripts/compose.ts`, `compose.test.ts`, `videos/scripts/build.ts`, `videos/theme/`, `videos/m1/composition/*.html`

**Interfaces:**

- Consumes: `TimedScene` (Task 3), `speak` (Task 5), `toVtt` (Task 2), `takeState` (Task 3).
- Produces: `export function toHtml(title: string, scenes: readonly TimedScene[], theme: string): string;`

- [ ] **Step 1: Write the failing tests for `toHtml`:** the root has `data-width="1920"` and `data-height="1080"`; each `take` segment gives a `<video muted>` with `data-start`, `data-duration` and `data-media-start`; each scene gives one `<audio>`; a mark gives a box at its pixels and times; `<` and `&` in code samples are escaped.
- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement `toHtml` and the theme.** Follow the video rules in the spec: highlight what the voice talks about, no paragraphs on screen. Text is at least 28 px at 1920x1080. Fonts are local files with an open licence, never fetched.
- [ ] **Step 4: Implement `build.ts`:** parse, stop on a stale or missing take, speak, build the timeline, copy inputs to `videos/.build/<lesson>/`, run `hyperframes check`, render at 30 fps to `videos/out/<lesson>.mp4`, write `videos/out/<lesson>.vtt`. A code sample is read with `git show <tag>:<path>`.
- [ ] **Step 5: Draw the three concept scenes** and take a snapshot of each with `hyperframes snapshot`. Look at every snapshot and fix cut or overlapping text.
- [ ] **Step 6: Run** `make videos-test`. Expected: PASS.
- [ ] **Step 7: Commit** with `feat: compose and render a lesson video`.

### Task 7: Takes from the cluster

**Files:** Create `scripts/video-takes.sh`, `videos/m1/takes/smoke.tape`, `ask.tape`, `trace.ts`, `control-plane.ts`

Needs Docker running, the demo deployed (`make up`) and a quiet machine.

- [ ] **Step 1: Write `scripts/video-takes.sh <lesson> [<take>]`:** run preflight, open its own port-forwards and close them on exit, skip takes that are `fresh`, record the hash only after a take succeeded.
- [ ] **Step 2: Write the two tapes.** 1920x1080, prompt `$ `, a fixed `PATH`, and `Wait` on the expected text (`PASS smoke`, `answer:`) with a 10 minute timeout, not a fixed sleep.
- [ ] **Step 3: Write `trace.ts`:** open Aspire, go to Traces, open the newest `Market_Analyst.arun`, then each span in the order of the script. Use a fresh browser profile.
- [ ] **Step 4: Capture** with `make video-takes L=m1`. If the `ask` run made no tool call, capture that take again: the narration describes a tool call.
- [ ] **Step 5: Owner gate, control plane.** The owner signs in to os.agno.com once in a capture profile kept in `videos/.takes/profile/`. Never read or copy that profile's cookies. `control-plane.ts` then records steps 7 to 14 of the lesson and covers name, email and avatar with a solid box during capture. The lesson page says these steps were never run: if a step does not match, fix `1-agent.mdx` and its caution note. If the owner prefers no sign-in, remove the `control-plane` scene; the lesson works without it.
- [ ] **Step 6: Look at frames of every take**, one every 5 seconds, for personal details and errors on screen. Set the `cut` and `mark` values in `script.md` from what you see.
- [ ] **Step 7: Commit** the tapes, scripts and script changes with `feat: screen takes of lesson 1`.

### Task 8: The pilot (owner gate)

- [ ] **Step 1: Render twice:** `make videos L=m1`, keep the `framemd5` output, delete `videos/out/m1.mp4`, run it again, compare. Expected: no difference.
- [ ] **Step 2: Run** `make videos-check L=m1`. Expected: every line is `PASS`.
- [ ] **Step 3: Watch it yourself** as frames, one every 5 seconds, next to the captions. Check that the picture shows what the voice says at that time.
- [ ] **Step 4: Fact check** the final script again if Task 7 changed it.
- [ ] **Step 5: Run the wider gate:** `make check`, `make videos-test`, and `scripts/check-docs.sh all`, which includes a new build. Expected: all pass. Add the new targets to the README's "Targets" table.
- [ ] **Step 6: Commit** with `docs: the video targets, and what the pilot measured`.
- [ ] **Step 7: Owner gate.** Give the owner the full path of the MP4. Ask about the look, the voice and the pace, one question each. Apply the answers and render again.
- [ ] **Step 8: After the yes,** write the delivery 3 plan: the overview video, lessons 0 and 2 to 8, the release upload and the embedding with captions.
