from pathlib import Path

import pytest
from agno.workflow import Workflow
from sqlalchemy import create_engine

from agno_demo.profile import CompanyInfo
from agno_demo.runner import TeamRunError
from agno_demo.store import EvaluationStore
from agno_demo.workflow import WorkflowRunnable, build_workflow, run_workflow
from tests.fakes import FakeDecisionModel, FakeFetch, FakeTeamRunner, FakeWriter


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
) -> Workflow:
    return build_workflow(
        db=None,
        store=store,
        fetch=fetch or FakeFetch(),
        decision_model=FakeDecisionModel(),
        team_runner=runner or FakeTeamRunner(),
        writer=writer or FakeWriter(),
    )


def test_workflow_stores_scorecard_under_run_id(store: EvaluationStore) -> None:
    result = run_workflow(_workflow(store), " nvda ")
    assert result.failure is None
    assert result.evaluation is not None
    assert result.evaluation.members_called == ["Market Analyst"]
    stored = store.get_evaluation(result.run_id)
    assert stored is not None
    assert stored.scorecard == result.evaluation.scorecard
    assert stored.scorecard.ticker == "NVDA"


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


def test_workflow_is_workflow_runnable(store: EvaluationStore) -> None:
    # Pyright checks this call: agno's Workflow must fit the Protocol run_workflow uses.
    workflow = _workflow(store)
    assert _as_runnable(workflow) is workflow


def test_workflow_keeps_given_run_id(store: EvaluationStore) -> None:
    # The trace and the feedback form find a run by this id, so agno must keep ours.
    output = _workflow(store).run(
        "NVDA", run_id="run-fixed", additional_data={"run_id": "run-fixed"}
    )
    assert output.run_id == "run-fixed"
    assert store.get_evaluation("run-fixed") is not None
