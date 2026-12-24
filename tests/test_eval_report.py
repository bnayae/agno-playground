from agno_demo.evals.classifier import CaseResult
from agno_demo.evals.perf import PerfLine, build_performance_eval, perf_from_seconds
from agno_demo.evals.report import EvalReport, render_report
from agno_demo.evals.team_check import TeamCheck

HEADINGS = [
    "== Classifier accuracy (sector, exact match) ==",
    "== Confidence vs correctness ==",
    "== Team reliability (coordinate) ==",
    "== Performance ==",
]


def _r(
    answer: str | None,
    confidence: float | None = 0.9,
    judge: int | None = None,
    model: str = "gemma3:270m",
    ticker: str = "NVDA",
) -> CaseResult:
    error = None if answer is not None else "no valid answer for sector"
    conf = confidence if answer is not None else None
    return CaseResult(ticker, model, "technology", answer, conf, error, 1.5, judge)


def _team(problems: list[str] | None = None) -> TeamCheck:
    asked = ["news-analyst", "market-analyst"]
    agno = "PASSED" if not problems else "FAILED"
    return TeamCheck("NVDA", 278.4, "completed", asked, agno, problems or [])


def _report(**kw: object) -> str:
    accuracy = [_r("technology", 0.9, 9), _r("other", 0.5, 2), _r(None)]
    base = EvalReport(
        accuracy=accuracy,
        perf=[PerfLine("profile gemma (4 questions)", 3, 2.0, 1.5, 2.5)],
        team=_team(["price_trend window quarter (profile says year)"]),
        team_skip=None,
        notes=[],
    )
    if "team_skip" in kw:
        base = EvalReport(base.accuracy, base.perf, None, "team check skipped: TEAM_MODE=tasks", [])
    if "accuracy" in kw:
        base = EvalReport([_r("technology", 0.9), _r("other", 0.9)], base.perf, base.team, None, [])
    return render_report(base)


def test_render_report_sections_in_order() -> None:
    text = _report()
    assert text.startswith("M7 evals (learning demo: small models on CPU; not financial advice)")
    positions = [text.index(h) for h in HEADINGS]
    assert positions == sorted(positions)


def test_render_accuracy_counts_errors_as_wrong() -> None:
    line = next(x for x in _report().splitlines() if x.startswith("gemma3:270m"))
    assert "1/3" in line
    assert "33%" in line
    assert line.split()[2] == "1"  # errors column
    assert "5.5" in line  # judge avg over the two scored cases


def test_render_case_rows() -> None:
    text = _report()
    assert "WRONG" in text
    assert "ERROR: no valid answer for sector" in text
    assert any(x.startswith("NVDA") and x.rstrip().endswith("ok") for x in text.splitlines())


def test_render_judge_dash_when_unscored() -> None:
    line = next(x for x in _report(accuracy=True).splitlines() if x.startswith("gemma3:270m"))
    assert line.split()[-1] == "-"


def test_render_constant_confidence_line() -> None:
    assert "gemma3:270m: confidence is always 0.90: it carries no signal" in _report(accuracy=True)


def test_render_calibration_rows() -> None:
    text = _report()
    assert "0.8-1.0  n=1  correct=1" in text
    assert "0.5-0.8  n=1  correct=0" in text


def test_render_team_section() -> None:
    text = _report()
    assert "NVDA: FAILED in 278 s; asked: news-analyst, market-analyst" in text
    assert "agno ReliabilityEval: FAILED" in text
    assert "- price_trend window quarter (profile says year)" in text


def test_render_team_notes() -> None:
    note = "price_trend: the model asked for AAPL, the tool returned NVDA"
    team = TeamCheck("NVDA", 200.0, "completed", ["market-analyst"], "PASSED", [], [note])
    text = render_report(EvalReport([], [], team, None, []))
    assert "NVDA: PASSED in 200 s" in text
    assert f"note: {note}" in text


def test_render_team_skip_note() -> None:
    text = _report(team_skip=True)
    team_part = text.split("== Team reliability (coordinate) ==")[1].split("== Performance ==")[0]
    assert "team check skipped: TEAM_MODE=tasks" in team_part


def test_render_perf_row() -> None:
    row = next(x for x in _report().splitlines() if x.startswith("profile gemma"))
    assert row.split()[-4:] == ["3", "2.0", "1.5", "2.5"]


def test_perf_from_seconds() -> None:
    assert perf_from_seconds("x", [1.0, 3.0]) == PerfLine("x", 2, 2.0, 1.0, 3.0)
    assert perf_from_seconds("x", []) == PerfLine("x", 0, 0.0, 0.0, 0.0)


def test_performance_eval_settings() -> None:
    ev = build_performance_eval("x", lambda: None, None)
    assert ev.warmup_runs == 1
    assert ev.num_iterations == 3
    assert ev.measure_memory is False
    assert ev.telemetry is False
    assert ev.show_spinner is False
