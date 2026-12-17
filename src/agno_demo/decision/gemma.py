"""Decision Model adapter: one Agno agent call per question on gemma3:270m.

Ollama turns the output schema into a grammar. It enforces enums (so Choice answers are
always valid labels) but ignores numeric bounds, so numbers are normalised here.
"""

from collections.abc import Callable, Sequence

from agno.agent import Agent
from agno.models.base import Model
from pydantic import BaseModel, Field, JsonValue, create_model

from agno_demo.decision.port import (
    ChoiceQuestion,
    Decision,
    DecisionError,
    Question,
    ScoreQuestion,
)
from agno_demo.runner import run_agent

CLASSIFIER_NAME = "Classifier"
INSTRUCTIONS = [
    "Answer the question using only the evidence.",
    "Give a confidence from 0 to 1.",
]


class ChoiceAnswer(BaseModel):
    answer: str
    confidence: float  # no bounds: Ollama ignores them, and a violation loses the answer


class ScoreAnswer(BaseModel):
    answer: float
    confidence: float


def choice_schema(question: ChoiceQuestion) -> type[ChoiceAnswer]:
    """ChoiceAnswer whose `answer` JSON schema carries the label set as an enum."""
    enum: list[JsonValue] = list(question.choices)
    return create_model(
        f"{question.id}_answer",
        __base__=ChoiceAnswer,
        answer=(str, Field(json_schema_extra={"enum": enum})),
    )


def normalise_confidence(raw: float) -> float:
    """gemma often answers in percent (95) or out of range (-1, 954)."""
    value = raw / 100 if 1 < raw <= 100 else raw
    return min(1.0, max(0.0, value))


def normalise_score(raw: float, low: float, high: float) -> float:
    return min(high, max(low, raw))


def _prompt(evidence: str, question: Question) -> str:
    if isinstance(question, ChoiceQuestion):
        options = f"Choices: {', '.join(question.choices)}"
    else:
        options = f"Answer with a number from {question.low:g} to {question.high:g}."
    return f"Evidence: {evidence}\nQuestion: {question.text}\n{options}"


class GemmaDecisionModel:
    """DecisionModel adapter. `run` is the seam tests use to avoid the network."""

    def __init__(self, model: Model, run: Callable[[Agent, str], object] = run_agent) -> None:
        self._model = model
        self._run = run

    def decide(self, evidence: str, questions: Sequence[Question]) -> list[Decision]:
        return [self._decide_one(evidence, q) for q in questions]

    def _decide_one(self, evidence: str, question: Question) -> Decision:
        schema = choice_schema(question) if isinstance(question, ChoiceQuestion) else ScoreAnswer
        agent = Agent(
            name=CLASSIFIER_NAME,
            model=self._model,
            output_schema=schema,
            instructions=INSTRUCTIONS,
            telemetry=False,  # no run telemetry to os-api.agno.com
        )
        prompt = _prompt(evidence, question)
        content: object = None
        for _ in range(2):  # one retry: a bad sample is common at 270M parameters
            content = self._run(agent, prompt)
            if isinstance(question, ChoiceQuestion) and isinstance(content, ChoiceAnswer):
                return Decision(
                    question_id=question.id,
                    answer=content.answer,
                    confidence=normalise_confidence(content.confidence),
                )
            if isinstance(question, ScoreQuestion) and isinstance(content, ScoreAnswer):
                return Decision(
                    question_id=question.id,
                    answer=normalise_score(content.answer, question.low, question.high),
                    confidence=normalise_confidence(content.confidence),
                )
        # On a model error agno returns the error text as content: show it.
        raise DecisionError(f"no valid answer for {question.id}: {str(content)[:200]}")
