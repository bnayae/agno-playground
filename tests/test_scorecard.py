import json

import pytest
from agno.agent import Agent
from agno.models.ollama import Ollama

from agno_demo.profile import CompanyProfile
from agno_demo.runner import MemberReply, TeamResult
from agno_demo.scorecard import (
    REPLY_LIMIT,
    WRITER_NAME,
    DraftDimension,
    ScorecardDraft,
    ScorecardError,
    active_dimensions,
    normalise_scorecard,
    write_scorecard,
    writer_input,
)
from agno_demo.team import ACTIVE_DIMENSIONS

PROFILE = CompanyProfile(
    ticker="NVDA",
    sector="technology",
    stage="mature",
    risk_tier=4,
    trend_window="quarter",
    decisions=[],
)
MODEL = Ollama(id="qwen3:1.7b")
RESULT = TeamResult(
    content="Leader summary",
    members=[MemberReply(name="Market Analyst", content="Down 43% this quarter.")],
    run_id="run-1",
    session_id="eval-NVDA-1",
)


def _draft(*dims: tuple[str, float, str], confidence: str = "medium") -> ScorecardDraft:
    return ScorecardDraft(
        dimensions=[DraftDimension(dimension=d, score=s, rationale=r) for d, s, r in dims],
        verdict="Neutral",
        confidence=confidence,
    )


def test_normalise_clamps_scores() -> None:
    draft = _draft(("news", 0, "a"), ("market", 7, "b"))
    card = normalise_scorecard(draft, "NVDA", PROFILE, ACTIVE_DIMENSIONS)
    assert [d.score for d in card.dimensions] == [1, 5]
    assert card.confidence == 0.6


def test_normalise_dedupes_dimensions() -> None:
    draft = _draft(("market", 2, "first"), ("market", 4, "second"))
    card = normalise_scorecard(draft, "NVDA", PROFILE, ACTIVE_DIMENSIONS)
    assert [(d.dimension, d.rationale) for d in card.dimensions] == [("market", "first")]


def test_normalise_drops_inactive_dimensions() -> None:
    # Only the dimensions of Analysts that replied are active.
    draft = _draft(("market", 3, "a"), ("peer", 3, "b"))
    card = normalise_scorecard(draft, "NVDA", PROFILE, ["news", "market"])
    assert [d.dimension for d in card.dimensions] == ["market"]


def test_normalise_no_dimensions_raises() -> None:
    draft = _draft(("peer", 3, "b"))
    with pytest.raises(ScorecardError):
        normalise_scorecard(draft, "NVDA", PROFILE, ["news", "market"])


def test_normalise_cuts_rationale() -> None:
    draft = _draft(("news", 3, "one\ntwo\nthree\nfour\nfive"), ("market", 3, "x" * 900))
    card = normalise_scorecard(draft, "NVDA", PROFILE, ACTIVE_DIMENSIONS)
    assert len(card.dimensions[0].rationale.splitlines()) <= 2
    assert len(card.dimensions[1].rationale) <= 300


def test_draft_schema_has_enums() -> None:
    schema = json.dumps(ScorecardDraft.model_json_schema())
    assert '"Attractive"' in schema and '"Concerning"' in schema
    assert '"sentiment"' in schema and '"fundamentals"' in schema and '"peer"' in schema
    assert '"medium"' in schema
    assert "minimum" not in schema and "maximum" not in schema


def test_active_dimensions_from_replies() -> None:
    replies = [MemberReply("News Analyst", "x"), MemberReply("Market Analyst", "y")]
    assert active_dimensions(replies) == ["news", "market"]
    assert active_dimensions([]) == ACTIVE_DIMENSIONS


def test_writer_input_has_replies() -> None:
    result = TeamResult(
        content="Leader text",
        members=[MemberReply("Market Analyst", "m" * 5000)],
        run_id=None,
        session_id="s",
    )
    text = writer_input(result)
    assert "Leader text" in text
    assert "## Market Analyst" in text
    assert "m" * 1500 in text and "m" * 1501 not in text


def test_write_scorecard_retries_then_raises() -> None:
    replies = iter(["bad one", "bad two"])
    calls: list[Agent] = []

    def run(agent: Agent, prompt: str) -> object:
        calls.append(agent)
        return next(replies)

    with pytest.raises(ScorecardError, match="bad two"):
        write_scorecard(RESULT, "NVDA", PROFILE, MODEL, run=run)
    assert len(calls) == 2
    assert calls[0].name == WRITER_NAME


def test_write_scorecard_fills_ticker_and_profile() -> None:
    prompts: list[str] = []

    def run(agent: Agent, prompt: str) -> object:
        prompts.append(prompt)
        return _draft(("market", 2, "falling"), ("news", 3, "not called"))

    card = write_scorecard(RESULT, "NVDA", PROFILE, MODEL, run=run)
    assert card.ticker == "NVDA"
    assert card.profile == PROFILE
    # Only the Market Analyst replied, so only `market` is kept.
    assert [d.dimension for d in card.dimensions] == ["market"]
    assert "Down 43% this quarter." in prompts[0]


def test_active_dimensions_six() -> None:
    replies = [MemberReply("Risk Analyst", "x"), MemberReply("Peer Analyst", "y")]
    assert active_dimensions(replies) == ["risk", "peer"]
    fundamentals = [MemberReply("Fundamentals Analyst", "z")]
    assert active_dimensions(fundamentals) == ["fundamentals"]


def test_writer_input_six_replies_fits() -> None:
    names = ["News", "Market", "Sentiment", "Fundamentals", "Risk", "Peer"]
    result = TeamResult(
        content="Leader text",
        members=[MemberReply(f"{n} Analyst", "m" * 5000) for n in names],
        run_id=None,
        session_id="s",
    )
    assert len(writer_input(result)) <= 6 * REPLY_LIMIT + 2000
