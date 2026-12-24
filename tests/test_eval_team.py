import json

from agno.models.response import ToolExecution
from agno.run.agent import RunOutput
from agno.run.base import RunStatus
from agno.run.team import TeamRunOutput

from agno_demo.evals.team_check import (
    CONTENT_CHARS,
    build_reliability_eval,
    check_team_output,
    run_team_check,
)
from agno_demo.tools.prices import summarise_prices


def _delegate(member_id: str) -> ToolExecution:
    args = {"member_id": member_id, "task": "study NVIDIA"}
    return ToolExecution(tool_name="delegate_task_to_member", tool_args=args)


def _member(agent_id: str, tools: list[ToolExecution]) -> RunOutput:
    return RunOutput(agent_id=agent_id, tools=tools)


def _news() -> RunOutput:
    return _member("news-analyst", [ToolExecution(tool_name="search_news", tool_args={})])


def _prices(symbol: str) -> str:
    """What price_trend really returns, so a renamed key breaks these tests."""
    history = json.dumps({"1000": {"Close": 100.0}, "2000": {"Close": 110.0}})
    return summarise_prices(symbol, "year", history)


def _market(window: str = "year", symbol: str = "NVDA", result: str | None = None) -> RunOutput:
    args = {"symbol": symbol, "window": window}
    trend = ToolExecution(
        tool_name="price_trend",
        tool_args=args,
        result=_prices("NVDA") if result is None else result,
    )
    return _member("market-analyst", [trend])


def _output(
    ids: list[str],
    members: list[RunOutput | TeamRunOutput],
    status: RunStatus = RunStatus.completed,
    content: str = "Verdict: Neutral",
) -> TeamRunOutput:
    return TeamRunOutput(
        team_id="evaluation-team",
        status=status,
        content=content,
        tools=[_delegate(i) for i in ids],
        member_responses=members,
    )


def test_good_run_passes() -> None:
    out = _output(["news-analyst", "market-analyst"], [_news(), _market()])
    check = check_team_output(out, "year", 12.0, None)
    assert check.problems == []
    assert check.agno_status == "PASSED"
    assert check.asked == ["news-analyst", "market-analyst"]
    assert check.status == "completed"
    assert check.seconds == 12.0
    assert check.ticker == "NVDA"
    assert check.passed


def test_window_mismatch_reported() -> None:
    out = _output(["market-analyst"], [_market("quarter")])
    check = check_team_output(out, "year", 1.0, None)
    assert check.problems == ["price_trend window quarter (profile says year)"]
    assert not check.passed


def test_prices_of_another_company_reported() -> None:
    out = _output(["market-analyst"], [_market(symbol="AAPL", result=_prices("AAPL"))])
    check = check_team_output(out, "year", 1.0, None)
    assert check.problems == ["price_trend returned prices of AAPL (the run is on NVDA)"]
    assert not check.passed


def test_wrong_symbol_argument_is_a_note_not_a_problem() -> None:
    # The tool takes the ticker from the run, so the model's argument does no harm.
    out = _output(["market-analyst"], [_market(symbol="AAPL")])
    check = check_team_output(out, "year", 1.0, None)
    assert check.problems == []
    assert check.notes == ["price_trend: the model asked for AAPL, the tool returned NVDA"]
    assert check.passed


def test_failed_price_lookup_is_shown_in_the_note() -> None:
    failed = summarise_prices("AAPL", "year", "{}")
    out = _output(["market-analyst"], [_market(result=failed)])
    check = check_team_output(out, "year", 1.0, None)
    assert check.problems == []
    assert check.notes == [
        "price_trend: the model asked for NVDA, the tool returned: No price data for AAPL (year)"
    ]


def test_long_price_error_is_cut_in_the_note() -> None:
    out = _output(["market-analyst"], [_market(result="x" * 500)])
    [note] = check_team_output(out, "year", 1.0, None).notes
    assert note.endswith("the tool returned: " + "x" * CONTENT_CHARS)


def test_empty_price_result_in_the_note() -> None:
    out = _output(["market-analyst"], [_market(result="")])
    check = check_team_output(out, "year", 1.0, None)
    assert check.notes == ["price_trend: the model asked for NVDA, the tool returned nothing"]


def test_market_not_asked_fails_agno() -> None:
    out = _output(["news-analyst"], [_news()])
    check = check_team_output(out, "year", 1.0, None)
    assert check.agno_status == "FAILED"
    assert not check.passed


def test_unknown_member_id_reported() -> None:
    out = _output(["ceo-analyst", "market-analyst"], [_market()])
    check = check_team_output(out, "year", 1.0, None)
    assert "unknown member id ceo-analyst" in check.problems


def test_too_many_delegations() -> None:
    ids = ["news-analyst", "market-analyst", "risk-analyst", "peer-analyst"]
    members: list[RunOutput | TeamRunOutput] = [
        _news(),
        _market(),
        _member("risk-analyst", [ToolExecution(tool_name="web_search", tool_args={})]),
        _member("peer-analyst", [ToolExecution(tool_name="peer_list", tool_args={})]),
    ]
    check = check_team_output(_output(ids, members), "year", 1.0, None)
    assert check.problems == ["4 delegations (expected 1-3)"]


def test_no_delegation_reported() -> None:
    check = check_team_output(_output([], []), "year", 1.0, None)
    assert "0 delegations (expected 1-3)" in check.problems


def test_member_without_tool_reported() -> None:
    out = _output(["news-analyst", "market-analyst"], [_news(), _member("market-analyst", [])])
    check = check_team_output(out, "year", 1.0, None)
    assert "market-analyst ran no tool" in check.problems


def test_member_with_only_errored_tool_reported() -> None:
    bad = ToolExecution(tool_name="search_news", tool_args={}, tool_call_error=True)
    out = _output(["news-analyst", "market-analyst"], [_member("news-analyst", [bad]), _market()])
    check = check_team_output(out, "year", 1.0, None)
    assert check.problems == ["news-analyst ran no tool"]


def test_team_error_status_reported() -> None:
    text = "Potential jailbreaking or prompt injection detected."
    out = _output([], [], status=RunStatus.error, content=text)
    check = check_team_output(out, "year", 1.0, None)
    assert check.status == "error"
    assert check.agno_status == "-"
    assert check.problems == [f"run ended with status error: {text}"]
    assert not check.passed


def test_reliability_eval_sends_no_telemetry() -> None:
    ev = build_reliability_eval(TeamRunOutput(team_id="t"), None)
    assert ev.telemetry is False
    assert ev.show_spinner is False
    assert ev.allow_additional_tool_calls is True


class _FakeTeam:
    def __init__(self, result: object) -> None:
        self.result = result
        self.calls: list[tuple[str, str]] = []
        self.dependencies: list[dict[str, object] | None] = []

    def run(self, input: str, *, session_id: str, dependencies: dict[str, object] | None) -> object:
        self.calls.append((input, session_id))
        self.dependencies.append(dependencies)
        return self.result


def test_run_team_check_session_prefix() -> None:
    team = _FakeTeam(_output(["market-analyst"], [_market()]))
    check = run_team_check(team, None)
    [(prompt, session_id)] = team.calls
    assert session_id.startswith("evals-nvda-")
    assert "Trend Window: year" in prompt
    assert "Ticker: NVDA" in prompt
    assert team.dependencies == [{"ticker": "NVDA"}]
    assert check.passed


def test_run_team_check_without_team_output() -> None:
    check = run_team_check(_FakeTeam("not a run"), None)
    assert check.status == "error"
    assert check.agno_status == "-"
    assert check.problems == ["team returned no TeamRunOutput"]
