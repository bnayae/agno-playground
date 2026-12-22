import io

from agno_demo.decision import Decision
from agno_demo.evals.__main__ import EvalDeps, report_and_exit
from agno_demo.evals.team_check import TeamCheck
from tests.fakes import FakeDecisionModel


class _TeamCheck:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def __call__(self) -> TeamCheck:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return TeamCheck("NVDA", 200.0, "completed", ["market-analyst"], "PASSED", [])


def _wrong_model() -> FakeDecisionModel:
    return FakeDecisionModel([Decision(question_id="sector", answer="other", confidence=0.9)])


def _deps(model: FakeDecisionModel, team: _TeamCheck | None) -> EvalDeps:
    return EvalDeps(
        models={"gemma3:270m": model},
        judge=None,
        profile_fn=lambda: None,
        team_check=team,
        team_skip=None if team is not None else "team check skipped: TEAM_MODE=tasks",
        db=None,
    )


def test_main_exits_1_when_no_answers() -> None:
    out = io.StringIO()
    team = _TeamCheck()
    code = report_and_exit(_deps(FakeDecisionModel(fail=True), team), out)
    assert code == 1
    assert "no Classifier answers: is Ollama up?" in out.getvalue()
    assert team.calls == 0


def test_report_and_exit_0_on_low_scores() -> None:
    out = io.StringIO()
    assert report_and_exit(_deps(_wrong_model(), _TeamCheck()), out) == 0
    assert "0/8" in out.getvalue()
    assert "team run (coordinate)" in out.getvalue()


def test_run_evals_team_failure_keeps_report() -> None:
    out = io.StringIO()
    code = report_and_exit(_deps(_wrong_model(), _TeamCheck(RuntimeError("boom"))), out)
    assert code == 0
    assert "team check failed: boom" in out.getvalue()
    assert "== Classifier accuracy (sector, exact match) ==" in out.getvalue()


def test_team_skipped_when_not_coordinate() -> None:
    out = io.StringIO()
    assert report_and_exit(_deps(_wrong_model(), None), out) == 0
    assert "team check skipped: TEAM_MODE=tasks" in out.getvalue()
