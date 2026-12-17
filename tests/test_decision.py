from collections.abc import Sequence

import pytest
from pydantic import ValidationError

from agno_demo.decision import (
    ChoiceQuestion,
    Decision,
    DecisionModel,
    Question,
    ScoreQuestion,
)


def test_choice_question_needs_two_choices() -> None:
    with pytest.raises(ValidationError):
        ChoiceQuestion(id="x", text="t", choices=["a"])


def test_score_question_needs_low_below_high() -> None:
    with pytest.raises(ValidationError):
        ScoreQuestion(id="x", text="t", low=5, high=1)


def test_decision_confidence_in_unit_range() -> None:
    with pytest.raises(ValidationError):
        Decision(question_id="x", answer="a", confidence=1.5)
    assert Decision(question_id="x", answer="a", confidence=0.5).confidence == 0.5


class FakeDecisionModel:
    def __init__(self, decisions: list[Decision]) -> None:
        self.decisions = decisions

    def decide(self, evidence: str, questions: Sequence[Question]) -> list[Decision]:
        return self.decisions


def test_protocol_accepts_fake() -> None:
    canned = [Decision(question_id="stage", answer="growth", confidence=0.9)]
    model: DecisionModel = FakeDecisionModel(canned)
    q = ChoiceQuestion(id="stage", text="Stage?", choices=["early", "growth"])
    assert model.decide("evidence", [q]) == canned
