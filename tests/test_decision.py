from collections.abc import Sequence

import pytest
from agno.agent import Agent
from pydantic import BaseModel, ValidationError

from agno_demo.config import Settings
from agno_demo.decision import (
    ChoiceQuestion,
    Decision,
    DecisionError,
    DecisionModel,
    Question,
    ScoreQuestion,
)
from agno_demo.decision.gemma import (
    ChoiceAnswer,
    GemmaDecisionModel,
    ScoreAnswer,
    choice_schema,
    normalise_confidence,
    normalise_score,
)
from agno_demo.models import system1_model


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


STAGE = ChoiceQuestion(id="stage", text="Stage?", choices=["early", "growth", "mature"])
RISK = ScoreQuestion(id="risk_tier", text="Risk?", low=1, high=5)


@pytest.mark.parametrize(
    ("raw", "expected"), [(95, 0.95), (100, 1.0), (0.7, 0.7), (-1, 0.0), (954, 1.0)]
)
def test_normalise_confidence(raw: float, expected: float) -> None:
    assert normalise_confidence(raw) == pytest.approx(expected)


@pytest.mark.parametrize(("raw", "expected"), [(7, 5), (0, 1), (3.2, 3.2)])
def test_normalise_score(raw: float, expected: float) -> None:
    assert normalise_score(raw, 1, 5) == expected


def test_choice_schema_has_enum() -> None:
    schema = choice_schema(STAGE).model_json_schema()
    assert schema["properties"]["answer"]["enum"] == STAGE.choices
    # Ollama ignores numeric bounds; they must not be in the schema either.
    for prop in schema["properties"].values():
        assert "maximum" not in prop and "minimum" not in prop


class FakeRun:
    """Stands in for agent.run(prompt).content; records the schema it was asked for."""

    def __init__(self, replies: list[object]) -> None:
        self.replies = replies
        self.calls = 0

    def __call__(self, agent: Agent, prompt: str) -> object:
        self.calls += 1
        return self.replies.pop(0)


def _model(run: FakeRun) -> GemmaDecisionModel:
    return GemmaDecisionModel(system1_model(Settings.from_env({})), run=run)


def test_decide_maps_answers() -> None:
    stage_cls = choice_schema(STAGE)
    run = FakeRun(
        [stage_cls(answer="growth", confidence=95), ScoreAnswer(answer=4.0, confidence=0.5)]
    )
    decisions = _model(run).decide("evidence", [STAGE, RISK])
    assert decisions == [
        Decision(question_id="stage", answer="growth", confidence=0.95),
        Decision(question_id="risk_tier", answer=4.0, confidence=0.5),
    ]


def test_decide_clamps_out_of_range_score() -> None:
    run = FakeRun([ScoreAnswer(answer=7.0, confidence=954)])
    [decision] = _model(run).decide("evidence", [RISK])
    assert decision.answer == 5 and decision.confidence == 1.0


def test_decide_retries_then_raises() -> None:
    run = FakeRun(['{"answer": "growth", "confidence": 954}', "not json"])
    with pytest.raises(DecisionError, match="stage"):
        _model(run).decide("evidence", [STAGE])
    assert run.calls == 2


def test_decide_retry_can_succeed() -> None:
    run = FakeRun(["raw string", ChoiceAnswer(answer="mature", confidence=0.4)])
    [decision] = _model(run).decide("evidence", [STAGE])
    assert decision.answer == "mature" and run.calls == 2


def test_answer_models_are_pydantic() -> None:
    assert issubclass(ChoiceAnswer, BaseModel) and issubclass(ScoreAnswer, BaseModel)


def test_decision_error_carries_model_reply() -> None:
    # On a transport error agno returns the error text as content; it must reach the user.
    run = FakeRun(["Connection refused", "Connection refused"])
    with pytest.raises(DecisionError, match="Connection refused"):
        _model(run).decide("evidence", [STAGE])


def test_system1_timeout_fits_curl_budget() -> None:
    # 4 questions x 2 tries x timeout must stay under the 180 s curl limit in make/verify.
    timeout = system1_model(Settings.from_env({})).timeout
    assert isinstance(timeout, int | float) and 4 * 2 * timeout < 180
