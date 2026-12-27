"""The Fundamentals and Peer tools also take the ticker from the run, not from the model.

Real agno Agent and Team with scripted models: no Ollama, no Yahoo.
"""

from collections.abc import Callable
from dataclasses import dataclass

import pytest
from agno.agent import Agent
from agno.models.response import ModelResponse
from agno.run.agent import RunOutput
from agno.run.team import TeamRunOutput
from agno.team import Team
from agno.team.mode import TeamMode
from pydantic import TypeAdapter

from agno_demo.analysts.fundamentals import build_fundamentals_analyst
from agno_demo.analysts.peer import build_peer_analyst
from agno_demo.config import Settings
from tests.fakes import ScriptedModel, SentTool, run_with_ticker, tool_call

TASK = "Judge the valuation of the company"
PEER = "PEER"  # the one company that Yahoo calls similar
RUN_TICKER_LOGGER = "agno_demo.tools.run_ticker"


@dataclass(frozen=True)
class Case:
    build: Callable[[Settings, None], Agent]
    member_id: str
    tool: str


CASES = [
    Case(build_fundamentals_analyst, "fundamentals-analyst", "get_stock_fundamentals"),
    Case(build_fundamentals_analyst, "fundamentals-analyst", "get_analyst_recommendations"),
    Case(build_peer_analyst, "peer-analyst", "peer_fundamentals"),
]
each_tool = pytest.mark.parametrize("case", CASES, ids=[c.tool for c in CASES])


@pytest.fixture
def looked_up(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The companies that the tools ask Yahoo about (not the peers they find)."""
    symbols: list[str] = []

    class FakeRecommendations:
        def to_json(self, orient: str) -> str:
            return "{}"

    class FakeTicker:
        def __init__(self, symbol: str, session: object = None) -> None:
            if symbol != PEER:
                symbols.append(symbol)
            self.info = {"longName": symbol, "marketCap": 1e9, "forwardPE": 20.0}
            self.recommendations = FakeRecommendations()

    def similar(symbol: str) -> list[str]:
        symbols.append(symbol)
        return [PEER]

    monkeypatch.setattr("agno.tools.yfinance.yf.Ticker", FakeTicker)
    monkeypatch.setattr("agno_demo.tools.peers.similar_symbols", similar)
    return symbols


def _analyst(case: Case, symbol: str) -> tuple[Agent, ScriptedModel]:
    agent = case.build(Settings.from_env({}), None)
    model = ScriptedModel(tool_call(case.tool, symbol=symbol), ModelResponse(content="Fair."))
    agent.model = model
    return agent, model


def _check_tool(output: object, case: Case, company: str) -> None:
    assert isinstance(output, RunOutput)
    [tool] = output.tools or []
    assert tool.tool_name == case.tool
    assert tool.tool_call_error is False
    # The model asked for another company, so the result must say which one it is about.
    assert company in (tool.result or "")


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == RUN_TICKER_LOGGER]


@each_tool
def test_wrong_symbol_looks_up_the_ticker_of_the_run(
    case: Case, looked_up: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    agent, _ = _analyst(case, "NVDA")
    _check_tool(run_with_ticker(agent, TASK, "AMD"), case, "AMD")
    assert looked_up == ["AMD"]
    assert _warnings(caplog) == [f"{case.tool}: the model asked for NVDA, the run is on AMD"]


@each_tool
def test_without_a_run_ticker_the_model_picks_the_symbol(
    case: Case, looked_up: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    # A chat with the standalone Analyst in AgentOS.
    agent, _ = _analyst(case, "JNJ")
    _check_tool(run_with_ticker(agent, "What about Johnson & Johnson?", None), case, "JNJ")
    assert looked_up == ["JNJ"]
    assert _warnings(caplog) == []


@each_tool
def test_model_sees_only_symbol(case: Case, looked_up: list[str]) -> None:
    agent, model = _analyst(case, "NVDA")
    run_with_ticker(agent, TASK, "AMD")
    tools = TypeAdapter(list[SentTool]).validate_json(model.tools_json[0])
    [function] = [t.function for t in tools if t.function.name == case.tool]
    assert list(function.parameters.properties) == ["symbol"]
    assert function.parameters.required == ["symbol"]


@each_tool
def test_member_tool_gets_the_ticker_of_the_team_run(case: Case, looked_up: list[str]) -> None:
    analyst, _ = _analyst(case, "NVDA")
    leader = ScriptedModel(
        tool_call("delegate_task_to_member", member_id=case.member_id, task=TASK),
        ModelResponse(content="Verdict: Neutral"),
    )
    team = Team(members=[analyst], model=leader, mode=TeamMode.coordinate, telemetry=False)
    output = run_with_ticker(team, "Evaluate this company.", "AMD")
    assert isinstance(output, TeamRunOutput)
    [member] = output.member_responses
    _check_tool(member, case, "AMD")
    assert looked_up == ["AMD"]
