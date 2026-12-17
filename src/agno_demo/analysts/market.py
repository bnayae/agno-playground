"""Market Analyst: price trend from Yahoo Finance."""

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.tools.yfinance import YFinanceTools

from agno_demo.config import Settings
from agno_demo.models import system2_model

MARKET_ANALYST_ID = "market-analyst"

INSTRUCTIONS = [
    "Always call the price tools before you answer.",
    "State the trend (up, down or flat) and the period it covers.",
    "Give numbers from the tools. Do not give investment advice.",
]


def market_tools() -> list[YFinanceTools]:
    return [YFinanceTools(enable_stock_price=True, enable_historical_prices=True)]


def build_market_analyst(settings: Settings, db: BaseDb | None) -> Agent:
    return Agent(
        id=MARKET_ANALYST_ID,
        name="Market Analyst",
        model=system2_model(settings, think=False),
        tools=list(market_tools()),
        instructions=INSTRUCTIONS,
        db=db,
        markdown=True,
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
