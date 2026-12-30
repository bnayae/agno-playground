# Changelog

## One command for the whole demo (2026-12-30)

- New `make demo`. It starts Docker Desktop when Docker is off, waits for Kubernetes, runs `make up` and `make ports`, and opens the Aspire dashboard and `os.agno.com` in the browser. Ctrl-C closes the ports, and the pods stay. Like `make up`, it sets the model, `FEEDBACK_MODE` and `TEAM_MODE` back to the values in `deploy/`.
- `make demo` uses another port for Aspire, Postgres or Ollama when the normal one is taken, and says which one.
- New `make demo-down`. It scales all deployments to 0. The models and the data stay.

## Small faults of the make targets and the scripts (2026-12-29)

- Breaking: `make evaluate` now ends with an error when no run waits for review, for example after an error of the app or a timeout. It prints `No result to review` in place of `Not saved yet: make review ...`. Before, it always ended with exit code 0. A caller that evaluates in a loop must expect this.
- `make ports` has two new variables: `PG_PORT` (default 5432) and `OLLAMA_LOCAL_PORT` (default 11434). It now also warns when one of these two ports is in use. A variable with one of these names in your shell now changes the port.
- `make` now warns when Docker has less than 9.6 GiB, or less than 3.6 GiB when the models run on your machine. Before, the limit was 8 GiB for both. Fix: with Docker off, `scripts/preflight.sh` no longer stops with `mem_gb: unbound variable`.
- `make docs` and `make docs-check` now need `python3`, and wait for each other and for the site checks of `make test-fast` in the same folder, for at most 5 minutes.
- `make smoke` no longer blames the model when the run failed. The line is then `FAIL smoke: the run failed: ...`, and it says to look at the memory first.

## Clearer failures of the full run and the site checks (2026-12-28)

- `make verify` with the models on your own machine now says what it does before it moves them to the cluster: it starts the Ollama pod (6 GiB) and can download 1.9 GB. When this `make up` fails, the run stops with `FAILED` and exit code 1, and puts everything back. Before, it went on with the other parts.
- Fix: when the `make up` that brings the models back to your machine fails, `make verify` now ends with `FAILED put back` and exit code 1. Before, it could say `PASSED` while the Ollama pod was still there.
- `scripts/check-docs.sh` prints the whole output of a failed check below its `FAIL` line. Before, it printed the last 5 lines in the `FAIL` line itself. A caller that reads the reason from that line now finds only the npm script and its exit code there.
- `make check`, and so `make test-fast`, also tests the rules of `scripts/verify-all.sh` and `scripts/verify-chain.sh`: the last line, the exit code, the cleanup and the settings. These tests use fake programs and need no cluster.

## One shared chain for the full run (2026-12-28)

- `make verify` now runs the new `scripts/verify-all.sh`. M3 to M8 share three evaluations, where they needed eight before. The other checks of M0, M1, M2, M5, M6 and M7 run as before. The run took 14.5 minutes in our test. A busy machine needs longer.
- Breaking: a failed part no longer stops `make verify`. All parts run, and the last line starts with `PASSED` or `FAILED` and shows the seconds of each part. A caller that reads the output must look at this line.
- Breaking: `make verify` now runs on `qwen3:1.7b`, and always with the models in the cluster, also after `make model-server M=host`. When the app has another model or another feedback mode than `digest` before a part, the run stops with exit code 2. Before, it used the model of `deploy/base/app.yaml`.
- Exit codes of `scripts/verify-all.sh`: 0 passed, 1 failed, 2 wrong model or feedback mode, 128 + the signal after a signal. `make` turns 1 into 2, so a program that needs the code must call the script.
- At the end, and also after Ctrl-C, `make verify` puts back what it found: the model, `FEEDBACK_MODE`, `TEAM_MODE` and where the models run. Before, `make up` in M0 left the values of `deploy/base/app.yaml`. It does not change `deploy/.model-server`.
- `make verify` needs a deployed app. Run `make up` first. It refuses to start when `OLLAMA_HOST` of the app is not one of the two addresses that `make up` sets, because it could not put another one back.
- `make verify` holds the lock for live runs all the time. A `make test-branch` waits until it ends, and the other way round.
- `scripts/verify-chain.sh cluster` has a third evaluation and a new check `learning_in_trace`. It sets `FEEDBACK_MODE=learning`, restarts the app, and puts the mode back at the end. `CHAIN_LIMIT_S` is still 900 by default. `make verify` gives the chain 1800 seconds.
- `scripts/verify-chain.sh`, and so `make test-branch`, now ends with `FAILED cleanup` and exit code 1 when it cannot delete its notes or its test database, or cannot put the feedback mode back. The last line names what is left. Before, it printed a warning and could still say `PASSED`.
- `scripts/verify-m0.sh` to `scripts/verify-m8.sh` do not change and still work one by one.
- Fix: Ctrl-C during the start of a program no longer lets `make test-fast` or `make test-branch` wait until that program ends.
- Fix: `verify-chain.sh` no longer says that the Ollama pod restarted when it cannot read the number of restarts.

## Two shared live evaluations for a branch (2026-12-28)

- New `make test-branch`. It starts the app of your folder on your machine and evaluates NVDA and AMD on the real `qwen3:1.7b`. The limit is 15 minutes. It needs Ollama, Postgres and Aspire in the cluster, and the internet. With `make model-server M=host` it uses Ollama on your machine.
- Each run makes its own database `test_<8 letters>` and deletes it at the end. The database `agno` and the settings of the demo do not change. `make auth-on` has no effect on this run.
- The last line is `PASSED` (exit code 0), `FAILED` (1) or `INCOMPLETE` (3). `INCOMPLETE` means that nothing failed, but at least one check did not run. It is not a pass. `make` turns 1 and 3 into 2, so a program that needs the code must call `scripts/verify-chain.sh local`.
- Only one live run at a time: a second one prints `waiting for another live run (pid N)`. The wait does not count in the 15 minutes.
- `scripts/verify-chain.sh cluster` runs the same checks on the app in the cluster, with the demo database. It refuses to start the evaluations when the app does not use `qwen3:1.7b` and the feedback mode `digest`. It deletes its own notes, and its two evaluations stay.
- `CHAIN_LIMIT_S` changes the limit, in seconds.
- `scripts/test-env.sh` stops each SQL call after 30 seconds, and after 15 seconds in the cleanup. So `make test-fast` and `make test-branch` fail when Postgres hangs. They do not wait forever.

## Fast tests of the whole app (2026-12-28)

- New `make test-fast`. It runs `make check`, `scripts/check-docs.sh all` and the new wiring tests at the same time. The target is 3 minutes. It needs Postgres in the cluster, but no model. The first run in a new folder also needs the internet, because it runs `npm ci` in `site/`.
- The wiring tests in `tests/wiring/` run the real app, agno and Postgres. Only Ollama, Yahoo, web search and Hacker News are fake. They cover review, traces, the ticker of the run, the digest, recall, learnings and tool confirmation.
- Each run makes its own database `test_<8 letters>` and deletes it at the end. The database `agno` is not used. Without Postgres the run fails, it never skips.
- Plain `pytest` and `make check` leave out the wiring tests (pytest marker `wiring`) and still need no cluster.

## Fix: a new cluster can download its models again (2026-12-28)

- `ollama pull` fails for three of the four models with `http: no Location header in response` (Ollama issue 20912). The job `ollama-pull` has a new first step, `small-files`, with the image `curlimages/curl:8.20.0`. It sends the small files of each model to Ollama, checked by their hash. Then the pull works as before. Each retry is a new pod that starts from the first step, so a failed pod can stay in `make status`. A cluster that has its models downloads nothing.
- What you must do: a cluster with the old job refuses the new one (`field is immutable`), and `make up` stops with `The pull job or its model list changed: run make pull-models, then make up`. Run these two commands once.

## Choose where the models run (2026-12-28)

- New `make model-server M=cluster|host`. `cluster` is the default and works as before. With `host`, the app uses Ollama on your own machine with `qwen3:1.7b`, and the Ollama pod is not deployed. The volume `ollama-data` stays. Only a Mac with an M1 Pro was tested.
- The choice is saved in `deploy/.model-server` (ignored by git), so `make up` keeps it. The variable `MODEL_SERVER` wins over the file. `scripts/model-server.sh show` prints the choice.
- `make up`, `make pull-models`, `make ports`, `scripts/verify-m0.sh` and `scripts/verify-m5.sh` follow the choice. With `host`, the checks about the pull job print `NOT RUN`.
- New `deploy/host/`, `scripts/model-server.sh`, `scripts/verify-model-server.sh` and ADR 0008.
- When `ollama pull` fails on your machine with `http: no Location header in response` (Ollama issue 20912), the script sends the small files of the model to Ollama through its API and tries again.

## The app sends the context length (2026-12-28)

- Every chat request to Ollama now carries `options={"num_ctx": 8192}` (`OLLAMA_CONTEXT` in `agno_demo.models`). An Ollama outside the cluster can pick a smaller default. The pod already uses 8192, so it behaves as before. The embedder does not send it.
- The trace attribute `llm.invocation_parameters` now includes `options`. The Leader and the Classifier have the attribute too now.

## Fix: fundamentals and peers of the wrong company (2026-12-24)

- In an evaluation, `get_stock_fundamentals`, `get_analyst_recommendations` and `peer_fundamentals` now also use the run's ticker, whatever `symbol` the model passes. They log the same warning as `price_trend` when the two differ. Without a ticker in the run, they use the model's `symbol`, as before.
- The schemas that the model sees are unchanged.
- The warning now comes from the logger `agno_demo.tools.run_ticker` (was `agno_demo.tools.prices`).
- The results of `get_analyst_recommendations` and `peer_fundamentals` now start with a line that names the company: `Analyst recommendations for AMD:` and `Companies similar to AMD:`. The error texts and `no peers found for <ticker>` are unchanged.
- Breaking: the result of `get_analyst_recommendations` is no longer plain JSON. Code that parses it must skip the first line.

## Fix: prices of the wrong company (2026-12-24)

- In an evaluation, `price_trend` now fetches the prices of the run's ticker, whatever `symbol` the model passes. When the two differ, it logs one warning. Without a ticker in the run (a chat in AgentOS), it uses the model's `symbol`, as before. The schema that the model sees is unchanged.
- Breaking: `TeamRunner` (`agno_demo.evaluate`) is now `(prompt, session_id, sector, ticker)`. Custom team runners passed to `build_app(team_runner=...)` or `build_workflow(team_runner=...)` must take the ticker.
- Breaking: `run_team(team, prompt, session_id, knowledge_filters=None, ticker=None)` passes the ticker to `Team.run` as `dependencies={"ticker": ...}`. A `TeamRunnable` must accept `dependencies`. A caller that leaves `ticker` out gets the old behaviour.
- Breaking: `run_team_check` (`agno_demo.evals.team_check`) also passes `dependencies`, so its team must accept it.
- `make evals` reports a problem when `price_trend` returned another company than the case's ticker, and shows the symbol the model asked for as a note.

## M8 fixes (2026-12-23)

- `AllNotes` now takes named indexes (`AllNotes({"recall": ..., "learnings": ...})`, was a list) and raises `NotesNotIndexed` with the names of the stores that failed. Callers that built `AllNotes([...])` must pass a dict.
- `POST /feedback` indexes each note on its own: a failed note no longer stops the others. The page says `Saved, but recall indexing failed for <k> of <n> notes (<stores>).`
- `scripts/verify-m8.sh` restores the `FEEDBACK_MODE` it found (not always `digest`) and ignores a second Ctrl-C during that restore.
- `scripts/verify-m4.sh` and `scripts/verify-m5.sh` also delete the learnings their notes create.

## M8: Feedback as learnings (2026-12-22)

- New setting `FEEDBACK_MODE` (`digest`, the default, or `learning`); the app refuses to start on any other value. New ConfigMap key `FEEDBACK_MODE: digest`.
- `POST /feedback` also saves each note as a learning in the new table `ai.feedback_learnings`. If that fails, the ratings stay saved and the page says "Saved, but recall indexing failed.".
- New optional `learnings` parameter on `build_app`, `build_team`, `build_members` and every `build_<x>_analyst`. In `learning` mode the Analysts and the Leader get no Feedback Digest.
- New `make feedback-mode M=digest|learning` and `scripts/verify-m8.sh`; `make verify` runs M0–M8.
- Not breaking: new parameters have defaults, and `digest` mode keeps today's prompts.

## M7: Evals (2026-12-22)

- Added `agno_demo.evals` (`python -m agno_demo.evals`) and `make evals`: Classifier accuracy, confidence vs correctness, team reliability and performance in one report. Results also go to agno's `agno_eval_runs` table.
- Added `scripts/verify-m7.sh`; `make verify` now runs M0–M7.
- No breaking change.

## M6: Review before save (2026-12-21)

- `POST /evaluate/{ticker}` no longer saves the evaluation. It pauses before the store step and the reply adds `status: "paused"` and `review_url: "/review/{run_id}"`. To save, POST the form field `decision=approve` to `/review/{run_id}` (`decision=reject` discards the run). Then `/feedback/{run_id}` works.
- `GET/POST /feedback/{run_id}` for a run that is not saved returns 404 `no saved evaluation <run_id>; review it at /review/<run_id>` (was `unknown run`).
- `EvaluateStep` has a new required field `run_id`. `WorkflowResult` has a new field `outcome` (`paused`, `saved`, `rejected`).
- `run_workflow` returns a paused run. Use `resume_workflow(workflow, run_id, approve)` to finish it.
- The Evaluation Team has `PromptInjectionGuardrail`: a Team input with a known injection phrase (the company name, or a chat message) now fails the run; an evaluation fails with 502 `team run failed`. It does not check Yahoo text, Feedback Digests or tool results.
- New dependency `pyjwt` (needed by AgentOS auth). New AgentOS agent `guarded-analyst`.

## M5: Six Analysts and sector Recall (2026-12-21)

### Changed (breaking)

- `TeamRunner` (`agno_demo.evaluate`) is now `(prompt, session_id, sector)`. Custom team runners passed to `build_app(team_runner=...)` must take the sector.
- `run_team(team, prompt, session_id, knowledge_filters=None)` passes `knowledge_filters` to `Team.run`. A `TeamRunnable` must accept it.
- A Scorecard can now hold up to six dimensions: `fundamentals`, `risk` and `peer` join `news`, `market` and `sentiment`.
- Ollama needs a third model, `nomic-embed-text`. After pulling this change, run `make pull-models` (`make up` says so).

### Added

- Fundamentals, Risk and Peer Analysts. In `coordinate` mode the Leader still has 3 calls, so it asks at most 3 of the 6.
- `build_app(notes=..., knowledge=...)`: `POST /feedback` stores each note in `ai.feedback_notes` for sector Recall.
- `EMBED_MODEL` setting (default `nomic-embed-text`).

## M4: Evaluation Workflow and feedback (2026-12-21)

### Changed (breaking)

- `POST /evaluate/{ticker}` now runs the Evaluation Workflow. The trace of an evaluation belongs to the workflow run, so `ai.agno_traces.run_id` is the reply's new `run_id`. Looking up a trace by `team_run_id` returns nothing. Callers must use `run_id`.
- An unexpected error during an evaluation now returns 502 `evaluation failed: <message>` instead of 500.

### Added

- `run_id` in the `POST /evaluate/{ticker}` reply.
- `GET /feedback/{run_id}` (HTML form) and `POST /feedback/{run_id}`.
- The app creates the `public.evaluations` and `public.feedback` tables at startup, so it needs Postgres to start.
