# Small Faults Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Fix the small faults that the work on faster tests left for later.

**Architecture:** Small changes in the Makefile, the scripts, their tests and the pages. No new part.

**Spec:** `docs/superpowers/specs/2026-12-28-faster-tests-design.md`. The faults come from the reviews of that work.

## Global Constraints

- Exit codes and last lines of the scripts stay: PASSED 0, FAILED 1, INCOMPLETE 3. Never a false PASSED.
- Defaults stay: without a new setting, every `make` target works as before.
- The scripts run with bash 3.2 (macOS) and on Linux.
- Page texts: CEFR B2, short sentences, no em dashes. Type-safe Python.

## Left out, with the reason

- Old generated ConfigMaps (a few KB, also the two that `deploy/host` does not use): code that deletes objects in the cluster is a larger risk than these files. `make nuke` removes them.
- An automatic repeat of the chain: the recall check does not depend on the Classifier any more.
- The guardrail that agno skips on a `run` after a first `arun`: a fault of agno, not of this repo.
- `scripts/verify-m5.sh` keeps its rule of one sector: the lesson explains it.

### Task 1: Fix the small faults

**Files:** `Makefile`, `scripts/`, `tests/full_run/`, `README.md`, `site/src/content/docs/`, `docs/adr/0003-team-inside-workflow.md`, `docs/design.md`

- [ ] **Step 1: `make ports`.** New variables `PG_PORT` (default 5432) and `OLLAMA_LOCAL_PORT` (default 11434), with the same warning as the other two ports when a port is in use. With the model server `host`, no warning and no forward for Ollama, as today. The printed addresses use the variables. Pages that say these ports have no setting or no warning: correct them. Lessons 5 and 8 use both addresses in their code: say in one sentence what to change.
- [ ] **Step 2: `scripts/preflight.sh`.** With Docker off, `docker info` prints `0` and fails, so the value has two lines and the script ends with `mem_gb: unbound variable`. Say `WARN: cannot read the memory of Docker (is Docker running?)` and go on, as for low memory. The limits: 9.6 GiB for the model server `cluster` (README), 3.6 GiB for `host` (2.25 for the pods, 0.3 for Kubernetes, 1 for a restart). A wrong saved choice must not stop preflight. Compare in MiB. Show the value with one decimal. Correct the pages that say `make` warns only below 8 GiB.
- [ ] **Step 3: `make evaluate`.** After a timeout or an error it still prints `Not saved yet: make review ...`. Print this hint only when the reply holds a `run_id` that waits for review. Else say in one line that there is no result to review, and end with an exit code that is not 0. After a timeout, say that the evaluation can still be running in the pod.
- [ ] **Step 4: `make smoke` after `OOMKilled`.** Find the advice (see `howto-run-report.md` and the ledger in `.superpowers/sdd/2026-12-28-faster-tests/`) and correct it, so that a reader first looks at the memory, not at the model.
- [ ] **Step 5: Site commands side by side.** `make docs`, `make docs-check` and `make test-fast` write the same `site/dist`. `make test-fast` has a lock for its own runs. Use the same lock for all three, also when one calls the other. If this needs more than a small change, stop and report it.
- [ ] **Step 6: `scripts/test-env.sh`, live lock.** On Linux, `ps lstart` can differ by a second for the same process, so a live lock can look old. Accept a difference of at most 2 seconds.
- [ ] **Step 7: `scripts/verify-chain.sh`.**
  - `watch_parent` kills saved process ids. Kill one only when it still is a `kubectl` port-forward.
  - When this run saved no note, the last line must not say that notes are left.
  - The `FAIL recall` for the copies names the sector of evaluation 1.
- [ ] **Step 8: Tests in `tests/full_run`.** `SECTORS` cannot be read: `FAILED setup`, code 1. A cut-off while the copies are stored: `NOT RUN recall`, the notes are deleted, never PASSED. No note saved and Postgres down: the last line names no notes. preflight with Docker off, with low memory, and in `host`. The hint of `make evaluate`, for a good reply, an error and a timeout. Give the tests a limit that also holds on a very busy machine (load above 150), without making a normal run slower.
- [ ] **Step 9: Troubleshooting page.** Give the command that lists left notes that start with `verify-chain-`, and the one that deletes them in `public.feedback`, `ai.feedback_notes` and `ai.feedback_learnings`. Say to run it only when no test runs.
- [ ] **Step 10: "Use it yourself" samples.** The qwen3 samples of the lessons 0, 1 and 3 to 8 build `Ollama(...)` without a context length. Add `options={"num_ctx": 8192}`, as the demo does.
- [ ] **Step 11: ADR 0003.** It says of `coordinate`: "So it does choose, but not yet by fit". Later runs (lesson 3) showed that the Leader asked for all six Analysts and the tool call limit cut the list after three. Add a dated correction, and make `docs/design.md` agree. Then update the generated copy in the site.
- [ ] **Step 12: Check and commit.** `uv run pytest tests/full_run -q`, `make check`, `make docs-check`, `make test-fast`, shellcheck without new findings. CHANGELOG only when a caller must change something.
