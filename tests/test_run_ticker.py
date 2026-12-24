"""The ticker of a price lookup comes from the run, not from the model.

Real agno Agent and Team with scripted models: no Ollama, no Yahoo.
"""

import json
from typing import Protocol

import pytest
from agno.agent import Agent
from agno.models.response import ModelResponse
from agno.run.agent import RunOutput
from agno.run.team import TeamRunOutput
from agno.team import Team
from agno.team.mode import TeamMode
from pydantic import BaseModel, TypeAdapter

from agno_demo.analysts.market import build_market_analyst
from agno_demo.config import Settings
from agno_demo.digest import FeedbackDigest
from tests.fakes import FakeDigests, ScriptedModel, tool_call

# The Leader's typical task: it names no company, so the model has to guess the symbol.
TASK = "Read the stock price trend for the week"
NVDA_NOTE = "NVDA: only the last week matters"
PRICES_LOGGER = "agno_demo.tools.prices"


class _Runnable(Protocol):
    """The part of agno's Agent and Team that these tests use."""

    def run(self, input: str, *, dependencies: dict[str, object] | None) -> object: ...


def _run(runner: _Runnable, prompt: str, ticker: str | None) -> object:
    return runner.run(prompt, dependencies=None if ticker is None else {"ticker": ticker})


class _Parameters(BaseModel):
    properties: dict[str, object]
    required: list[str]


class _Function(BaseModel):
    name: str
    parameters: _Parameters


class _Tool(BaseModel):
    function: _Function


@pytest.fixture
def fetched(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The symbols that price_trend asks Yahoo for."""
    symbols: list[str] = []

    class FakeYahoo:
        def __init__(self, enable_historical_prices: bool) -> None:
            pass

        def get_historical_stock_prices(self, symbol: str, period: str, interval: str) -> str:
            symbols.append(symbol)
            return json.dumps({"1000": {"Close": 100.0}, "2000": {"Close": 110.0}})

    monkeypatch.setattr("agno_demo.tools.prices.YFinanceTools", FakeYahoo)
    return symbols


def _analyst(symbol: str) -> tuple[Agent, ScriptedModel]:
    """The production Market Analyst, with a note on NVDA and a model that asks for `symbol`."""
    digests = FakeDigests()
    digests.digests["market"] = FeedbackDigest("market", 1, 4.0, [NVDA_NOTE])
    agent = build_market_analyst(Settings.from_env({}), None, digests)
    model = ScriptedModel(
        tool_call("price_trend", symbol=symbol, window="week"), ModelResponse(content="Up 10%.")
    )
    agent.model = model
    return agent, model


def _price_result(output: object) -> str:
    assert isinstance(output, RunOutput)
    [tool] = output.tools or []
    assert tool.tool_name == "price_trend"
    assert tool.tool_call_error is False
    return tool.result or ""


def test_wrong_symbol_fetches_the_ticker_of_the_run(
    fetched: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    agent, model = _analyst("NVDA")
    output = _run(agent, TASK, "AMD")
    assert NVDA_NOTE in model.prompts[0]
    assert fetched == ["AMD"]
    assert '"symbol": "AMD"' in _price_result(output)
    [warning] = [r for r in caplog.records if r.name == PRICES_LOGGER]
    assert warning.levelname == "WARNING"
    assert "NVDA" in warning.getMessage()
    assert "AMD" in warning.getMessage()


def test_right_symbol_logs_no_warning(fetched: list[str], caplog: pytest.LogCaptureFixture) -> None:
    agent, _ = _analyst("AMD")
    _run(agent, TASK, "AMD")
    assert fetched == ["AMD"]
    assert [r for r in caplog.records if r.name == PRICES_LOGGER] == []


def test_without_a_run_ticker_the_model_picks_the_symbol(
    fetched: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    # A chat with the standalone Market Analyst in AgentOS.
    agent, _ = _analyst("JNJ")
    output = _run(agent, "How did Johnson & Johnson do this week?", None)
    assert fetched == ["JNJ"]
    assert '"symbol": "JNJ"' in _price_result(output)
    assert [r for r in caplog.records if r.name == PRICES_LOGGER] == []


@pytest.mark.parametrize("blank", ["", " "])
def test_blank_run_ticker_is_no_ticker(
    blank: str, fetched: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    agent, _ = _analyst("JNJ")
    _run(agent, TASK, blank)
    assert fetched == ["JNJ"]
    assert [r for r in caplog.records if r.name == PRICES_LOGGER] == []


def test_model_sees_only_symbol_and_window(fetched: list[str]) -> None:
    agent, model = _analyst("NVDA")
    _run(agent, TASK, "AMD")
    [tool] = TypeAdapter(list[_Tool]).validate_json(model.tools_json[0])
    assert tool.function.name == "price_trend"
    assert list(tool.function.parameters.properties) == ["symbol", "window"]
    assert tool.function.parameters.required == ["symbol"]


def test_member_tool_gets_the_ticker_of_the_team_run(fetched: list[str]) -> None:
    analyst, member_model = _analyst("NVDA")
    leader = ScriptedModel(
        tool_call("delegate_task_to_member", member_id="market-analyst", task=TASK),
        ModelResponse(content="Verdict: Neutral"),
    )
    team = Team(members=[analyst], model=leader, mode=TeamMode.coordinate, telemetry=False)
    output = _run(team, "Evaluate this company.", "AMD")
    assert isinstance(output, TeamRunOutput)
    assert fetched == ["AMD"]
    [member] = output.member_responses
    assert '"symbol": "AMD"' in _price_result(member)
    # The ticker travels beside the prompts, not in them.
    assert TASK in member_model.prompts[0]
    assert "AMD" not in member_model.prompts[0]
    assert "AMD" not in leader.prompts[0]
