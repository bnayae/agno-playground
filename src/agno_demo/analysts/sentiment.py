"""Sentiment Analyst: public opinion about the company."""

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.tools.duckduckgo import DuckDuckGoTools

from agno_demo.analysts.common import ANALYST_RULES
from agno_demo.config import Settings
from agno_demo.models import system2_model
from agno_demo.tools.hn import hn_comments

SENTIMENT_ANALYST_ID = "sentiment-analyst"
SENTIMENT_ANALYST_NAME = "Sentiment Analyst"


def build_sentiment_analyst(settings: Settings, db: BaseDb | None) -> Agent:
    return Agent(
        id=SENTIMENT_ANALYST_ID,
        name=SENTIMENT_ANALYST_NAME,
        role="Judges public opinion about the company",
        model=system2_model(settings, think=False),
        tools=[hn_comments, DuckDuckGoTools(enable_search=True, enable_news=False)],
        instructions=[
            "Read Hacker News comments and web results about the company.",
            "Say if public opinion is positive, negative or mixed, and why.",
            *ANALYST_RULES,
        ],
        db=db,
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
