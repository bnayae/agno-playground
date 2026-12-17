from agno.models.ollama import Ollama

from agno_demo.analysts.market import MARKET_ANALYST_ID, build_market_analyst, market_tools
from agno_demo.config import Settings
from agno_demo.models import system2_model


def test_market_analyst_wiring() -> None:
    agent = build_market_analyst(Settings.from_env({}), db=None)
    assert agent.id == MARKET_ANALYST_ID == "market-analyst"
    assert isinstance(agent.model, Ollama)
    assert agent.model.id == "qwen3:1.7b"
    assert agent.model.host == "http://ollama:11434"
    assert agent.model.request_params == {"think": False}


def test_market_tools_cover_price_and_history() -> None:
    # Agent.tools is loosely typed in agno, so the typed factory is what we test.
    names = {name for t in market_tools() for name in t.functions}
    assert {"get_current_stock_price", "get_historical_stock_prices"} <= names


def test_market_analyst_timeout() -> None:
    # One CPU tool loop takes 1-2 min; the client must not give up first.
    agent = build_market_analyst(Settings.from_env({}), db=None)
    assert isinstance(agent.model, Ollama)
    assert agent.model.timeout == 300


def test_leader_model_keeps_thinking() -> None:
    assert system2_model(Settings.from_env({}), think=True).request_params is None
