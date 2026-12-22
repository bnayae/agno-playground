"""Market Analyst: price trend from Yahoo Finance."""

from collections.abc import Callable

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.knowledge.knowledge import Knowledge

from agno_demo.analysts.common import analyst_instructions
from agno_demo.config import Settings
from agno_demo.digest import DigestSource
from agno_demo.learning import feedback_learning
from agno_demo.models import system2_model
from agno_demo.tools.prices import price_trend

MARKET_ANALYST_ID = "market-analyst"
MARKET_ANALYST_NAME = "Market Analyst"

INSTRUCTIONS = [
    "Always call price_trend before you answer.",
    "Pass the Trend Window as window: week, quarter or year (default quarter).",
    "State the trend (up, down or flat) and the period it covers.",
    "Give numbers from the tools. Do not give investment advice.",
]


def market_tools() -> list[Callable[..., str]]:
    # A bounded summary: the raw history overflowed the 8k context in the M3 spike.
    return [price_trend]


def market_instructions(digests: DigestSource | None) -> Callable[[], list[str]]:
    return analyst_instructions(INSTRUCTIONS, digests, "market")


def build_market_analyst(
    settings: Settings,
    db: BaseDb | None,
    digests: DigestSource | None = None,
    knowledge: Knowledge | None = None,
    learnings: Knowledge | None = None,
) -> Agent:
    return Agent(
        id=MARKET_ANALYST_ID,
        name=MARKET_ANALYST_NAME,
        model=system2_model(settings, think=False),
        tools=list(market_tools()),
        instructions=market_instructions(digests),
        # Recall: notes of the run's sector go into the message, no search tool call.
        knowledge=knowledge,
        add_knowledge_to_context=knowledge is not None,
        search_knowledge=False,
        db=db,
        markdown=True,
        role="Reads the stock price trend for the Trend Window",
        # M8: FEEDBACK_MODE=learning reads its dimension's learnings (needs db; else agno skips it).
        learning=feedback_learning(learnings, "market"),
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
