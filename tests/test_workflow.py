import threading
import time
from pathlib import Path

import pytest
from agno.db.sqlite import SqliteDb
from agno.workflow import Workflow
from agno.workflow.types import StepOutput
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from agno_demo.profile import CompanyInfo
from agno_demo.runner import TeamRunError
from agno_demo.scorecard import Scorecard
from agno_demo.store import EvaluationStore
from agno_demo.workflow import (
    REVIEW_MESSAGE,
    STORE,
    EvaluateStep,
    ReviewableWorkflow,
    ReviewClosed,
    ReviewNotFound,
    WorkflowRunnable,
    build_workflow,
    pending_review,
    resume_workflow,
    run_workflow,
)
from tests.fakes import (
    FakeDecisionModel,
    FakeFetch,
    FakeTeamRunner,
    FakeWriter,
    fake_scorecard,
)


@pytest.fixture
def store(tmp_path: Path) -> EvaluationStore:
    s = EvaluationStore(create_engine(f"sqlite:///{tmp_path / 'store.db'}"))
    s.create_tables()
    return s


def _workflow(
    store: EvaluationStore,
    fetch: FakeFetch | None = None,
    runner: FakeTeamRunner | None = None,
    writer: FakeWriter | None = None,
    db: SqliteDb | None = None,
) -> Workflow:
    return build_workflow(
        db=db,
        store=store,
        fetch=fetch or FakeFetch(),
        decision_model=FakeDecisionModel(),
        team_runner=runner or FakeTeamRunner(),
        writer=writer or FakeWriter(),
    )


def _db(tmp_path: Path) -> SqliteDb:
    return SqliteDb(db_file=str(tmp_path / "wf.db"))


def test_run_pauses_before_store(store: EvaluationStore) -> None:
    result = run_workflow(_workflow(store), " nvda ")
    assert (result.failure, result.outcome) == (None, "paused")
    assert result.evaluation is not None
    assert result.evaluation.members_called == ["Market Analyst"]
    assert result.evaluation.scorecard.ticker == "NVDA"
    assert result.evaluation.run_id == result.run_id
    assert store.get_evaluation(result.run_id) is None


def test_approve_saves(store: EvaluationStore, tmp_path: Path) -> None:
    workflow = _workflow(store, db=_db(tmp_path))
    paused = run_workflow(workflow, "NVDA")
    result = resume_workflow(workflow, paused.run_id, approve=True)
    assert (result.failure, result.outcome) == (None, "saved")
    assert result.evaluation is not None and paused.evaluation is not None
    assert result.evaluation.scorecard == paused.evaluation.scorecard
    stored = store.get_evaluation(paused.run_id)
    assert stored is not None
    assert stored.scorecard == paused.evaluation.scorecard


def test_reject_does_not_save(store: EvaluationStore, tmp_path: Path) -> None:
    workflow = _workflow(store, db=_db(tmp_path))
    paused = run_workflow(workflow, "NVDA")
    result = resume_workflow(workflow, paused.run_id, approve=False)
    assert (result.failure, result.outcome) == (None, "rejected")
    assert store.get_evaluation(paused.run_id) is None


def test_resume_twice_is_closed(store: EvaluationStore, tmp_path: Path) -> None:
    workflow = _workflow(store, db=_db(tmp_path))
    paused = run_workflow(workflow, "NVDA")
    resume_workflow(workflow, paused.run_id, approve=True)
    with pytest.raises(ReviewClosed):
        resume_workflow(workflow, paused.run_id, approve=True)
    with pytest.raises(ReviewClosed):
        pending_review(workflow, paused.run_id)


def test_resume_unknown_run(store: EvaluationStore, tmp_path: Path) -> None:
    workflow = _workflow(store, db=_db(tmp_path))
    with pytest.raises(ReviewNotFound):
        resume_workflow(workflow, "no-such-run", approve=True)
    with pytest.raises(ReviewNotFound):
        pending_review(workflow, "no-such-run")


def test_pending_review_returns_scorecard(store: EvaluationStore, tmp_path: Path) -> None:
    workflow = _workflow(store, db=_db(tmp_path))
    paused = run_workflow(workflow, "NVDA")
    assert paused.evaluation is not None
    assert pending_review(workflow, paused.run_id) == paused.evaluation


class _SlowStore(EvaluationStore):
    """Saving takes a moment, so a second decision arrives while the first is running."""

    saving = threading.Event()

    def save_evaluation(
        self, run_id: str, scorecard: Scorecard, members_called: list[str], team_session_id: str
    ) -> None:
        self.saving.set()
        time.sleep(0.3)
        super().save_evaluation(run_id, scorecard, members_called, team_session_id)


def test_concurrent_decisions_one_wins(tmp_path: Path) -> None:
    # A double click, or Approve then Reject: the second decision is closed, never a
    # second run of the store step and never "Discarded" for a saved run.
    store = _SlowStore(create_engine(f"sqlite:///{tmp_path / 'store.db'}"))
    store.create_tables()
    workflow = _workflow(store, db=_db(tmp_path))
    paused = run_workflow(workflow, "NVDA")
    outcomes: list[str] = []

    def decide(approve: bool) -> None:
        try:
            result = resume_workflow(workflow, paused.run_id, approve=approve)
            outcomes.append(str(result.outcome or result.failure))
        except ReviewClosed:
            outcomes.append("closed")

    approve = threading.Thread(target=decide, args=(True,))
    approve.start()
    assert store.saving.wait(10)  # the approval is inside the store step now
    decide(False)
    approve.join()
    assert sorted(outcomes) == ["closed", "saved"]
    assert store.get_evaluation(paused.run_id) is not None


class _BrokenStore(EvaluationStore):
    def save_evaluation(self, *args: object, **kwargs: object) -> None:
        raise OperationalError("insert", {}, Exception("postgres down"))


def test_approve_store_failure(tmp_path: Path) -> None:
    store = _BrokenStore(create_engine(f"sqlite:///{tmp_path / 'store.db'}"))
    store.create_tables()
    workflow = _workflow(store, db=_db(tmp_path))
    paused = run_workflow(workflow, "NVDA")
    result = resume_workflow(workflow, paused.run_id, approve=True)
    assert result.outcome is None
    assert result.failure is not None and result.failure[0] == "store"


def test_store_step_requires_confirmation(store: EvaluationStore) -> None:
    output = _workflow(store).run("NVDA", run_id="r1", additional_data={"run_id": "r1"})
    [requirement] = output.active_step_requirements
    assert requirement.step_name == STORE
    assert requirement.requires_confirmation
    assert requirement.confirmation_message == REVIEW_MESSAGE == "Save this evaluation?"


def test_workflow_stops_after_failed_evaluate(store: EvaluationStore) -> None:
    writer = FakeWriter()
    runner = FakeTeamRunner(error=TeamRunError("Failed to connect to Ollama"))
    result = run_workflow(_workflow(store, runner=runner, writer=writer), "NVDA")
    assert result.failure is not None
    assert result.failure[0] == "team"
    assert "Failed to connect to Ollama" in result.failure[1]
    assert result.evaluation is None
    assert store.get_evaluation(result.run_id) is None
    assert writer.results == []


def test_workflow_does_not_retry(store: EvaluationStore) -> None:
    runner = FakeTeamRunner(error=TeamRunError("down"))
    run_workflow(_workflow(store, runner=runner), "NVDA")
    assert len(runner.calls) == 1


def test_workflow_unexpected_error_stops(store: EvaluationStore) -> None:
    result = run_workflow(_workflow(store, writer=FakeWriter(error=RuntimeError("boom"))), "NVDA")
    assert result.failure is not None
    assert result.failure[0] == "internal"
    assert "boom" in result.failure[1]
    assert store.get_evaluation(result.run_id) is None


def test_workflow_unknown_ticker(store: EvaluationStore) -> None:
    runner = FakeTeamRunner()
    result = run_workflow(
        _workflow(store, fetch=FakeFetch(info=CompanyInfo()), runner=runner), "ZZZZ"
    )
    assert result.failure is not None and result.failure[0] == "unknown_ticker"
    assert runner.calls == []


def test_workflow_yahoo_down(store: EvaluationStore) -> None:
    fetch = FakeFetch(error=ConnectionError("down"))
    result = run_workflow(_workflow(store, fetch=fetch), "NVDA")
    assert result.failure is not None and result.failure[0] == "yahoo"


def test_workflow_bad_ticker_input(store: EvaluationStore) -> None:
    fetch = FakeFetch()
    result = run_workflow(_workflow(store, fetch=fetch), ";drop")
    assert result.failure is not None and result.failure[0] == "unknown_ticker"
    assert fetch.calls == []


def _as_runnable(workflow: WorkflowRunnable) -> WorkflowRunnable:
    return workflow


def _as_reviewable(workflow: ReviewableWorkflow) -> ReviewableWorkflow:
    return workflow


def test_workflow_is_workflow_runnable(store: EvaluationStore) -> None:
    # Pyright checks this call: agno's Workflow must fit the Protocol run_workflow uses.
    workflow = _workflow(store)
    assert _as_runnable(workflow) is workflow
    assert _as_reviewable(workflow) is workflow


def test_workflow_keeps_given_run_id(store: EvaluationStore) -> None:
    # The trace and the feedback form find a run by this id, so agno must keep ours.
    output = _workflow(store).run(
        "NVDA", run_id="run-fixed", additional_data={"run_id": "run-fixed"}
    )
    assert output.run_id == "run-fixed"
    assert output.is_paused


class _RecordingWorkflow:
    """Records the session_id run_workflow passes; replies like a finished run."""

    def __init__(self) -> None:
        self.sessions: list[str] = []

    def run(
        self, input: str, *, run_id: str, session_id: str, additional_data: dict[str, object]
    ) -> "_Output":
        self.sessions.append(session_id)
        step = EvaluateStep(
            run_id=run_id,
            scorecard=fake_scorecard(input),
            members_called=[],
            team_run_id=None,
            team_session_id="s",
        )
        return _Output([StepOutput(step_name="store", content=step.model_dump_json())])


class _Output:
    is_paused = False

    def __init__(self, step_results: list[StepOutput | list[StepOutput]]) -> None:
        self.step_results = step_results


def test_each_run_gets_its_own_workflow_session() -> None:
    # agno keeps the first session_id on a shared Workflow; concurrent runs would share it.
    workflow = _RecordingWorkflow()
    first = run_workflow(workflow, "NVDA")
    second = run_workflow(workflow, "NVDA")
    assert workflow.sessions == [f"wf-{first.run_id}", f"wf-{second.run_id}"]


def test_workflow_passes_profile_sector(store: EvaluationStore) -> None:
    # The Team's knowledge filter: Analysts recall notes from this sector only.
    runner = FakeTeamRunner()
    result = run_workflow(_workflow(store, runner=runner), "NVDA")
    assert result.evaluation is not None
    assert runner.sectors == [result.evaluation.scorecard.profile.sector]


def test_workflow_passes_the_ticker(store: EvaluationStore) -> None:
    runner = FakeTeamRunner()
    run_workflow(_workflow(store, runner=runner), " amd ")
    assert runner.tickers == ["AMD"]
