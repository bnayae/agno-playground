"""Evaluation Workflow: classify → evaluate → store (ADR 0003).

agno 3.3.4 does not stop a workflow when a step raises: it records the error and runs the
next step. It also retries a step 3 times by default. So every step catches every
exception, returns a failed StepOutput with `stop=True`, and has `max_retries=0`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import uuid4

from agno.db.base import BaseDb
from agno.workflow import Step, Workflow
from agno.workflow.types import StepInput, StepOutput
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
    scorecard: Scorecard
    members_called: list[str]
    team_run_id: str | None
    team_session_id: str


@dataclass(frozen=True)
class WorkflowResult:
    run_id: str
    evaluation: EvaluateStep | None
    failure: tuple[FailureKind, str] | None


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
            result = team_runner(prompt, session_id, done.profile.sector)
            scorecard = writer(result, done.ticker, done.profile)
            step = EvaluateStep(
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
            # agno types a step executor as one-argument, so the run id comes in
            # additional_data (run_workflow sets it to the workflow's own run_id).
            run_id = (step_input.additional_data or {}).get(RUN_ID_KEY)
            if not isinstance(run_id, str):
                raise StepFailure("internal", "no run_id in additional_data")
            content = _content(step_input, EVALUATE)
            step = EvaluateStep.model_validate_json(content)
            store.save_evaluation(run_id, step.scorecard, step.members_called, step.team_session_id)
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
            Step(name=STORE, executor=save, max_retries=0),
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


class WorkflowRunnable(Protocol):
    """The part of `Workflow` that `run_workflow` uses; agno's `Workflow` satisfies it."""

    def run(
        self, input: str, *, run_id: str, session_id: str, additional_data: dict[str, object]
    ) -> _WorkflowOutput: ...


def _parse_failure(error: str | None) -> tuple[FailureKind, str]:
    text = error or "step failed"
    for kind in FAILURE_KINDS:
        prefix = f"{kind}: "
        if text.startswith(prefix):
            return kind, text[len(prefix) :]
    return "internal", text


def run_workflow(workflow: WorkflowRunnable, ticker: str) -> WorkflowResult:
    run_id = str(uuid4())
    # agno keeps the first session_id on a shared Workflow, so every run names its own.
    output = workflow.run(
        ticker, run_id=run_id, session_id=f"wf-{run_id}", additional_data={RUN_ID_KEY: run_id}
    )
    results: list[_StepResult] = []
    for item in output.step_results:
        results.extend(item if isinstance(item, list) else [item])
    for step in results:
        if not step.success:
            return WorkflowResult(
                run_id=run_id, evaluation=None, failure=_parse_failure(step.error)
            )
    stored = next((s for s in results if s.step_name == STORE), None)
    content = None if stored is None else stored.content
    if not isinstance(content, str):
        return WorkflowResult(run_id, None, ("internal", "store step did not run"))
    return WorkflowResult(run_id, EvaluateStep.model_validate_json(content), None)
