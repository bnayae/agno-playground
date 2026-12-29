# Agno Playground: Company Evaluation Demo

Status: accepted design, 2026-12-16. Built in milestones M0 to M8.

## Goal

This repo is a place to learn [Agno](https://docs.agno.com) (version 3.x) by building one demo, step by step.
The demo evaluates a company from its stock ticker. Several agents work on it, and a **Leader** decides which ones to use.
A person then rates the result. The next run reads those ratings and adjusts.

Every milestone must stay small and runnable. Simple beats complete.

Terms in **bold** are defined in [GLOSSARY.md](GLOSSARY.md). Decisions with trade-offs are in [adr/](adr/).

## What it shows

| Agno capability | Where it appears |
| --- | --- |
| Agent + toolkits | M1 Market Analyst (`YFinanceTools`) |
| Structured output (`output_schema`) | M2 **Classifier**, M3 **Scorecard** |
| Team (`coordinate`, `broadcast`, `tasks` modes) | M3 **Evaluation Team** |
| Session storage (`PostgresDb`) | M3 |
| Workflow (`Step`, function steps) | M4 **Evaluation Workflow** |
| Context injection from our own data | M4 **Feedback Digest** |
| Knowledge + PgVector | M5 **Feedback** recall |
| Human-in-the-loop (`HumanReview`, tool confirmation) | M6 |
| Guardrails, pre/post hooks, reasoning tools | M6 |
| AgentOS (API, Traces view) | M1 onward |
| Evals (`AccuracyEval`, `ReliabilityEval`, `PerformanceEval`) | M7 |
| `LearningMachine` | M8 (optional) |

## Architecture

```text
            ticker
              │
   ┌──────────▼───────────┐
   │  Evaluation Workflow │  (deterministic shell)
   └──────────┬───────────┘
   step 1     │  Classifier (System 1, gemma3:270m)
              │  → Company Profile
   step 2     │  Evaluation Team (System 2, qwen3:1.7b)
              │    Leader ── delegates ──► News / Market / Sentiment
              │                            (+ Fundamentals / Risk / Peer in M5)
              │  → Scorecard
   step 3     │  Review: a person approves (M6), then save Evaluation Run
              ▼
   Feedback form  ──►  feedback table  ──►  Feedback Digest on next run
```

### Runtime (all in Kubernetes)

Docker Desktop Kubernetes, kind mode (node `desktop-control-plane`). Namespace `agno-demo`.

| Component | Image / tech | Notes |
| --- | --- | --- |
| `ollama` | `ollama/ollama` | CPU only. Docker Desktop for Mac cannot pass the Metal GPU to containers. Models live on a PVC. |
| `ollama-pull` Job | `ollama/ollama`, `curlimages/curl` | Pulls models into the PVC on first `make up`. The first step sends the small files that `ollama pull` cannot get (Ollama issue 20912). |
| `postgres` | `pgvector/pgvector` | Agno sessions, traces, knowledge, our feedback table. |
| `aspire-dashboard` | `mcr.microsoft.com/dotnet/aspire-dashboard` | OTLP receiver + trace UI. Unsecured, local only. |
| `app` | our image | AgentOS (FastAPI) + feedback form. Auth off ([ADR 0007](adr/0007-agentos-auth-off-locally.md)). |

Access: `make ports` runs `kubectl port-forward`. App `:7777`, Aspire UI `:18888`, Postgres `:5432`.
The os.agno.com control plane connects from the browser to `http://localhost:7777`.

Images: host builds are not visible to the kind node (`imagePullPolicy: Never` fails; tested in M0 with `make image-check`).
A `registry:2` container `agno-registry` on `localhost:5001` serves our images, and the node pulls `localhost:5001/<image>`. It runs in Docker, not Kubernetes. It is plumbing only.

Docker Desktop has about 11.7 GB RAM, shared with other work (see the known limit below). Ollama uses about 2.5 GB with the settings below and qwen3:1.7b.

**Known limit: a shared Docker VM.** The Docker Desktop VM is shared with other work (other namespaces and plain Docker containers). On 2026-12-22 pods in other namespaces with no memory requests or limits filled the VM: free memory fell by about 5 GB in 2 minutes and swap ran out. The kernel's OOM killer then picks the process with the highest `oom_score` (resident memory plus `oom_score_adj`). Ollama was the biggest process, so it was killed 3 times at about 4.7 GB, below its own 6Gi limit (`OOMKilled`, exit 137). The evaluation then fails with `Server disconnected` (502), a Classifier timeout, or a 600 s timeout, and the kube API itself can time out.

Bypass: Ollama, app and Postgres have memory request = limit. The kubelet sets `oom_score_adj` from the request: Ollama 486 (was 872), app and Postgres 915 (were 968 and 979). Pods without requests get 1000, so the kernel kills them first. CPU stays without a limit, so speed does not change. This does not add memory: if the VM is still short, other work is killed or slows down. Check `kubectl get pods -A` for restart loops elsewhere before you blame agno. That was not enough: integration tests in plain Docker (testcontainers: mysql, postgres, localstack, started every few minutes) still filled the VM and Ollama was killed at 2.7 GB. So the deployed `SYSTEM2_MODEL` is `qwen3:0.6b` (about 0.5 GB loaded, against 2.0 GB for qwen3:1.7b; set in `deploy/base/app.yaml`). Accuracy is lower, which is acceptable for a demo. The code default stays `qwen3:1.7b`: set it back in the ConfigMap when the VM has room. Other options: a bigger Docker VM, or stopping the other work while you use the demo. CPU is the second limit: with the Mac at load average 180 (many parallel sessions) and the VM swapping, even a gemma3:270m call took 10 to 33 s (about 1 s normally), so the Classifier timed out. No pod setting fixes that: run the demo when the machine is quiet.

### Models

See [ADR 0001](adr/0001-local-models-cpu-ollama-in-kubernetes.md) and [ADR 0002](adr/0002-system-one-decision-model-port.md).

| Role | Model | Settings |
| --- | --- | --- |
| **System 2**, **Leader** | `qwen3:1.7b` | Thinking on. |
| **System 2**, **Analysts** | `qwen3:1.7b` | `request_params={"think": False}` to save CPU. Fall back to `qwen2.5:1.5b` (not pulled by default) if bug [#12421](https://github.com/agno-agi/agno/issues/12421) empties answers. |
| **System 2**, **Scorecard Writer** | `qwen3:1.7b` | No tools, `output_schema`, thinking off. |
| **System 1**, Classifier | `gemma3:270m` | No tools. Answers typed **Decision Questions** through an `output_schema`. |
| Embeddings (M5) | `nomic-embed-text` | **Recall** over feedback notes. 768 dimensions. Alias of `hf.co/nomic-ai/nomic-embed-text-v1.5-GGUF:Q8_0` (146 MB). Measured: 4.6 s cold, 0.35 s warm per embedding. `OLLAMA_MAX_LOADED_MODELS=3` keeps it loaded next to qwen3 and gemma3. |

Deployed today: `SYSTEM2_MODEL=qwen3:0.6b` (Leader and Analysts) because of the shared-VM memory limit above. `qwen3:1.7b` stays the code default and is still pulled.

Why these models: they are the smallest that keep each feature. `qwen3:1.7b` has tool calls and a thinking mode. `gemma3:270m` has no tool support, but Ollama forces its output into our JSON schema, so it can still give typed answers. Quality is low, and that is fine: the goal is to see the features work.

Ollama turns the output schema into a grammar. It enforces enums, so a Choice answer is always one of its labels. It ignores numeric bounds (`ge`/`le`): gemma gives confidences like `95` or `-1`. The adapter asks one question per call and normalises numbers in code (measured in M2).

Ollama memory tuning: `OLLAMA_CONTEXT_LENGTH=8192` (big enough for tool prompts), `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=3`, `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0` (halves the context cache). Pod limit `6Gi`: a `tasks`-mode team run peaked at about 3.96 GiB and was OOMKilled at 4Gi.

Model source: Hugging Face GGUF builds, aliased to the short names above ([ADR 0001](adr/0001-local-models-cpu-ollama-in-kubernetes.md)). Measured: both loaded use 2.5 GB; qwen3 answers a short prompt in about 20 s on CPU.

One env setting (`OLLAMA_HOST`) can point at the Ollama on the host when speed matters. The default stays in-cluster.

### Decision Model port

The **Classifier** follows the shape of TypeSafe's Jev "System One" model: typed questions in, answer + confidence out, no prose.
Jev is a hosted product, so it cannot run in the cluster. We copy its interface, not its model.

```python
class ChoiceQuestion(BaseModel):  # one of a fixed set of labels
    id: str
    text: str
    choices: list[str]

class ScoreQuestion(BaseModel):   # a number in a range
    id: str
    text: str
    low: float
    high: float

class Decision(BaseModel):
    question_id: str
    answer: str | float
    confidence: float  # 0..1, self-reported by gemma3:270m, not a true probability

class DecisionModel(Protocol):
    def decide(self, evidence: str, questions: list[ChoiceQuestion | ScoreQuestion]) -> list[Decision]: ...
```

First adapter: a `gemma3:270m` Agno agent. Later adapters (a Jev API client, a local zero-shot classifier) plug into the same port.

Questions for the **Company Profile**: sector, stage (early / growth / mature), risk tier, and **Trend Window** (week / quarter / year).

### Team

`Team(mode=TeamMode.coordinate)` by default. Env `TEAM_MODE` switches to `broadcast` or `tasks` to compare the modes in traces.
The **Leader** gets the **Company Profile** and each **Analyst**'s **Feedback Digest** in context. It is free to pick which **Analysts** to call.
This is the part that is not deterministic, on purpose ([ADR 0003](adr/0003-team-inside-workflow.md)). In our `coordinate` runs for lesson 3, `qwen3:1.7b` did not really choose: it asked for all six, and the tool call limit cut the list after three.

How M3 builds it (agno 3.3.4, `qwen3:1.7b` on CPU):

- The Leader has no `output_schema`. Ollama rejects a JSON schema together with tools (HTTP 400), and `tasks` mode skips agno's `parser_model`. A tool-free **Scorecard Writer** agent (`output_schema`) turns the Leader's text plus each Analyst's reply into a Scorecard draft. Code then clamps scores, removes duplicate dimensions and keeps only the dimensions of Analysts that replied. If no Analyst replied, the Writer scores all six dimensions from the Leader's text alone; `members_called: []` in the reply marks such a Scorecard as not based on tool data, and the M3 `delegation` check fails.
- A failed team run does not raise in agno: it returns `status=error` with the error text as content. `run_team` raises `TeamRunError`, and the route returns 502.
- `Team.tool_call_limit` caps the Leader: 3 calls in `coordinate`, 1 in `broadcast`. Since M5 there are six Analysts, so in `coordinate` at most 3 of them run, also when the Leader asks for all six ([ADR 0003](adr/0003-team-inside-workflow.md)). One `broadcast` call reaches all six. In `tasks` mode agno applies that limit per iteration, so `max_iterations=4` caps the loop instead (agno's default is 10). Without the cap, one live run delegated all three Analysts 5 times (512 s).
- In `tasks` mode the Leader gets one more rule: pass the task id to `execute_task` without square brackets. agno prints `Task created: [350d446d]`, and one live run copied the brackets, so no Analyst ran.
- Each evaluation runs in its own session (`eval-<ticker>-<id>`), because the same Team object also serves chat in AgentOS.

**Analysts:**

| Analyst | Milestone | Tools (free, no API key) |
| --- | --- | --- |
| News | M3 | `DuckDuckGoTools` (`search_news`), `hn_stories` (HN Algolia search) |
| Market | M1 | `price_trend(symbol, window)`: a short summary of Yahoo price history (start, end, change, min, max, 10 samples) |
| Sentiment | M3 | `hn_comments` (HN Algolia search), `DuckDuckGoTools` (`web_search`) |
| Fundamentals | M5 | `YFinanceTools`: `get_stock_fundamentals`, `get_analyst_recommendations` (about 300 characters each). Not `get_key_financial_ratios`: 9.9k characters for NVDA overflow the 8k context. In an evaluation both use the ticker of the run, and both results name it. |
| Risk | M5 | `DuckDuckGoTools` (`search_news`, `web_search`): lawsuits, regulation |
| Peer | M5 | `peer_fundamentals(symbol)`: Yahoo's similar symbols (top 3) with name, industry, market cap and P/E. These are "people also watch" tickers, not true competitors: NVDA gets TSLA, AMZN, AAPL. In an evaluation it uses the ticker of the run, and the result names it. |

### Scorecard

```python
class DimensionScore(BaseModel):
    dimension: Literal["news", "market", "sentiment", "fundamentals", "risk", "peer"]
    score: int        # 1..5
    rationale: str    # at most 2 lines

class Scorecard(BaseModel):
    ticker: str
    profile: CompanyProfile
    dimensions: list[DimensionScore]
    verdict: Literal["Attractive", "Neutral", "Concerning"]
    confidence: float  # 0..1
```

This is a learning demo, not financial advice. Accuracy is not a goal.

The Writer picks confidence as `low` / `medium` / `high` (0.3 / 0.6 / 0.9). A numeric confidence followed the 1–5 score scale in the spike and could not be normalised safely. Why the tools changed: `HackerNewsTools` cannot search, and the full price history overflowed the 8k context (722k tokens).

### Feedback loop

See [ADR 0004](adr/0004-feedback-digest-before-knowledge.md).

1. After a run, `GET /feedback/{run_id}` shows the **Scorecard** as a plain HTML form (no JavaScript, every value escaped). Each dimension gets an optional 1–5 rating and a note (up to 1000 characters).
2. The store step saves each run to `public.evaluations` (`run_id, ticker, sector, scorecard_json, members_called_json, team_session_id, created_at`). `POST /feedback/{run_id}` adds rows to `public.feedback` (`run_id, ticker, sector, dimension, rating, note, created_at`). The app creates both tables at startup (SQLAlchemy `create_all`), next to agno's `ai` schema.
3. M4: on the next run, each Analyst gets its **Feedback Digest**, built across all tickers: the average rating and the 5 newest notes (200 characters each). The Leader gets every digest.
   Format: `Feedback Digest (market): avg 2.8 from 4 ratings. Notes: 'only the last week matters for small caps'.` With no rows: `Feedback Digest (market): no feedback yet.` If the database is down: `Feedback Digest (market): unavailable.` and the run goes on.
   The instructions are a callable, so agno reads the digest again on every run.
4. M5 **Recall**: `POST /feedback` also stores each note as a vector in `ai.feedback_notes` (Agno `Knowledge` + `PgVector`, `nomic-embed-text`). The text is `<dimension> note on <ticker>: <note>`, the metadata `{sector, dimension, ticker, run_id, note_id}`. The note is written with `PgVector.upsert` keyed by `note_id`, not `Knowledge.insert`: insert logs a failed write and returns. If indexing fails, the ratings stay saved and the page says so.
   Every Analyst gets the same Knowledge with `add_knowledge_to_context=True` (no search tool call). The workflow passes `knowledge_filters={"sector": <this run's sector>}` to `Team.run`; agno hands that filter to each member with knowledge. Before the Analyst's model call, agno searches with the delegated task as the query and adds up to 3 notes of that sector to the message in a `<references>` block. Notes of other sectors never match. A run with no sector filter (a chat with the Team in AgentOS) gets no notes. All dimensions of the sector match: the Feedback Digest stays the per-dimension view.
   Facts we rely on (agno 3.3.4): a search error (embedder or database down) is logged and returns no notes, so the run goes on. Filter keys are validated (and possibly dropped) only in the agentic search tool and only with a `contents_db`; we use neither. `Knowledge` creates the table at startup, so the app needs Postgres to start (true since M4).

5. M8 **Learnings** (`FEEDBACK_MODE=learning`, agno `LearningMachine`): `POST /feedback` also saves each note as a learning in `ai.feedback_learnings` (both modes; the mode only decides what the Analysts read). Title `<dimension> feedback on <ticker> (<note_id>)`, text `A reviewer's note on the <dimension> analysis of <ticker>: <note>`, namespace = the dimension. In learning mode each Analyst has `learning=LearningMachine(learned_knowledge=…)` for its dimension, and no Feedback Digest; the Leader gets no feedback. Before the Analyst's model call, agno searches its namespace with the delegated task as the query and puts up to 5 matches in the system message as `<relevant_learnings>`. The store is recall-only: `LearningMode.AGENTIC` with `enable_agent_tools=False` and empty guidance (`RecallOnlyLearnings`). `make feedback-mode M=digest|learning` switches the mode (ConfigMap + restart); `make up` resets it to `digest`.

   | | Feedback Digest (M4) | Learnings (M8) |
   | --- | --- | --- |
   | Store | our `public.feedback` table | agno learned-knowledge store on `PgVector` (`ai.feedback_learnings`) |
   | What reaches the Analyst | average rating + 5 newest notes of its dimension, every ticker | up to 5 notes of its dimension that match the task text by meaning |
   | Ratings without a note | counted in the average | not stored (no text to learn) |
   | Leader | every digest | nothing |
   | Where in the prompt | an instruction line `Feedback Digest (market): …` | a `<relevant_learnings>` block in the system message |
   | Cost per Analyst run | two SQL queries | one embedding call + one vector search |
   | Trace evidence | `scripts/verify-m4.sh digest_in_trace` | `scripts/verify-m8.sh learning_in_trace` |

   Facts we rely on (agno 3.3.4): `LearningMode.ALWAYS` runs an extraction model call after every run; on qwen3:1.7b it took 130 s and saved invented learnings, so we never use it. AGENTIC's default guidance tells the model to call `search_learnings`/`save_learning`, so a tool-less store must return empty `instructions()`. A save whose title exists returns `True` and writes nothing, so every title holds a note id. A save whose vector write fails (embedder or Postgres down) also returns `True`, so `LearningNoteIndex` checks the row by its title (`name_exists`) and raises, and the page says indexing failed. Agent learning is silently off without `db`. A recall error is logged and swallowed: only the trace proves delivery.

The digest text appears in each span's prompt in the traces. That makes the loop visible.

### Control (M6)

- **Review**: the store step has `HumanReview(requires_confirmation=True, confirmation_message="Save this evaluation?")`. Every run pauses after the Scorecard. `POST /evaluate/{ticker}` returns the Scorecard with `status: "paused"` and `review_url`. `GET /review/{run_id}` shows it with **Approve** and **Reject** (plain HTML form). `POST /review/{run_id}` (`decision=approve|reject`) loads the paused run from the workflow db and calls `workflow.continue_run`. Approve saves the Evaluation Run; Reject skips the store step and nothing is saved. Only saved runs can be rated. A second decision gets 409, an unknown run 404.
- **Guarded Analyst** (chat only, in AgentOS): `get_current_stock_price` has `requires_confirmation`, so the run pauses until a person confirms the call (os.agno.com, or `POST /agents/guarded-analyst/runs/{run_id}/continue` with the confirmed tools). It also has `ReasoningTools` (`think`, `analyze`) and `PromptInjectionGuardrail`. It is not a Team member: a member that pauses inside the workflow is a different flow.
- **Guardrail on the Team**: `PromptInjectionGuardrail` in `pre_hooks`. It checks only the Team's input: the prompt with the ticker, company name and Company Profile, or a chat message. It does not see instructions (so not the Feedback Digests), the M8 learnings in an Analyst's system message, the Yahoo business summary (only the Classifier reads it, without a guardrail), or tool results. A match ends the run before any model call and the evaluation fails as `team` (502).
- **ReasoningTools stay off the Leader**: its `tool_call_limit` (3 in coordinate mode) is for delegations.
- **`OS_SECURITY_KEY`** is opt-in ([ADR 0007](adr/0007-agentos-auth-off-locally.md)). `make auth-on` stores a random key in Secret `os-security` (an optional `secretRef` of the app) and restarts the app; `make auth-off` removes it. With the key, AgentOS answers 401 on every route but `/health`, `/`, `/info` and the docs, including ours. The scripts and make targets send the bearer through `scripts/auth.sh`; a browser cannot, so the review and feedback forms stop working while auth is on.

### Evals (M7)

`make evals` runs `python -m agno_demo.evals` in the app pod and prints one report. An **Eval** measures the system against known answers; it is not an Evaluation. Exit 0 whenever the report prints; exit 1 only when no Classifier case got an answer (Ollama down) or an exception escaped. Each agno eval also writes to `agno_eval_runs`, so AgentOS lists it (`GET /eval-runs`).

- **Classifier accuracy**: the sector question on 8 frozen Yahoo snapshots (`src/agno_demo/evals/cases.json`, one ticker per sector; re-record with `python -m agno_demo.evals.record`). The label is Yahoo's own sector, lower case: the only Profile answer with an objective truth. Exact match is the score; errors count as wrong. The same adapter runs on gemma3:270m and qwen3:1.7b (ADR 0002). `AccuracyEval` with a local qwen3:1.7b judge adds a 1-10 score next to it, never as the headline.
- **Confidence vs correctness**: answered cases in buckets 0.0-0.5, 0.5-0.8, 0.8-1.0. When every answered case has the same confidence, the report says it carries no signal.
- **Team reliability** (coordinate mode only): one live team run on NVDA with a fixed profile whose Trend Window is `year` (not the Market Analyst's default `quarter`). `ReliabilityEval` checks that the Leader called `delegate_task_to_member` with `member_id="market-analyst"` and that `price_trend` ran. Our own checks add: known member ids, 1-3 delegations, each asked Analyst ran a tool cleanly, and `price_trend` got the profile's window and returned prices of the run's ticker. The symbol that the model asked for is shown as a note; it does not fail the check.
- **Performance**: `PerformanceEval` times a 4-question gemma profile (1 warm-up, 3 runs, no memory: memory would measure the client, not Ollama). Classifier and team times come from the runs above, to save CPU.

First live result (2026-12-22, 514 s): gemma3:270m 4/8 (answered "technology" for JNJ, JPM and XOM), qwen3:1.7b 8/8; judge average 5.5 and 10.0. Both said confidence 1.00 on every case, so self-reported confidence carried no signal. Team: FAILED in 191 s: the Leader asked news, market and sentiment, but the Market Analyst ran `price_trend` with `quarter`: the Leader does not pass the Trend Window on (same in the plan spike). Performance: gemma 4.3 s per question (one 21 s outlier), qwen 2.5 s, profile 6.6 s.

### Tracing

See [ADR 0005](adr/0005-dual-trace-export.md).

One OTel `TracerProvider` with two processors:

- `OTLPSpanExporter` → Aspire dashboard (gRPC `:18889` in-cluster).
- Agno `DatabaseSpanExporter(db)` → Postgres → AgentOS Traces view.

`openinference-instrumentation-agno` (`AgnoInstrumentor`) creates the spans.
We call `agno.tracing.setup_tracing(db)` first, then add the OTLP processor to the provider it installed. AgentOS shows Traces as enabled only when Agno's own provider is the active one, so we do not build our own ([ADR 0005](adr/0005-dual-trace-export.md)).
Watch out: `setup_tracing` returns early if a provider already exists. So it must run before anything else sets one.

## Milestones

Each milestone ends with a runnable demo and passing checks.

| # | Name | Delivers | Done when |
| --- | --- | --- | --- |
| M0 | Infra | Kustomize manifests, `Makefile` (`up`, `down`, `ports`, `logs`), Ollama + pull Job, Postgres, Aspire, image loading test | `make up` is green; `ollama list` in the pod shows both models; Aspire UI opens |
| M1 | One agent | Market Analyst on `qwen3:1.7b` behind AgentOS; dual tracing | Ask "NVDA trend" from os.agno.com; trace shows in Aspire and in AgentOS |
| M2 | System 1 | `DecisionModel` port + gemma adapter; **Company Profile** | Unit tests on schemas pass; classifier returns a valid profile for 3 tickers |
| M3 | Team | Leader + News, Market, Sentiment; **Scorecard**; sessions in Postgres; `TEAM_MODE` | Team run returns a valid Scorecard; trace shows delegation |
| M4 | Workflow + feedback | **Evaluation Workflow**; feedback form; feedback table; **Feedback Digest** | Rate a run, rerun the same ticker, see the digest in the next trace |
| M5 | Grow | Fundamentals, Risk, Peer; Knowledge recall with `nomic-embed-text` | Notes from one company in a sector show up for another company in that sector |
| M6 | Control | `HumanReview` on the save step; tool confirmation; guardrails; `ReasoningTools`; `OS_SECURITY_KEY` lesson | A paused run continues after approval |
| M7 | Evals | Agno evals: Classifier accuracy, team reliability (right Analysts called), performance; confidence vs correctness | `make evals` prints a report |
| M8 | Optional | `LearningMachine` (`agno.learn`) as an alternative to our digest | Compare both in traces |

## Code layout

```text
src/agno_demo/
  config.py           # env settings (models, hosts, TEAM_MODE)
  tracing.py          # Agno provider + OTLP processor
  models.py           # Ollama model factories (System 1, System 2)
  decision/           # DecisionModel port + gemma adapter
  profile.py          # Company Profile: Yahoo evidence + 4 questions; GET /profile/{ticker}
  runner.py           # typed views of Agent.run and Team.run for pyright strict
  tools/              # price_trend, Yahoo fundamentals, peer_fundamentals, run_symbol, hn_stories / hn_comments
  analysts/           # one module per analyst
  team.py             # Evaluation Team
  scorecard.py        # Scorecard types and the Scorecard Writer
  evaluate.py         # Team prompt; TeamRunner and Writer types
  workflow.py         # Evaluation Workflow: classify → evaluate → store
  store.py            # evaluations and feedback tables (SQLAlchemy)
  digest.py           # Feedback Digest text
  feedback_page.py    # feedback form HTML and form parsing
  recall.py           # Recall: feedback notes in Knowledge (PgVector)
  app.py              # AgentOS app; /profile, /evaluate, /feedback routes
  evals/              # M7 evals: cases, Classifier accuracy, team check, perf, report
  learning.py         # M8 feedback learnings: recall-only LearningMachine, note index
deploy/
  base/               # Kustomize base
Makefile
tests/
```

## Engineering

- Python 3.12, `uv`, `pytest`, `ruff`, `pyright` strict.
- Unit tests cover pure logic (schemas, digest building, scoring) with stubbed models.
- `make smoke` asks the Market Analyst one question through the cluster.
- `make check` runs lint, type check and unit tests. The tests in `tests/full_run/` run the real `scripts/verify-all.sh` and `scripts/verify-chain.sh` with fake programs in place of `kubectl`, `make` and the app.
- Three levels of tests: `make test-fast` (the whole app with a fake model, every change), `make test-branch` (two live evaluations of a branch, at most 15 minutes) and `make verify` (once, at the very end).
- `make verify` runs `scripts/verify-all.sh`: m0, m1, m2, `scripts/verify-chain.sh cluster`, `models` of m5, `confirm` of m6 and m7, all on `qwen3:1.7b` in the cluster. The chain shares three evaluations between m3 to m6 and m8: NVDA, AMD, then NVDA with `FEEDBACK_MODE=learning`. The run holds the lock for live runs from its start to its end, and at the end it puts back the settings that it found. `scripts/verify-m0.sh` to `verify-m8.sh` also work one by one.

## Agno 3.x facts we rely on

Checked against the agno 3.3.4 source and docs on 2026-12-16. Recheck when upgrading.

- `Team(mode=TeamMode.coordinate | route | broadcast | tasks)`. "collaborate" no longer exists.
- `Workflow(...)` takes keyword args only. A `Step` can wrap an agent, a team or a Python callable.
- An exception in a step does not stop a workflow: agno records it, runs the next step and reports `completed`. Our steps catch every exception and return `StepOutput(success=False, stop=True)`. This stops the run and the route returns the right error, but agno still stores the run as `completed` (agno 3.3.4 sets `error` only for its own errors). So in AgentOS and Aspire a failed evaluation looks finished; the HTTP reply and the missing `public.evaluations` row are the truth.
- `Step.max_retries` defaults to 3. Our steps set 0, so a failed Team run is not repeated.
- The AgentOS workflow endpoint runs a sync workflow on the event loop (`/health` waited behind it in the spike). So the Evaluation Workflow is not registered in AgentOS; `POST /evaluate` runs it from a sync route (thread pool).
- `workflow.run(input, run_id=..., additional_data=...)` keeps the given `run_id`. Inner Team and Agent runs nest in the workflow's trace, and that trace's `run_id` is the workflow's.
- Workflow HITL uses `Step(human_review=HumanReview(...))` and `workflow.continue_run(...)`.
- Agent HITL: `run_output.is_paused`, then `RunRequirement.confirm()` / `.reject()`, then `continue_run(requirements=...)`.
- A paused workflow run is stored with status `paused`. `get_run_output(run_id, session_id)` loads it on any instance. After `continue_run`, `previous_step_outputs` are kept but `additional_data` is `None`. On reject the run is `completed` and the step is missing from `step_results`. A second `continue_run` raises `ValueError`.
- The resumed store step is written as its own root trace without a `run_id`, so it is not in the run's trace.
- `PromptInjectionGuardrail` does not raise: the Agent or Team run returns `RunStatus.error` with `Potential jailbreaking or prompt injection detected.`
- `OS_SECURITY_KEY` needs the `pyjwt` package (without it every request fails with `ModuleNotFoundError: jwt`). The auth middleware also guards routes we add with `add_api_route`.
- `output_schema=` works with Ollama natively (the schema goes to Ollama's `format`), but not on an agent or team that also has tools: Ollama returns 400.
- Agno does not read Ollama's `thinking` field. It splits `<think>` tags out of the content only.
- `Knowledge.insert()` replaces the removed `add_content*` methods.
- `DuckDuckGoTools` methods are `web_search` and `search_news`.
- "Culture" was removed in v3.
- `AccuracyEval`'s default judge is OpenAI; pass `model=` for a local judge. Ollama does not enforce the judge's 1-10 bounds.
- `AccuracyEval`, `ReliabilityEval` and `PerformanceEval` default to `telemetry=True` and do not read `AGNO_TELEMETRY`: pass `telemetry=False`.
- The judge Agent that `AccuracyEval` builds keeps agno's default `telemetry=True` (only `AGNO_TELEMETRY` turns it off). We build it with `get_evaluator_agent()`, set `telemetry=False`, and pass it back as `evaluator_agent`.
- `ReliabilityEval(team_response=...)` adds every member's tool calls to the Leader's. All delegations are named `delegate_task_to_member`; the Analyst is in `member_id`. A delegation to an unknown id answers "not found" as text and still counts as a clean call.
- `PerformanceEval` defaults to 10 warm-ups and 50 runs with memory tracking.
