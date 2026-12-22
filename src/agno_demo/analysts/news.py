"""News Analyst: recent news about the company."""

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
from agno_demo.tools.hn import hn_stories

NEWS_ANALYST_ID = "news-analyst"
NEWS_ANALYST_NAME = "News Analyst"


INSTRUCTIONS = [
    "Search the news and Hacker News stories for the company.",
    "Say if the news is good, bad or mixed for the company, and why.",
    *ANALYST_RULES,
]


def news_instructions(digests: DigestSource | None) -> Callable[[], list[str]]:
    return analyst_instructions(INSTRUCTIONS, digests, "news")


def build_news_analyst(
    settings: Settings,
    db: BaseDb | None,
    digests: DigestSource | None = None,
    knowledge: Knowledge | None = None,
    learnings: Knowledge | None = None,
) -> Agent:
    return Agent(
        id=NEWS_ANALYST_ID,
        name=NEWS_ANALYST_NAME,
        role="Finds recent news about the company",
        model=system2_model(settings, think=False),
        tools=[DuckDuckGoTools(enable_search=False, enable_news=True), hn_stories],
        instructions=news_instructions(digests),
        # Recall: notes of the run's sector go into the message, no search tool call.
        knowledge=knowledge,
        add_knowledge_to_context=knowledge is not None,
        search_knowledge=False,
        db=db,
        # M8: FEEDBACK_MODE=learning reads its dimension's learnings (needs db; else agno skips it).
        learning=feedback_learning(learnings, "news"),
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
