"""News Analyst: recent news about the company."""

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.tools.duckduckgo import DuckDuckGoTools

from agno_demo.analysts.common import ANALYST_RULES
from agno_demo.config import Settings
from agno_demo.models import system2_model
from agno_demo.tools.hn import hn_stories

NEWS_ANALYST_ID = "news-analyst"
NEWS_ANALYST_NAME = "News Analyst"


def build_news_analyst(settings: Settings, db: BaseDb | None) -> Agent:
    return Agent(
        id=NEWS_ANALYST_ID,
        name=NEWS_ANALYST_NAME,
        role="Finds recent news about the company",
        model=system2_model(settings, think=False),
        tools=[DuckDuckGoTools(enable_search=False, enable_news=True), hn_stories],
        instructions=[
            "Search the news and Hacker News stories for the company.",
            "Say if the news is good, bad or mixed for the company, and why.",
            *ANALYST_RULES,
        ],
        db=db,
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
