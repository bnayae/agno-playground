"""Scorecard types and the Scorecard Writer (design.md "Scorecard").

The Team's Leader cannot return a schema (Ollama rejects a schema together with tools,
and agno's `tasks` mode skips the parser), so a tool-free Writer turns the team's text
into a draft. Ollama enforces enums but ignores numeric bounds, so numbers are
normalised here, as in M2.
"""

from collections.abc import Callable, Sequence
from typing import Literal

from agno.agent import Agent
from agno.models.base import Model
from pydantic import BaseModel, Field, JsonValue

from agno_demo.analysts.fundamentals import FUNDAMENTALS_ANALYST_NAME
from agno_demo.analysts.market import MARKET_ANALYST_NAME
from agno_demo.analysts.news import NEWS_ANALYST_NAME
from agno_demo.analysts.peer import PEER_ANALYST_NAME
from agno_demo.analysts.risk import RISK_ANALYST_NAME
from agno_demo.analysts.sentiment import SENTIMENT_ANALYST_NAME
from agno_demo.profile import CompanyProfile
from agno_demo.runner import MemberReply, TeamResult, run_agent
from agno_demo.team import ACTIVE_DIMENSIONS

Dimension = Literal["news", "market", "sentiment", "fundamentals", "risk", "peer"]
Verdict = Literal["Attractive", "Neutral", "Concerning"]
DIMENSIONS: tuple[Dimension, ...] = ("news", "market", "sentiment", "fundamentals", "risk", "peer")
VERDICTS: tuple[Verdict, ...] = ("Attractive", "Neutral", "Concerning")
# The Writer's numeric confidence followed the 1-5 score scale in the spike, so it
# picks a word and code maps it.
CONFIDENCE_VALUE = {"low": 0.3, "medium": 0.6, "high": 0.9}
ANALYST_DIMENSION = {
    NEWS_ANALYST_NAME: "news",
    MARKET_ANALYST_NAME: "market",
    SENTIMENT_ANALYST_NAME: "sentiment",
    FUNDAMENTALS_ANALYST_NAME: "fundamentals",
    RISK_ANALYST_NAME: "risk",
    PEER_ANALYST_NAME: "peer",
}
REPLY_LIMIT = 1500
RATIONALE_LINES = 2
RATIONALE_CHARS = 300
WRITER_NAME = "Scorecard Writer"
WRITER_INSTRUCTIONS = [
    "Turn the evaluation text into a Scorecard. Use only the text.",
    "Score each dimension from 1 (bad) to 5 (good), with one short reason.",
    "Pick a verdict and a confidence (low, medium or high).",
    "This is a learning demo, not financial advice.",
]


class DimensionScore(BaseModel):
    dimension: Dimension
    score: int = Field(ge=1, le=5)
    rationale: str


class Scorecard(BaseModel):
    ticker: str
    profile: CompanyProfile
    dimensions: list[DimensionScore]
    verdict: Verdict
    confidence: float = Field(ge=0, le=1)


def _enum(values: Sequence[str]) -> dict[str, JsonValue]:
    labels: list[JsonValue] = list(values)
    return {"enum": labels}


class DraftDimension(BaseModel):
    """What the model fills: enums kept (Ollama enforces them), no numeric bounds."""

    dimension: str = Field(json_schema_extra=_enum(ACTIVE_DIMENSIONS))
    score: float
    rationale: str


class ScorecardDraft(BaseModel):
    dimensions: list[DraftDimension]
    verdict: str = Field(json_schema_extra=_enum(VERDICTS))
    confidence: str = Field(json_schema_extra=_enum(list(CONFIDENCE_VALUE)))


class ScorecardError(Exception):
    """The Writer gave no usable Scorecard."""


def active_dimensions(members: Sequence[MemberReply]) -> list[str]:
    """Dimensions of the Analysts that replied; all of them when none did."""
    found = [ANALYST_DIMENSION[m.name] for m in members if m.name in ANALYST_DIMENSION]
    unique = list(dict.fromkeys(found))
    return unique or list(ACTIVE_DIMENSIONS)


def writer_input(result: TeamResult) -> str:
    """The Leader's text plus each reply: in `tasks` mode the Leader's text alone had no data."""
    parts = [result.content]
    for member in result.members:
        parts.append(f"## {member.name}\n{member.content[:REPLY_LIMIT]}")
    return "\n\n".join(parts)


def _cut(rationale: str) -> str:
    lines = [line for line in rationale.strip().splitlines() if line.strip()]
    return "\n".join(lines[:RATIONALE_LINES])[:RATIONALE_CHARS]


def _verdict(raw: str) -> Verdict:
    for verdict in VERDICTS:
        if verdict == raw:
            return verdict
    raise ScorecardError(f"unknown verdict: {raw[:50]}")


def normalise_scorecard(
    draft: ScorecardDraft, ticker: str, profile: CompanyProfile, active: Sequence[str]
) -> Scorecard:
    confidence = CONFIDENCE_VALUE.get(draft.confidence)
    if confidence is None:
        raise ScorecardError(f"unknown confidence: {draft.confidence[:50]}")
    kept: dict[Dimension, DimensionScore] = {}
    for entry in draft.dimensions:
        for dimension in DIMENSIONS:
            if dimension == entry.dimension and dimension in active and dimension not in kept:
                score = round(min(5.0, max(1.0, entry.score)))
                kept[dimension] = DimensionScore(
                    dimension=dimension, score=score, rationale=_cut(entry.rationale)
                )
    if not kept:
        raise ScorecardError("no dimension scored")
    return Scorecard(
        ticker=ticker,
        profile=profile,
        dimensions=list(kept.values()),
        verdict=_verdict(draft.verdict),
        confidence=confidence,
    )


def write_scorecard(
    result: TeamResult,
    ticker: str,
    profile: CompanyProfile,
    model: Model,
    run: Callable[[Agent, str], object] = run_agent,
) -> Scorecard:
    agent = Agent(
        name=WRITER_NAME,
        model=model,
        output_schema=ScorecardDraft,
        instructions=WRITER_INSTRUCTIONS,
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
    prompt = writer_input(result)
    active = active_dimensions(result.members)
    content: object = None
    for _ in range(2):  # one retry, as in M2
        content = run(agent, prompt)
        if isinstance(content, ScorecardDraft):
            return normalise_scorecard(content, ticker, profile, active)
    # On a model error agno returns the error text as content: show it.
    raise ScorecardError(f"no valid Scorecard: {str(content)[:200]}")
