from collections.abc import Sequence

import pytest

from agno_demo.decision import Decision, DecisionError, Question, ScoreQuestion
from agno_demo.profile import (
    PROFILE_QUESTIONS,
    CompanyInfo,
    UnknownTicker,
    YahooUnavailable,
    build_profile,
    format_evidence,
    parse_company_info,
)

NVDA_INFO = CompanyInfo(
    name="NVIDIA Corporation",
    sector="Technology",
    industry="Semiconductors",
    market_cap="2958719975424 USD",
    employees=42000,
    revenue_growth=1.032,
    summary="x" * 1000,
)


class FakeDecisionModel:
    def __init__(self, decisions: list[Decision]) -> None:
        self.decisions = decisions

    def decide(self, evidence: str, questions: Sequence[Question]) -> list[Decision]:
        return self.decisions


def _d(qid: str, answer: str | float) -> Decision:
    return Decision(question_id=qid, answer=answer, confidence=0.5)


GOOD = [
    _d("sector", "technology"),
    _d("stage", "growth"),
    _d("risk_tier", 3.6),
    _d("trend_window", "quarter"),
]


def test_format_evidence_includes_known_fields() -> None:
    text = format_evidence("NVDA", NVDA_INFO)
    assert "NVIDIA Corporation" in text
    assert "Sector: Technology" in text
    assert "x" * 400 in text and "x" * 401 not in text
    assert "None" not in text  # missing fields are left out, not printed


def test_unknown_ticker_raises() -> None:
    with pytest.raises(UnknownTicker):
        format_evidence("ZZZZQX", CompanyInfo(name=None))


def test_parse_company_info_reads_agno_json() -> None:
    text = '{"Name": "NVIDIA Corporation", "Sector": "Technology", "Employees": 42000, "EPS": 2.1}'
    info = parse_company_info(text)
    assert info.name == "NVIDIA Corporation" and info.employees == 42000


def test_parse_company_info_error_text_is_unavailable() -> None:
    # YFinanceTools catches exceptions and returns plain text instead of JSON.
    with pytest.raises(YahooUnavailable):
        parse_company_info("Could not fetch company info for NVDA")


def test_build_profile_maps_decisions() -> None:
    profile = build_profile("NVDA", FakeDecisionModel(GOOD), NVDA_INFO)
    assert (profile.sector, profile.stage, profile.risk_tier, profile.trend_window) == (
        "technology",
        "growth",
        4,
        "quarter",
    )
    assert profile.ticker == "NVDA" and profile.decisions == GOOD


def test_profile_rejects_unknown_label() -> None:
    bad = [d if d.question_id != "stage" else _d("stage", "startup") for d in GOOD]
    with pytest.raises(DecisionError, match="stage"):
        build_profile("NVDA", FakeDecisionModel(bad), NVDA_INFO)


def test_profile_missing_decision_raises() -> None:
    with pytest.raises(DecisionError, match="trend_window"):
        build_profile("NVDA", FakeDecisionModel(GOOD[:3]), NVDA_INFO)


def test_profile_questions_shape() -> None:
    assert [q.id for q in PROFILE_QUESTIONS] == ["sector", "stage", "risk_tier", "trend_window"]
    risk = PROFILE_QUESTIONS[2]
    assert isinstance(risk, ScoreQuestion) and (risk.low, risk.high) == (1, 5)
