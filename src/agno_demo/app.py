"""AgentOS app. Tracing is installed by the caller (see main.py), not here."""

import logging
from collections.abc import Callable
from html import escape
from typing import Annotated, Literal

from agno.db.base import BaseDb
from agno.knowledge.knowledge import Knowledge
from agno.os import AgentOS
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from agno_demo.analysts.guarded import build_guarded_analyst
from agno_demo.analysts.market import build_market_analyst
from agno_demo.config import Settings
from agno_demo.decision import DecisionError, DecisionModel
from agno_demo.decision.gemma import GemmaDecisionModel
from agno_demo.digest import format_digest
from agno_demo.evaluate import TeamRunner, Writer
from agno_demo.feedback_page import parse_feedback, render_form
from agno_demo.learning import NotesNotIndexed
from agno_demo.models import system1_model, system2_model
from agno_demo.profile import (
    CompanyInfo,
    CompanyProfile,
    UnknownTicker,
    build_profile,
    fetch_info,
    normalise_ticker,
)
from agno_demo.recall import NoteIndex
from agno_demo.review_page import render_review, render_review_done
from agno_demo.runner import TeamResult, run_team
from agno_demo.scorecard import Scorecard, write_scorecard
from agno_demo.store import EvaluationStore
from agno_demo.team import build_team
from agno_demo.workflow import (
    FailureKind,
    ReviewClosed,
    ReviewNotFound,
    build_workflow,
    pending_review,
    resume_workflow,
    run_workflow,
)

_log = logging.getLogger(__name__)

# Failure kind → (HTTP status, detail prefix). The prefixes are the M3 ones.
FAILURE_HTTP: dict[FailureKind, tuple[int, str]] = {
    "unknown_ticker": (404, "unknown ticker, or Yahoo returned no data"),
    "yahoo": (503, "Yahoo Finance unavailable"),
    "classifier": (502, "classifier failed"),
    "team": (502, "team run failed"),
    "writer": (502, "scorecard writer failed"),
    "store": (502, "storing the evaluation failed"),
    "internal": (502, "evaluation failed"),
}


class EvaluationResponse(BaseModel):
    run_id: str
    # M6: every run waits for review; it is saved only after Approve on review_url.
    status: Literal["paused"]
    review_url: str
    scorecard: Scorecard
    members_called: list[str]
    team_run_id: str | None
    team_session_id: str


def build_app(
    settings: Settings,
    db: BaseDb,
    *,
    store: EvaluationStore,
    decision_model: DecisionModel | None = None,
    fetch: Callable[[str], CompanyInfo] = fetch_info,
    team_runner: TeamRunner | None = None,
    writer: Writer | None = None,
    notes: NoteIndex | None = None,
    knowledge: Knowledge | None = None,
    learnings: Knowledge | None = None,
) -> FastAPI:
    team = build_team(settings, db, store, knowledge, learnings)
    agent_os = AgentOS(
        id="agno-demo",
        name="Agno Demo",
        db=db,
        agents=[build_market_analyst(settings, db), build_guarded_analyst(settings, db)],
        # Registered so os.agno.com shows team sessions and traces (chat replies are text).
        # The Evaluation Workflow is not registered: AgentOS runs a sync workflow on the
        # event loop, and a 2-8 min run would block /health (M4 spike).
        teams=[team],
        tracing=True,
        # Agno telemetry goes to os-api.agno.com; off by choice (see README).
        telemetry=False,
    )
    # Routes go on the app AgentOS builds. AgentOS(base_app=...) would turn FastAPI
    # request tracing back on, and every /health probe would send spans to Aspire.
    app = agent_os.get_app()
    model = decision_model or GemmaDecisionModel(system1_model(settings))
    writer_model = system2_model(settings, think=False)

    def default_team_runner(prompt: str, session_id: str, sector: str, ticker: str) -> TeamResult:
        return run_team(team, prompt, session_id, {"sector": sector}, ticker)

    def default_writer(result: TeamResult, ticker: str, profile: CompanyProfile) -> Scorecard:
        return write_scorecard(result, ticker, profile, writer_model)

    workflow = build_workflow(
        db=db,
        store=store,
        fetch=fetch,
        decision_model=model,
        team_runner=team_runner or default_team_runner,
        writer=writer or default_writer,
    )

    def clean_ticker(ticker: str) -> str:
        symbol = normalise_ticker(ticker)
        if symbol is None:
            raise HTTPException(422, f"invalid ticker {ticker!r}")
        return symbol

    # Sync handlers: FastAPI runs them in a thread pool, so slow model calls do not
    # block the event loop.
    def get_profile(ticker: str) -> CompanyProfile:
        symbol = clean_ticker(ticker)
        try:
            info = fetch(symbol)
        except Exception as e:  # network errors, rate limits, agno's error text
            raise HTTPException(503, f"Yahoo Finance unavailable: {e}") from e
        try:
            return build_profile(symbol, model, info)
        except UnknownTicker as e:
            raise HTTPException(404, f"unknown ticker, or Yahoo returned no data: {symbol}") from e
        except DecisionError as e:
            raise HTTPException(502, f"classifier failed: {e}") from e

    # One evaluation takes 2-8 min on CPU; callers wait up to 600 s.
    def post_evaluate(ticker: str) -> EvaluationResponse:
        symbol = clean_ticker(ticker)
        result = run_workflow(workflow, symbol)
        if result.failure is not None:
            kind, message = result.failure
            status, prefix = FAILURE_HTTP[kind]
            detail = f"{prefix}: {symbol}" if kind == "unknown_ticker" else f"{prefix}: {message}"
            raise HTTPException(status, detail)
        if result.evaluation is None:
            raise HTTPException(502, "evaluation failed: no result")
        e = result.evaluation
        return EvaluationResponse(
            run_id=result.run_id,
            status="paused",
            review_url=f"/review/{result.run_id}",
            scorecard=e.scorecard,
            members_called=e.members_called,
            team_run_id=e.team_run_id,
            team_session_id=e.team_session_id,
        )

    def not_saved(run_id: str) -> HTTPException:
        return HTTPException(404, f"no saved evaluation {run_id}; review it at /review/{run_id}")

    def not_waiting(run_id: str) -> HTTPException:
        return HTTPException(409, f"run {run_id} is not waiting for review")

    def get_review(run_id: str) -> HTMLResponse:
        try:
            step = pending_review(workflow, run_id)
        except ReviewNotFound as e:
            raise HTTPException(404, f"unknown run {run_id}") from e
        except ReviewClosed as e:
            raise not_waiting(run_id) from e
        return HTMLResponse(render_review(run_id, step))

    def post_review(run_id: str, decision: Annotated[str, Form()] = "") -> HTMLResponse:
        if decision not in ("approve", "reject"):
            raise HTTPException(422, "decision must be approve or reject")
        try:
            result = resume_workflow(workflow, run_id, approve=decision == "approve")
        except ReviewNotFound as e:
            raise HTTPException(404, f"unknown run {run_id}") from e
        except ReviewClosed as e:
            raise not_waiting(run_id) from e
        if result.failure is not None or result.outcome is None:
            kind, message = result.failure or ("internal", "no outcome")
            status, prefix = FAILURE_HTTP[kind]
            raise HTTPException(status, f"{prefix}: {message}")
        return HTMLResponse(render_review_done(run_id, result.outcome))

    def get_feedback(run_id: str) -> HTMLResponse:
        evaluation = store.get_evaluation(run_id)
        if evaluation is None:
            raise not_saved(run_id)
        return HTMLResponse(render_form(run_id, evaluation))

    # The rows are already committed: an indexing failure must not turn into a 500,
    # or a retry would store the ratings twice.
    async def index_notes(run_id: str, card: Scorecard, ratings: dict[str, tuple[int, str]]) -> str:
        if notes is None:
            return ""
        index = notes
        texts = {dim: note for dim, (_, note) in ratings.items() if note}

        # One note per call: a failed note does not stop the others.
        def add_all() -> tuple[int, list[str]]:
            failed = 0
            stores: list[str] = []
            for dim, note in texts.items():
                try:
                    index.add_note(
                        run_id=run_id,
                        ticker=card.ticker,
                        sector=card.profile.sector,
                        dimension=dim,
                        note=note,
                    )
                except NotesNotIndexed as e:
                    failed += 1
                    stores += [s for s in e.stores if s not in stores]
                except Exception:
                    _log.warning("recall indexing failed for run %s", run_id, exc_info=True)
                    failed += 1
            return failed, stores

        failed, stores = await run_in_threadpool(add_all)
        if failed:
            where = f" ({', '.join(stores)})" if stores else ""
            return (
                f"<p>Saved, but recall indexing failed for {failed} of {len(texts)} notes"
                f"{escape(where)}.</p>"
            )
        return f"<p>Recall: {len(texts)} notes indexed.</p>"

    # Async so it can await the form body; store calls go to the thread pool.
    async def post_feedback(run_id: str, request: Request) -> HTMLResponse:
        evaluation = await run_in_threadpool(store.get_evaluation, run_id)
        if evaluation is None:
            raise not_saved(run_id)
        form = await request.form()
        fields = {k: v for k, v in form.items() if isinstance(v, str)}
        dimensions = [d.dimension for d in evaluation.scorecard.dimensions]
        try:
            ratings = parse_feedback(fields, dimensions)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        if not ratings:
            raise HTTPException(422, "nothing rated: give at least one rating from 1 to 5")
        saved = await run_in_threadpool(store.add_feedback, run_id, ratings)
        recall = await index_notes(run_id, evaluation.scorecard, ratings)
        items: list[str] = []
        for dim in ratings:
            digest = await run_in_threadpool(store.digest, dim)
            items.append(f"<li>{escape(format_digest(digest))}</li>")
        return HTMLResponse(
            "<!doctype html><html><head><meta charset='utf-8'><title>Thanks</title></head>"
            f"<body><p>Thanks: {saved} ratings saved.</p>{recall}"
            f"<p>The next run's Analysts read:</p><ul>{''.join(items)}</ul></body></html>"
        )

    app.add_api_route("/profile/{ticker}", get_profile, methods=["GET"], tags=["Profile"])
    app.add_api_route("/evaluate/{ticker}", post_evaluate, methods=["POST"], tags=["Evaluate"])
    app.add_api_route("/review/{run_id}", get_review, methods=["GET"], tags=["Review"])
    app.add_api_route("/review/{run_id}", post_review, methods=["POST"], tags=["Review"])
    app.add_api_route("/feedback/{run_id}", get_feedback, methods=["GET"], tags=["Feedback"])
    app.add_api_route("/feedback/{run_id}", post_feedback, methods=["POST"], tags=["Feedback"])
    return app
