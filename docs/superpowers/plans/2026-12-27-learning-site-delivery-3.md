# Learning Site, Delivery 3 (All Videos, Embedded) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** All ten videos (overview and lessons 0 to 8) pass the check and play in their pages with captions.

**Architecture:** The pipeline of delivery 2 stays. Each video is one folder under `videos/` with a script, takes and drawings. New parts: waits are cut automatically, the recorder survives a restart of the app, and a site component plays the files that a fetch script puts in `site/public/videos/`.

**Tech Stack:** as in delivery 2, plus an Astro component, `gh` and GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-23-learning-site-design.md`, sections "Accuracy rules" and "Video pipeline" to "Done when".

## Decided by the owner

- 2026-12-27: look, voice (`af_heart`, speed 0.9) and pace of the pilot are approved.
- 2026-12-27: no control-plane scene in lesson 1.

## Global Constraints

- The Global Constraints of `2026-12-27-learning-site-delivery-2.md` hold here too: Agno is the subject, CEFR B2, a source for every claim, aim for 6 minutes and never more than 9, 60 MB, 1920x1080 at 30 fps, no change under `src/`, `deploy/` or `tests/`, no personal details, no large binaries in git, no telemetry, type-safe code without casts.
- **Overview:** 2 to 3 minutes, concept scenes only.
- **The approved lesson 1 stays as it is.** Do not change `videos/theme/terminal.tape`, `videos/scripts/browser.ts`, `videos/scripts/aspire.ts` or `videos/voice.env`: its takes depend on them.
- **The narration describes the kind of answer,** never the exact words or numbers of a run. A failed Eval in lesson 7 is shown as it is.
- **No control-plane scene in any video.** It needs a personal sign-in, and the owner dropped it for lesson 1.
- **Cluster state goes back.** After the last recording: model `qwen3:0.6b`, feedback mode `digest`, auth off. Never `make down` or `make nuke`.
- **A run that fails twice for a machine reason:** stop and report.
- **Publishing needs the owner's yes, each time:** push, release upload, turning Pages on.

## Review Focus

- A take has no still stretch, but its scene asks for an automatic cut: the build stops and names the scene (Task 1).
- The app restarts during a take: later takes still reach it (Task 2).
- A video file is missing when the site is built: the page says so locally, and the published build fails (Task 8).
- The captions file is missing or belongs to another video: the fetch script stops (Task 8).
- Marks are written out of order, or a scene id has a space: the build stops and names the scene (Task 1).

## Decisions made here

- **Automatic cut.** `cut: still A few minutes later` cuts the longest still stretch of the take, and leaves one second on each side. So a new recording needs no new numbers. Tapes with a long wait start with `Set CursorBlink false`.
- **One evaluation, several scenes.** Scenes in a row share a take, as in the pilot.
- **Run ids.** A tape keeps the id in a shell variable. A browser take asks the app or the database for the newest run.
- **Recording order:** 0 and 2 with `qwen3:0.6b`, then 3 to 8 with `qwen3:1.7b`, as the lessons say. Lesson 5 needs the note from lesson 4.
- **Fact check.** A fresh reviewer checks the narration against the lesson page, the code and the installed agno package, before the recording. Two rounds: lessons 0 and 2 to 4 with the overview, then lessons 5 to 8.

## Tasks

### Task 1: Pipeline fixes that nine more scripts need

**Files:** `videos/scripts/{script,timeline,compose,check,build}.ts` with their tests, `videos/README.md`, `Makefile`

**Produces:** `type Cut = { from: number; to: number; card: string } | { still: true; card: string }`; `stillStretch(log: string, seconds: number): { from: number; to: number } | undefined` in `videos/scripts/still.ts`, which reads the output of ffmpeg `freezedetect`.

- [ ] **Failing tests, then code:**
  - `cut: still <text>` parses. `cut` on a `concept` or `code` scene is an error. A line that starts with `#` in the narration is an error.
  - `stillStretch` returns the longest stretch, less one second on each side; a freeze without an end runs to the end of the take; nothing longer than 4 s gives `undefined`.
  - The build stops with `<scene>: no still stretch to cut in take "<take>"`.
  - Marks or focus lines out of order: `<scene>: "<phrase>" comes before the line above it`.
  - A scene id that does not match `/^[a-z0-9-]+$/` is an error.
  - `videoProblems` reports a frame rate other than 30.
  - Every `videos/*/script.md` has at most 900 words, and `overview` at most 420.
- [ ] `video-takes` shows the usage before preflight; `L` must match `[a-z0-9]+`.
- [ ] **Verify:** `make videos-test` passes. `node videos/scripts/takes.ts m1` still shows six fresh takes. Commit `fix: pipeline rules for the other videos`.

### Task 2: Recorder for the other pages

**Files:** `scripts/video-takes.sh`, create `videos/scripts/dashboard.ts`, `videos/scripts/takes.ts` with test

**Produces:** `openRun(page, name)`, `openSpanOf(page, name, index)`, `newestRunId(ticker): Promise<string>`.

- [ ] **Failing test, then code:** the hash of a browser take also covers local imports outside the shared list, and the hashes of lesson 1 do not change.
- [ ] A port-forward starts again when its pod is replaced, and stops with the script.
- [ ] **Verify:** `make videos-test`; six fresh takes for `m1`; restart the app during a forward, and the next request answers. Commit `feat: recorder for pages of the demo`.

### How each video is made (Tasks 3 to 5)

In this order:

- [ ] Write `videos/<name>/script.md` from the lesson page, in the shape of the pilot: what Agno gives you, the run, the path, the technique, use it yourself. Write the drawings.
- [ ] Fact check (see above). Apply the findings.
- [ ] `node videos/scripts/build.ts <name> --drawings`, and look at the frames.
- [ ] Write the takes, record, look at the frames, set the marks.
- [ ] `make videos L=<name>`, `make videos-check L=<name>`: all `PASS`.
- [ ] Compare one frame per caption with the narration, and look for personal details.
- [ ] Commit `feat: video of lesson <n>`.

### The videos

| Task | Video | Agno idea | Takes |
| --- | --- | --- | --- |
| 3 | `overview` | What Agno gives you; one whole run; which lesson teaches which part | none |
| 3 | `m0` | AgentOS is a normal container next to models, database and traces | `up` (`make up`, `make status`, `ollama list`), `dashboard` |
| 3 | `m2` | `output_schema`: a typed object instead of free text | `profile`, `trace` |
| 4 | `m3` | A Team: a leader model with members, and a stored session | `model` (switch to `qwen3:1.7b`), `evaluate` (still cut), `trace` |
| 4 | `m4` | A Workflow with fixed steps, and your own data in the instructions | `rate` (feedback form), `evaluate` (still cut), `prompt` (the note in the trace) |
| 4 | `m5` | Knowledge: search by meaning with PgVector, added to the message | `note`, `evaluate` (still cut), `prompt` |
| 5 | `m6` | Pause for a person, confirm a tool, guardrail, app key | `review` (still cut), `review-page`, `confirm`, `guardrail`, `auth` |
| 5 | `m7` | Evals: accuracy, judge, reliability, performance | `evals` (still cut), `eval-runs`, `case` |
| 5 | `m8` | LearningMachine: a store that later runs read | `mode`, `evaluate` (still cut), `prompt` |

### Task 3: Overview, lessons 0 and 2

- [ ] The steps above, for each of them.

### Task 4: Lessons 3, 4 and 5

- [ ] The steps above, for each of them.

### Task 5: Lessons 6, 7 and 8

- [ ] The steps above, for each of them.
- [ ] **At the end:** put the cluster state back and show it: `printenv SYSTEM2_MODEL FEEDBACK_MODE`, and `/agents` answers 200 without a key.

### Task 6: All videos together

- [ ] `make videos-check` passes for all ten. The total size is below 600 MB.
- [ ] Terms, pace and layout are the same in all ten: one contact sheet per video, looked at side by side.
- [ ] Update the status and the measurements in `videos/README.md`. Commit.

### Task 7: Owner check

- [ ] Give the owner the paths of the nine new videos. Apply the answers.

### Task 8: The videos in the site

**Files:** create `site/src/components/LessonVideo.astro`, `scripts/site-videos.sh`, `.github/workflows/site.yml`; change the nine lesson pages, `start/what-agno-gives-you.mdx`, `.gitignore`, `Makefile`, `scripts/check-docs.sh`

**Produces:** `<LessonVideo name="m1" title="..." />`; `make docs-videos` copies `videos/out/*.{mp4,vtt}` to the git-ignored `site/public/videos/`; `scripts/site-videos.sh --release <tag>` downloads them from the GitHub Release instead.

- [ ] The component renders `<video controls preload="metadata">` with an English captions `<track>`. When the file is missing, a local build shows "This video is not built on your machine", and a build with `REQUIRE_VIDEOS=1` fails.
- [ ] A check `videos` in `check-docs.sh`: each lesson page and the start page has its video, and each MP4 has its captions.
- [ ] The workflow downloads the release, builds with `REQUIRE_VIDEOS=1` and deploys to Pages. Actions are pinned by commit.
- [ ] **Verify:** `scripts/check-docs.sh all videos` passes. In a browser, one page plays, seeks and shows captions. Commit `feat: videos in the lesson pages`.

### Task 9: Final review and publishing gate

- [ ] `make check`, `make videos-test`, `scripts/check-docs.sh all videos`. A fresh reviewer reads the whole branch. Fix Critical and Important findings.
- [ ] Ask the owner, one question each: merge and push; create the release `videos-v1` with the 20 files; turn Pages on. State first that 22 pages of the site are still stubs.
