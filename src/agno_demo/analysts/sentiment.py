"""Sentiment Analyst: public opinion about the company."""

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
from agno_demo.tools.hn import hn_comments

SENTIMENT_ANALYST_ID = "sentiment-analyst"
SENTIMENT_ANALYST_NAME = "Sentiment Analyst"


INSTRUCTIONS = [
    "Read Hacker News comments and web results about the company.",
    "Say if public opinion is positive, negative or mixed, and why.",
    *ANALYST_RULES,
]


def sentiment_instructions(digests: DigestSource | None) -> Callable[[], list[str]]:
    return analyst_instructions(INSTRUCTIONS, digests, "sentiment")


def build_sentiment_analyst(
    settings: Settings,
    db: BaseDb | None,
    digests: DigestSource | None = None,
    knowledge: Knowledge | None = None,
    learnings: Knowledge | None = None,
) -> Agent:
    return Agent(
        id=SENTIMENT_ANALYST_ID,
        name=SENTIMENT_ANALYST_NAME,
        role="Judges public opinion about the company",
        model=system2_model(settings, think=False),
        tools=[hn_comments, DuckDuckGoTools(enable_search=True, enable_news=False)],
        instructions=sentiment_instructions(digests),
        # Recall: notes of the run's sector go into the message, no search tool call.
        knowledge=knowledge,
        add_knowledge_to_context=knowledge is not None,
        search_knowledge=False,
        db=db,
        # M8: FEEDBACK_MODE=learning reads its dimension's learnings (needs db; else agno skips it).
        learning=feedback_learning(learnings, "sentiment"),
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
