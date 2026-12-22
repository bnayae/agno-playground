"""Risk Analyst: lawsuits, regulation and other risks from web and news search."""

from collections.abc import Callable

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.knowledge.knowledge import Knowledge
from agno.tools.duckduckgo import DuckDuckGoTools

from agno_demo.analysts.common import ANALYST_RULES, analyst_instructions
from agno_demo.config import Settings
from agno_demo.digest import DigestSource
from agno_demo.learning import feedback_learning
from agno_demo.models import system2_model

RISK_ANALYST_ID = "risk-analyst"
RISK_ANALYST_NAME = "Risk Analyst"

INSTRUCTIONS = [
    "Search the news and the web for lawsuits, regulation and other risks for the company.",
    "Say if the risk is high, medium or low, and name the main risk.",
    *ANALYST_RULES,
]


def risk_tools() -> DuckDuckGoTools:
    return DuckDuckGoTools(enable_search=True, enable_news=True)


def risk_instructions(digests: DigestSource | None) -> Callable[[], list[str]]:
    return analyst_instructions(INSTRUCTIONS, digests, "risk")


def build_risk_analyst(
    settings: Settings,
    db: BaseDb | None,
    digests: DigestSource | None = None,
    knowledge: Knowledge | None = None,
    learnings: Knowledge | None = None,
) -> Agent:
    return Agent(
        id=RISK_ANALYST_ID,
        name=RISK_ANALYST_NAME,
        role="Finds lawsuits, regulation and other risks",
        model=system2_model(settings, think=False),
        tools=[risk_tools()],
        instructions=risk_instructions(digests),
        # Recall: notes of the run's sector go into the message, no search tool call.
        knowledge=knowledge,
        add_knowledge_to_context=knowledge is not None,
        search_knowledge=False,
        db=db,
        # M8: FEEDBACK_MODE=learning reads its dimension's learnings (needs db; else agno skips it).
        learning=feedback_learning(learnings, "risk"),
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
