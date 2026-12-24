"""Evaluation Workflow: classify → evaluate → review → store (ADR 0003, M6).

agno 3.3.4 does not stop a workflow when a step raises: it records the error and runs the
next step. It also retries a step 3 times by default. So every step catches every
exception, returns a failed StepOutput with `stop=True`, and has `max_retries=0`.

M6 Review: the store step has HumanReview(requires_confirmation=True), so every run pauses
before saving. resume_workflow loads the paused run from the workflow db and continues it.
After a resume agno passes no additional_data, so the run id travels in EvaluateStep.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import uuid4

from agno.db.base import BaseDb
from agno.run.workflow import WorkflowRunOutput
from agno.workflow import Step, Workflow
from agno.workflow.types import HumanReview, StepInput, StepOutput
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from agno_demo.decision import DecisionError, DecisionModel
from agno_demo.evaluate import TeamRunner, team_prompt
from agno_demo.profile import (
    CompanyInfo,
    CompanyProfile,
    UnknownTicker,
    build_profile,
    normalise_ticker,
)
from agno_demo.runner import TeamResult, TeamRunError
from agno_demo.scorecard import Scorecard, ScorecardError
from agno_demo.store import EvaluationStore

EVALUATION_WORKFLOW_ID = "evaluation-workflow"
CLASSIFY, EVALUATE, STORE = "classify", "evaluate", "store"
RUN_ID_KEY = "run_id"
REVIEW_MESSAGE = "Save this evaluation?"

Outcome = Literal["paused", "saved", "rejected"]

FailureKind = Literal[
    "unknown_ticker", "yahoo", "classifier", "team", "writer", "store", "internal"
]
FAILURE_KINDS: tuple[FailureKind, ...] = (
    "unknown_ticker",
    "yahoo",
    "classifier",
    "team",
    "writer",
    "store",
    "internal",
)


class StepFailure(Exception):
    """Raised inside a step body; the guard turns it into a stopping StepOutput."""

    def __init__(self, kind: FailureKind, message: str) -> None:
        super().__init__(message)
        self.kind: FailureKind = kind


class ProfileStep(BaseModel):
    ticker: str
    info: CompanyInfo
    profile: CompanyProfile


class EvaluateStep(BaseModel):
    run_id: str
    scorecard: Scorecard
    members_called: list[str]
    team_run_id: str | None
    team_session_id: str


@dataclass(frozen=True)
class WorkflowResult:
    run_id: str
    evaluation: EvaluateStep | None
    failure: tuple[FailureKind, str] | None
    outcome: Outcome | None = None  # None only with a failure


class ReviewNotFound(Exception):
    """No workflow run with this id."""


class ReviewClosed(Exception):
    """The run is not waiting for review (already approved or rejected)."""


def _failed(kind: FailureKind, message: str) -> StepOutput:
    return StepOutput(content=message, success=False, error=f"{kind}: {message}", stop=True)


def _kind_of(error: Exception) -> FailureKind:
    if isinstance(error, StepFailure):
        return error.kind
    if isinstance(error, UnknownTicker):
        return "unknown_ticker"
    if isinstance(error, DecisionError):
        return "classifier"
    if isinstance(error, TeamRunError):
        return "team"
    if isinstance(error, ScorecardError):
        return "writer"
    if isinstance(error, SQLAlchemyError):
        return "store"
    return "internal"


def _run_id(step_input: StepInput) -> str:
    # agno types a step executor as one-argument, so the run id comes in
    # additional_data (run_workflow sets it to the workflow's own run_id).
    run_id = (step_input.additional_data or {}).get(RUN_ID_KEY)
    if not isinstance(run_id, str):
        raise StepFailure("internal", "no run_id in additional_data")
    return run_id


def _content(step_input: StepInput, name: str) -> str:
    outputs = step_input.previous_step_outputs or {}
    output = outputs.get(name)
    content = None if output is None else output.content
    if not isinstance(content, str):
        raise StepFailure("internal", f"step {name} left no output")
    return content


def build_workflow(
    *,
    db: BaseDb | None,
    store: EvaluationStore,
    fetch: Callable[[str], CompanyInfo],
    decision_model: DecisionModel,
    team_runner: TeamRunner,
    writer: Callable[[TeamResult, str, CompanyProfile], Scorecard],
) -> Workflow:
    def classify(step_input: StepInput) -> StepOutput:
        try:
            ticker = normalise_ticker(str(step_input.input or ""))
            if ticker is None:
                raise StepFailure("unknown_ticker", f"invalid ticker {step_input.input!r}")
            try:
                info = fetch(ticker)
            except Exception as e:  # network errors, rate limits, agno's error text
                raise StepFailure("yahoo", f"Yahoo Finance unavailable: {e}") from e
            profile = build_profile(ticker, decision_model, info)
            return StepOutput(
                content=ProfileStep(ticker=ticker, info=info, profile=profile).model_dump_json()
            )
        except Exception as e:
            return _failed(_kind_of(e), str(e))

    def evaluate(step_input: StepInput) -> StepOutput:
        try:
            done = ProfileStep.model_validate_json(_content(step_input, CLASSIFY))
            # A fresh session per evaluation: the same Team instance also serves chat.
            session_id = f"eval-{done.ticker}-{uuid4().hex[:8]}"
            prompt = team_prompt(done.ticker, done.info, done.profile)
            result = team_runner(prompt, session_id, done.profile.sector, done.ticker)
            scorecard = writer(result, done.ticker, done.profile)
            step = EvaluateStep(
                run_id=_run_id(step_input),
                scorecard=scorecard,
                members_called=[m.name for m in result.members],
                team_run_id=result.run_id,
                team_session_id=result.session_id,
            )
            return StepOutput(content=step.model_dump_json())
        except Exception as e:
            return _failed(_kind_of(e), str(e))

    def save(step_input: StepInput) -> StepOutput:
        try:
            # Runs after a review: additional_data is gone, the run id is in EvaluateStep.
            content = _content(step_input, EVALUATE)
            step = EvaluateStep.model_validate_json(content)
            store.save_evaluation(
                step.run_id, step.scorecard, step.members_called, step.team_session_id
            )
            return StepOutput(content=content)
        except Exception as e:
            return _failed(_kind_of(e), str(e))

    return Workflow(
        id=EVALUATION_WORKFLOW_ID,
        name="Evaluation Workflow",
        db=db,
        steps=[
            Step(name=CLASSIFY, executor=classify, max_retries=0),
            Step(name=EVALUATE, executor=evaluate, max_retries=0),
            Step(
                name=STORE,
                executor=save,
                max_retries=0,
                human_review=HumanReview(
                    requires_confirmation=True, confirmation_message=REVIEW_MESSAGE
                ),
            ),
        ],
        telemetry=False,  # no run telemetry to os-api.agno.com
    )


class _StepResult(Protocol):
    @property
    def step_name(self) -> str | None: ...
    @property
    def success(self) -> bool: ...
    @property
    def error(self) -> str | None: ...
    @property
    def content(self) -> object: ...


class _WorkflowOutput(Protocol):
    @property
    def step_results(self) -> list[StepOutput | list[StepOutput]]: ...
    @property
    def is_paused(self) -> bool: ...


class WorkflowRunnable(Protocol):
    """The part of `Workflow` that `run_workflow` uses; agno's `Workflow` satisfies it."""

    def run(
        self, input: str, *, run_id: str, session_id: str, additional_data: dict[str, object]
    ) -> _WorkflowOutput: ...


class ReviewableWorkflow(Protocol):
    """The part of `Workflow` that the review functions use; agno's `Workflow` satisfies it."""

    def get_run_output(
        self, run_id: str, session_id: str | None = None
    ) -> WorkflowRunOutput | None: ...

    def continue_run(self, run_response: WorkflowRunOutput | None = None) -> WorkflowRunOutput: ...


def _session_id(run_id: str) -> str:
    return f"wf-{run_id}"


def _parse_failure(error: str | None) -> tuple[FailureKind, str]:
    text = error or "step failed"
    for kind in FAILURE_KINDS:
        prefix = f"{kind}: "
        if text.startswith(prefix):
            return kind, text[len(prefix) :]
    return "internal", text


def _flatten(step_results: list[StepOutput | list[StepOutput]]) -> list[_StepResult]:
    results: list[_StepResult] = []
    for item in step_results:
        results.extend(item if isinstance(item, list) else [item])
    return results


def _step_content(results: list[_StepResult], name: str) -> str | None:
    step = next((s for s in results if s.step_name == name), None)
    content = None if step is None else step.content
    return content if isinstance(content, str) else None


def _result(run_id: str, output: _WorkflowOutput) -> WorkflowResult:
    results = _flatten(output.step_results)
    for step in results:
        if not step.success:
            return WorkflowResult(run_id, None, _parse_failure(step.error))
    evaluated = _step_content(results, EVALUATE)
    if evaluated is None:
        return WorkflowResult(run_id, None, ("internal", "evaluate step did not run"))
    evaluation = EvaluateStep.model_validate_json(evaluated)
    if output.is_paused:
        return WorkflowResult(run_id, evaluation, None, "paused")
    if _step_content(results, STORE) is None:
        return WorkflowResult(run_id, evaluation, None, "rejected")
    return WorkflowResult(run_id, evaluation, None, "saved")


def run_workflow(workflow: WorkflowRunnable, ticker: str) -> WorkflowResult:
    """Runs classify and evaluate; the run then waits for review before the store step."""
    run_id = str(uuid4())
    # agno keeps the first session_id on a shared Workflow, so every run names its own.
    output = workflow.run(
        ticker,
        run_id=run_id,
        session_id=_session_id(run_id),
        additional_data={RUN_ID_KEY: run_id},
    )
    return _result(run_id, output)


def _paused_run(workflow: ReviewableWorkflow, run_id: str) -> WorkflowRunOutput:
    run = workflow.get_run_output(run_id, _session_id(run_id))
    if run is None:
        raise ReviewNotFound(run_id)
    if not run.is_paused:
        raise ReviewClosed(run_id)
    return run


def pending_review(workflow: ReviewableWorkflow, run_id: str) -> EvaluateStep:
    """The Scorecard of a run that waits for review."""
    evaluation = _result(run_id, _paused_run(workflow, run_id)).evaluation
    if evaluation is None:
        raise ReviewClosed(run_id)
    return evaluation


# One decision at a time: agno checks "paused" on the run it loaded, so two requests that
# load the same run before either continues would both run (a double click, or Approve and
# Reject at once). The app runs one process, so a process lock is enough.
_DECISION_LOCK = threading.Lock()


def resume_workflow(workflow: ReviewableWorkflow, run_id: str, approve: bool) -> WorkflowResult:
    """Approve (store step runs) or reject (store step skipped) a paused run."""
    with _DECISION_LOCK:
        run = _paused_run(workflow, run_id)
        for requirement in run.active_step_requirements:
            if approve:
                requirement.confirm()
            else:
                requirement.reject()
        try:
            output = workflow.continue_run(run)
        except ValueError as e:  # agno: "Cannot continue a run that is not paused"
            raise ReviewClosed(run_id) from e
    return _result(run_id, output)
