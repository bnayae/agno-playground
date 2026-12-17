"""AgentOS app. Tracing is installed by the caller (see main.py), not here."""

import re
from collections.abc import Callable

from agno.db.base import BaseDb
from agno.os import AgentOS
from fastapi import FastAPI, HTTPException

from agno_demo.analysts.market import build_market_analyst
from agno_demo.config import Settings
from agno_demo.decision import DecisionError, DecisionModel
from agno_demo.decision.gemma import GemmaDecisionModel
from agno_demo.models import system1_model
from agno_demo.profile import (
    CompanyInfo,
    CompanyProfile,
    UnknownTicker,
    build_profile,
    fetch_info,
)

# Letters, digits, dot and dash: NVDA, BRK-B, 0700.HK, 7203.T.
TICKER_RE = re.compile(r"[A-Za-z0-9.\-]{1,12}")


def build_app(
    settings: Settings,
    db: BaseDb,
    *,
    decision_model: DecisionModel | None = None,
    fetch: Callable[[str], CompanyInfo] = fetch_info,
) -> FastAPI:
    agent_os = AgentOS(
        id="agno-demo",
        name="Agno Demo",
        db=db,
        agents=[build_market_analyst(settings, db)],
        tracing=True,
        # Agno telemetry goes to os-api.agno.com; off by choice (see README).
        telemetry=False,
    )
    # Routes go on the app AgentOS builds. AgentOS(base_app=...) would turn FastAPI
    # request tracing back on, and every /health probe would send spans to Aspire.
    app = agent_os.get_app()
    model = decision_model or GemmaDecisionModel(system1_model(settings))

    # Sync handler: FastAPI runs it in a thread pool, so slow model calls do not block
    # the event loop.
    def get_profile(ticker: str) -> CompanyProfile:
        symbol = ticker.strip().upper()
        if not TICKER_RE.fullmatch(symbol):
            raise HTTPException(422, f"invalid ticker {ticker!r}")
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

    app.add_api_route("/profile/{ticker}", get_profile, methods=["GET"], tags=["Profile"])
    return app
