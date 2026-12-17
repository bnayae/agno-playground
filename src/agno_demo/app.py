"""AgentOS app. Tracing is installed by the caller (see main.py), not here."""

import re
from collections.abc import Callable

from agno.db.base import BaseDb
from agno.os import AgentOS
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from agno_demo.analysts.market import build_market_analyst
from agno_demo.config import Settings
from agno_demo.decision import DecisionError, DecisionModel
from agno_demo.decision.gemma import GemmaDecisionModel
from agno_demo.evaluate import Evaluation, evaluate
from agno_demo.models import system1_model, system2_model
from agno_demo.profile import (
    CompanyInfo,
    CompanyProfile,
    UnknownTicker,
    build_profile,
    fetch_info,
)
from agno_demo.runner import TeamRunError, run_team
from agno_demo.scorecard import Scorecard, ScorecardError, write_scorecard
from agno_demo.team import build_team

# Letters, digits, dot and dash: NVDA, BRK-B, 0700.HK, 7203.T.
TICKER_RE = re.compile(r"[A-Za-z0-9.\-]{1,12}")

Evaluator = Callable[[str, CompanyInfo], Evaluation]


class EvaluationResponse(BaseModel):
    scorecard: Scorecard
    members_called: list[str]
    team_run_id: str | None
    team_session_id: str


def build_app(
    settings: Settings,
    db: BaseDb,
    *,
    decision_model: DecisionModel | None = None,
    fetch: Callable[[str], CompanyInfo] = fetch_info,
    evaluator: Evaluator | None = None,
) -> FastAPI:
    team = build_team(settings, db)
    agent_os = AgentOS(
        id="agno-demo",
        name="Agno Demo",
        db=db,
        agents=[build_market_analyst(settings, db)],
        # Registered so os.agno.com shows team sessions and traces (chat replies are text).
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

    def default_evaluator(symbol: str, info: CompanyInfo) -> Evaluation:
        return evaluate(
            symbol,
            info=info,
            decision_model=model,
            team_runner=lambda prompt, session_id: run_team(team, prompt, session_id),
            writer=lambda result, ticker, profile: write_scorecard(
                result, ticker, profile, writer_model
            ),
        )

    run_evaluation = evaluator or default_evaluator

    def clean_ticker(ticker: str) -> str:
        symbol = ticker.strip().upper()
        if not TICKER_RE.fullmatch(symbol):
            raise HTTPException(422, f"invalid ticker {ticker!r}")
        return symbol

    def fetch_or_503(symbol: str) -> CompanyInfo:
        try:
            return fetch(symbol)
        except Exception as e:  # network errors, rate limits, agno's error text
            raise HTTPException(503, f"Yahoo Finance unavailable: {e}") from e

    # Sync handler: FastAPI runs it in a thread pool, so slow model calls do not block
    # the event loop.
    def get_profile(ticker: str) -> CompanyProfile:
        symbol = clean_ticker(ticker)
        info = fetch_or_503(symbol)
        try:
            return build_profile(symbol, model, info)
        except UnknownTicker as e:
            raise HTTPException(404, f"unknown ticker, or Yahoo returned no data: {symbol}") from e
        except DecisionError as e:
            raise HTTPException(502, f"classifier failed: {e}") from e

    # One evaluation takes 2-4 min on CPU; callers wait up to 600 s.
    def post_evaluate(ticker: str) -> EvaluationResponse:
        symbol = clean_ticker(ticker)
        info = fetch_or_503(symbol)
        try:
            result = run_evaluation(symbol, info)
        except UnknownTicker as e:
            raise HTTPException(404, f"unknown ticker, or Yahoo returned no data: {symbol}") from e
        except DecisionError as e:
            raise HTTPException(502, f"classifier failed: {e}") from e
        except TeamRunError as e:
            raise HTTPException(502, f"team run failed: {e}") from e
        except ScorecardError as e:
            raise HTTPException(502, f"scorecard writer failed: {e}") from e
        return EvaluationResponse(
            scorecard=result.scorecard,
            members_called=result.members_called,
            team_run_id=result.team_run_id,
            team_session_id=result.team_session_id,
        )

    app.add_api_route("/profile/{ticker}", get_profile, methods=["GET"], tags=["Profile"])
    app.add_api_route("/evaluate/{ticker}", post_evaluate, methods=["POST"], tags=["Evaluate"])
    return app
