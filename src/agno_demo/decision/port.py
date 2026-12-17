"""Decision Model port: typed questions in, decisions with a confidence out (ADR 0002).

The shape copies TypeSafe's Jev "System One" interface; adapters plug in behind it.
"""

from collections.abc import Sequence
from typing import Protocol, Self

from pydantic import BaseModel, Field, model_validator


class ChoiceQuestion(BaseModel):
    """Pick one label from a fixed set."""

    id: str
    text: str
    choices: list[str] = Field(min_length=2)


class ScoreQuestion(BaseModel):
    """Give a number in the closed range [low, high]."""

    id: str
    text: str
    low: float
    high: float

    @model_validator(mode="after")
    def _low_below_high(self) -> Self:
        if self.low >= self.high:
            raise ValueError(f"low ({self.low}) must be below high ({self.high})")
        return self


Question = ChoiceQuestion | ScoreQuestion


class Decision(BaseModel):
    question_id: str
    answer: str | float
    # Self-reported by the model (gemma3:270m today). Not a calibrated probability.
    confidence: float = Field(ge=0, le=1)


class DecisionModel(Protocol):
    def decide(self, evidence: str, questions: Sequence[Question]) -> list[Decision]: ...


class DecisionError(Exception):
    """A Decision Model could not give a valid answer."""
