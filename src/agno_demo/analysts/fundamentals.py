"""Fundamentals Analyst: valuation and analyst views from Yahoo Finance."""

from collections.abc import Callable

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.knowledge.knowledge import Knowledge

from agno_demo.analysts.common import ANALYST_RULES, analyst_instructions
from agno_demo.config import Settings
from agno_demo.digest import DigestSource
from agno_demo.learning import feedback_learning
from agno_demo.models import system2_model
from agno_demo.tools.fundamentals import RunFundamentalsTools

FUNDAMENTALS_ANALYST_ID = "fundamentals-analyst"
FUNDAMENTALS_ANALYST_NAME = "Fundamentals Analyst"

INSTRUCTIONS = [
    "Call get_stock_fundamentals and get_analyst_recommendations with the ticker.",
    "Say if the valuation (P/E, P/B) looks high, fair or low, and what analysts recommend.",
    *ANALYST_RULES,
]


def fundamentals_tools() -> RunFundamentalsTools:
    # Small outputs only: get_key_financial_ratios returned 9.9k characters for NVDA.
    return RunFundamentalsTools(
        enable_stock_price=False,
        enable_stock_fundamentals=True,
        enable_analyst_recommendations=True,
    )


def fundamentals_instructions(digests: DigestSource | None) -> Callable[[], list[str]]:
    return analyst_instructions(INSTRUCTIONS, digests, "fundamentals")


def build_fundamentals_analyst(
    settings: Settings,
    db: BaseDb | None,
    digests: DigestSource | None = None,
    knowledge: Knowledge | None = None,
    learnings: Knowledge | None = None,
) -> Agent:
    return Agent(
        id=FUNDAMENTALS_ANALYST_ID,
        name=FUNDAMENTALS_ANALYST_NAME,
        role="Judges the company's valuation and analyst views",
        model=system2_model(settings, think=False),
        tools=[fundamentals_tools()],
        instructions=fundamentals_instructions(digests),
        # Recall: notes of the run's sector go into the message, no search tool call.
        knowledge=knowledge,
        add_knowledge_to_context=knowledge is not None,
        search_knowledge=False,
        db=db,
        # M8: FEEDBACK_MODE=learning reads its dimension's learnings (needs db; else agno skips it).
        learning=feedback_learning(learnings, "fundamentals"),
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
