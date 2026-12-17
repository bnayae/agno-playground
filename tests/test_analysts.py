from collections.abc import Callable

import pytest
from agno.agent import Agent
from agno.db.base import BaseDb
from agno.models.ollama import Ollama

from agno_demo.analysts.news import NEWS_ANALYST_ID, build_news_analyst
from agno_demo.analysts.sentiment import SENTIMENT_ANALYST_ID, build_sentiment_analyst
from agno_demo.config import Settings

Factory = Callable[[Settings, BaseDb | None], Agent]


@pytest.mark.parametrize(
    ("factory", "agent_id", "name"),
    [
        (build_news_analyst, NEWS_ANALYST_ID, "News Analyst"),
        (build_sentiment_analyst, SENTIMENT_ANALYST_ID, "Sentiment Analyst"),
    ],
)
def test_analyst_wiring(factory: Factory, agent_id: str, name: str) -> None:
    agent = factory(Settings.from_env({}), None)
    assert agent.id == agent_id
    assert agent.name == name
    assert agent.role
    assert agent.telemetry is False
    assert isinstance(agent.model, Ollama)
    assert agent.model.request_params == {"think": False}


def test_analyst_ids() -> None:
    assert (NEWS_ANALYST_ID, SENTIMENT_ANALYST_ID) == ("news-analyst", "sentiment-analyst")
