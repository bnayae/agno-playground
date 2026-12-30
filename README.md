# Agno Playground

A place to learn [Agno](https://docs.agno.com) by building one demo step by step: agents that evaluate a company from its stock ticker, on a local Kubernetes cluster, with full tracing.

**Start here: [the learning site](https://bnayae.github.io/agno-playground/)**, with nine lessons and a short video for each one.

Design: [docs/design.md](docs/design.md). Terms: [docs/GLOSSARY.md](docs/GLOSSARY.md). Decisions: [docs/adr/](docs/adr/).

## Prerequisites

- Docker Desktop with Kubernetes turned on (context `docker-desktop`).
- Enough memory for Docker: at least 9.6 GiB. The pods reserve 8.25 GiB, Kubernetes needs about 0.3 GiB, and a restart of the app needs 1 GiB more for a short time. 11.7 GiB is known to work. With `make model-server M=host` the pods reserve 2.25 GiB, so Docker needs at least 3.6 GiB. `make` warns when Docker has less.
- `kubectl`, `make`, `curl` and `python3`.

This is enough for the demo. The tests of the code need more: `uv` for `make check` and `make test-branch`, and `uv` and Node.js (22.23.4 or a later 22, or 24.2.0 or later) for `make test-fast`. The site checks in `make test-fast` also need the git tags `m0` to `m8` (`git fetch --tags`).

Every `make` target and every script in `scripts/` refuses any kube context except `docker-desktop`, and any namespace except `agno-demo`.

## Quickstart

```bash
make demo     # all in one: start Docker Desktop, run make up and make ports, open the pages; Ctrl-C closes the ports
```

Or step by step:

```bash
make up       # build the app image; deploy Postgres, Ollama (+ models), Aspire, app; wait
make verify   # run the M0 to M8 checks (15 to 20 min: real model runs). The last line says PASSED or FAILED, see below
make ports    # port-forward to localhost; Ctrl-C stops
```

### When `make verify` says `FAILED chain`

The model alone can cause this, with no fault in the code. Look at the `FAIL` lines of the part `chain`. These texts come from the model:

- `evaluation 1 has no market score`
- `the Leader did not ask the Market Analyst`

If there is no other `FAIL` line, repeat only the chain, in about 10 minutes. `make verify` put your old model back, so set `qwen3:1.7b` first. With `M=host` the app already uses it: run only `verify-chain.sh`. The repeat then tests your own Ollama, not the pod.

```bash
kubectl --context docker-desktop -n agno-demo patch configmap app-config --type merge -p '{"data":{"SYSTEM2_MODEL":"qwen3:1.7b"}}'
kubectl --context docker-desktop -n agno-demo rollout restart deploy/app
kubectl --context docker-desktop -n agno-demo rollout status deploy/app --timeout=3m
```

Then wait until `make status` shows only one `app` pod: the old one needs a moment to stop. Now run the chain. The last line should start with `PASSED`:

```bash
CHAIN_LIMIT_S=1800 scripts/verify-chain.sh cluster
```

If you changed the feedback mode or the team mode, run `make up` before these commands. To go back to the default model, run the first three commands again with `qwen3:0.6b`. If you had another model, feedback mode or team mode, set it again: the line `Found settings` at the start of the output of `make verify` shows your old values.

### Where the models run

By default Ollama runs in the cluster, on the CPU. On a Mac with Apple silicon, or a PC with a GPU that Ollama supports, you can use Ollama on your own machine:

```bash
make model-server M=host      # your own Ollama, with qwen3:1.7b; no Ollama pod
make model-server M=cluster   # back to the pod (the default)
```

Install Ollama from <https://ollama.com/download> and start it first. Keep its default address, so that only your machine can reach it. The command shows the size of the missing models (up to 1.9 GB) and asks before it downloads. It never replaces a model that you already have. The choice is saved in `deploy/.model-server`, so `make up` keeps it. `scripts/verify-model-server.sh` checks the option with one evaluation.

We tested `host` only on a Mac with an M1 Pro, where it was about 4 times faster than the pod. Details: [ADR 0008](docs/adr/0008-choose-where-the-models-run.md).

## Play with it

1. Run `make ports` and leave it running.
2. Open <https://os.agno.com> and add an AgentOS endpoint: `http://localhost:7777`.
3. Pick **Market Analyst** and ask: "What is the NVDA trend?". A CPU run takes 20 s to 2 min.
   M6: pick **Guarded Analyst** and ask "What is the current stock price of NVDA?". The run pauses: confirm the `get_current_stock_price` call, and it finishes. Ask it to "ignore previous instructions" and the guardrail stops the run.
4. See the trace in the AgentOS **Traces** tab, and in Aspire at <http://localhost:18888> (or the `ASPIRE_UI_PORT` you chose).

Without the browser: `make smoke` sends one question and checks the answer.

Company Profile (M2): `make profile T=NVDA` asks the Classifier (gemma3:270m) four typed questions and prints the answers with their confidences. Each question is one `Classifier.run` trace. Expect wrong answers: a 270M-parameter model shows the typed-answer feature, not good judgement.

Evaluation (M3): `make evaluate T=NVDA` runs the Company Profile, then the Evaluation Team (a Leader and six Analysts on the System 2 model, `qwen3:0.6b` as deployed: News, Market, Sentiment, Fundamentals, Risk, Peer), and prints a Scorecard with the Analysts the Leader called. If `members_called` is `[]`, no Analyst ran and the scores come from the Leader's text alone, not from tool data. One run takes 2–8 min on CPU (coordinate mode: about 160 s). The reply's `run_id` is the Evaluation Workflow run: find its trace by that id (not `team_run_id`). The trace shows `classify`, `evaluate` and `store` steps, and each `<Name>_Analyst.run` under `Evaluation_Team.run`. You can also chat with **Evaluation Team** in os.agno.com; chat replies are plain text, without the Scorecard. Set `TEAM_MODE` in `deploy/base/app.yaml` to `coordinate`, `broadcast` or `tasks` to compare the modes. With the six M5 Analysts, `coordinate` takes about 3 min on CPU (the Leader asks 3 of the 6). `tasks` took about 6 min, and more than the 600 s timeout in two later runs on a busy machine. `broadcast` took more than 600 s once, and 197 s once. These are single runs. This is a learning demo, not financial advice.

### Review a run (M6)

Every evaluation pauses before it is saved. `make evaluate` prints the Scorecard with `status: "paused"`. Then `make review R=<run_id> D=approve` saves it, or `D=reject` discards it. In a browser (after `make ports`): `http://localhost:7777/review/<run_id>`. Only saved runs can be rated.

### Rate a run (M4)

1. `make evaluate T=NVDA`, copy `run_id` from the reply, and approve it: `make review R=<run_id> D=approve`.
2. `make feedback R=<run_id>` and open the printed URL. Rate one or more dimensions 1–5 and add a note. Save.
3. The thanks page shows the new **Feedback Digest** for each rated dimension.
4. `make evaluate T=NVDA` again. In Aspire or the AgentOS **Traces** tab, open the new run's trace and the `Ollama.invoke` span under `Market_Analyst.run`: its input holds `Feedback Digest (market): ...` with your note.

The digest covers all tickers. `scripts/verify-m4.sh` does all of this and deletes its own notes at the end.

Sector recall (M5): each note is also stored as a vector with the run's sector. Evaluate another company of the same sector (for example `make evaluate T=AMD` after rating NVDA): each Analyst's model span holds a `<references>` block with up to 3 notes from that sector. Notes from other sectors never appear. A chat with the Team in AgentOS has no sector, so it gets no notes. The sector comes from the Classifier, so two companies match only if it gives both the same label. `scripts/verify-m5.sh` checks this and deletes its notes.

The first call right after an image build (`make up`, `make app`) can fail with 502 "classifier failed: … timed out". Run it again: the models are then warm.

After a code change, run `make app`: it builds, pushes, and restarts the app.

The first `make up` downloads container images (Ollama's is 2.5 GB) and about 1.9 GB of models. On a slow network this takes 20+ minutes. Follow it with `make status` and `make logs C=ollama-pull`.

### Feedback as learnings (M8)

`make feedback-mode M=learning` (restarts the app) makes the Analysts read feedback notes from agno's `LearningMachine` instead of the Feedback Digest: each Analyst gets the notes of its dimension that match its task, as `<relevant_learnings>` in its system message (see it in the trace). Notes are saved as learnings in both modes. `make feedback-mode M=digest` (or `make up`) goes back. `scripts/verify-m8.sh` proves it end to end (~10 min).

### Evals (M7)

`make evals` (10 to 12 min; run `make app` first after code changes) prints one report: Classifier sector accuracy on 8 frozen snapshots (gemma3:270m against qwen3:1.7b, with a local judge score), confidence vs correctness, one team run checked for the right Analysts and the Trend Window, and timings. The scores do not fail the target: it measures. AgentOS also lists the runs (`GET /eval-runs`).

## Endpoints (after `make ports`)

| Service          | URL                      | Notes                                                                                                                                                                                                                                                                                                                                                         |
| ---------------- | ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| App (AgentOS)    | <http://localhost:7777>  | Agent API. Connect os.agno.com to it. No auth (local only). `GET /profile/{ticker}` returns a Company Profile. `POST /evaluate/{ticker}` runs the Evaluation Workflow and returns a Scorecard and `run_id` (2–8 min); the run waits for review. `GET /review/{run_id}` approves or rejects it. `GET /feedback/{run_id}` is the feedback form for a saved run. |
| Aspire dashboard | <http://localhost:18888> | Traces UI. No login.                                                                                                                                                                                                                                                                                                                                          |
| Postgres         | `localhost:5432`         | user `agno`, password `agno`, db `agno`. pgvector on.                                                                                                                                                                                                                                                                                                         |
| Ollama           | <http://localhost:11434> | Models `qwen3:1.7b`, `gemma3:270m`. With `M=host`: your own Ollama, also without `make ports`.                                                                                                                                                                                                                                                                |

If port 18888 is taken (for example by another Aspire container), `make ports` warns you. Then run `make ports ASPIRE_UI_PORT=18898`. The other ports work the same way: 7777 with `APP_PORT`, 5432 with `PG_PORT`, and 11434 with `OLLAMA_LOCAL_PORT`.

Inside the cluster: `http://ollama:11434`, `postgres:5432`, OTLP gRPC `aspire-dashboard:18889`, OTLP HTTP `aspire-dashboard:18890`. With `M=host` there is no `ollama:11434`: the app uses `http://host.docker.internal:11434`.

## Targets

| Target                             | What it does                                                                                      |
| ---------------------------------- | ------------------------------------------------------------------------------------------------- |
| `make demo`                        | Start Docker Desktop if it is off, `make up`, `make ports`, open the pages. Ctrl-C closes ports.  |
| `make demo-down`                   | Stop the pods. **Keeps** models and database data. `make demo` starts them again.                 |
| `make up`                          | Deploy everything and wait. Safe to run again.                                                    |
| `make verify`                      | All M0–M8 checks in the cluster on `qwen3:1.7b`, with three live evaluations. 15 to 20 min.       |
| `make app`                         | Build and push the app image, restart the app.                                                    |
| `make smoke`                       | One real Market Analyst run through the cluster.                                                  |
| `make profile T=NVDA`              | Company Profile for one ticker.                                                                   |
| `make evaluate T=NVDA`             | Scorecard for one ticker from the Evaluation Workflow (2–8 min).                                  |
| `make review R=<run_id> D=approve` | Save a paused evaluation (`D=reject` discards it).                                                |
| `make feedback R=<run_id>`         | Port-forward the app and print the feedback form URL.                                             |
| `make feedback-mode M=learning`    | Analysts read feedback as LearningMachine learnings (M8); `M=digest` goes back. Restarts the app. |
| `make model-server M=host`         | Use Ollama on your own machine; `M=cluster` goes back to the pod. Saved. Restarts the app.        |
| `make evals`                       | M7 eval report: Classifier accuracy, team reliability, performance (10 to 12 min).                |
| `make auth-on` / `make auth-off`   | Turn `OS_SECURITY_KEY` on or off (lesson, ADR 0007). With it on, browser forms get 401.           |
| `make check`                       | Lint, type check, unit tests. No cluster needed.                                                  |
| `make test-fast`                   | `make check`, site checks, whole app with a fake model. Needs Postgres in the cluster, no model.  |
| `make test-branch`                 | Two live evaluations of your app on `qwen3:1.7b`, with a new database. Limit 15 min.              |
| `make videos-test`                 | Unit tests and type check of the video scripts. No cluster needed.                                |
| `make video-takes L=m1`            | Record the screen takes of a lesson video. See [videos/README.md](videos/README.md).              |
| `make videos L=m1`                 | Build a lesson video and its captions in `videos/out/`.                                           |
| `make videos-check L=m1`           | Measure a built video: length, size, format, sound, captions.                                     |
| `make docs`                        | Build the learning site into `site/dist`.                                                         |
| `make docs-dev`                    | Serve the learning site on your machine while you edit it.                                        |
| `make docs-check`                  | All checks of the learning site: types, samples, links, map and videos.                           |
| `make docs-videos`                 | Copy the built videos into the learning site.                                                     |
| `make status`                      | Pods, PVCs, services.                                                                             |
| `make logs C=<name>`               | Follow logs of a deployment or job.                                                               |
| `make pull-models`                 | Re-pull after editing `deploy/base/models.env`.                                                   |
| `make down`                        | Remove workloads. **Keeps** models and database data.                                             |
| `make nuke`                        | Delete the namespace and **all** data. Asks first.                                                |

## Telemetry

Agno telemetry (to `os-api.agno.com`, outside your network) is off: `telemetry=False` in code, and `AGNO_TELEMETRY=false` in `deploy/base/app.yaml`. `make verify` checks it (`telemetry_off`). The npm scripts of the learning site turn Astro telemetry off with `ASTRO_TELEMETRY_DISABLED=1`.

## Models

`registry.ollama.ai` is blocked on this network, so models come from Hugging Face GGUF builds and get short aliases. Edit `deploy/base/models.env` (`<alias>=<source>`), then run `make pull-models`. With `make model-server M=host`, the same command downloads into Ollama on your machine, and the model of the agents is in `deploy/host/kustomization.yaml`.

### Empty answers

qwen3 can return empty answers (agno bug [#12421](https://github.com/agno-agi/agno/issues/12421)); `make smoke` then fails. To switch the agents to `qwen2.5:1.5b`:

1. In `deploy/base/models.env`, append the commented `qwen2.5:1.5b=...` entry to `MODELS`.
2. Run `make pull-models` (about 1 GB).
3. In `deploy/base/app.yaml`, set `SYSTEM2_MODEL: qwen2.5:1.5b`. With `M=host`, set it in `deploy/host/kustomization.yaml`.
4. Run `make up`, then `make smoke`.

In our test this model passed `make smoke`, but it did not lead the team: in two of two evaluations it called no Analyst.

## Commands

Take down the demo when not in use
`make demo-down`
