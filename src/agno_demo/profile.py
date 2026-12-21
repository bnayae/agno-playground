"""Company Profile: four Decisions about a company, from Yahoo Finance evidence."""

import re
from collections.abc import Mapping
from typing import Literal

from agno.tools.yfinance import YFinanceTools
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agno_demo.decision import (
    ChoiceQuestion,
    Decision,
    DecisionError,
    DecisionModel,
    Question,
    ScoreQuestion,
)

Stage = Literal["early", "growth", "mature"]
TrendWindow = Literal["week", "quarter", "year"]

# Yahoo's own sector names, lower case: the evidence quotes Yahoo's sector, so a small
# model can copy it.
SECTORS = [
    "technology",
    "healthcare",
    "financial services",
    "consumer cyclical",
    "consumer defensive",
    "industrials",
    "communication services",
    "energy",
    "basic materials",
    "real estate",
    "utilities",
    "other",
]
_STAGES: dict[str, Stage] = {"early": "early", "growth": "growth", "mature": "mature"}
_WINDOWS: dict[str, TrendWindow] = {"week": "week", "quarter": "quarter", "year": "year"}

SECTOR_Q = ChoiceQuestion(id="sector", text="Which sector is this company in?", choices=SECTORS)
STAGE_Q = ChoiceQuestion(id="stage", text="What stage is this company in?", choices=list(_STAGES))
RISK_Q = ScoreQuestion(
    id="risk_tier", text="How risky is this company, 1 (low) to 5 (high)?", low=1, high=5
)
WINDOW_Q = ChoiceQuestion(
    id="trend_window",
    text="Which period of price history matters most for this company?",
    choices=list(_WINDOWS),
)
PROFILE_QUESTIONS: list[Question] = [SECTOR_Q, STAGE_Q, RISK_Q, WINDOW_Q]

SUMMARY_CHARS = 400


# Letters, digits, dot and dash: NVDA, BRK-B, 0700.HK, 7203.T.
TICKER_RE = re.compile(r"[A-Za-z0-9.\-]{1,12}")


def normalise_ticker(raw: str) -> str | None:
    """Strip and upper-case; None when it is not a ticker."""
    symbol = raw.strip().upper()
    return symbol if TICKER_RE.fullmatch(symbol) else None


class UnknownTicker(Exception):
    """Yahoo has no company for this ticker (or returned no data)."""


class YahooUnavailable(Exception):
    """Yahoo Finance did not answer (network error, rate limit)."""


class CompanyInfo(BaseModel):
    """The fields of agno's `YFinanceTools.get_company_info` JSON that the evidence uses."""

    # Agno's JSON keys ("Market Cap") on input; Python names in code and tests.
    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True)

    name: str | None = Field(default=None, validation_alias="Name")
    sector: str | None = Field(default=None, validation_alias="Sector")
    industry: str | None = Field(default=None, validation_alias="Industry")
    market_cap: str | None = Field(default=None, validation_alias="Market Cap")
    employees: int | None = Field(default=None, validation_alias="Employees")
    revenue_growth: float | None = Field(default=None, validation_alias="Revenue Growth")
    summary: str | None = Field(default=None, validation_alias="Summary")


class CompanyProfile(BaseModel):
    ticker: str
    sector: str
    stage: Stage
    risk_tier: int = Field(ge=1, le=5)
    trend_window: TrendWindow
    decisions: list[Decision]  # raw, with confidences, for traces and later evals


def parse_company_info(text: str) -> CompanyInfo:
    """Validate agno's JSON. On any error agno returns plain text instead of JSON."""
    try:
        return CompanyInfo.model_validate_json(text)
    except ValidationError as e:
        raise YahooUnavailable(text[:200]) from e


def fetch_info(ticker: str) -> CompanyInfo:
    """The only network call: Yahoo Finance company info, through agno's typed toolkit."""
    return parse_company_info(YFinanceTools(enable_company_info=True).get_company_info(ticker))


def format_evidence(ticker: str, info: CompanyInfo) -> str:
    if not info.name:
        raise UnknownTicker(ticker)
    fields = [
        ("Sector", info.sector),
        ("Industry", info.industry),
        ("Market cap", info.market_cap),
        ("Employees", info.employees),
        ("Revenue growth", info.revenue_growth),
    ]
    parts = [f"Ticker {ticker}: {info.name}."]
    parts += [f"{label}: {value}." for label, value in fields if value is not None]
    if info.summary:
        parts.append(f"Summary: {info.summary[:SUMMARY_CHARS]}")
    return " ".join(parts)


def _choice(by_id: Mapping[str, Decision], question: ChoiceQuestion) -> str:
    answer = _get(by_id, question.id).answer
    if not isinstance(answer, str) or answer not in question.choices:
        raise DecisionError(f"{question.id}: {answer!r} is not one of {question.choices}")
    return answer


def _get(by_id: Mapping[str, Decision], question_id: str) -> Decision:
    if question_id not in by_id:
        raise DecisionError(f"no decision for {question_id}")
    return by_id[question_id]


def build_profile(ticker: str, model: DecisionModel, info: CompanyInfo) -> CompanyProfile:
    decisions = model.decide(format_evidence(ticker, info), PROFILE_QUESTIONS)
    by_id = {d.question_id: d for d in decisions}
    risk = _get(by_id, RISK_Q.id).answer
    if isinstance(risk, str):
        raise DecisionError(f"{RISK_Q.id}: expected a number, got {risk!r}")
    return CompanyProfile(
        ticker=ticker,
        sector=_choice(by_id, SECTOR_Q),
        stage=_STAGES[_choice(by_id, STAGE_Q)],
        risk_tier=round(risk),
        trend_window=_WINDOWS[_choice(by_id, WINDOW_Q)],
        decisions=decisions,
    )
