from collections.abc import Sequence

from agno.eval.accuracy import AccuracyEvaluation, AccuracyResult
from agno.models.ollama import Ollama

from agno_demo.decision import Decision, Question
from agno_demo.evals.cases import EvalCase
from agno_demo.evals.classifier import (
    Bucket,
    CaseResult,
    build_accuracy_eval,
    calibration,
    classify_case,
    constant_confidence,
    run_accuracy,
    valid_score,
)
from agno_demo.profile import CompanyInfo
from tests.fakes import FakeDecisionModel


def _case(ticker: str = "NVDA", sector: str = "technology") -> EvalCase:
    info = CompanyInfo(name=f"{ticker} Inc", sector=sector.title())
    return EvalCase(ticker=ticker, expected_sector=sector, info=info)


def _model(answer: str, confidence: float = 0.9) -> FakeDecisionModel:
    return FakeDecisionModel([Decision(question_id="sector", answer=answer, confidence=confidence)])


def _res(confidence: float, correct: bool) -> CaseResult:
    return CaseResult(
        ticker="NVDA",
        model="m",
        expected="technology",
        answer="technology" if correct else "other",
        confidence=confidence,
        error=None,
        seconds=1.0,
        judge_score=None,
    )


def _res_error() -> CaseResult:
    return CaseResult("NVDA", "m", "technology", None, None, "timeout", 1.0, None)


class _Judge:
    def __init__(self, score: int | None = 8) -> None:
        self.score = score
        self.calls: list[tuple[str, str, str]] = []

    def __call__(self, input: str, expected: str, answer: str) -> int | None:
        self.calls.append((input, expected, answer))
        return self.score


class _CountingModel:
    def __init__(self) -> None:
        self.calls = 0

    def decide(self, evidence: str, questions: Sequence[Question]) -> list[Decision]:
        self.calls += 1
        return [Decision(question_id="sector", answer="technology", confidence=0.5)]


def test_classify_case_correct() -> None:
    judge = _Judge()
    r = classify_case("gemma", _model("technology"), _case(), judge)
    assert r.correct
    assert r.answer == "technology"
    assert r.confidence == 0.9
    assert r.error is None
    assert r.judge_score == 8
    assert r.model == "gemma"
    assert judge.calls[0][1:] == ("technology", "technology")
    assert "Which sector is this company in?" in judge.calls[0][0]


def test_classify_case_wrong_answer() -> None:
    r = classify_case("gemma", _model("other"), _case(), None)
    assert r.correct is False
    assert r.error is None
    assert r.judge_score is None


def test_classify_case_decision_error() -> None:
    r = classify_case("gemma", FakeDecisionModel(fail=True), _case(), None)
    assert r.answer is None
    assert r.correct is False
    assert r.error == "no valid answer for stage"


def test_judge_skipped_without_answer() -> None:
    judge = _Judge()
    classify_case("gemma", FakeDecisionModel(fail=True), _case(), judge)
    assert judge.calls == []


def test_run_accuracy_warms_up_uncounted() -> None:
    model = _CountingModel()
    results = run_accuracy({"m": model}, [_case(), _case("JNJ", "healthcare")], None)
    assert model.calls == 3
    assert [r.ticker for r in results] == ["NVDA", "JNJ"]


def test_judge_out_of_range_is_none() -> None:
    def result(score: int) -> AccuracyResult:
        ev = AccuracyEvaluation(input="q", output="a", expected_output="e", score=score, reason="")
        return AccuracyResult(run_id="r", results=[ev])

    assert valid_score(result(11)) is None
    assert valid_score(result(0)) is None
    assert valid_score(result(7)) == 7
    assert valid_score(None) is None
    assert valid_score(AccuracyResult(run_id="r")) is None


def test_calibration_buckets() -> None:
    rs = [_res(0.3, True), _res(0.6, False), _res(0.9, True), _res(0.95, False), _res_error()]
    assert calibration(rs) == [
        Bucket("0.0-0.5", 1, 1),
        Bucket("0.5-0.8", 1, 0),
        Bucket("0.8-1.0", 2, 1),
    ]


def test_calibration_keeps_empty_buckets_and_top_edge() -> None:
    assert calibration([_res(1.0, True)]) == [
        Bucket("0.0-0.5", 0, 0),
        Bucket("0.5-0.8", 0, 0),
        Bucket("0.8-1.0", 1, 1),
    ]


def test_constant_confidence_flagged() -> None:
    assert constant_confidence([_res(0.9, True), _res(0.9, False)]) == 0.9
    assert constant_confidence([_res(0.9, True), _res(0.5, False)]) is None
    assert constant_confidence([_res(0.9, True), _res_error()]) is None  # only 1 answered


def test_constant_confidence_ignores_errors() -> None:
    assert constant_confidence([_res(1.0, True), _res(1.0, False), _res_error()]) == 1.0


def test_accuracy_eval_sends_no_telemetry() -> None:
    ev = build_accuracy_eval("q", "technology", Ollama(id="qwen3:1.7b"), None)
    assert ev.telemetry is False
    assert ev.show_spinner is False


def test_accuracy_judge_agent_sends_no_telemetry() -> None:
    ev = build_accuracy_eval("q", "technology", Ollama(id="qwen3:1.7b"), None)
    assert ev.get_evaluator_agent().telemetry is False
