from collections.abc import Callable

import pytest
from agno.agent import Agent
from agno.db.base import BaseDb
from agno.models.ollama import Ollama

from agno_demo.analysts.common import analyst_instructions
from agno_demo.analysts.fundamentals import (
    FUNDAMENTALS_ANALYST_ID,
    build_fundamentals_analyst,
    fundamentals_instructions,
    fundamentals_tools,
)
from agno_demo.analysts.market import INSTRUCTIONS as MARKET_INSTRUCTIONS
from agno_demo.analysts.market import market_instructions
from agno_demo.analysts.news import NEWS_ANALYST_ID, build_news_analyst, news_instructions
from agno_demo.analysts.peer import (
    PEER_ANALYST_ID,
    build_peer_analyst,
    peer_instructions,
    peer_tools,
)
from agno_demo.analysts.risk import (
    RISK_ANALYST_ID,
    build_risk_analyst,
    risk_instructions,
    risk_tools,
)
from agno_demo.analysts.sentiment import (
    SENTIMENT_ANALYST_ID,
    build_sentiment_analyst,
    sentiment_instructions,
)
from agno_demo.config import Settings
from agno_demo.digest import FeedbackDigest
from agno_demo.tools.peers import peer_fundamentals
from tests.fakes import FakeDigests

Factory = Callable[[Settings, BaseDb | None], Agent]


@pytest.mark.parametrize(
    ("factory", "agent_id", "name"),
    [
        (build_news_analyst, NEWS_ANALYST_ID, "News Analyst"),
        (build_sentiment_analyst, SENTIMENT_ANALYST_ID, "Sentiment Analyst"),
        (build_fundamentals_analyst, FUNDAMENTALS_ANALYST_ID, "Fundamentals Analyst"),
        (build_risk_analyst, RISK_ANALYST_ID, "Risk Analyst"),
        (build_peer_analyst, PEER_ANALYST_ID, "Peer Analyst"),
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


def test_analyst_instructions_include_digest() -> None:
    source = FakeDigests()
    source.digests["market"] = FeedbackDigest("market", 1, 2.0, ["x"])
    instructions = analyst_instructions(["base"], source, "market")
    assert instructions() == [
        "base",
        "Feedback Digest (market): avg 2.0 from 1 ratings. Notes: 'x'.",
    ]
    source.digests["market"] = FeedbackDigest("market", 2, 3.0, [])
    assert instructions()[-1] == "Feedback Digest (market): avg 3.0 from 2 ratings."


def test_analyst_instructions_without_source() -> None:
    assert analyst_instructions(["base"], None, "market")() == ["base"]


def test_digest_instructions_survive_store_error() -> None:
    instructions = analyst_instructions(
        ["base"], FakeDigests(error=RuntimeError("db down")), "market"
    )
    assert instructions()[-1] == "Feedback Digest (market): unavailable."


def test_analysts_read_their_own_dimension() -> None:
    # Agent.instructions is loosely typed in agno, so the typed builders are what we test.
    source = FakeDigests()
    for builder, dimension in [
        (news_instructions, "news"),
        (market_instructions, "market"),
        (sentiment_instructions, "sentiment"),
        (fundamentals_instructions, "fundamentals"),
        (risk_instructions, "risk"),
        (peer_instructions, "peer"),
    ]:
        assert builder(source)()[-1] == f"Feedback Digest ({dimension}): no feedback yet."
    assert market_instructions(None)() == list(MARKET_INSTRUCTIONS)


def test_new_analyst_ids() -> None:
    assert (FUNDAMENTALS_ANALYST_ID, RISK_ANALYST_ID, PEER_ANALYST_ID) == (
        "fundamentals-analyst",
        "risk-analyst",
        "peer-analyst",
    )


def test_fundamentals_tools_are_small() -> None:
    # get_key_financial_ratios returned 9.9k characters for NVDA: too big for 8k context.
    assert list(fundamentals_tools().functions) == [
        "get_stock_fundamentals",
        "get_analyst_recommendations",
    ]


def test_risk_tools_search_web_and_news() -> None:
    assert sorted(risk_tools().functions) == ["search_news", "web_search"]


def test_peer_tools_is_peer_fundamentals() -> None:
    assert peer_tools() == [peer_fundamentals]
