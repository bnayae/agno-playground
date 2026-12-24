"""The ticker of a tool call comes from the run, because a small model guesses it."""

import logging

from agno.run.base import RunContext

from agno_demo.runner import TICKER_KEY

_log = logging.getLogger(__name__)


def run_symbol(tool: str, symbol: str, run_context: RunContext | None) -> str:
    """The ticker of the run if it has one, else the model's symbol (a chat in AgentOS)."""
    dependencies = None if run_context is None else run_context.dependencies
    ticker: object = (dependencies or {}).get(TICKER_KEY)
    if not isinstance(ticker, str) or not ticker.strip():
        return symbol
    if symbol.strip().upper() != ticker.upper():
        _log.warning("%s: the model asked for %s, the run is on %s", tool, symbol, ticker)
    return ticker
