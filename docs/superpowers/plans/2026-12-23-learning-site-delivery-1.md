# Learning Site, Delivery 1 (Site and Written Path) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Starlight site in `site/` that teaches Agno through this demo: start pages, nine lessons, concept, how-to and reference pages, all passing `make docs-check`.

**Architecture:** An Astro Starlight project lives in `site/`. Hand-written pages are `.mdx` files in `site/src/content/docs/`. Glossary and ADR pages are generated from `docs/` before every build, so `docs/` stays the single source. Small TypeScript scripts, run by Node directly, prove three things: a code sample equals the code at its tag, every Agno capability has a page, and every lesson has the agreed shape. A Starlight plugin fails the build on a broken link.

**Tech Stack:** Node `^22.23.4 || >=24.2.0` (26 here): `astro` 7.5.3 needs 22.23.4, and the scripts use `import.meta.main`, which Node 23 and Node 24.0 to 24.1 lack, Astro, `@astrojs/starlight` 0.43.x, `starlight-links-validator`, `zod`, TypeScript run through Node's type stripping, `node:test`, bash, make, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-23-learning-site-design.md`. This plan covers its delivery 1 only. Deliveries 2 and 3 (videos) get their own plans.

## Global Constraints

- **The subject is Agno, not the demo.** A lesson teaches what Agno provides, how to use it, the path of a run and the technique. The demo's modules are samples. No page walks through a module.
- **Writing:** English, CEFR B2. Short sentences, plain words. Page text uses the terms of `docs/GLOSSARY.md`.
- **No change under `src/`, `deploy/` or `tests/`.** A bug found while writing a lesson is reported, not fixed here.
- **The learner runs on `main`.** Tags `m0` to `m8` are for reading diffs and for samples.
- **Name it and defer it.** When a command shows something from a later lesson, the step says so in one line and links that lesson.
- **Model output is shown as a shape**, with at most one real output marked "sample output".
- **Every Agno claim has a source:** this repo's code, `docs/design.md`, or docs.agno.com for agno 3.3.4. A claim with no source is removed.
- **The agno version is never typed into a page.** Pages read it from `site/src/facts.ts`.
- **Internal links** are absolute, start with `/agno-playground/` and end with `/`. External links are checked by hand with `curl -sIL` when written.
- **Dependencies are pinned to exact versions** (`save-exact`). Before a package is added, read its licence on its own repo: MIT, Apache-2.0, ISC or BSD only.
- **Type safety:** TypeScript `strict`, `noUncheckedIndexedAccess`, `erasableSyntaxOnly`. No `any`, no `as` casts, no `// @ts-ignore`. JSON is parsed through a `zod` schema.
- **Cluster work:** every script and make target refuses any kube context but `docker-desktop` and any namespace but `agno-demo`. Run cluster steps when the machine is quiet. If a run fails twice for a machine reason (OOM kill, timeout), stop and report. Do not loop.
- **Model:** lessons use the System 2 model that `deploy/base/app.yaml` deploys (`qwen3:0.6b` today). If a lesson's verify script does not pass on it, stop and ask the owner.
- **Owner gates:** the review after Task 7; any `make nuke` (the owner runs it: it prompts); pushing a branch or tags; turning on GitHub Pages. Approval of this plan does not cover them.
- **Installs:** approval of this plan covers the site's npm packages, installed into `site/node_modules` only: `astro`, `@astrojs/starlight` and what the Starlight scaffold adds, `starlight-links-validator`, `zod`, `typescript`, `@types/node`, `@astrojs/check`. Any other install needs the owner's yes first.
- **Astro telemetry stays off.** Every npm script in `site/package.json` that runs the `astro` CLI starts with `ASTRO_TELEMETRY_DISABLED=1 `. The repo keeps telemetry off on purpose (README "Telemetry").
- **No linter is added** for the site. `astro check` and `tsc --noEmit` are the gate there. `make check` must stay green.
- **No video elements yet.** Delivery 3 adds them.

## Review Focus

1. **A sample's tag is missing locally** (a clone without tags). Expected: `tag m1 not found: run "git fetch --tags"` and exit 1, not a stack trace. Pinned by `readAtTag reports a missing tag` (Task 3).
2. **A heading in `docs/design.md` is renamed**, so a list is found empty and the map check passes with nothing to check. Expected: `list "capabilities" not found in docs/design.md`, exit 1. Pinned by `designItems fails on a missing list` (Task 4).
3. **A sample is indented differently in the page than in the file.** Expected: equal when only the common indentation differs; a problem when any other character differs. Pinned by `checkSample ignores common indentation` and `checkSample reports a changed line` (Task 3).
4. **A page links to a page that does not exist, or uses a relative link.** Expected: the build fails. Pinned by the deliberate broken link in Task 1, Step 8.
5. **`docs/GLOSSARY.md` or an ADR gains a relative link**, which would break on the site. Expected: the sync stops with `relative link '<target>' is not supported in synced pages`. Pinned by `a relative link in a source fails loudly` (Task 2).

## File Structure

```text
site/
  package.json, package-lock.json, .npmrc, astro.config.mjs, tsconfig.json
  capability-map.json                  the map: design.md item -> page and section
  scripts/
    tsconfig.json
    sync-reference.ts (+ .test.ts)     docs/GLOSSARY.md and docs/adr/ -> reference pages
    check-samples.ts  (+ .test.ts)     a sample equals the file at its tag
    check-map.ts      (+ .test.ts)     capability map rules
    check-pages.ts    (+ .test.ts)     lesson shape, stubs, Tested line
    facts.test.ts                      tests of src/facts.ts
  src/
    content.config.ts                  from the scaffold, unchanged
    facts.ts                           agnoVersion, read from ../pyproject.toml
    components/Tested.astro            "Tested on <date> with agno <version> and <model>."
    content/docs/                      the pages (see "Pages")
scripts/check-docs.sh                  PASS/FAIL runner, same style as scripts/verify-m1.sh
.github/workflows/site.yml             build and deploy to GitHub Pages
Makefile                               targets docs, docs-dev, docs-check
```

Generated and git-ignored: `site/node_modules/`, `site/dist/`, `site/.astro/`, `site/src/content/docs/reference/glossary.md`, `site/src/content/docs/reference/decisions/`.

## Pages

Every hand-written page is `.mdx`. Path is under `site/src/content/docs/`. The slug is the path without `.mdx`.

| Group | File | Title |
| --- | --- | --- |
| root | `index.mdx` | Learn Agno by running it |
| Start here | `start/what-agno-gives-you.mdx` | What Agno gives you |
| | `start/the-whole-run.mdx` | The whole run in one picture |
| | `start/setup.mdx` | Set up your machine |
| | `start/how-to-use-this-site.mdx` | How to use this site |
| Lessons | `lessons/0-local-kubernetes.mdx` | Agno on local Kubernetes |
| | `lessons/1-agent.mdx` | An agent, its tools and its model |
| | `lessons/2-typed-answers.mdx` | Typed answers from a model |
| | `lessons/3-team.mdx` | A team of agents |
| | `lessons/4-workflow.mdx` | A workflow, and your own data in the prompt |
| | `lessons/5-knowledge.mdx` | Knowledge and recall |
| | `lessons/6-control.mdx` | Control: review, confirmation, guardrails, auth |
| | `lessons/7-evals.mdx` | Evals |
| | `lessons/8-learnings.mdx` | Learnings |
| Concepts | `concepts/the-model.mdx` | The model inside Agno |
| | `concepts/path-of-a-run.mdx` | The path of a run |
| | `concepts/agents-and-tools.mdx` | Agents and tools |
| | `concepts/structured-output.mdx` | Structured output |
| | `concepts/team-modes.mdx` | Team modes |
| | `concepts/workflows.mdx` | Workflows |
| | `concepts/knowledge-and-recall.mdx` | Knowledge and recall |
| | `concepts/human-in-the-loop.mdx` | Human in the loop |
| | `concepts/guardrails.mdx` | Guardrails |
| | `concepts/evals.mdx` | Evals |
| | `concepts/tracing.mdx` | Tracing |
| | `concepts/system-1-and-2.mdx` | System 1 and System 2 |
| | `concepts/why-local-models.mdx` | Why local models |
| How-to | `how-to/deploy-your-own-agent.mdx` | Deploy your own agent to the cluster |
| | `how-to/switch-a-model.mdx` | Switch a model |
| | `how-to/compare-team-modes.mdx` | Compare team modes |
| | `how-to/connect-the-control-plane.mdx` | Connect the AgentOS control plane |
| | `how-to/turn-on-auth.mdx` | Turn on auth |
| | `how-to/switch-feedback-mode.mdx` | Switch feedback mode |
| | `how-to/run-on-a-small-machine.mdx` | Run on a small machine |
| | `how-to/take-the-demo-down.mdx` | Take the demo down |
| Reference | `reference/glossary.md` (generated) | Glossary |
| | `reference/decisions/<NNNN-slug>.md` (generated) | ADR NNNN: … |
| | `reference/make-targets.mdx` | Make targets |
| | `reference/endpoints.mdx` | Endpoints |
| | `reference/agno-facts.mdx` | Agno facts we rely on |
| | `reference/sample-code-map.mdx` | Map of the sample code |
| | `reference/troubleshooting.mdx` | Troubleshooting |

## Lesson Template

Every lesson has these `##` headings, in this order, spelled exactly:

`What Agno gives you` · `Before you start` · `Run it` · `Follow the path` · `The technique` · `Use it yourself` · `Try it` · `Check` · `If it fails` · `Go deeper`

- **What Agno gives you:** two or three sentences on the capability, with one link to its page on docs.agno.com.
- **Before you start:** the lesson before this one, and that `make up` is green.
- **Run it:** a `<Steps>` list. Each step is one command or one click, then "You should see…". State the time when it is more than a few seconds.
- **Follow the path:** the run, read from its trace in Aspire (`http://localhost:18888`): which agent ran, which model, what Agno sent to it, which tools were called, what was stored.
- **The technique:** how this demo uses the capability and why. At most two samples, each at most 30 lines.
- **Use it yourself:** the pattern without the demo's domain, and the pitfalls (from "Agno 3.x facts we rely on").
- **Try it:** one or two small changes with a visible effect.
- **Check:** the lesson's verify script, then `<Tested date="YYYY-MM-DD" model="<deployed System 2 model>" />`.
- **If it fails:** the known failures, from the README and `docs/design.md`.
- **Go deeper:** links to concept pages, ADRs and the Agno docs.

A sample is a fenced code block with a marker line directly above it and a fixed title:

````mdx
{/* sample: m1:src/agno_demo/analysts/market.py#L23-L33 */}
```python title="src/agno_demo/analysts/market.py (as of m1)"
def build_market_analyst(settings: Settings, db: BaseDb | None) -> Agent:
    ...
```
````

The code under the marker is lines 23 to 33 of that file at tag `m1`, copied exactly. When the file differs on `main`, one sentence after the sample names the later lessons that changed it and links the file on `main`.

## Lesson Data

Sources for every lesson: the matching sections of `docs/design.md`, the matching README section, the milestone's plan in `docs/superpowers/plans/`, and the code at the lesson's tag.

| # | Tag | Run it | Follow the path | Samples (file at the tag, construct) | Check |
| --- | --- | --- | --- | --- | --- |
| 0 | `m0` | `make up`, `make status`, `make ports`, open Aspire, `ollama list` in the pod | From `make up` to four healthy services; how an image and a model reach the cluster | `deploy/base/ollama-pull-job.yaml` (the Job), `deploy/base/kustomization.yaml` | `scripts/verify-m0.sh all` |
| 1 | `m1` | `make smoke`; then the control plane: sign in at os.agno.com, add `http://localhost:7777`, ask the Market Analyst | Request, AgentOS, `Market_Analyst.run`, `Ollama.invoke`, tool call, second `Ollama.invoke`, reply | `analysts/market.py` (`build_market_analyst`), `app.py` (`build_app`) | `scripts/verify-m1.sh all` |
| 2 | `m2` | `make profile T=NVDA` | One `Classifier.run` per question; the schema as Ollama `format`; the typed answer back | `decision/gemma.py` (`choice_schema` and the agent in `GemmaDecisionModel`), `decision/port.py` (`DecisionModel`) | `scripts/verify-m2.sh all` |
| 3 | `m3` | `make evaluate T=NVDA`, then the borrowed `make review R=<run_id> D=approve` | `Evaluation_Team.run`, each `delegate_task_to_member`, each `<Name>_Analyst.run`, the writer; `members_called` | `team.py` (`build_team`), `scorecard.py` (`write_scorecard`) | `scripts/verify-m3.sh all` |
| 4 | `m4` | `make feedback R=<run_id>`, rate, `make evaluate T=NVDA` again | The `classify`, `evaluate`, `store` steps; the `Ollama.invoke` span whose input holds `Feedback Digest (market): …` | `workflow.py` (`build_workflow`, the `Step` list), `analysts/common.py` (`analyst_instructions`) | `scripts/verify-m4.sh all` |
| 5 | `m5` | Rate an NVDA run, then `make evaluate T=AMD` | Embedding call, vector search, the `<references>` block in the Analyst's message | `recall.py` (`build_recall`), one Analyst's `knowledge=` arguments | `scripts/verify-m5.sh all` |
| 6 | `m6` | `make evaluate T=NVDA` (paused), `make review R=<run_id> D=reject`, then approve another; Guarded Analyst in the control plane; `make auth-on`, `make auth-off` | The paused run in the database, `continue_run`, the resumed step's own trace; where the guardrail stops a run | `workflow.py` (the `HumanReview` step), `analysts/guarded.py` (`build_guarded_analyst`) | `scripts/verify-m6.sh all` |
| 7 | `m7` | `make evals`, then `GET /eval-runs` | An eval run, the judge call, the report | `evals/classifier.py` (`build_accuracy_eval`), `evals/team_check.py` (`build_reliability_eval`) | `scripts/verify-m7.sh all` |
| 8 | `m8` | `make feedback-mode M=learning`, `make evaluate T=NVDA`, `make feedback-mode M=digest` | The namespace search; `<relevant_learnings>` in the system message, against the digest line of lesson 4 | `learning.py` (`RecallOnlyLearnings`, `feedback_learning`) | `scripts/verify-m8.sh all` |

Sample paths in rows 1 to 8 are under `src/agno_demo/`.

More data per lesson:

- **0:** No login anywhere. Explain: the five runtime parts, the local registry (`localhost:5001`), the model pull Job and `deploy/base/models.env`, settings in the ConfigMap, `make ports`, `AGNO_TELEMETRY=false`. Defer: the `app` deployment to lesson 1. Try it: `make logs C=ollama-pull`; `make down` then `make up` (data stays).
- **1:** The control plane sign-in is a numbered step, with what the learner sees after it. The terminal steps come first. Explain the model thread here for the first time: `system2_model`, thinking off, what `Ollama.invoke` receives. Also: two trace exports from one provider (ADR 0005). Try it: another ticker; find the tool's arguments in the trace.
- **2:** One question per call; enums enforced, numeric bounds not; numbers normalised in code. Try it: `make profile T=JNJ` and compare the sector and the confidence.
- **3:** Name and defer: six Analysts (lesson 5), the pause (lesson 6), the workflow (lesson 4). Why a tool-free writer: Ollama rejects a schema together with tools. `tool_call_limit`. Try it: set `TEAM_MODE` to `tasks` in `deploy/base/app.yaml`, `make up`, compare the trace; warn that `broadcast` passes the 600 s timeout on CPU.
- **4:** Instructions as a callable. A failed step does not stop a workflow in agno, so the steps return `StepOutput(success=False, stop=True)`. Try it: add a note, run again, find it in the prompt.
- **5:** `add_knowledge_to_context` with no search tool; the sector filter; upsert by key. Try it: evaluate a company of another sector and see no notes.
- **6:** Three kinds of control, kept apart: workflow review, agent tool confirmation, guardrail. The app's `OS_SECURITY_KEY` is not the Agno account: say so. Terminal path for the Guarded Analyst: `scripts/verify-m6.sh confirm`, and one `scripts/app-curl.sh` call that sends an injection prompt to `/agents/guarded-analyst/runs`. Try it: reject a run and see that nothing is saved; `make auth-on` and see a browser form get 401.
- **7:** An Eval is not an Evaluation (glossary). Show the report as it prints, including a failed check. Try it: read `GET /eval-runs`.
- **8:** The comparison table "Feedback Digest (M4) against Learnings (M8)" from `docs/design.md`. Try it: switch modes and compare the two places in the prompt.

## Capability Map Data

`site/capability-map.json` is an array of `{ "list": "capabilities" | "runtime" | "facts", "match": string, "page": string, "section": string }`.

- `match` is a substring that occurs in exactly one item of its list.
- `page` is a slug from "Pages". `section` is the text of a `##` or `###` heading on that page.

Where each item is taught:

| List in `docs/design.md` | Item | Page |
| --- | --- | --- |
| "What it shows" | Agent + toolkits; AgentOS | `lessons/1-agent` |
| | Structured output | `lessons/2-typed-answers` |
| | Team; Session storage | `lessons/3-team` |
| | Workflow; Context injection from our own data | `lessons/4-workflow` |
| | Knowledge + PgVector | `lessons/5-knowledge` |
| | Human-in-the-loop; Guardrails, pre/post hooks, reasoning tools | `lessons/6-control` |
| | Evals | `lessons/7-evals` |
| | `LearningMachine` | `lessons/8-learnings` |
| "Runtime (all in Kubernetes)" | `ollama`, `ollama-pull` Job, `postgres`, `aspire-dashboard`, `app` | `lessons/0-local-kubernetes` |
| "Agno 3.x facts we rely on" | Ollama's `thinking` field | `lessons/1-agent` |
| | `output_schema=` with Ollama | `lessons/2-typed-answers` |
| | `Team(mode=…)` | `lessons/3-team` |
| | `Workflow(...)` keyword args; an exception in a step; `Step.max_retries`; the AgentOS workflow endpoint; `workflow.run(…, run_id=…)` | `lessons/4-workflow` |
| | `Knowledge.insert()` | `lessons/5-knowledge` |
| | Workflow HITL; Agent HITL; a paused workflow run; the resumed store step; `PromptInjectionGuardrail`; `OS_SECURITY_KEY` | `lessons/6-control` |
| | `AccuracyEval`'s judge; eval `telemetry`; the judge Agent; `ReliabilityEval`; `PerformanceEval` | `lessons/7-evals` |
| | `DuckDuckGoTools`; "Culture" | `reference/agno-facts` |

---

### Task 1: Scaffold the site

**Files:**

- Create: `site/` (scaffold), `site/.npmrc`, every `.mdx` in "Pages" as a stub
- Modify: `site/astro.config.mjs`, `site/package.json`, `.gitignore`, `Makefile`

**Interfaces:**

- Produces: `make docs` (builds `site/dist/`), `make docs-dev`; the stub marker text `This page is not written yet.`; npm scripts `build` and `dev`.

- [ ] **Step 1: Scaffold**

Run from the repo root: `npm create astro@latest -- site --template starlight --install --no-git --yes --skip-houston`
Expected: `site/package.json` lists `astro` and `@astrojs/starlight`. If the wizard still asks: directory `site`, install yes, git no.

- [ ] **Step 2: Pin versions**

Create `site/.npmrc` with `save-exact=true`. In `site/package.json` replace each version range with the exact installed version (`npm ls --depth=0`), and add `"engines": { "node": "^22.23.4 || >=24.2.0" }` (`astro` 7.5.3 needs 22.23.4; the scripts need `import.meta.main`). In `site/tsconfig.json` add `"compilerOptions": { "noUncheckedIndexedAccess": true, "erasableSyntaxOnly": true }`. Then, in `site/`: `npm install --save-dev starlight-links-validator zod typescript @types/node @astrojs/check`.
Expected: no `^` or `~` in `site/package.json`.

- [ ] **Step 3: Write `site/astro.config.mjs`**

```js
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import starlightLinksValidator from 'starlight-links-validator';

export default defineConfig({
  site: 'https://bnayae.github.io',
  base: '/agno-playground',
  integrations: [
    starlight({
      title: 'Agno Playground',
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/bnayae/agno-playground' }],
      plugins: [starlightLinksValidator()],
      sidebar: [
        { label: 'Start here', items: ['start/what-agno-gives-you', 'start/the-whole-run', 'start/setup', 'start/how-to-use-this-site'] },
        { label: 'Lessons', items: [{ autogenerate: { directory: 'lessons' } }] },
        { label: 'Concepts', items: ['concepts/the-model', 'concepts/path-of-a-run', 'concepts/agents-and-tools', 'concepts/structured-output', 'concepts/team-modes', 'concepts/workflows', 'concepts/knowledge-and-recall', 'concepts/human-in-the-loop', 'concepts/guardrails', 'concepts/evals', 'concepts/tracing', 'concepts/system-1-and-2', 'concepts/why-local-models'] },
        { label: 'How-to', items: ['how-to/deploy-your-own-agent', 'how-to/switch-a-model', 'how-to/compare-team-modes', 'how-to/connect-the-control-plane', 'how-to/turn-on-auth', 'how-to/switch-feedback-mode', 'how-to/run-on-a-small-machine', 'how-to/take-the-demo-down'] },
        { label: 'Reference', items: ['reference/make-targets', 'reference/endpoints', 'reference/agno-facts', 'reference/sample-code-map', 'reference/troubleshooting'] },
      ],
    }),
  ],
});
```

- [ ] **Step 4: Create the stub pages**

Delete the scaffold's example pages. For each hand-written page in "Pages", create the file with frontmatter `title` (from the table) and `description` (one sentence), and this body:

```mdx
:::caution
This page is not written yet.
:::
```

`index.mdx` keeps the scaffold's `template: splash` and gets one hero action: text `Start here`, link `/agno-playground/start/what-agno-gives-you/`. Lesson file names already sort in order, so they need no `sidebar.order`.

- [ ] **Step 5: Ignore generated files**

Append to `.gitignore`: `site/node_modules/`, `site/dist/`, `site/.astro/`, `site/src/content/docs/reference/glossary.md`, `site/src/content/docs/reference/decisions/`.

- [ ] **Step 6: Add make targets**

Add `docs docs-dev docs-check` to `.PHONY`, and:

```make
docs: ## Build the learning site into site/dist
	@cd site && { test -d node_modules || npm ci; } && npm run build

docs-dev: ## Serve the learning site locally (Ctrl-C stops)
	@cd site && { test -d node_modules || npm ci; } && npm run dev
```

- [ ] **Step 7: Build**

Run: `make docs`
Expected: exit 0, `site/dist/index.html` exists, the build log reports at least 40 pages.

- [ ] **Step 8: Prove that a broken link fails the build**

Add `[bad](/agno-playground/nope/)` to `index.mdx`. Run `make docs`. Expected: non-zero exit and a message that names the invalid link. Replace it with the relative link `[rel](./start/setup/)`. Run `make docs`. Expected: non-zero exit. Remove the line. Run `make docs`. Expected: exit 0.
If either bad link does not fail the build, stop and report: Review Focus 4 depends on it.

- [ ] **Step 9: Prove the sample marker syntax**

Create a throwaway page `site/src/content/docs/start/marker-test.mdx` with a title and this body:

````mdx
{/* sample: m1:README.md#L1-L1 */}
```md title="README.md (as of m1)"
# Agno Playground
```
````

Run `make docs`. Expected: exit 0, and `site/dist/start/marker-test/index.html` holds the code block with its title and does not hold the text `sample:`. Delete the page and run `make docs` again.
If the build fails or the marker shows on the page, stop and report: Task 3 and every lesson depend on this syntax.

- [ ] **Step 10: Commit**

```bash
git add site .gitignore Makefile
git commit -m "build: scaffold the learning site with Starlight"
```

### Task 2: Glossary and ADR pages from `docs/`

**Files:**

- Create: `site/scripts/sync-reference.ts`, `site/scripts/sync-reference.test.ts`, `site/scripts/tsconfig.json`
- Modify: `site/package.json` (scripts), `site/astro.config.mjs` (sidebar)

**Interfaces:**

- Produces:
  - `glossaryPage(source: string): string`
  - `adrPage(fileName: string, source: string): { slug: string; content: string }`
  - npm scripts: `sync` (`node scripts/sync-reference.ts`), `prebuild` and `predev` (both run `sync`), `test` (`node --test "scripts/*.test.ts"`), `typecheck` (`ASTRO_TELEMETRY_DISABLED=1 astro check && tsc --noEmit -p scripts`).
  - Generated pages: `reference/glossary`, `reference/decisions/<NNNN-slug>`.

- [ ] **Step 1: Write the failing tests** in `site/scripts/sync-reference.test.ts`

```ts
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { adrPage, glossaryPage } from './sync-reference.ts';

test('glossaryPage adds frontmatter and drops the H1', () => {
  const page = glossaryPage('# Company Evaluation\n\nIntro.\n\n## Thinking styles\n');
  assert.ok(page.startsWith('---\ntitle: "Glossary"\n'));
  assert.ok(!page.includes('# Company Evaluation'));
  assert.ok(page.includes('Intro.\n\n## Thinking styles\n'));
});

test('adrPage builds slug, title and order from the file name', () => {
  const { slug, content } = adrPage(
    '0003-team-inside-workflow.md',
    '# A non-deterministic Team inside a deterministic Workflow\n\nBody.\n',
  );
  assert.equal(slug, '0003-team-inside-workflow');
  assert.ok(content.startsWith('---\ntitle: "ADR 0003: A non-deterministic Team inside a deterministic Workflow"\n'));
  assert.ok(content.includes('sidebar:\n  order: 3\n'));
  assert.ok(content.endsWith('Body.\n'));
});

test('a relative link in a source fails loudly', () => {
  assert.throws(
    () => adrPage('0001-x.md', '# T\n\nSee [design](../design.md).\n'),
    /0001-x\.md: relative link '\.\.\/design\.md' is not supported in synced pages/,
  );
});

test('an https link is kept', () => {
  const { content } = adrPage('0001-x.md', '# T\n\nSee [agno](https://docs.agno.com).\n');
  assert.ok(content.includes('[agno](https://docs.agno.com)'));
});
```

- [ ] **Step 2: Add the npm scripts and `site/scripts/tsconfig.json`**, then run `cd site && npm test`
Expected: FAIL, `sync-reference.ts` not found. The tsconfig sets `strict`, `noUncheckedIndexedAccess`, `erasableSyntaxOnly`, `allowImportingTsExtensions`, `noEmit`, `module: nodenext`, `types: ["node"]`.

- [ ] **Step 3: Implement `sync-reference.ts`**

Titles go through `JSON.stringify`. Each page gets a line after the frontmatter: `<!-- Generated from docs/<source>. Edit that file, not this one. -->`. Run as a program, it reads `../docs/GLOSSARY.md` and `../docs/adr/*.md` (paths from `process.cwd()`, which is always `site/`) and writes the generated pages. The pure functions do no file access.

- [ ] **Step 4: Run** `cd site && npm test && npm run typecheck`
Expected: 4 tests pass, typecheck clean.

- [ ] **Step 5: Add the generated pages to the sidebar**

In the `Reference` group of `site/astro.config.mjs`, put `'reference/glossary'` first, then `{ label: 'Decisions (ADRs)', items: [{ autogenerate: { directory: 'reference/decisions' } }] }`.

- [ ] **Step 6: Build** with `make docs`
Expected: exit 0; `site/dist/reference/glossary/index.html` and seven folders under `site/dist/reference/decisions/` exist.

- [ ] **Step 7: Commit**

```bash
git add site
git commit -m "build: generate glossary and ADR pages from docs/"
```

### Task 3: Sample check

**Files:**

- Create: `site/scripts/check-samples.ts`, `site/scripts/check-samples.test.ts`
- Modify: `site/package.json` (script `check:samples`)

**Interfaces:**

- Produces:
  - `type SampleRef = { tag: string; path: string; start: number; end: number }`
  - `type Sample = { ref: SampleRef; title: string | null; code: string; page: string; line: number }`
  - `findSamples(page: string, mdx: string): Sample[]`: a marker is a line that matches `^\{\/\* sample: (m[0-8]):(\S+)#L(\d+)-L(\d+) \*\/\}$`. It throws `Error` when a marker is not directly followed by a code fence.
  - `checkSample(sample: Sample, fileAtTag: string): string[]`: the problems, empty when fine.
  - `readAtTag(repoRoot: string, tag: string, path: string): string`: runs `git show <tag>:<path>` with `execFileSync`.
  - `npm run check:samples`: checks every `.mdx` under `src/content/docs/`, prints `<page>:<line>: <problem>`, exits 1 on any problem.

- [ ] **Step 1: Write the failing tests**

```ts
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { checkSample, findSamples, readAtTag, type Sample } from './check-samples.ts';

const FILE = ['import a', '', 'def f():', '    x = 1', '    return x', ''].join('\n');
const page = (code: string, title = 'title="src/f.py (as of m1)"') =>
  ['# P', '', '{/* sample: m1:src/f.py#L3-L5 */}', '```python ' + title, code, '```', ''].join('\n');
const only = (samples: Sample[]): Sample => {
  const [sample] = samples;
  assert.ok(sample, 'expected one sample');
  assert.equal(samples.length, 1);
  return sample;
};

test('findSamples reads the marker, the title and the code', () => {
  const sample = only(findSamples('lessons/x', page('def f():\n    x = 1\n    return x')));
  assert.deepEqual(sample.ref, { tag: 'm1', path: 'src/f.py', start: 3, end: 5 });
  assert.equal(sample.title, 'src/f.py (as of m1)');
  assert.equal(sample.page, 'lessons/x');
  assert.equal(sample.line, 3);
});

test('checkSample passes on an exact copy', () => {
  const sample = only(findSamples('p', page('def f():\n    x = 1\n    return x')));
  assert.deepEqual(checkSample(sample, FILE), []);
});

test('checkSample ignores common indentation', () => {
  const md = ['{/* sample: m1:src/f.py#L4-L5 */}', '```python title="src/f.py (as of m1)"', 'x = 1', 'return x', '```'].join('\n');
  assert.deepEqual(checkSample(only(findSamples('p', md)), FILE), []);
});

test('checkSample reports a changed line', () => {
  const sample = only(findSamples('p', page('def f():\n    x = 2\n    return x')));
  assert.deepEqual(checkSample(sample, FILE), ['code differs from src/f.py at m1, lines 3-5']);
});

test('checkSample reports a wrong title', () => {
  const sample = only(findSamples('p', page('def f():\n    x = 1\n    return x', 'title="f.py"')));
  assert.deepEqual(checkSample(sample, FILE), ['title must be "src/f.py (as of m1)"']);
});

test('checkSample reports a range past the end of the file', () => {
  const md = ['{/* sample: m1:src/f.py#L5-L9 */}', '```python title="src/f.py (as of m1)"', 'return x', '```'].join('\n');
  assert.deepEqual(checkSample(only(findSamples('p', md)), FILE), ['lines 5-9 are outside src/f.py at m1 (5 lines)']);
});

test('findSamples fails on a marker without a fence', () => {
  assert.throws(() => findSamples('p', '{/* sample: m1:src/f.py#L1-L2 */}\n\ntext\n'), /p:1: sample marker is not followed by a code fence/);
});

test('readAtTag reports a missing tag', () => {
  assert.throws(() => readAtTag(process.cwd() + '/..', 'm999', 'README.md'), /tag m999 not found: run "git fetch --tags"/);
});
```

A file's line count ignores the empty string after a final newline, so `FILE` has 5 lines.

- [ ] **Step 2: Run** `cd site && npm test`
Expected: FAIL, `check-samples.ts` not found.

- [ ] **Step 3: Implement `check-samples.ts`**

Compare after removing the common leading whitespace from both sides and trailing whitespace from each line. `readAtTag` first runs `git rev-parse --verify --quiet refs/tags/<tag>` and throws the "tag not found" error when it fails.

- [ ] **Step 4: Run** `cd site && npm test && npm run typecheck && npm run check:samples`
Expected: all tests pass; `check:samples` prints nothing and exits 0 (no samples yet).

- [ ] **Step 5: Commit**

```bash
git add site
git commit -m "build: check that code samples match the code at their tag"
```

### Task 4: Capability map check

**Files:**

- Create: `site/scripts/check-map.ts`, `site/scripts/check-map.test.ts`, `site/capability-map.json` (content: `[]`)
- Modify: `site/package.json` (script `check:map`)

**Interfaces:**

- Produces:
  - `type ListName = 'capabilities' | 'runtime' | 'facts'`
  - `type MapEntry = { list: ListName; match: string; page: string; section: string }`
  - `designItems(designMd: string): Record<ListName, string[]>`: `capabilities` is the first cell of each row of the table under `## What it shows`; `runtime` is the first cell of each row of the table under `### Runtime (all in Kubernetes)`; `facts` is each top-level bullet (a line that starts with `-` and a space) under `## Agno 3.x facts we rely on`. It throws `Error('list "<name>" not found in docs/design.md')` when a list is empty.
  - `entryProblems(entries: MapEntry[], items: Record<ListName, string[]>, pages: Map<string, string>): string[]`: `pages` maps a slug to its file text.
  - `missingItems(entries: MapEntry[], items: Record<ListName, string[]>): string[]`
  - `npm run check:map` runs `entryProblems`; `npm run check:map -- --complete` also runs `missingItems`. Exit 1 on any problem.

- [ ] **Step 1: Write the failing tests**

```ts
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { designItems, entryProblems, missingItems, type MapEntry } from './check-map.ts';

const DESIGN = [
  '## What it shows', '', '| Agno capability | Where |', '| --- | --- |',
  '| Agent + toolkits | M1 |', '| Team (`coordinate`) | M3 |', '',
  '### Runtime (all in Kubernetes)', '', '| Component | Image |', '| --- | --- |', '| `ollama` | x |', '',
  '## Agno 3.x facts we rely on', '', 'Checked on a date.', '', '- "Culture" was removed in v3.', '- `Step.max_retries` defaults to 3.', '',
].join('\n');
const items = designItems(DESIGN);
const pages = new Map([['lessons/1-agent', '## The technique\n\ntext\n\n### A pitfall\n']]);
const entry = (over: Partial<MapEntry>): MapEntry => ({ list: 'capabilities', match: 'Agent + toolkits', page: 'lessons/1-agent', section: 'The technique', ...over });

test('designItems reads the three lists', () => {
  assert.deepEqual(items.capabilities, ['Agent + toolkits', 'Team (`coordinate`)']);
  assert.deepEqual(items.runtime, ['`ollama`']);
  assert.deepEqual(items.facts, ['"Culture" was removed in v3.', '`Step.max_retries` defaults to 3.']);
});

test('designItems fails on a missing list', () => {
  assert.throws(() => designItems('## Something else\n'), /list "capabilities" not found in docs\/design\.md/);
});

test('a valid entry has no problems', () => {
  assert.deepEqual(entryProblems([entry({})], items, pages), []);
  assert.deepEqual(entryProblems([entry({ section: 'A pitfall' })], items, pages), []);
});

test('entryProblems names each bad entry', () => {
  assert.deepEqual(entryProblems([entry({ match: 'Nope' })], items, pages), ['capabilities "Nope": matches no item']);
  assert.deepEqual(entryProblems([entry({ list: 'facts', match: 'e' })], items, pages), ['facts "e": matches 2 items']);
  assert.deepEqual(entryProblems([entry({ page: 'lessons/9' })], items, pages), ['capabilities "Agent + toolkits": page lessons/9 does not exist']);
  assert.deepEqual(entryProblems([entry({ section: 'Gone' })], items, pages), ['capabilities "Agent + toolkits": no heading "Gone" on lessons/1-agent']);
});

test('missingItems lists items without an entry', () => {
  assert.deepEqual(missingItems([entry({})], items), [
    'capabilities: Team (`coordinate`)', 'runtime: `ollama`',
    'facts: "Culture" was removed in v3.', 'facts: `Step.max_retries` defaults to 3.',
  ]);
});
```

- [ ] **Step 2: Run** `cd site && npm test`
Expected: FAIL, `check-map.ts` not found.

- [ ] **Step 3: Implement `check-map.ts`**

Parse `capability-map.json` with a `zod` schema for `MapEntry[]`. Read `../docs/design.md` and the pages from `process.cwd()`.

- [ ] **Step 4: Run** `cd site && npm test && npm run typecheck && npm run check:map`
Expected: tests pass; `check:map` exits 0. `npm run check:map -- --complete` exits 1 and lists 39 items (12 capabilities, 5 runtime, 22 facts). If the counts differ, the parser or this plan is wrong: check `docs/design.md` and report.

- [ ] **Step 5: Commit**

```bash
git add site
git commit -m "build: check that every Agno capability has a page"
```

### Task 5: Page checks, the `Tested` line and `make docs-check`

**Files:**

- Create: `site/scripts/check-pages.ts`, `site/scripts/check-pages.test.ts`, `site/src/facts.ts`, `site/scripts/facts.test.ts`, `site/src/components/Tested.astro`, `scripts/check-docs.sh`
- Modify: `site/scripts/tsconfig.json` (include `../src/facts.ts`)
- Modify: `site/package.json` (script `check:pages`), `Makefile` (`docs-check`)

**Interfaces:**

- Produces:
  - `STUB_MARKER = 'This page is not written yet.'`
  - `LESSON_SECTIONS`: the ten headings of "Lesson Template", in order.
  - `lessonProblems(mdx: string): string[]`: problems of one written lesson.
  - `isStub(mdx: string): boolean`
  - `npm run check:pages`: every lesson that is not a stub has no problems. `npm run check:pages -- --strict`: also, no page is a stub.
  - `parseAgnoVersion(pyproject: string): string` and `agnoVersion: string` in `site/src/facts.ts`.
  - `<Tested date="YYYY-MM-DD" model="qwen3:0.6b" />`, imported in a lesson as `import Tested from '../../../components/Tested.astro';`. It renders `Tested on <date> with agno <agnoVersion> and <model>.`
  - `scripts/check-docs.sh [all|<check>...]` with checks `types tests samples map pages build`, and by name only `map_complete pages_strict`. Each check prints `PASS <name>` or `FAIL <name>: <reason>`. Exit 0 only when every requested check passed.
  - `make docs-check` runs `scripts/check-docs.sh all map_complete pages_strict`.

- [ ] **Step 1: Write the failing tests**

`site/scripts/check-pages.test.ts`:

```ts
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { LESSON_SECTIONS, isStub, lessonProblems } from './check-pages.ts';

const lesson = (sections: readonly string[], tested = '<Tested date="2026-12-24" model="qwen3:0.6b" />') =>
  sections.map((s) => `## ${s}\n\ntext\n`).join('\n') + `\n${tested}\n`;

test('a complete lesson has no problems', () => {
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS)), []);
});

test('a missing section is named', () => {
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS.filter((s) => s !== 'Try it'))), ['missing section "Try it"']);
});

test('sections out of order are reported', () => {
  const swapped = LESSON_SECTIONS.map((s) =>
    s === 'Run it' ? 'Follow the path' : s === 'Follow the path' ? 'Run it' : s,
  );
  assert.deepEqual(lessonProblems(lesson(swapped)), ['section "Follow the path" is out of order']);
});

test('a missing or malformed Tested line is reported', () => {
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS, '')), ['no <Tested date="YYYY-MM-DD" model="..." /> line']);
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS, '<Tested date="24/12/2026" model="x" />')), ['no <Tested date="YYYY-MM-DD" model="..." /> line']);
});

test('isStub finds the marker', () => {
  assert.equal(isStub(':::caution\nThis page is not written yet.\n:::\n'), true);
  assert.equal(isStub('## What Agno gives you\n'), false);
});
```

`site/scripts/facts.test.ts`:

```ts
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseAgnoVersion } from '../src/facts.ts';

test('parseAgnoVersion reads the pinned version', () => {
  assert.equal(parseAgnoVersion('dependencies = [\n    "agno==3.3.4",\n    "ddgs>=9.16.1",\n]'), '3.3.4');
});

test('parseAgnoVersion fails when agno is not pinned', () => {
  assert.throws(() => parseAgnoVersion('dependencies = ["agno>=3"]'), /agno==<version> not found in pyproject\.toml/);
});
```

A section is out of order when it appears before the section that precedes it in `LESSON_SECTIONS`.

- [ ] **Step 2: Run** `cd site && npm test`
Expected: FAIL, modules not found.

- [ ] **Step 3: Implement** `check-pages.ts`, `facts.ts` (`agnoVersion` reads `../pyproject.toml` from `process.cwd()`) and `Tested.astro`.

- [ ] **Step 4: Write `scripts/check-docs.sh`**

Same shape as `scripts/verify-m1.sh`: `set -uo pipefail`, `pass`/`fail`, a `check_<name>` function per check, `ALL=(types tests samples map pages build)`, unknown names fail. No preflight: nothing here touches a cluster. Before the first check it runs `npm ci` in `site/` when `site/node_modules` is missing. Each check runs one npm script in `site/` and, on failure, puts the last lines of its output in the reason: `types` runs `typecheck`, `tests` runs `test`, `samples` runs `check:samples`, `map` runs `check:map`, `pages` runs `check:pages`, `build` runs `build`, `map_complete` runs `check:map -- --complete`, `pages_strict` runs `check:pages -- --strict`. Add to the `Makefile`:

```make
docs-check: ## Check the site: types, tests, samples, capability map, pages, links
	@scripts/check-docs.sh all map_complete pages_strict
```

- [ ] **Step 5: Run**

`cd site && npm test && npm run typecheck`: all pass.
`scripts/check-docs.sh all`: six `PASS` lines, exit 0.
`make docs-check`: `FAIL map_complete` and `FAIL pages_strict`, exit 1. That is right until Task 19.
`scripts/check-docs.sh nope`: `FAIL nope: unknown check`.

- [ ] **Step 6: Commit**

```bash
git add site scripts/check-docs.sh Makefile
git commit -m "build: page checks, the Tested line and make docs-check"
```

### Task 6: Start pages

**Files:**

- Modify: `site/src/content/docs/index.mdx`, `start/what-agno-gives-you.mdx`, `start/the-whole-run.mdx`, `start/setup.mdx`, `start/how-to-use-this-site.mdx`

**Interfaces:**

- Consumes: `agnoVersion` from `site/src/facts.ts`; the page slugs in "Pages".

- [ ] **Step 1: Write the four pages and the landing page**

- `index.mdx`: one sentence on what the site is, the hero action, and three cards: Start here, Lessons, Reference.
- `what-agno-gives-you.mdx`: the big rock. What Agno is in three sentences, with the agno version from `facts.ts`. One table: each row of "What it shows" in `docs/design.md`, in plain words, with the lesson that teaches it. Then one paragraph: the demo is a sample, and any module could be swapped.
- `the-whole-run.mdx`: the architecture drawing from `docs/design.md` as a text diagram, then the path of one evaluation in numbered steps, from ticker to rated result. Each step names its lesson. It introduces every glossary term the lessons use, each linked to `/agno-playground/reference/glossary/`.
- `setup.mdx`: prerequisites from the README, `make up`, `make status`, how long the first run takes and why (about 4 GB of images and models), `make ports`, the endpoints table. State that no account is needed. State the platform: `Tested on macOS on Apple silicon with Docker Desktop Kubernetes.` Leave one line for Task 20: `Tested on a clean checkout: not yet.`
- `how-to-use-this-site.mdx`: the four kinds of page; the ten sections of a lesson in one line each; "you run on `main`, the samples show the code as it was at each step"; how long lessons take on CPU.

- [ ] **Step 2: Run** `scripts/check-docs.sh all`
Expected: six `PASS` lines.

- [ ] **Step 3: Fact check**

A reviewer that did not write the pages compares every Agno claim with the code and `docs/design.md`, and removes any claim with no source.

- [ ] **Step 4: Commit**

```bash
git add site
git commit -m "docs: start pages of the learning site"
```

### Task 7: Lesson 1, the template in full

**Files:**

- Modify: `site/src/content/docs/lessons/1-agent.mdx`, `site/capability-map.json`

**Interfaces:**

- Consumes: "Lesson Template", row 1 of "Lesson Data", "Capability Map Data", `Tested.astro`, the sample marker.
- Produces: the worked example that Tasks 9 to 16 copy.

- [ ] **Step 1: Show that the lesson is still a stub**

Run: `cd site && npm run check:pages -- --strict`
Expected: exit 1, and `lessons/1-agent` is in the list of stubs.

- [ ] **Step 2: Read the sources**

`docs/design.md` (Models, Tracing, the M1 row), README "Play with it", `docs/superpowers/plans/2026-12-17-m1-one-agent.md`, ADR 0005, and at tag `m1`: `src/agno_demo/analysts/market.py`, `app.py`, `models.py`, `tracing.py`.

- [ ] **Step 3: Run the lesson on the cluster**

Run `make up` if the cluster is down, then `scripts/verify-m1.sh all`.
Expected: eight `PASS` lines. If a check fails on the deployed model, stop and ask the owner.

Then make one run of your own and read its path from the trace store. "Follow the path" must describe a run you observed, not the design record:

```bash
make ports                       # in a second terminal; leave it running
scripts/app-curl.sh -sS -m 600 -F 'message=What is the NVDA price trend over the last 5 days?' -F stream=false \
  http://localhost:7777/agents/market-analyst/runs | python3 -c 'import json,sys; print(json.load(sys.stdin)["run_id"])'
kubectl --context docker-desktop -n agno-demo exec deploy/postgres -- psql -U agno -d agno -c \
  "select s.name, p.name as parent, left(s.attributes->>'input.value', 400) as input
     from ai.agno_spans s
     join ai.agno_traces t on s.trace_id = t.trace_id
     left join ai.agno_spans p on s.parent_span_id = p.span_id
    where t.run_id = '<run_id printed above>'"
```

The first call is the one `scripts/verify-m1.sh` (`check_smoke`) makes; note how long it takes. The query lists the spans of that run, each with its parent and the start of its input. Note the span names, their nesting, and what the `Ollama.invoke` input holds. In later lessons `make evaluate` prints the `run_id`. `scripts/verify-m4.sh` (`check_digest_in_trace`) shows the same kind of query. The lesson page sends the learner to Aspire for the same facts, so also open `http://localhost:18888` after `make ports` and note where they show there; if you cannot open a browser, say so in your report and the reviewer checks the Aspire wording.

- [ ] **Step 4: Check the control plane steps**

Follow <https://docs.agno.com/agent-os/connect-your-os>: note the exact steps and labels on screen. Signing in needs the owner's account: ask the owner to do the sign-in and to read back what the screen shows, or to confirm the steps. Also ask whether the account is free, and write the answer in the lesson.

- [ ] **Step 5: Write the lesson**

Ten sections, as "Lesson Template" and the lesson 1 data say. The terminal steps come first in "Run it"; the control plane steps follow, with the sign-in as its own numbered step.

- [ ] **Step 6: Add the samples and check them**

Run: `cd site && npm run check:samples`
Expected: exit 0.

- [ ] **Step 7: Add the map entries** for lesson 1 from "Capability Map Data"

Run: `cd site && npm run check:map`
Expected: exit 0.

- [ ] **Step 8: Run the page as written**

Run every command of "Run it", "Try it" and "Check" exactly as it is typed on the page, in page order. Compare what happens with each "You should see". Fix the page where they differ.
Then put the cluster back: revert any edit under `deploy/`, check that `git status --short deploy/ src/` prints nothing, and run `make up` if a setting was changed.

- [ ] **Step 9: Add the `Tested` line** with today's date and the deployed System 2 model, only after Step 8 passed. Then run `scripts/check-docs.sh all`
Expected: six `PASS` lines, and `npm run check:pages -- --strict` no longer lists `lessons/1-agent`.

- [ ] **Step 10: Fact check**, as in Task 6, Step 3.

- [ ] **Step 11: Commit**

```bash
git add site
git commit -m "docs: lesson 1, an agent, its tools and its model"
```

### Task 8: Owner gate

- [ ] **Step 1: Show the work**

Run `make docs-dev` and give the owner the local URL of the start pages and of lesson 1.

- [ ] **Step 2: Wait for the owner's answer**

Ask: does the lesson teach Agno the way you want, and should the template change? Do not start Task 9 before the answer.

- [ ] **Step 3: Apply the answer**

If the template changes: update "Lesson Template" in this plan, `LESSON_SECTIONS` and its tests, and lesson 1. Run `scripts/check-docs.sh all`, then commit.

### Tasks 9 to 16: Lessons 0 and 2 to 8

One task per lesson, in this order: 0, 2, 3, 4, 5, 6, 7, 8 (Task 9 is lesson 0, Task 16 is lesson 8).

**Files (each task):**

- Modify: the lesson's `.mdx` from "Pages", `site/capability-map.json`

**Interfaces:**

- Consumes: Task 7's steps, with this lesson's row in "Lesson Data", its bullet under "More data per lesson" and its rows in "Capability Map Data".

**Brief for the implementer:** a subagent sees only its own task. So each of these task briefs carries, copied in full: "Global Constraints", "Lesson Template", this lesson's row and bullet from "Lesson Data", its rows from "Capability Map Data", all eleven steps of Task 7, and the path of the finished `lessons/1-agent.mdx` as the worked example.

- [ ] **Step 1 to Step 3:** as Task 7, Steps 1 to 3, with this lesson's sources, its verify script from the "Check" column, and the lesson's own main command in place of `make smoke`.
- [ ] **Step 4:** Lesson 6 only: confirm the control plane steps for the Guarded Analyst with the owner, as in Task 7, Step 4. Other lessons skip this step.
- [ ] **Step 5 to Step 10:** as Task 7, Steps 5 to 10.
- [ ] **Step 11: Commit** with the message `docs: lesson <n>, <title in lower case>`.

Per-lesson notes:

- **Lesson 0 (Task 9):** samples are YAML, so the fence language is `yaml` and the paths are under `deploy/base/`.
- **Lesson 4 (Task 12):** `scripts/verify-m4.sh` deletes its own notes. For "Run it", rate one run by hand and leave that note in place: lesson 5 uses it.
- **Lesson 5 (Task 13):** needs the note from lesson 4 and a second company that the Classifier puts in the same sector. If AMD gets another sector on the deployed model, pick a ticker that matches and say so in the step.
- **Lesson 7 (Task 15):** `make evals` takes about 10 minutes. Show the report it prints, failed checks included.
- **Lesson 8 (Task 16):** end "Run it" with `make feedback-mode M=digest`, so the cluster is back in its default mode.

### Task 17: Concept pages

**Files:**

- Modify: the 13 files under `site/src/content/docs/concepts/`

**Interfaces:**

- Consumes: the written lessons, `docs/design.md`, the ADRs.

- [ ] **Step 1: Write the pages**

Each page explains one idea in 300 to 600 words: what it is in Agno, how the demo uses it, the trade-off, and links back to the lessons that show it. No steps: steps belong to lessons and how-tos.

- `the-model.mdx`: which model does which job (table from "Models" in `docs/design.md`); what Agno sends to a model (instructions, context, references, learnings, schema) with the lesson that shows each; thinking on and off; context length.
- `path-of-a-run.mdx`: one path for an agent run, one for a team run, one for a workflow run, each as a text diagram with the span names seen in Aspire.
- `system-1-and-2.mdx` and `why-local-models.mdx`: from the glossary and ADRs 0001 and 0002.
- `tracing.mdx`: from "Tracing" in `docs/design.md` and ADR 0005.
- The other eight: one per capability, from its section of `docs/design.md` and its ADR.

- [ ] **Step 2: Run** `scripts/check-docs.sh all`. Expected: six `PASS` lines.
- [ ] **Step 3: Fact check**, as in Task 6, Step 3.
- [ ] **Step 4: Commit** with `docs: concept pages`.

### Task 18: How-to pages

**Files:**

- Modify: the 8 files under `site/src/content/docs/how-to/`

- [ ] **Step 1: Write the pages**

Each page is one task: a goal in one sentence, numbered steps, and how to see that it worked. Sources: the README ("Models", "Empty answers", "Targets", "Commands") and `docs/design.md`.

- `deploy-your-own-agent.mdx`: add an agent to the app, `make app`, see it in `GET /agents`. Use the Market Analyst at `m1` as the pattern and link to it. No new code is added to the repo.
- `connect-the-control-plane.mdx`: the sign-in and connect steps from lesson 1, on their own.
- `run-on-a-small-machine.mdx`: the "Known limit" part of `docs/design.md`: memory requests, the small model, a quiet machine.
- The other five follow their README sections.

- [ ] **Step 2: Run every command of every page on the cluster**, and put the cluster back as it was (`make auth-off`, `make feedback-mode M=digest`, the deployed `TEAM_MODE` and model).
- [ ] **Step 3: Run** `scripts/check-docs.sh all`. Expected: six `PASS` lines.
- [ ] **Step 4: Fact check**, as in Task 6, Step 3.
- [ ] **Step 5: Commit** with `docs: how-to pages`.

### Task 19: Reference pages and the complete map

**Files:**

- Modify: the 5 hand-written files under `site/src/content/docs/reference/`, `site/capability-map.json`

- [ ] **Step 1: Write the pages**

- `make-targets.mdx`: every target that `make help` prints, with its one-line help text.
- `endpoints.mdx`: the README's "Endpoints" table and the in-cluster addresses.
- `agno-facts.mdx`: every bullet of "Agno 3.x facts we rely on", grouped under one `##` heading per capability, each with a link to the lesson that shows it.
- `sample-code-map.mdx`: one table, each module of `src/agno_demo/` with one line: which Agno capability it is a sample of, and its lesson. This is the only page that lists the modules.
- `troubleshooting.mdx`: the failures named in the README and in "Known limit", each as symptom, cause, fix.

- [ ] **Step 2: Complete the map**

Add the entries for `reference/agno-facts` from "Capability Map Data".
Run: `cd site && npm run check:map -- --complete`
Expected: exit 0, nothing missing.

- [ ] **Step 3: Run** `make docs-check`
Expected: eight `PASS` lines, exit 0. No page is a stub.

- [ ] **Step 4: Fact check**, as in Task 6, Step 3.
- [ ] **Step 5: Commit** with `docs: reference pages and the complete capability map`.

### Task 20: Clean-checkout test (owner gate)

**Files:**

- Modify: `site/src/content/docs/start/setup.mdx`

- [ ] **Step 1: Ask the owner for a time**

`make nuke` deletes the namespace, the models and all data. The download after it takes 20 minutes or more. Do not run it without the owner's yes for this run.

- [ ] **Step 2: Run the test**

```bash
git clone --branch learning-site "$(git rev-parse --show-toplevel)" <a new empty folder outside the repo>
# The owner runs this one in their own terminal. It prompts, and it deletes the models and all data:
make nuke
make up            # in the new clone
scripts/verify-m0.sh all
```

Expected: `make up` ends green and every M0 check prints `PASS`. Follow `start/setup.mdx` and lesson 0 word for word while doing it. Every step that does not match what happens is a defect: fix the page.

- [ ] **Step 3: Record it**

Replace the line `Tested on a clean checkout: not yet.` with `Tested on a clean checkout on <date>.`

- [ ] **Step 4: Run** `make docs-check`, then commit with `docs: record the clean-checkout test`.

### Task 21: Pages workflow, README and the final check

**Files:**

- Create: `.github/workflows/site.yml`
- Modify: `README.md`

- [ ] **Step 1: Write the workflow**

Re-read <https://docs.astro.build/en/guides/deploy/github/> and use the action versions it shows on that day. On 2026-12-23 it showed:

```yaml
name: Deploy the learning site
on:
  push:
    branches: [main]
    paths: ['site/**', 'docs/GLOSSARY.md', 'docs/adr/**', 'pyproject.toml', '.github/workflows/site.yml']
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

jobs:
  build:
    runs-on: ubuntu-latest
    env:
      ASTRO_TELEMETRY_DISABLED: 1
    steps:
      - uses: actions/checkout@v7
      - uses: withastro/action@v6
        with:
          path: site
  deploy:
    needs: build
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@v5
```

Check that the Node version the action installs meets `engines.node` in `site/package.json`; if it does not, set `node-version` under `with:`. The build runs `prebuild`, so the glossary and ADR pages are generated in CI, and the links validator runs there too. The sample check needs the tags and stays a local check.

- [ ] **Step 2: Fix the README**

Line 19 becomes `make verify   # run the M0 to M8 checks: all lines should say PASS (slow: real model runs)`. Add `make docs`, `make docs-dev` and `make docs-check` to the "Targets" table. In the "Telemetry" section, add one line: the site's npm scripts turn Astro telemetry off with `ASTRO_TELEMETRY_DISABLED=1`. Do not add the site's URL yet: it does not exist before Step 5.

- [ ] **Step 3: Run the full gate**

`make docs-check`: eight `PASS` lines.
`make check`: ruff, pyright and pytest green.
`git status --short`: clean after the commit below.

- [ ] **Step 4: Commit**

```bash
git add .github/workflows/site.yml README.md
git commit -m "ci: deploy the learning site to GitHub Pages"
```

- [ ] **Step 5: Publish gate (owner)**

Ask the owner, one question per action: push branch `learning-site` and open a pull request; push tags `m0` to `m8`; set the repo's Pages source to "GitHub Actions". After the merge, check that the workflow run is green and that `https://bnayae.github.io/agno-playground/` opens. Then add that URL to the top of `README.md` in a follow-up commit.
