"""Shared test doubles (no network)."""

from collections.abc import Sequence

from agno_demo.decision import Decision, DecisionError, Question
from agno_demo.profile import CompanyInfo

GOOD_DECISIONS = [
    Decision(question_id="sector", answer="technology", confidence=0.5),
    Decision(question_id="stage", answer="growth", confidence=0.5),
    Decision(question_id="risk_tier", answer=3.6, confidence=0.5),
    Decision(question_id="trend_window", answer="quarter", confidence=0.5),
]


class FakeDecisionModel:
    def __init__(self, decisions: list[Decision] | None = None, fail: bool = False) -> None:
        self.decisions = GOOD_DECISIONS if decisions is None else decisions
        self.fail = fail

    def decide(self, evidence: str, questions: Sequence[Question]) -> list[Decision]:
        if self.fail:
            raise DecisionError("no valid answer for stage")
        return self.decisions


class FakeFetch:
    def __init__(self, info: CompanyInfo | None = None, error: Exception | None = None) -> None:
        self.info = CompanyInfo(name="NVIDIA Corporation") if info is None else info
        self.error = error
        self.calls: list[str] = []

    def __call__(self, ticker: str) -> CompanyInfo:
        self.calls.append(ticker)
        if self.error is not None:
            raise self.error
        return self.info
