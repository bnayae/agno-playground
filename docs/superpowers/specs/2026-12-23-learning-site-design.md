# Learning site and tutorial videos: design

Status: draft for the owner's approval, 2026-12-23. Nothing is built yet.

## Intent

This repo exists to teach [Agno](https://docs.agno.com) through one demo that grows in nine milestones (M0 to M8).
Today its documents serve the person who built it: a README with commands, a design record, seven ADRs and a glossary.
A newcomer gets no path through them.

This work adds two things:

1. A published site with a learning path. It starts with the big picture, then goes one Agno capability at a time, then into the fine detail.
2. A tutorial video for each lesson, made with free tools, that can be rebuilt when the code changes.

**The subject is Agno, not the demo.** The owner said it this way: the tutorial is about what Agno provides and how to take advantage of it, how to deploy it on a local Kubernetes, how the model is used inside Agno, what path a run takes, and which techniques this demo uses. The demo's modules are samples. A lesson does not walk through a module.

## Decided by the owner

| Date | Decision |
| --- | --- |
| 2026-12-23 | The learning material is a published website on GitHub Pages. |
| 2026-12-23 | Videos come from a scripted pipeline in the repo (way 1 below). |
| 2026-12-23 | The lessons teach Agno: what it provides, how to use it, how to deploy it locally on Kubernetes, how the model is used, the path of a run, and the techniques of this demo. Modules are samples and are not explained one by one. |
| 2026-12-23 | Deploying on the local machine should need no login. Where a login is needed, signing in is a step of the tutorial. |

## Reader

My call, not yet confirmed by the owner: the reader is a Python developer who is new to Agno.
They know Docker basics. They do not need to know Kubernetes in depth: the lessons explain the parts that matter for running Agno.
All text and narration is in English at CEFR B2 level: short sentences, plain words.

## Goals

1. For each Agno capability the demo uses, a learner knows what Agno provides, has seen it run, can follow the path of a run in a trace, and can name the technique this demo uses and why.
2. A learner can deploy Agno on a local Kubernetes: AgentOS, the models, the database and tracing. No account is needed for that.
3. A learner understands how a model is used inside Agno: which model does which job, what Agno sends to it, and what comes back.
4. Big rock first. A start page and an overview video explain the whole system before any part of it.
5. Every Agno fact on the site or in a video traces to this repo's code, to `docs/design.md`, or to docs.agno.com for agno 3.3.4.
6. One command rebuilds a video from files in the repo plus cached screen takes.
7. Zero cost. No tool whose licence depends on company size.

## Non-goals

- Explaining the demo's modules one by one. The stock-evaluation domain is a sample: one module could be swapped for another without changing a lesson.
- Teaching Kubernetes, Docker or Python in general. The lessons explain only what is needed to run Agno locally.
- Changing how the demo behaves. This work does not touch `src/`, `deploy/` or `tests/`. A bug that a lesson finds becomes a separate change.
- Translations.
- Talking-head or avatar video.
- A hosted playground where the demo runs in the browser.

## Anti-goals

These make the work a failure even if it is finished:

- A lesson that teaches the demo's business logic instead of Agno.
- A lesson step that fails on a clean checkout.
- A video or page that states something the code does not do.
- Lessons that bury the steps under explanation.
- Narration that a model wrote and nobody checked against the repo.
- A published video that shows personal account details.
- Large binary files in git.

## Constraints

- **Slow, shaky runs.** A run takes 20 s to 8 min on CPU. The Docker VM is shared, and Ollama has been OOM-killed (see `docs/design.md`, "Known limit"). Screen capture must be repeatable and must not block rendering.
- **Model output varies.** Two runs give different text. Narration and lesson text describe the shape of an answer, never its exact words.
- **GitHub limits.** Git blocks files over 100 MiB. A Pages site may hold 1 GB. A release asset may be up to 2 GiB.
- **Local tools.** Present: Node 26, `uv`, Python 3.12, `gh`. Missing: `ffmpeg`, `vhs`, Playwright.
- **The AgentOS control plane needs a sign-in.** Agno's docs say: "Open os.agno.com and sign in", then add the local endpoint `http://localhost:7777` ([Connect Your AgentOS](https://docs.agno.com/agent-os/connect-your-os)). The page talks to the local app from the browser. Whether the account is free is not confirmed; delivery 1 checks it.
- **Publishing is the owner's action.** Turning on GitHub Pages, pushing tags and uploading release assets each need the owner's yes at that moment. Approval of this design does not cover them.
- **Milestone tags.** Tags `m0` to `m8` exist locally (created 2026-12-23). Compare links on GitHub work only after the owner pushes them.

## Approaches

### How to make the videos

| Way | What it gives | What it costs |
| --- | --- | --- |
| 1. Scripted pipeline in the repo | Narration text per lesson lives in the repo. A local voice model reads it. Real footage of this demo: terminal and browser. Animation for concepts. One command rebuilds a video. | Most build work. Four tools to install. Footage needs a healthy cluster. |
| 2. NotebookLM video overviews | Explainer videos made from the docs in Google's web UI. | Least work. A model writes the narration, so Agno facts can be wrong. No footage of this demo. No rebuild from the repo. Google's help pages do not state the free quota. The official API covers audio overviews, not video. Automation exists only through an unofficial library that drives undocumented Google endpoints with the owner's account. |
| 3. Animation-only explainers | Short concept clips made in code. | Good for the big picture. The `video-explainer` skill caps at 2 minutes. No real footage, so it cannot show a run. |

**The owner picked way 1.**
Reason: goal 5 (facts trace to the repo) and goal 6 (rebuild) rule out way 2 as the main path, and way 3 cannot show the demo running.
Way 1 uses way 3's style for its concept scenes. One hand-made NotebookLM overview may be added later as an extra. It is not part of this design.

### Which tools

| Job | Tool | Licence | Why this one |
| --- | --- | --- | --- |
| Compose and render | [HyperFrames](https://github.com/heygen-com/hyperframes) 0.10.x | Apache-2.0 | HTML in, MP4 out, from a CLI. Same input gives the same frames. Ships agent skills for Claude Code. Needs Node 22.19+ and ffmpeg. |
| Voice | Kokoro-82M, through `hyperframes tts` | Apache-2.0 (code and weights) | Runs locally. No account, no API key. |
| Terminal footage | [VHS](https://github.com/charmbracelet/vhs) 2.x | MIT | A `.tape` file scripts the session and writes `.mp4`. The tape is checked in. |
| Browser footage | [Playwright](https://playwright.dev/docs/api/class-screencast) `page.screencast` | Apache-2.0 | Scripted browser sessions. Writes `.mp4` on Chromium (since v1.59). |
| Join, encode, check | ffmpeg | LGPL/GPL | Needed by HyperFrames and VHS anyway. |

How these facts were checked: on 2026-12-23 a research agent fetched each tool's own repo, licence file or docs page and reported what it found. The pages went through a page summarizer, so the quotes are as the summarizer returned them. Before a tool is installed, the builder reads its licence file directly.

Installs need the owner's yes, one by one: `ffmpeg`, `vhs`, Playwright with Chromium, the HyperFrames package (and its Claude Code plugin, if used), and the Kokoro model download.

Skills and artifact types that were considered:

| Option | Verdict | Reason |
| --- | --- | --- |
| HyperFrames skills | Use | See the table above. |
| `video-explainer` skill (MIT, built on HyperFrames) | Borrow ideas, do not use as is | It aims at 60 to 75 seconds and caps at 2 minutes. Its script-to-video flow and its checks are a good model for the overview video. |
| Local `animate` skill | Not the main path | It makes one-file canvas animations with a synthesized score, in fixed art styles. It has no way to place screen footage. It could make the overview video if HyperFrames disappoints. |
| Local `anatomy` skill | Optional, for still figures | It draws interactive isometric SVG figures. One could explain a concept on a concept page. Not needed for the first version. |
| Motion artifact type (claude.ai) | No | It cannot record a voice in this setup, and it lives outside the repo, so `make videos` could not rebuild it. |
| NotebookLM | Extra only | See "How to make the videos". |

Rejected:

- **Remotion.** Its licence is free only for individuals and for companies with up to 3 employees. It says nothing about a personal project of someone employed at a larger company. That is a licence condition, so goal 7 rules it out.
- **Manim.** Strong for maths. This demo needs screen footage and system diagrams, not equations.
- **Motion Canvas.** Its maintenance state is disputed in the sources I found, and it has no agent skill.
- **asciinema.** Its player shows text recordings on a web page. That is useful, but it does not give video to mix with narration. VHS covers the terminal.
- **Piper** as the voice. The active repo is GPL-3.0 and is looking for maintainers. Kokoro is already inside HyperFrames.

### Which site generator

My call, the owner may overrule it: **Astro Starlight** (MIT, 0.43.x).

| Option | For | Against |
| --- | --- | --- |
| Astro Starlight | Built-in steps, tabs, file trees, search, and code blocks with file names and marked lines. These fit a code tutorial. Official GitHub Pages action. Node is already needed for HyperFrames. | Pages live under `site/`, not `docs/`. Pre-1.0. |
| Zensical | Reads Markdown straight from `docs/`. Python toolchain, like the repo. | Version 0.1.7: very young. |
| Material for MkDocs | Mature today. | Its team ended feature work. Fixes stop on 2027-05-05. |

### How the content is organised

[Diátaxis](https://diataxis.fr/): four kinds of page that do not mix.
Lessons (learning by doing), how-to guides (one task), concept pages (understanding), reference (facts to look up).
This is how the site goes from the big rock to the subtle parts: lessons stay short and concrete, and the detail lives in concept and reference pages that lessons link to.

Two ways to order the lessons were weighed:

| Order | For | Against |
| --- | --- | --- |
| By Agno capability, in milestone order | Each milestone already adds one capability, from simple to complex. Tags and verify scripts exist per milestone. | The names "M0 to M8" mean nothing to a learner, so lesson titles use the capability, not the milestone. |
| By module of the demo | Follows the code layout. | Teaches the demo, not Agno. The owner ruled it out. |

## Design

### Three deliveries

Each delivery gets its own implementation plan and ends in a state the owner can review.

1. **Site and written path.** The whole site with all lesson, concept, how-to and reference pages. No videos yet. It has a gate inside: the owner reviews the start page and lesson 1 before the other pages are written. A wrong template would cost eight rewrites.
2. **Video pipeline and pilot.** The pipeline, proven on one lesson (lesson 1). The owner watches the pilot and approves the look and the voice.
3. **The other videos.** The overview video and the other eight lessons.

The written path comes first because each narration script is derived from its lesson page.

### Site structure

```text
Start here
  What Agno gives you          (big picture: the capabilities, the demo as a sample, overview video)
  The whole run in one picture (the path from a ticker to a saved, rated result)
  Set up your machine          (prerequisites, make up, how long it takes)
  How to use this site
Lessons
  0  Agno on local Kubernetes  (M0)
  1  An agent, its tools and its model, served by AgentOS  (M1)
  2  Typed answers from a model (M2)
  3  A team of agents          (M3)
  4  A workflow, and your own data in the prompt  (M4)
  5  Knowledge and recall      (M5)
  6  Control: review, confirmation, guardrails, auth  (M6)
  7  Evals                     (M7)
  8  Learnings                 (M8)
Concepts
  The model inside Agno · The path of a run · Agents and tools · Structured output
  Team modes · Workflows · Knowledge and recall · Human in the loop · Guardrails
  Evals · Tracing · System 1 and System 2 · Why local models
How-to
  Deploy your own agent to the cluster · Switch a model · Compare team modes
  Connect the AgentOS control plane · Turn on auth · Switch feedback mode
  Run on a small machine · Take the demo down
Reference
  Glossary · Decisions (ADRs) · Make targets · Endpoints
  Agno facts we rely on · Map of the sample code · Troubleshooting
```

Rules:

- `docs/GLOSSARY.md` and `docs/adr/` stay where they are, as the single source. The site shows them through a build step. They are not copied by hand.
- `docs/design.md` stays the design record. Concept and reference pages take their facts from it. Where a page restates a fact, it links to the code.
- `README.md` stays the quick start and gains one link to the site.
- Page names use the glossary's terms.
- "Map of the sample code" is one short page: each module with one line on what it is a sample of. It is the only place that lists the modules.

### Lesson template

Every lesson has the same sections, in this order. The rules come from Diátaxis.

1. **What Agno gives you.** The capability in two or three sentences, and the lesson's video. The learner knows the destination before step one.
2. **Before you start.** The lesson before this one, and that `make up` is green.
3. **Run it.** Numbered steps on the local cluster. Each step is one command or one click, followed by "You should see…". Results come early and often.
4. **Follow the path.** The path this run took, read from its trace: which agent ran, what Agno sent to the model, which tools were called, what was stored. This is the teaching moment.
5. **The technique.** How this demo uses the capability, and why. One small sample of code shows the Agno API in use. The lesson does not walk through the module around it.
6. **Use it yourself.** The same pattern without the demo's domain: what to copy, what to change, and the pitfalls found here (from "Agno 3.x facts we rely on" in `docs/design.md`).
7. **Try it.** One or two small changes with a visible effect, for example a different `TEAM_MODE`.
8. **Check.** The milestone's `scripts/verify-mN.sh`.
9. **If it fails.** The failures this capability is known for, taken from the README and `docs/design.md`.
10. **Go deeper.** Links to concept pages, ADRs and the Agno docs.

More rules:

- **Agno first, sample second.** A sentence about the demo's domain (tickers, analysts, scorecards) is there only to make the Agno point visible.
- **The model is a thread through every lesson.** Each "Follow the path" says which model did the work, what reached it (instructions, context, references, learnings, schema) and what came back. The concept page "The model inside Agno" collects this.
- The learner runs everything on `main`. Tags are for reading diffs, not for checking out and deploying. Reason: old tags lack later fixes, such as the Ollama memory settings, so a deploy from a tag can fail for reasons that teach nothing.
- **`main` is ahead of every lesson.** Measured on 2026-12-23: 40 files under `src/` changed between `m1` and `main`. Three rules follow:
  - **Samples show the lesson's tag.** Each sample is labelled "as of `m1`", with a link to the file on `main` when it differs.
  - **Name it and defer it.** When a command on `main` shows something from a later lesson, the step says so in one line and points to that lesson. Examples: in lesson 0, `make up` also deploys the app, which lesson 1 explains. In lesson 3, `make evaluate` runs six Analysts (lesson 5) and answers `status: "paused"` (lesson 6); the step says so and gives the one command that continues.
  - **A lesson may borrow a later command** when `main` needs it to finish the step, such as `make review … D=approve` before `make feedback` in lesson 4. The step gives the command and defers the explanation.
- The same rules hold for footage and narration, so a video never uses a term before its lesson.
- Steps hold almost no explanation. Explanation goes to "Follow the path" and "The technique" (short) and to concept pages (long).
- A lesson shows one way to do a thing. Options go to how-to pages.
- Each step states how long it takes when that is more than a few seconds.
- Model output is shown as a shape ("a Scorecard with three to six dimensions"), with one real sample marked as a sample.

### Lessons

| # | Tag | What Agno provides | Technique in this demo | Path to follow | Main command |
| --- | --- | --- | --- | --- | --- |
| 0 | `m0` | AgentOS as a container; a runtime that needs a model server, a database and a trace receiver | Ollama, Postgres with pgvector and Aspire in one namespace; images through a local registry; models through a pull Job; settings in a ConfigMap; port-forward; no login; telemetry off | From `make up` to four healthy services | `make up`, `make status`, `make ports` |
| 1 | `m1` | `Agent`, toolkits, a model class, AgentOS (API and control plane), tracing | One agent with one tool on a local model; thinking off to save CPU; two trace exports from one provider | Request, AgentOS, agent, model, tool call, model, reply | `make smoke` |
| 2 | `m2` | `output_schema` | A very small model gives typed answers: one question per call, enums enforced by Ollama's grammar, numbers normalised in code; a port so the model can be swapped | Schema to Ollama `format`, then the answer back as a typed object | `make profile T=NVDA` |
| 3 | `m3` | `Team` and its modes, sessions in `PostgresDb` | A Leader delegates; `tool_call_limit` caps it; a tool-free writer agent gives the typed result, because Ollama rejects a schema together with tools | Leader, `delegate_task_to_member`, each member's run, writer | `make evaluate T=NVDA` |
| 4 | `m4` | `Workflow`, `Step` (agent, team or function) | A fixed shell around a free team; instructions as a callable, so our own data enters the prompt on every run | Step by step, then the model span that holds the injected text | `make feedback R=<run_id>` |
| 5 | `m5` | `Knowledge`, `PgVector`, an embedder, filters | `add_knowledge_to_context` without a search tool; a metadata filter per run; upsert by key | Embedding call, vector search, `<references>` in the model's message | `make evaluate T=AMD` |
| 6 | `m6` | `HumanReview`, tool confirmation, `PromptInjectionGuardrail`, `ReasoningTools`, `OS_SECURITY_KEY` | Pause before the save step; continue from another request; what the guardrail sees and does not see | Paused run, stored state, `continue_run` | `make review R=<run_id> D=approve` |
| 7 | `m7` | `AccuracyEval`, `ReliabilityEval`, `PerformanceEval` | Frozen inputs; exact match as the headline with a local judge beside it; confidence against correctness | Eval run, judge call, report, `GET /eval-runs` | `make evals` |
| 8 | `m8` | `LearningMachine` | Recall-only learnings per namespace, compared with our own digest | Search of the namespace, `<relevant_learnings>` in the system message | `make feedback-mode M=learning` |

### Capability map: every part has a lesson

"Each and every part" means every Agno capability, technique and deployment part, not every module. A map makes that checkable.

- The map is one checked-in file. Its entries come from three lists in `docs/design.md`: "What it shows" (the capabilities), "Runtime" (the deployment parts) and "Agno 3.x facts we rely on" (the pitfalls).
- Each entry names the page and section that teaches it.
- `make docs-check` fails when an entry has no page, or points to a page or section that does not exist.
- A row added to one of those three lists without a map entry also fails the check.

### The AgentOS control plane and logins

- **Local deployment needs no login.** The app runs with auth off ([ADR 0007](../../adr/0007-agentos-auth-off-locally.md)). Lesson 0 and every terminal step work without any account.
- **The control plane needs an Agno account.** Lesson 1 connects it. Signing in is a numbered step of that lesson, with what the learner should see after it. Later lessons use the control plane where it shows the capability best: chat, the Traces view, the tool confirmation in lesson 6.
- **Every lesson can still be finished from the terminal.** The verify scripts already work that way, so the terminal steps come first and the control plane steps follow.
- Lesson 6 also teaches the app's own auth (`OS_SECURITY_KEY`), which is a different thing from the Agno account. The lesson says so.

### Who does what

- **The building agent** writes the pages, runs every lesson command on the local cluster, and runs captures and renders. It works in a session the owner started, as in M0 to M8. The plan marks each task that needs the cluster, so it can wait for a quiet machine. When a run fails twice for a machine reason (OOM kill, timeout), the agent stops and reports. It does not retry in a loop.
- **A reviewer agent** that did not write the page does the fact-check pass. For this design, that pass counts as "checked".
- **The owner** decides at these gates: each install; the start page and lesson 1; the pilot video (look and voice); the sign-in to os.agno.com for footage; each publishing action (push tags, turn on Pages, upload videos); and any run of `make nuke`.

### Accuracy rules

- **Eval results are shown as they are.** `make evals` can print a failed check: on 2026-12-22 the team check failed because the Leader did not pass the Trend Window on (`docs/design.md`, "Evals"). Lesson 7 shows the report it gets and explains what the eval found. No fix lands first: finding such a failure is the point of an eval.
- **Samples.** A code sample on the site quotes a file at a tag. A check script fails when a sample no longer matches that file at that tag. Tags do not move, so a passing sample stays correct.
- **Commands.** Every command in a lesson is run against the cluster, on `main`, before the lesson counts as done. The lesson records the date of that run.
- **Model.** The lessons use the System 2 model that `main` deploys (today `qwen3:0.6b`). Times and sample outputs are measured again on it. If a milestone's verify script does not pass on that model, the work stops and the owner decides.
- **Version.** The agno version (3.3.4) is stated once, in one place the pages read from.
- **Fact check.** Each page and each narration script gets one review pass that compares every Agno claim with the code and `docs/design.md`. A claim with no source is removed.
- **Links.** A link check runs in the site build.

### Video pipeline

Capture and render are separate stages. Capture needs the cluster and gives different footage each time. Render needs only files and gives the same video each time.

```text
lesson page
    │ derive
    ▼
script.md ──► voice (Kokoro) ──► audio per scene ─┐
    │                                             │
    ├──► terminal takes (VHS tapes)  ─┐           ▼
    ├──► browser takes (Playwright)  ─┼──► compose (HyperFrames) ──► render ──► check ──► publish
    └──► concept scenes (HTML)       ─┘
         └────── capture: needs the cluster ──────┘   └──── render: files only ────┘
```

1. **Script.** `videos/<lesson>/script.md` lists the scenes. Each scene has its narration text, its kind (concept, terminal, browser, code) and the take or drawing it uses. It is written from the lesson page and reviewed before any capture or render.
2. **Capture.** VHS tapes record the terminal. Playwright scripts record the browser: the Aspire dashboard, the demo's own pages (`/review/<run_id>`, `/feedback/<run_id>`) and the AgentOS control plane. Raw takes go to a git-ignored folder. A take is kept and reused until its tape or script changes.
   - **No personal details in a take.** Terminal takes use a fixed prompt and a neutral working folder, so no user name, home path, host name or git identity shows. Browser takes use a browser profile made for capture. For the control plane, the owner signs in once in that profile; account details (name, email, avatar) are masked in the composition, and a person checks each control-plane take before it is published.
   - **Browser format.** Playwright's `.mp4` is AV1. If `page.screencast` gives trouble, the fallback is `recordVideo` (WebM). Either way the final video is encoded as H.264 so every browser plays it.
3. **Voice.** `hyperframes tts` reads each scene's narration with one fixed Kokoro voice.
4. **Compose.** One HyperFrames composition per video places title cards, concept scenes, takes and code highlights on a timeline. The narration's length sets each scene's length. Waiting time inside a take is cut and marked with a short "3 minutes later" card.
5. **Render.** One command per video writes the MP4 and a WebVTT caption file made from the narration text.
6. **Check.** A script measures: length within the limit, audio present, no long silence, captions cover the narration, file size under budget. Then a person watches it.
7. **Publish.** MP4 and caption files go to a GitHub Release. The Pages build downloads them into the site. Each upload needs the owner's yes.

### Video rules

These come from Guo, Kim and Rubin's edX study and from Mayer's multimedia principles.

- **Same shape as the lesson.** What Agno gives you, the run, the path, the technique. A video does not tour a module.
- **Length.** Aim for 6 minutes. Never more than 9. The overview video is 2 to 3 minutes.
- **One idea per scene.** A scene that needs two ideas becomes two scenes.
- **Signal.** The thing being talked about is highlighted on screen at that moment.
- **Voice with pictures.** The narration explains; the screen shows. No paragraphs of on-screen text that repeat the voice.
- **Captions** are a separate track that the viewer can turn on.
- **Names first.** A video uses a term only after the start page or an earlier video introduced it.
- **No music under narration.**
- **Model output.** The narration says what kind of answer appears, not its words.

### Videos

| Video | Kind of scenes | Target |
| --- | --- | --- |
| Overview: what Agno gives you, and the whole run in one picture | concept only | 2 to 3 min |
| Lessons 0 to 8, one each | concept, terminal, browser, code | about 6 min each |

### Pilot

The pipeline is built on lesson 1 only, and the owner reviews that video before any other is made.
The pilot must prove what the tool check could not confirm:

1. Kokoro runs on this Mac, and the voice is good enough.
2. HyperFrames can place recorded takes on its timeline. If it cannot, the fallback is to render concept scenes with HyperFrames and join them to the takes with ffmpeg.
3. Playwright records the Aspire dashboard through a port-forward, and the control plane in a signed-in profile.
4. Two renders from the same files give the same video.
5. A 6-minute video fits the size budget: 60 MB per video, 600 MB for all. If it does not fit, the fallback is to host videos on YouTube, which needs the owner's account and approval.

The owner picks the voice from two or three samples and reacts to the look at this gate.

### Layout and commands

```text
site/                          Starlight project (lessons, concepts, how-to, reference)
videos/
  README.md                    how to capture and render
  <lesson>/script.md           scenes and narration
  <lesson>/takes/              VHS tapes and Playwright scripts
  <lesson>/composition/        HyperFrames HTML
  .takes/  out/                raw takes and rendered files: git-ignored
scripts/check-docs.sh          sample check and capability map check
.github/workflows/site.yml     build and deploy the site to GitHub Pages
```

New `make` targets. Like the existing ones, the capture target refuses any kube context except `docker-desktop`.

| Target | What it does |
| --- | --- |
| `make docs` | Build the site. |
| `make docs-dev` | Serve the site locally. |
| `make docs-check` | Sample check, capability map check and link check. |
| `make video-takes L=m1` | Capture the takes of one lesson. Needs the cluster. |
| `make videos L=m1` | Voice, compose and render one video. Files only. |
| `make videos-check L=m1` | Measure one rendered video. |

### Done when

#### Delivery 1

- `make docs` and `make docs-check` pass. That includes the capability map: no capability, deployment part or pitfall without a page.
- Every lesson's commands ran on the cluster, on `main`, and the lesson records the date.
- The setup page states the platform the lessons were tested on: macOS on Apple silicon, Docker Desktop Kubernetes.
- One clean-checkout run of "Set up your machine" and lesson 0 passed: a fresh clone, `make nuke`, then `make up`. It deletes the models and all data, so it runs only at a time the owner chooses and with the owner's yes.
- `make check` still passes.
- The Pages workflow is green, once the owner has turned Pages on.

#### Delivery 2

- `make videos L=m1` renders the pilot twice with the same result.
- `make videos-check L=m1` passes.
- The owner approved the pilot.

#### Delivery 3

- All ten videos pass the check and are embedded in their pages with captions.

## Left to the builder

- Starlight settings, theme and sidebar details.
- How the build step brings `docs/GLOSSARY.md` and `docs/adr/` into the site.
- The exact format of `script.md` and of the capability map.
- Which link checker to use.
- The look of the videos (colours, type, drawing style), proposed in the pilot.
- How takes are cached and when one counts as stale.
- How account details are masked in control-plane takes.
- Encoding settings that meet the size budget.

## Calls I made

The owner did not decide these. Each can be changed at review.

1. The reader is a Python developer new to Agno, with Docker basics. English only.
2. Astro Starlight as the site generator.
3. The learner runs on `main`; tags are for reading diffs. What `main` shows from a later lesson is named and deferred. This call shapes every lesson. The other ways were: deploy each tag in turn (true step by step, but old tags lack later fixes), or switch later features off (needs code changes).
4. Lessons follow the milestones in order, one Agno capability each, with titles that name the capability.
5. The lessons use the model that `main` deploys (`qwen3:0.6b` today), and times are measured again on it. The other way was to start every lesson from `qwen3:1.7b`.
6. One real clean-checkout test with `make nuke`, at a time the owner chooses.
7. The control plane is a main step from lesson 1 on, with the sign-in as a tutorial step, and it appears in the videos with account details masked. Every lesson can still be finished from the terminal.
8. Videos live in a GitHub Release and are pulled into the Pages build. YouTube is the fallback.
9. The pilot is lesson 1.
10. No music under narration.
11. One design, three deliveries, three plans.
12. The building agent runs the cluster commands; a reviewer agent's fact check counts as "checked".
13. Lesson 7 shows a failed eval check as it is.
14. A capability map, not a file list, decides what "each and every part" means.

## Risks

- **Kokoro on a Mac CPU** is not confirmed. The pilot settles it.
- **HyperFrames with recorded takes** is not confirmed. The pilot settles it; ffmpeg is the fallback.
- **The control plane is a hosted page.** Agno can change it or its sign-in at any time, and a lesson step or a take then goes stale. The terminal steps do not depend on it.
- **A busy machine** breaks captures. Capture is its own stage for that reason, and takes are reused.
- **The small model.** `qwen3:0.6b` may not show a capability reliably, for example delegation in lesson 3. The accuracy rule "Model" makes the work stop there.
- **Starlight and HyperFrames are pre-1.0.** Versions are pinned.
- **Drift.** Lessons run on `main`, samples quote tags. If `main` moves far from `m8`, a lesson can describe old code. The sample check does not catch this. A new milestone means a new tag and a lesson review.

## Found on the way

- `README.md` line 19 says `make verify` runs "the M0 and M1 checks". The targets table says M0 to M8. Delivery 1 fixes the line.

## Sources

Read on 2026-12-23.

- Diátaxis, tutorials: <https://diataxis.fr/tutorials/>
- Guo, Kim, Rubin (2014), edX video engagement: <https://pg.ucsd.edu/publications/edX-MOOC-video-production-and-engagement_LAS-2014.txt>
- Mayer's principles, University of Washington summary: <https://sites.uw.edu/somlearningtech/principles-for-teaching-with-multimedia/>
- Agno, connect the control plane: <https://docs.agno.com/agent-os/connect-your-os>
- HyperFrames: <https://github.com/heygen-com/hyperframes>, CLI: <https://hyperframes.heygen.com/packages/cli>
- Kokoro: <https://huggingface.co/hexgrad/Kokoro-82M>
- VHS: <https://github.com/charmbracelet/vhs>
- Playwright screencast: <https://playwright.dev/docs/api/class-screencast>
- Remotion licence: <https://www.remotion.dev/docs/license/faq.md>
- NotebookLM video overviews: <https://support.google.com/notebooklm/answer/16454555?hl=en>
- notebooklm-py: <https://github.com/teng-lin/notebooklm-py>
- Starlight: <https://github.com/withastro/starlight>, Pages deploy: <https://docs.astro.build/en/guides/deploy/github/>
- Zensical: <https://zensical.org/compatibility/>
- Material for MkDocs, end of feature work: <https://squidfunk.github.io/mkdocs-material/blog/2025/11/05/zensical/>
- GitHub limits: <https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits>, <https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases>
