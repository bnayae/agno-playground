"""Team reliability: did the Leader ask the right Analysts, and pass the Trend Window?

"Right" is structural (user decision, M7 plan): valid member ids, 1-3 delegations, the
Market Analyst asked, each asked Analyst ran a tool cleanly, and `price_trend` got the
profile's Trend Window and returned prices of the run's company. Written for coordinate
mode, where each delegation is one `delegate_task_to_member` call.
"""

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol
from uuid import uuid4

from agno.db.base import BaseDb
from agno.eval.reliability import ReliabilityEval
from agno.models.response import ToolExecution
from agno.run.agent import RunOutput
from agno.run.base import RunStatus
from agno.run.team import TeamRunOutput
from pydantic import BaseModel, ValidationError

from agno_demo.analysts.fundamentals import FUNDAMENTALS_ANALYST_ID
from agno_demo.analysts.market import MARKET_ANALYST_ID
from agno_demo.analysts.news import NEWS_ANALYST_ID
from agno_demo.analysts.peer import PEER_ANALYST_ID
from agno_demo.analysts.risk import RISK_ANALYST_ID
from agno_demo.analysts.sentiment import SENTIMENT_ANALYST_ID
from agno_demo.evals.cases import load_cases
from agno_demo.evaluate import team_prompt
from agno_demo.profile import CompanyProfile
from agno_demo.runner import TICKER_KEY

ANALYST_IDS = frozenset(
    {
        NEWS_ANALYST_ID,
        MARKET_ANALYST_ID,
        SENTIMENT_ANALYST_ID,
        FUNDAMENTALS_ANALYST_ID,
        RISK_ANALYST_ID,
        PEER_ANALYST_ID,
    }
)
DELEGATE_TOOL = "delegate_task_to_member"
PRICE_TREND_TOOL = "price_trend"
# price_trend's own default, used when the Analyst leaves the window out.
DEFAULT_WINDOW = "quarter"
MAX_DELEGATIONS = 3  # LEADER_TOOL_CALL_LIMIT for coordinate mode
CONTENT_CHARS = 120

TEAM_CASE_TICKER = "NVDA"
# `year` on purpose: it is not the Market Analyst's default, so a pass proves the Leader
# passed the Trend Window on.
TEAM_CASE_PROFILE = CompanyProfile(
    ticker=TEAM_CASE_TICKER,
    sector="technology",
    stage="growth",
    risk_tier=3,
    trend_window="year",
    decisions=[],
)


@dataclass(frozen=True)
class TeamCheck:
    ticker: str
    seconds: float
    status: str
    asked: list[str]
    agno_status: str
    problems: list[str]
    notes: list[str] = field(default_factory=list[str])  # shown, never a reason to fail

    @property
    def passed(self) -> bool:
        return self.status == "completed" and self.agno_status == "PASSED" and not self.problems


class TeamRunnable(Protocol):
    """The part of agno's `Team` this check uses."""

    def run(
        self, input: str, *, session_id: str, dependencies: dict[str, object] | None
    ) -> object: ...


class _Prices(BaseModel):
    """The part of price_trend's JSON result this check reads."""

    symbol: str


def build_reliability_eval(output: TeamRunOutput, db: BaseDb | None) -> ReliabilityEval:
    # Member tools are unioned in, so extra calls must be allowed. Telemetry is on by
    # default and ignores AGNO_TELEMETRY.
    return ReliabilityEval(
        team_response=output,
        expected_tool_calls=[DELEGATE_TOOL, PRICE_TREND_TOOL],
        allow_additional_tool_calls=True,
        expected_tool_call_arguments={DELEGATE_TOOL: {"member_id": MARKET_ANALYST_ID}},
        name="team reliability",
        db=db,
        telemetry=False,
        show_spinner=False,
    )


def _arg(tool: ToolExecution, key: str) -> str | None:
    value = (tool.tool_args or {}).get(key)
    return value if isinstance(value, str) else None


def _clean(tool: ToolExecution) -> bool:
    return bool(tool.tool_name) and not tool.tool_call_error and not tool.is_paused


def _asked(output: TeamRunOutput) -> list[str]:
    ids = (_arg(t, "member_id") for t in output.tools or [] if t.tool_name == DELEGATE_TOOL)
    return [i for i in ids if i is not None]


def _members(output: TeamRunOutput) -> Sequence[RunOutput]:
    return [m for m in output.member_responses if isinstance(m, RunOutput)]


def _price_calls(output: TeamRunOutput) -> list[ToolExecution]:
    return [t for m in _members(output) for t in m.tools or [] if t.tool_name == PRICE_TREND_TOOL]


def _returned_symbol(tool: ToolExecution) -> str | None:
    """The company in the result; None when there are no prices ("No price data for ...")."""
    try:
        return _Prices.model_validate_json(tool.result or "").symbol
    except ValidationError:
        return None


def _returned(tool: ToolExecution) -> str:
    """The company in the result, else the start of the raw result (a failed lookup)."""
    symbol = _returned_symbol(tool)
    if symbol is not None:
        return f" {symbol}"
    return f": {tool.result[:CONTENT_CHARS]}" if tool.result else " nothing"


def _notes(output: TeamRunOutput) -> list[str]:
    return [
        f"price_trend: the model asked for {_arg(t, 'symbol') or 'no symbol'}, "
        f"the tool returned{_returned(t)}"
        for t in _price_calls(output)
    ]


def _problems(output: TeamRunOutput, asked: list[str], window: str) -> list[str]:
    problems = [f"unknown member id {i}" for i in asked if i not in ANALYST_IDS]
    if not 1 <= len(asked) <= MAX_DELEGATIONS:
        problems.append(f"{len(asked)} delegations (expected 1-{MAX_DELEGATIONS})")
    members = _members(output)
    worked = {m.agent_id for m in members if any(_clean(t) for t in m.tools or [])}
    problems += [
        f"{i} ran no tool" for i in dict.fromkeys(asked) if i in ANALYST_IDS and i not in worked
    ]
    for tool in _price_calls(output):
        got = _arg(tool, "window") or DEFAULT_WINDOW
        if got != window:
            problems.append(f"price_trend window {got} (profile says {window})")
        # The result, not the argument: the tool takes the ticker from the run.
        company = _returned_symbol(tool)
        if company is not None and company != TEAM_CASE_TICKER:
            problems.append(
                f"price_trend returned prices of {company} (the run is on {TEAM_CASE_TICKER})"
            )
    return problems


def check_team_output(
    output: TeamRunOutput, window: str, seconds: float, db: BaseDb | None
) -> TeamCheck:
    asked = _asked(output)
    status = output.status.value.lower()  # agno uses "COMPLETED"; the report reads lower case
    if output.status in (RunStatus.error, RunStatus.cancelled):
        content = "" if output.content is None else str(output.content)
        problem = f"run ended with status {status}: {content[:CONTENT_CHARS]}"
        return TeamCheck(TEAM_CASE_TICKER, seconds, status, asked, "-", [problem])
    result = build_reliability_eval(output, db).run(print_results=False)
    agno_status = "-" if result is None else result.eval_status
    return TeamCheck(
        TEAM_CASE_TICKER,
        seconds,
        status,
        asked,
        agno_status,
        _problems(output, asked, window),
        _notes(output),
    )


def run_team_check(team: TeamRunnable, db: BaseDb | None) -> TeamCheck:
    """One live team run on the frozen NVDA case. Takes 2-8 min on CPU."""
    case = next(c for c in load_cases() if c.ticker == TEAM_CASE_TICKER)
    prompt = team_prompt(TEAM_CASE_TICKER, case.info, TEAM_CASE_PROFILE)
    # `evals-`, not `eval-`: the Evaluation Workflow owns that prefix.
    session_id = f"evals-{TEAM_CASE_TICKER.lower()}-{uuid4().hex[:8]}"
    start = time.perf_counter()
    output = team.run(prompt, session_id=session_id, dependencies={TICKER_KEY: TEAM_CASE_TICKER})
    seconds = time.perf_counter() - start
    if not isinstance(output, TeamRunOutput):
        return TeamCheck(
            TEAM_CASE_TICKER, seconds, "error", [], "-", ["team returned no TeamRunOutput"]
        )
    return check_team_output(output, TEAM_CASE_PROFILE.trend_window, seconds, db)
