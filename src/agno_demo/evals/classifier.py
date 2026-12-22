"""Classifier accuracy (sector, exact match), a local judge, and confidence vs correctness."""

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from agno.db.base import BaseDb
from agno.eval.accuracy import AccuracyEval, AccuracyResult
from agno.models.base import Model

from agno_demo.decision import DecisionError, DecisionModel
from agno_demo.evals.cases import EvalCase
from agno_demo.profile import SECTOR_Q, format_evidence

# (input, expected, answer) -> judge score 1-10, or None when the judge gave no valid score.
Judge = Callable[[str, str, str], int | None]

# (label, low inclusive, high exclusive). 1.01 so a confidence of exactly 1.0 lands in the top.
BUCKETS = [("0.0-0.5", 0.0, 0.5), ("0.5-0.8", 0.5, 0.8), ("0.8-1.0", 0.8, 1.01)]
ERROR_CHARS = 120


@dataclass(frozen=True)
class CaseResult:
    ticker: str
    model: str
    expected: str
    answer: str | None
    confidence: float | None
    error: str | None
    seconds: float
    judge_score: int | None

    @property
    def correct(self) -> bool:
        return self.answer == self.expected


@dataclass(frozen=True)
class Bucket:
    label: str
    n: int
    correct: int


def classify_case(
    model_name: str, model: DecisionModel, case: EvalCase, judge: Judge | None
) -> CaseResult:
    """Ask only the sector question, on the frozen evidence."""
    evidence = format_evidence(case.ticker, case.info)
    start = time.perf_counter()
    answer: str | None = None
    confidence: float | None = None
    error: str | None = None
    try:
        decisions = model.decide(evidence, [SECTOR_Q])
        sector = next((d for d in decisions if d.question_id == SECTOR_Q.id), None)
        if sector is None:
            error = f"no decision for {SECTOR_Q.id}"
        else:
            answer = str(sector.answer)
            confidence = sector.confidence
    except DecisionError as e:
        error = str(e)[:ERROR_CHARS]
    seconds = time.perf_counter() - start
    score = None
    if judge is not None and answer is not None:
        score = judge(f"{evidence}\nQuestion: {SECTOR_Q.text}", case.expected_sector, answer)
    return CaseResult(
        ticker=case.ticker,
        model=model_name,
        expected=case.expected_sector,
        answer=answer,
        confidence=confidence,
        error=error,
        seconds=seconds,
        judge_score=score,
    )


def run_accuracy(
    models: Mapping[str, DecisionModel], cases: Sequence[EvalCase], judge: Judge | None
) -> list[CaseResult]:
    results: list[CaseResult] = []
    for name, model in models.items():
        # Warm-up, not counted: the first call after a deploy loads the model and often times out.
        classify_case(name, model, cases[0], None)
        results += [classify_case(name, model, case, judge) for case in cases]
    return results


def build_accuracy_eval(input: str, expected: str, model: Model, db: BaseDb | None) -> AccuracyEval:
    # The default judge is OpenAI; telemetry is on by default and ignores AGNO_TELEMETRY.
    ev = AccuracyEval(
        input=input,
        expected_output=expected,
        model=model,
        db=db,
        name="classifier sector (judge)",
        telemetry=False,
        show_spinner=False,
    )
    # agno builds the judge Agent with telemetry on (only AGNO_TELEMETRY turns it off).
    # Build it here and switch it off, so a run outside the pod sends nothing either.
    judge = ev.get_evaluator_agent()
    judge.telemetry = False
    ev.evaluator_agent = judge
    return ev


def valid_score(result: AccuracyResult | None) -> int | None:
    """The judge's score when it is in 1-10. Ollama does not enforce bounds."""
    if result is None or not result.results:
        return None
    score = result.results[0].score
    return score if 1 <= score <= 10 else None


def accuracy_judge(model: Model, db: BaseDb | None) -> Judge:
    def judge(input: str, expected: str, answer: str) -> int | None:
        ev = build_accuracy_eval(input, expected, model, db)
        return valid_score(
            ev.run_with_output(output=answer, print_summary=False, print_results=False)
        )

    return judge


def calibration(results: Sequence[CaseResult]) -> list[Bucket]:
    """One model's answered cases, bucketed by self-reported confidence."""
    answered = [r for r in results if r.confidence is not None]
    buckets: list[Bucket] = []
    for label, low, high in BUCKETS:
        inside = [r for r in answered if r.confidence is not None and low <= r.confidence < high]
        buckets.append(Bucket(label, len(inside), sum(r.correct for r in inside)))
    return buckets


def constant_confidence(results: Sequence[CaseResult]) -> float | None:
    """The one value when at least 2 answered cases all gave the same confidence.

    Errored cases are left out: one timeout must not hide a constant confidence.
    """
    values = [r.confidence for r in results if r.confidence is not None]
    if len(values) < 2 or len(set(values)) != 1:
        return None
    return values[0]
