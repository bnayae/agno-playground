# M2 System 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Classifier on `gemma3:270m` turns a ticker into a typed Company Profile (sector, stage, risk tier, Trend Window) through the `DecisionModel` port, and you can call it in the cluster with `GET /profile/{ticker}`.

**Architecture:** A `decision/` package holds the port (question and decision types, a `DecisionModel` protocol) and its first adapter, which asks gemma one question per call with a JSON schema that forces the label set. A `profile` module builds the evidence from Yahoo Finance, asks the four Profile questions, and maps the Decisions to a `CompanyProfile`. The AgentOS app gets one extra route.

**Tech Stack:** As M1 (Python 3.12, agno 3.3.4, pydantic v2, yfinance, pytest, pyright strict). No new dependencies.

**Spec:** [docs/design.md](../../design.md) ("Decision Model port", "Models", milestone M2), [GLOSSARY.md](../../GLOSSARY.md), [ADR 0002](../../adr/0002-system-one-decision-model-port.md). Builds on [M1](2026-12-17-m1-one-agent.md).

## Spike results (2026-12-17, gemma3:270m on the live cluster)

- One question per call takes 0.6–3 s. Four questions take 3–15 s.
- **Label sets are enforced:** a `str` field with `json_schema_extra={"enum": [...]}` goes into Ollama's `format`, and 8 of 8 answers were valid labels. No dynamic `Literal` types are needed (pyright strict cannot type them).
- **Numeric bounds are not enforced:** `ge`/`le` are ignored by Ollama. gemma gave `confidence` as `95`, `100`, `-1` and `954`. With bounds in the Pydantic model, validation fails and Agno returns the raw JSON string as `content`. So the schema sent to the model has no bounds, and our code normalises the numbers.
- Quality is low (JPM → "other", stage always "early"). The design accepts this: "the goal is to see the features work".
- An unknown ticker makes `yfinance` log a 404 and return an `info` dict without `longName` or `shortName`. NVDA, JPM, SOUN and `0700.HK` all have both.
- **`AgentOS(base_app=...)` turns FastAPI request tracing back on:** with it, every `/health` call emits `GET /health` and `fastapi.*` spans into our unfiltered OTLP processor (Aspire would fill with probe spans every 5 s). Adding the route to the app that `get_app()` returns emits no HTTP spans, and `/agents` and CORS still work. So the route goes on the returned app.
- `create_model(..., __base__=ChoiceAnswer, answer=(str, Field(json_schema_extra={"enum": enum})))` with `enum: list[JsonValue]` passes pyright strict with 0 errors.

## Global Constraints

- Types from design.md "Decision Model port", unchanged in shape: `ChoiceQuestion(id, text, choices)`, `ScoreQuestion(id, text, low, high)`, `Decision(question_id, answer: str | float, confidence: float)`, `DecisionModel.decide(evidence, questions) -> list[Decision]`.
- Profile questions (design.md): sector, stage (`early` / `growth` / `mature`), risk tier, Trend Window (`week` / `quarter` / `year`).
- `confidence` is self-reported by gemma3:270m and is not a probability. Say so in the docstring.
- Model id from env `SYSTEM1_MODEL` (default `gemma3:270m`). It is already pulled (`deploy/base/models.env`).
- No tools on the Classifier. No thinking.
- pyright strict, ruff clean, no `Any`, casts or ignores (user rule).
- New Make targets depend on `preflight`; new scripts call `scripts/preflight.sh` first (wrong-cluster guard from M0).

## Decisions this plan makes (the spec leaves them open)

- **Evidence source:** Yahoo Finance `info` (name, sector, industry, market cap, employees, beta, revenue growth, first 400 characters of the business summary), formatted as text. gemma has no tools, so evidence is fetched in code.
- **Sector labels:** the 11 sectors Yahoo uses, lower case, plus `other`. The evidence names the Yahoo sector, so a small model can copy it.
- **Risk tier:** a `ScoreQuestion` from 1 (low) to 5 (high), rounded to an int in the profile. This puts one Score question in the demo next to three Choice questions.
- **Where to call it:** `GET /profile/{ticker}` on the AgentOS app (added to the app `get_app()` returns, not via `base_app`; see spike) returns the `CompanyProfile` JSON. `make profile T=NVDA` calls it. Classifier runs show in traces as `Classifier.run`. M4 later moves this call into the Workflow.

## Review Focus

1. **Out-of-range numbers from gemma.** `confidence` of `95`, `-1` or `954`, or a score of `7` on a 1–5 question, must give a valid Decision, not an error. Pinned in Task 2 (`test_normalise_*`).
2. **Unparseable model output.** When `content` is not the answer model (Agno returns a raw string after a validation failure), the adapter retries once, then raises `DecisionError` naming the question. Pinned in Task 2 (`test_decide_retries_then_raises`).
3. **Unknown ticker.** `GET /profile/ZZZZQX` returns 404 with a clear message, not 500 and not a profile invented from empty evidence. Pinned in Task 3 (`test_unknown_ticker_raises`) and Task 4 (`test_profile_route_unknown_ticker_404`).
4. **Ticker input.** Lower case and spaces (`" nvda "`) work, and so do exchange suffixes with digits (`0700.HK`). Anything outside `^[A-Za-z0-9.\-]{1,12}$` gets 422 before any network call. Yahoo itself failing (network error, rate limit raising an exception) gives 503 "Yahoo Finance unavailable", not 500. Pinned in Task 4.
5. **A label outside the set.** If a Choice answer is somehow not in `choices` (for example a future adapter without the enum), the profile builder raises `DecisionError`; it never stores an unknown label. Pinned in Task 3 (`test_profile_rejects_unknown_label`).

---

## File Structure

```text
src/agno_demo/config.py               # + system1_model
src/agno_demo/models.py               # + system1_model()
src/agno_demo/decision/__init__.py    # re-exports the port
src/agno_demo/decision/port.py        # ChoiceQuestion, ScoreQuestion, Decision, DecisionModel, DecisionError
src/agno_demo/decision/gemma.py       # GemmaDecisionModel (Agno agent adapter)
src/agno_demo/profile.py              # evidence, PROFILE_QUESTIONS, CompanyProfile, build_profile
src/agno_demo/app.py                  # + GET /profile/{ticker}
tests/test_decision.py
tests/test_profile.py
tests/test_app.py                     # + profile route tests
scripts/verify-m2.sh
Makefile                              # + profile target; verify runs verify-m2
README.md
```

---

### Task 1: Decision Model port

**Files:**

- Create: `src/agno_demo/decision/__init__.py`, `src/agno_demo/decision/port.py`, `tests/test_decision.py`

**Interfaces:**

- Produces (in `decision/port.py`, re-exported from `decision/__init__.py`):
  - `ChoiceQuestion(BaseModel)`: `id: str`, `text: str`, `choices: list[str]` (at least 2, validated).
  - `ScoreQuestion(BaseModel)`: `id: str`, `text: str`, `low: float`, `high: float` (`low < high`, validated).
  - `Question = ChoiceQuestion | ScoreQuestion`.
  - `Decision(BaseModel)`: `question_id: str`, `answer: str | float`, `confidence: float` with `Field(ge=0, le=1)`.
  - `class DecisionModel(Protocol)`: `def decide(self, evidence: str, questions: Sequence[Question]) -> list[Decision]: ...`
  - `class DecisionError(Exception)`.

- [ ] **Step 1: Write the failing tests** in `tests/test_decision.py`:
  - `test_choice_question_needs_two_choices`: `ChoiceQuestion(id="x", text="t", choices=["a"])` raises `ValidationError`.
  - `test_score_question_needs_low_below_high`: `ScoreQuestion(id="x", text="t", low=5, high=1)` raises `ValidationError`.
  - `test_decision_confidence_in_unit_range`: `Decision(question_id="x", answer="a", confidence=1.5)` raises `ValidationError`; `confidence=0.5` is accepted.
  - `test_protocol_accepts_fake`: a small `FakeDecisionModel` class in the test file, assigned to a variable typed `DecisionModel`, type-checks (pyright) and returns its canned decisions.
- [ ] **Step 2: Run and see them fail.** `uv run pytest tests/test_decision.py -q` → import error.
- [ ] **Step 3: Implement `decision/port.py` and `decision/__init__.py`.**
- [ ] **Step 4: Run `make check`.** Expected: all pass.
- [ ] **Step 5: Commit.** `git commit -m "feat: add decision model port"`

---

### Task 2: gemma adapter

**Files:**

- Create: `src/agno_demo/decision/gemma.py`
- Modify: `src/agno_demo/config.py`, `src/agno_demo/models.py`, `tests/test_config.py`, `tests/test_decision.py`

**Interfaces:**

- Consumes: Task 1 types, `Settings`.
- Produces:
  - `Settings.system1_model: str` ← `SYSTEM1_MODEL`, default `gemma3:270m`.
  - `system1_model(settings: Settings) -> Ollama` in `models.py`: `id=settings.system1_model`, `host=settings.ollama_host`, `timeout=120`.
  - `normalise_confidence(raw: float) -> float`: `raw` in (1, 100] → `raw / 100`; then clamp to [0, 1].
  - `normalise_score(raw: float, low: float, high: float) -> float`: clamp to [low, high].
  - Static answer models `ChoiceAnswer(BaseModel)`: `answer: str`, `confidence: float`; `ScoreAnswer(BaseModel)`: `answer: float`, `confidence: float`. **No `ge`/`le`** (see spike).
  - `choice_schema(question: ChoiceQuestion) -> type[ChoiceAnswer]`: `create_model(f"{question.id}_answer", __base__=ChoiceAnswer, answer=(str, Field(json_schema_extra={"enum": enum})))` with `enum: list[JsonValue] = list(question.choices)` (pydantic's `JsonDict` needs `JsonValue`, not `str`). `__base__` keeps the result typed as `ChoiceAnswer` under pyright strict, so `content.answer` needs no cast (checked).
  - `class GemmaDecisionModel`: `__init__(self, model: Model, run: Callable[[Agent, str], object] = run_agent)`, where `run_agent(agent, prompt)` returns `agent.run(prompt).content`. The `run` seam is how tests avoid the network. `decide(...)` implements `DecisionModel`. For each question: a fresh `Agent(name=CLASSIFIER_NAME, model=model, output_schema=choice_schema(q) or ScoreAnswer, instructions=[...])`; prompt = evidence + question text + (choices, or the range). If the result is not an instance of `ChoiceAnswer` / `ScoreAnswer`, retry once, then raise `DecisionError(f"no valid answer for {q.id}")`. Then normalise and build the `Decision`.
  - `CLASSIFIER_NAME = "Classifier"` (the trace name).

- [ ] **Step 1: Write the failing config test** `test_system1_model_default`: `Settings.from_env({}).system1_model == "gemma3:270m"`.
- [ ] **Step 2: Write the failing adapter tests** in `tests/test_decision.py`. No network: pass a fake `run` to `GemmaDecisionModel`, and the real `system1_model(Settings.from_env({}))` as the model (building it does not connect).
  - `test_normalise_confidence`: `95 → 0.95`, `100 → 1.0`, `0.7 → 0.7`, `-1 → 0.0`, `954 → 1.0`.
  - `test_normalise_score`: `(7, 1, 5) → 5`, `(0, 1, 5) → 1`, `(3.2, 1, 5) → 3.2`.
  - `test_choice_schema_has_enum`: `choice_schema(choice_q).model_json_schema()["properties"]["answer"]["enum"] == choice_q.choices`, and the schema has no `maximum`/`minimum`.
  - `test_decide_maps_answers`: fake returns schema instances `answer="growth", confidence=95` and `answer=4.0, confidence=0.5` → `[Decision("stage", "growth", 0.95), Decision("risk_tier", 4.0, 0.5)]`.
  - `test_decide_retries_then_raises`: fake returns a raw string twice → `DecisionError` naming the question id; the fake was called exactly 2 times.
- [ ] **Step 3: Run and see them fail.**
- [ ] **Step 4: Implement** `config.py`, `models.py`, `decision/gemma.py`.
- [ ] **Step 5: Run `make check`.** Expected: all pass.
- [ ] **Step 6: Commit.** `git commit -m "feat: add gemma decision model adapter"`

---

### Task 3: Company Profile

**Files:**

- Create: `src/agno_demo/profile.py`, `tests/test_profile.py`

**Interfaces:**

- Consumes: Task 1 port, `DecisionError`.
- Produces:
  - `SECTORS = ["technology", "healthcare", "financial services", "consumer cyclical", "consumer defensive", "industrials", "communication services", "energy", "basic materials", "real estate", "utilities", "other"]`.
  - `PROFILE_QUESTIONS: list[Question]`: ids `sector` (Choice, `SECTORS`), `stage` (Choice, `early`/`growth`/`mature`), `risk_tier` (Score, 1–5), `trend_window` (Choice, `week`/`quarter`/`year`).
  - `class UnknownTicker(Exception)`.
  - `format_evidence(ticker: str, info: Mapping[str, object]) -> str`: pure. Raises `UnknownTicker` when `info` has neither `longName` nor `shortName`. Fields as listed under "Decisions this plan makes"; missing fields are left out, not printed as `None`.
  - `fetch_info(ticker: str) -> Mapping[str, object]`: `yfinance.Ticker(ticker).info`. The only network call; not unit tested.
  - `CompanyProfile(BaseModel)`: `ticker: str`, `sector: str`, `stage: Literal["early", "growth", "mature"]`, `risk_tier: int` (1–5), `trend_window: Literal["week", "quarter", "year"]`, `decisions: list[Decision]` (raw, with confidences, for traces and later evals).
  - `build_profile(ticker: str, model: DecisionModel, info: Mapping[str, object]) -> CompanyProfile`: format evidence, `model.decide(evidence, PROFILE_QUESTIONS)`, map by `question_id`. Raises `DecisionError` if a question has no Decision or a Choice answer is not in its `choices`. `risk_tier` = `round(score)`.

- [ ] **Step 1: Write the failing tests** in `tests/test_profile.py` (a `FakeDecisionModel` returns canned Decisions; `info` is a dict literal):
  - `test_format_evidence_includes_known_fields`: has the name, `Sector: Technology`, and the summary cut to 400 characters; no `None` text when `beta` is missing.
  - `test_unknown_ticker_raises`: `format_evidence("ZZZZQX", {"trailingPegRatio": None})` raises `UnknownTicker`.
  - `test_build_profile_maps_decisions`: canned decisions → `CompanyProfile(sector="technology", stage="growth", risk_tier=4, trend_window="quarter")`, `risk_tier` from score `3.6`.
  - `test_profile_rejects_unknown_label`: a Decision `stage="startup"` → `DecisionError`.
  - `test_profile_missing_decision_raises`: no `trend_window` Decision → `DecisionError`.
  - `test_profile_questions_shape`: ids in order `sector, stage, risk_tier, trend_window`; `risk_tier` is a `ScoreQuestion` with `low=1, high=5`.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement `profile.py`.**
- [ ] **Step 4: Run `make check`.** Expected: all pass.
- [ ] **Step 5: Commit.** `git commit -m "feat: build company profile from decisions"`

---

### Task 4: Profile route, deploy and M2 checks

**Files:**

- Modify: `src/agno_demo/app.py`, `tests/test_app.py`, `tests/test_tracing.py`, `deploy/base/app.yaml`, `Makefile`, `README.md`, `docs/design.md` (Models: Ollama enforces enums but not numeric bounds; Code layout: `profile.py` and the `/profile` route), `docs/adr/0002-system-one-decision-model-port.md` (Result line: enum enforced, bounds normalised in code, quality low)
- Create: `scripts/verify-m2.sh`

**Interfaces:**

- Consumes: `GemmaDecisionModel`, `system1_model`, `build_profile`, `fetch_info`, `UnknownTicker`, `DecisionError`.
- Produces:
  - `build_app(settings: Settings, db: BaseDb, *, decision_model: DecisionModel | None = None, fetch: Callable[[str], Mapping[str, object]] = fetch_info) -> FastAPI`. Defaults build `GemmaDecisionModel(system1_model(settings))`. Tests inject fakes.
  - Route `GET /profile/{ticker}`, added with `app.get(...)` to the FastAPI app that `AgentOS(...).get_app()` returns. **Not** `base_app` (it re-enables HTTP request spans; see spike). Normalises the ticker (strip, upper case). Returns `CompanyProfile` JSON. 422 if the ticker does not match `^[A-Za-z0-9.\-]{1,12}$` after stripping. 404 on `UnknownTicker` (message: "unknown ticker, or Yahoo returned no data"). 503 when `fetch` raises any other exception. 502 with the message on `DecisionError`. The route is `def` (sync), so FastAPI runs it in a thread pool and the event loop stays free.
  - `app-config` ConfigMap gains `SYSTEM1_MODEL: gemma3:270m`.
  - `make profile T=<ticker>`: port-forward the app on 27777, `curl` the route, pretty-print.
  - `scripts/verify-m2.sh [all|profile|profile_unknown]` (same style as verify-m1; preflight first): `profile` counts `Classifier.run` rows in `ai.agno_traces`, calls `/profile/{NVDA,JPM,SOUN}`, and passes when each returns 200 with all four fields and labels in their sets, **and** the count rose by at least 12 (4 questions × 3 tickers). `profile_unknown` expects 404 for `ZZZZQX`. `make verify` runs it after verify-m1.

- [ ] **Step 1: Write the failing app tests** in `tests/test_app.py` (fake model, fake `fetch`):
  - `test_profile_route_returns_profile`: `GET /profile/nvda` → 200, `ticker == "NVDA"`, `stage` in its set.
  - `test_profile_route_unknown_ticker_404`: fetch returns `{}` → 404.
  - `test_profile_route_rejects_bad_ticker`: `GET /profile/;drop` → 422, and the fake `fetch` was never called.
  - `test_profile_route_decision_error_502`: fake model raises `DecisionError` → 502.
  - `test_profile_route_yahoo_down_503`: fake `fetch` raises `ConnectionError` → 503.
  - `test_profile_route_accepts_exchange_suffix`: `GET /profile/0700.hk` → 200 with `ticker == "0700.HK"`.
  - Extend `tests/test_tracing.py::test_install_tracing_dual_and_idempotent` (the one test that owns the global provider): after the probe span, build the app with fakes, call `GET /health` and `GET /profile/NVDA` through `TestClient`, flush, and assert no finished span name starts with `GET ` or `fastapi.`. This pins the `base_app` finding.
- [ ] **Step 2: Write `scripts/verify-m2.sh`** and run it: `bash scripts/verify-m2.sh all` → `FAIL` (route missing in the cluster).
- [ ] **Step 3: Run the app tests and see them fail.**
- [ ] **Step 4: Implement** the route, the `build_app` arguments, the ConfigMap key, the Make target.
- [ ] **Step 5: Run `make check`.** Expected: all pass.
- [ ] **Step 6: Deploy and pass.** `make app && bash scripts/verify-m2.sh all`. Expected: `PASS profile`, `PASS profile_unknown`. Then `make verify`: all M0, M1 and M2 checks pass.
- [ ] **Step 7: Docs.** Update `docs/design.md` and ADR 0002 as listed under Files. README: Add `GET /profile/{ticker}` to the endpoints, `make profile T=NVDA` to the targets and the "Play with it" section, and one line that profile quality is low on purpose (270M-parameter model).
- [ ] **Step 8: Lint.** `shellcheck scripts/*.sh` and `make check`.
- [ ] **Step 9: Commit.** `git commit -m "feat: serve company profile and add M2 checks"`

---

## Milestone check (end of M2)

- `make check` passes.
- `make verify` prints all `PASS` (M0, M1, M2).
- `make profile T=NVDA` prints a profile with four fields and their confidences.
- `verify-m2.sh profile` confirms 4 `Classifier.run` traces per ticker in `ai.agno_traces`.
