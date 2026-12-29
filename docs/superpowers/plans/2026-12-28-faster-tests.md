# Faster Tests and a Choice of Model Server: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** No test run before the end takes more than 15 minutes, several branches can test on one cluster, and a reader can run the models in the cluster or on the GPU of the machine.

**Architecture:** Fast tests run the real app in-process against a fake Ollama HTTP server and a new Postgres database. One bash script, `scripts/verify-chain.sh`, runs shared live evaluations, either against a local app process or against the pod. A second kustomize folder deploys the app without the Ollama pod.

**Tech Stack:** Python 3.12, agno 3.3.4, pytest, FastAPI TestClient, bash 3.2, kustomize through kubectl, Ollama 0.40.

**Spec:** `docs/superpowers/specs/2026-12-28-faster-tests-design.md` (Task 0 puts it there)

## Global Constraints

- Limits: `make test-fast` 3 minutes, `make test-branch` 15 minutes, `make verify` about 40 minutes.
- `NOT RUN` is never a pass. Exit codes of the branch run: 0 `PASSED`, 1 `FAILED`, 3 `INCOMPLETE`.
- Type-safe Python: pyright strict, no `Any`, casts or ignores.
- Kube context `docker-desktop` and namespace `agno-demo` only. `scripts/preflight.sh` keeps its rule.
- Scripts never use the local ports 5432, 7777 or 11434. They never run `make down` or `make nuke`.
- A script only deletes databases, notes and processes that it made itself in this run.
- Ollama on a reader's machine listens on `127.0.0.1` only. No text or script uses `0.0.0.0` for it.
- `model-server` never installs, starts or stops the reader's Ollama, and never replaces a model.
- `cluster` is the default. Without a saved choice, everything works as before.
- Texts: CEFR B2, short sentences, no em dashes. `CHANGELOG.md` gets an entry in the same change.
- Do not change files under `videos/`. Bash must work on 3.2 (macOS): no `flock`, no associative arrays.

## Review Focus

Each line has its test in the named task.

1. Ctrl-C during any script: the app process, port-forwards, database, lock and settings are cleaned up or put back (Tasks 4, 5, 6).
2. A reader picks `host`, but Ollama is not running or has no models: a clear message, and the cluster is unchanged (Task 2).
3. A lock left by a killed run: the next run ignores it and starts (Task 5).
4. A reader has a different model under the same name: it is used, not replaced, and the reader is told (Task 2).
5. Sign-in is on (`make auth-on`): the full chain still works; the branch run uses its own app without sign-in (Tasks 5, 6).

## File Structure

| File | Responsibility |
| --- | --- |
| `src/agno_demo/models.py` | Sends the context length |
| `deploy/host/kustomization.yaml` | The demo without the Ollama pod |
| `scripts/model-server.sh` | Checks and saves the reader's choice, gets the models |
| `scripts/verify-model-server.sh` | Proves the `host` path from the pod |
| `scripts/test-env.sh` | Sourced: free ports, port-forwards, test database, lock |
| `tests/wiring/fake_ollama.py` | The fake Ollama HTTP server |
| `tests/wiring/conftest.py` | The real app on the fake server and a test database |
| `tests/wiring/test_*.py` | The six wiring tests |
| `scripts/test-fast.sh` | Three jobs at the same time |
| `scripts/verify-chain.sh` | The shared live evaluations |

## Order

Task 0 starts when the lesson videos are done. Tasks 1 and 2 come before the missing pages, because
some of those pages describe the choice. Tasks 3 to 6 come after the pages. Task 7 is the last work
of all.

---

### Task 0: Branch and documents

- [ ] **Step 1:** Create the branch `faster-tests` from the branch that holds the finished videos.
- [ ] **Step 2:** Copy `design.md` to the spec path above, and this file to `docs/superpowers/plans/2026-12-28-faster-tests.md`.
- [ ] **Step 3:** Commit: `docs: design and plan for faster tests`.

### Task 1: Context length from the app, and the GPU measurement

**Files:** Modify `src/agno_demo/models.py`, `CHANGELOG.md`. Test: `tests/test_models.py` (create).

**Interfaces:** Produces `OLLAMA_CONTEXT = 8192` in `agno_demo.models`.

- [ ] **Step 1: Write the failing test**

```python
@pytest.mark.parametrize("model", [
    system1_model(Settings.from_env({})),
    system2_model(Settings.from_env({}), think=False),
    system2_model(Settings.from_env({}), think=True),
], ids=["system1", "system2", "leader"])
def test_every_model_sends_the_context_length(model: Ollama) -> None:
    assert model.get_request_params()["options"] == {"num_ctx": 8192}

def test_think_off_is_still_sent() -> None:
    params = system2_model(Settings.from_env({}), think=False).get_request_params()
    assert params["think"] is False
```

- [ ] **Step 2:** Run `uv run pytest -q tests/test_models.py`. Expected: the first test fails, because `options` is missing.
- [ ] **Step 3:** Pass `options={"num_ctx": OLLAMA_CONTEXT}` in both factories. Not the embedder: its model has its own limit of 2048.
- [ ] **Step 4:** Run `make check`. Expected: all pass. Commit: `feat: send the context length from the app`.
- [ ] **Step 5: Start Ollama for the measurement.** Check first that nothing listens on 11434. Start it as our own process, with the default address `127.0.0.1`: `ollama serve`. Get the models of `deploy/base/models.env` with `ollama pull` and `ollama cp`. The owner approved this download of about 1.5 GB on this Mac.
- [ ] **Step 6: Prove the path.** From the app pod, `GET http://host.docker.internal:11434/api/version`. Expected: HTTP 200. If it fails, stop and report: Task 2 depends on it.
- [ ] **Step 7: Measure.** Run the app locally with port-forwards on free ports and a new database, `SYSTEM2_MODEL=qwen3:1.7b`. Evaluate NVDA and AMD, once with `OLLAMA_HOST` on the pod and once on the Mac, with a load average below 15. Record for each run: seconds, `ollama ps` (the processor column must show GPU on the Mac), number of Analysts, tool errors.
- [ ] **Step 8:** Write the numbers into the spec under "Measure first". Stop our own Ollama process. If the Mac is not at least twice as fast, stop and ask the owner before Task 2.

### Task 2: `make model-server M=cluster|host`

**Files:** Create `deploy/host/kustomization.yaml`, `scripts/model-server.sh`, `scripts/verify-model-server.sh`, `docs/adr/0008-choose-where-the-models-run.md`. Modify `Makefile` (`up`, `pull-models`, `ports`), `scripts/verify-m0.sh`, `scripts/verify-m5.sh`, `.gitignore`, `README.md`, `CHANGELOG.md`, and the site pages below.

**Interfaces:**
- Produces: the file `deploy/.model-server` (ignored by git), which holds `cluster` or `host`. The make variable `MODEL_SERVER`: the environment first, then the file, then `cluster`.
- Produces: `scripts/model-server.sh check` (exit 0 when the host Ollama answers), `pull`, and `set <cluster|host>`.

- [ ] **Step 1: Write the overlay.** `resources: [../base]`. Patches with `$patch: delete` remove Deployment `ollama`, Service `ollama` and Job `ollama-pull`. The PersistentVolumeClaim stays. A patch of ConfigMap `app-config` sets `OLLAMA_HOST: http://host.docker.internal:11434` and `SYSTEM2_MODEL: qwen3:1.7b`.
- [ ] **Step 2: Check it without a cluster change.** `kubectl kustomize deploy/host | grep -E '^kind|name: ollama|OLLAMA_HOST|SYSTEM2_MODEL'`. Expected: no Deployment, Service or Job named `ollama`; the claim `ollama-data` is there; both values are right. `kubectl kustomize deploy/base` gives the same output as before the task.
- [ ] **Step 3: `check` and `set`.** Order of `set host`: preflight, `check`, `pull`, save the file, `make up`. When `check` fails, print how to install and start Ollama, exit 1, and change nothing. `set cluster`: save the file, `make up`. Any other value: usage and exit 1.
- [ ] **Step 4: `pull`.** For each entry of `MODELS`: when `ollama list` already has the short name, print `KEEP <name>: you already have a model with this name, the demo uses it`. Else collect it. When the list is not empty, print the names and the total size, ask `Download? [y/N]`, then `ollama pull <source>` and `ollama cp <source> <name>`. `YES=1` skips the question. The answer N exits 1 and changes nothing.
- [ ] **Step 5: Make targets.** `up` applies `deploy/host` when `MODEL_SERVER=host`, deletes Deployment and Service `ollama` and Job `ollama-pull` if they exist, and skips `wait-job.sh`. `pull-models` calls `model-server.sh pull` for `host`. `ports` does not forward 11434 for `host`, and prints `Ollama      http://localhost:11434 (on this machine)`.
- [ ] **Step 6: Scripts.** In `host` mode, `verify-m0.sh` `ollama` and `verify-m5.sh` `models` ask the Ollama of the machine. The checks about the pull job print `NOT RUN <name>: models run on this machine`, and do not count as failures there.
- [ ] **Step 7: `verify-model-server.sh`,** with a limit of 15 minutes: `reach` (the pod gets HTTP 200 from `/api/version`), `models` (all four names), `evaluate` (HTTP 200 and a Scorecard from the pod).
- [ ] **Step 8: Test the bad cases by hand,** and write the output into the report:

| Case | Expected |
| --- | --- |
| Ollama is not running, `M=host` | the message, exit 1, `kubectl get deploy` is the same as before |
| A name already exists with other content | `KEEP`, and `ollama list` shows the same ID as before |
| The answer to the question is N | exit 1, no file saved, cluster unchanged |
| `make up` after `M=host` | still `host` |
| `M=cluster` after `M=host` | four pods, `verify-m0.sh all` passes, no new download |

- [ ] **Step 9: Pages.** A table in `start/setup` helps the reader choose. Explain the option in `how-to/run-on-a-small-machine`, `how-to/switch-a-model`, `reference/make-targets`, README and ADR 0008 (extends 0001). Add one short note for `host` in lessons 0 and 5, `reference/endpoints` and `start/the-whole-run`. Say that only a Mac with an M1 Pro was tested.
- [ ] **Step 10:** Run `make check`, `scripts/check-docs.sh all` and `verify-model-server.sh`. Expected: all pass. Put the cluster back to `cluster`. Commit: `feat: choose where the models run`.

### Task 3: Fake Ollama and the test database

**Files:** Create `tests/wiring/__init__.py`, `tests/wiring/fake_ollama.py`, `tests/wiring/conftest.py`, `tests/wiring/test_fake_ollama.py`, `scripts/test-env.sh`. Modify `pyproject.toml`.

**Interfaces:**

```python
class ChatRequest(BaseModel):   # what the fake received: role, text of all messages, tool names
    role: Role; prompt: str; tools: list[str]; answered_tools: list[str]
Role = Literal["classifier", "leader", "news", "market", "sentiment", "fundamentals", "risk", "peer", "guarded", "writer"]
class FakeOllama:               # ThreadingHTTPServer on 127.0.0.1, port 0
    url: str
    requests: list[ChatRequest]
    errors: list[str]
    def prompts(self, role: Role) -> list[str]: ...
    def reset(self) -> None: ...
```

- Fixtures: `ollama: FakeOllama`, `client: Callable[[FeedbackMode], TestClient]`, `sql: Callable[[str], list[tuple[object, ...]]]`.
- `scripts/test-env.sh` produces these bash functions: `free_port`, `forward <svc> <port> <remote>`, `create_test_db` (sets `TEST_DB`), `drop_test_db`, `cleanup_test_env`.

Behaviour of the fake:
- `POST /api/chat`: the role comes from the system message (the instructions of each agent are different). The Leader first asks the News, Market and Peer Analysts, then gives a text. An Analyst first calls its first tool with the symbol `ZZZZ`, then gives a text. The Classifier always answers with the first allowed choice, so all companies get one sector. The Writer gives a valid Scorecard with the dimensions news, market and peer.
- `POST /api/embed`: one vector of 768 numbers for each text, made from its words, so texts with a shared word are closer.
- Anything else, or an unknown role: HTTP 500 and one line in `errors`. A fixture fails the test when `errors` is not empty at the end.

- [ ] **Step 1: Write the failing tests** in `test_fake_ollama.py`, through the real `ollama.Client`: `test_embed_has_768_numbers`, `test_shared_word_is_closer`, `test_unknown_role_is_an_error` (HTTP 500 and one entry in `errors`), `test_market_analyst_first_calls_its_tool`.
- [ ] **Step 2:** Run them. Expected: they fail on the import. Then write the server until they pass.
- [ ] **Step 3: Marker.** In `pyproject.toml`: `markers = ["wiring: needs Postgres"]` and `addopts = "-m 'not wiring'"`. `conftest.py` marks every test in the folder. The tests of the fake itself need no Postgres, but run here too.
- [ ] **Step 4: The app fixture.** Read `WIRING_DB_HOST`, `WIRING_DB_PORT` and `WIRING_DB_NAME`. In the database fixture, not at import: when one is missing or Postgres does not answer, call `pytest.exit("...", returncode=1)`, never `skip`. `make check` must not reach this code. Before the import of `agno_demo.main`: set the environment, replace `agno_demo.tracing.otlp_exporter` with an in-memory exporter, and replace `yfinance.Ticker`, `ddgs.DDGS`, `similar_symbols` and `hn_search` with fixed answers. A second feedback mode reloads `agno_demo.main`; `install_tracing` allows this.
- [ ] **Step 5:** `test_app_starts`: `/health` gives 200, and the table `public.evaluations` exists in the test database.
- [ ] **Step 6: `test-env.sh`.** `create_test_db` makes `test_` plus 8 random letters through `kubectl exec deploy/postgres`, with the `vector` extension. `drop_test_db` only accepts the name in `TEST_DB` and only when it matches `^test_[a-z]{8}$`.
- [ ] **Step 7:** Run the wiring tests by hand, and `make check`. Expected: both pass, and `make check` does not run the wiring tests. Commit: `test: fake Ollama and the app on a test database`.

### Task 4: The six wiring tests and `make test-fast`

**Files:** Create `tests/wiring/test_review.py`, `test_trace.py`, `test_notes.py`, `test_confirm.py`, `scripts/test-fast.sh`. Modify `Makefile`, `CHANGELOG.md`, `site/src/content/docs/reference/make-targets.mdx`.

**Interfaces:** Consumes the fixtures of Task 3. Produces `make test-fast`.

- [ ] **Step 1: Write the tests.** Names and assertions:

| Test | Assertions |
| --- | --- |
| `test_saved_only_after_approval` | status `paused`; review page 200; 0 rows before; approve 200; 1 row after; second approve 409 |
| `test_trace_and_session` | spans `Evaluation_Workflow.run`, `classify.execute`, `evaluate.execute`, `Evaluation_Team.run`, `Market_Analyst.run`, `Ollama.invoke`; one team session row |
| `test_tools_get_the_ticker_of_the_run` | the fake asked for `ZZZZ`; Yahoo was asked for `NVDA` |
| `test_note_reaches_the_next_digest` | feedback row with run, dimension, rating 2 and note; the word is after `Feedback Digest (market)` in the next Market prompt |
| `test_recall_stays_in_the_sector` | the AMD run has the NVDA note in `<references>`; the note moved to sector `other` is in no `<references>` |
| `test_learning_mode` | one learning row for each note; the word is in `<relevant_learnings>`; no `Feedback Digest (market)` in that prompt |
| `test_guarded_analyst_waits` | through the AgentOS routes: `PAUSED` on `get_current_stock_price`, then `COMPLETED` with a result |

- [ ] **Step 2: Prove that they can fail.** For each test, break the matching line in the app for a moment, and see the test fail. For recall this is `knowledge=recall` in `main.py`; for learnings, `learnings=learnings`. Put the line back. Write the seven failures into the report.
- [ ] **Step 3: `test-fast.sh`.** Create the test environment, start `make check`, `check-docs.sh all` and `uv run pytest -q -m wiring tests/wiring` at the same time, and wait for all three. Print one line for each job, with its seconds. Print the whole output of a failed job. Exit 1 when one failed.
- [ ] **Step 4: Test the cleanup.** Press Ctrl-C after 10 seconds. Expected: no `test_` database of this run, no port-forward of this run, no pytest process.
- [ ] **Step 5:** Run `make test-fast` three times. Expected: three passes, each below 3 minutes. Then run it twice at the same time. Expected: both pass. Commit: `test: fast tests of the whole app`.

### Task 5: `verify-chain.sh` and `make test-branch`

**Files:** Create `scripts/verify-chain.sh`. Modify `scripts/test-env.sh`, `Makefile`, `CHANGELOG.md`, `reference/make-targets.mdx`.

**Interfaces:**
- `scripts/verify-chain.sh local|cluster`. `local` starts `uv run uvicorn agno_demo.main:app` on a free port, with `POSTGRES_DB=$TEST_DB`, `SYSTEM2_MODEL=qwen3:1.7b`, `AGNO_TELEMETRY=false`, `OTEL_SERVICE_NAME=agno-demo-app` and forwarded addresses. `OLLAMA_HOST` follows `MODEL_SERVER`.
- `test-env.sh` also produces `take_live_lock` and `release_live_lock`: the folder `${TMPDIR:-/tmp}/agno-demo-live.lock`, made with `mkdir`, with the process id inside.
- `CHAIN_LIMIT_S`, default 900. The time starts after the lock.

- [ ] **Step 1: The checks.** Take the exact conditions from the scripts of today:

| Evaluation | Checks (source) |
| --- | --- |
| before | `profile` once, not a check (m8) |
| 1, NVDA | `evaluate`, `delegation`, `team_session` (m3), `workflow` (m4), `review` (m6), `feedback` (m4), one learning for each note (m8) |
| 2, AMD | `digest_in_trace` (m4), `recall` (m5) |

- [ ] **Step 2: The three results.** `NOT RUN` in `local` mode when: evaluation 1 has no `market` score; the sectors differ; the Leader did not ask the Market Analyst in evaluation 2; the time is over. In `cluster` mode the first three are `FAIL`, as today. The last line is `PASSED`, `FAILED` or `INCOMPLETE`, with the seconds and both load averages.
- [ ] **Step 3: Test the results without the model.** `CHAIN_LIMIT_S=5`: exit 3, `INCOMPLETE`, every check named. A wrong `OLLAMA_HOST`: exit 1, `FAILED evaluate`.
- [ ] **Step 4: Test the lock and the cleanup.**

| Case | Expected |
| --- | --- |
| Two runs at the same time | the second prints `waiting for another live run (pid N)` and starts later; the wait is not in its seconds |
| `kill -9` on a run, then a new run | the new run removes the old lock and starts |
| Ctrl-C in evaluation 1 | no app process, port-forward, lock or test database of this run |
| `make auth-on` is active | the branch run passes; the pod's Secret is unchanged |

- [ ] **Step 5:** Compare the demo database before and after: the same number of rows in `evaluations` and `feedback`. Run `make test-branch` twice. Expected: each ends within 15 minutes, with `PASSED`, or with `INCOMPLETE` for a model choice. Commit: `test: two shared live evaluations for a branch`.

### Task 6: The chain in `make verify`

**Files:** Create `scripts/verify-all.sh`. Modify `scripts/verify-chain.sh`, `Makefile`, `CHANGELOG.md`, `README.md`, `docs/design.md`, `reference/make-targets.mdx`.

**Interfaces:** `make verify` calls `scripts/verify-all.sh`. `scripts/verify-m0.sh` to `verify-m8.sh` keep working one by one.

- [ ] **Step 1: Evaluation 3 in `cluster` mode.** Switch to `FEEDBACK_MODE=learning`, call `/profile` once, evaluate NVDA, and check `learning_in_trace` as `verify-m8.sh` does. Do not check that the moved note is absent: learnings do not use the sector. Then delete our own notes from `public.feedback`, `ai.feedback_notes` and `ai.feedback_learnings`, by the random word of this run.
- [ ] **Step 2: `verify-all.sh`.** Save the ConfigMap values and the model-server choice. Run with `MODEL_SERVER=cluster`: m0, set `qwen3:1.7b`, m1, m2, `verify-chain.sh cluster`, `verify-m5.sh models`, `verify-m6.sh confirm`, m7. Before each part, stop with exit 2 when the model is not `qwen3:1.7b`. After each part, report an Ollama restart. A failed part does not stop the others. The last line is `PASSED` or `FAILED`, with the seconds of each part.
- [ ] **Step 3: Put everything back,** also after Ctrl-C: model, `FEEDBACK_MODE`, `TEAM_MODE`, and the model-server choice. Test it with Ctrl-C during evaluation 3.
- [ ] **Step 4: One live test with sign-in on.** `make auth-on`, `CHAIN_LIMIT_S=900 scripts/verify-chain.sh cluster`, `make auth-off`. Expected: `PASSED` within 15 minutes, and our notes are gone from the three tables. When the model's choice makes a check fail, repeat once.
- [ ] **Step 5:** Run `make test-fast` and `shellcheck scripts/*.sh`. Expected: a pass, and no new warnings in the new scripts. Do not run `make verify` here: it runs once, in Task 7. Commit: `test: one shared chain for the full run`.

### Task 7: The full run, once, at the very end

Only when the pages, the videos and Tasks 0 to 6 are done.

- [ ] **Step 1:** Check that nobody uses the cluster and that the load average is below 15.
- [ ] **Step 2:** Run `make verify`. Expected: `PASSED`, about 40 minutes.
- [ ] **Step 3:** When a part fails: find the cause first (`check-test-env`), then repeat only that part.
- [ ] **Step 4:** Write the measured times into the spec, the README and `reference/make-targets`. Commit: `docs: measured times of the test levels`.
- [ ] **Step 5:** Final review of the whole branch by a fresh reviewer. Pushing needs the owner's yes.

### Task 8: Recall check for every sector

Added on 2026-12-29 after the full run. The spec's part "Recall does not depend on the Classifier" is the authority.

**Files:**
- Modify: `scripts/verify-chain.sh`
- Test: `tests/full_run/test_verify_chain.py`, `tests/full_run/fakes/kubectl`
- Modify: `README.md`, `site/src/content/docs/reference/troubleshooting.mdx`, the make-targets page, and every other text that describes the old rule of the chain

**Interfaces:**
- `$WORD`, `$NOTE` (`$WORD-same`) and `$OTHER` (`$WORD-other`) stay the short tokens for LIKE patterns.
- Sent text of both notes: token + `. Find recent news, the price trend and public opinion about Advanced Micro Devices, Inc.` `check_feedback` compares the whole text; `check_learning` and the trace checks use the token.
- In `ai.feedback_notes`, the row of a sector holds `$NOTE-<slug>` in place of `$NOTE`. The slug is the sector with `-` for each space.
- The sectors come from `SECTORS` in `src/agno_demo/profile.py`. No second list in bash.

- [ ] **Step 1: Failing tests** in `test_verify_chain.py`. Replace the two tests with different sectors:
  - `cluster, two sectors` (`technology`, `healthcare`): `PASS recall`, last line `PASSED after `, code 0
  - `local, two sectors`: the same
  - a copy for another sector is in a prompt: `FAIL recall`, last line `FAILED recall, after `, code 1
  - the moved note is in a prompt: `FAIL recall`
  - no copy in a prompt: `FAIL recall`
  - the number of stored copies is wrong: `FAIL recall`
  - a choice of the model (no `market` score, or the Market Analyst not asked) still gives code 3 in `local` and code 1 in `cluster`. The old tests covered these codes with the sectors.
- [ ] **Step 2: Run them.** `uv run pytest tests/full_run -q`. Expected: the new ones fail.
- [ ] **Step 3: Store the copies** in `first_evaluation`, next to the move of `$OTHER`, before evaluation 2. The row that the app wrote must have the sector of evaluation 1, and becomes the copy for that sector. Every other sector gets one new row with the same vector and its own `id`, `name`, `content_hash` and `meta_data`. Judge at once: exactly one row for each sector, else `FAIL recall`.
- [ ] **Step 4: Change `check_recall`.** Fail when `$OTHER`, or a copy for a sector other than that of evaluation 2, is in any `<references>` of that run. Pass when the copy for its sector is in at least one Analyst model call. Print both sectors and the number of calls. Remove `Recall needs one sector`. When the sector of evaluation 2 is not in `SECTORS`, say so in the `FAIL`.
- [ ] **Step 5: Try the SQL on a real Postgres.** The fakes do not run SQL. Use a new test database as `make test-branch` does, never the demo tables. Show: 12 rows, the right marks, `delete_own_notes` removes all, and the check fails for spans made by a filter that does not work.
- [ ] **Step 6: Pages.** Remove the sectors as a reason for `FAILED chain`, and the count 8 of 13 as a current fact. Keep the other two reasons. `scripts/verify-m5.sh` and its text on the pages keep the old rule: say clearly that only this script has it.
- [ ] **Step 7: Check and commit.** `uv run pytest tests/full_run -q`, `shellcheck scripts/*.sh`, `make check`, `make docs-check`, `make test-fast`. Commit only named files.
