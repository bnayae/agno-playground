"""Bounded price trend: a short summary instead of the full price history."""

import json
import logging
import math

from agno.run.base import RunContext
from agno.tools.yfinance import YFinanceTools
from pydantic import BaseModel, TypeAdapter, ValidationError

from agno_demo.profile import TrendWindow
from agno_demo.runner import TICKER_KEY

_log = logging.getLogger(__name__)

# (period, interval) for yfinance, per Trend Window.
WINDOW_PERIOD: dict[TrendWindow, tuple[str, str]] = {
    "week": ("5d", "1d"),
    "quarter": ("3mo", "1d"),
    "year": ("1y", "1wk"),
}
MAX_SAMPLES = 10


class Bar(BaseModel):
    Close: float
    Open: float | None = None
    High: float | None = None
    Low: float | None = None
    Volume: float | None = None


_HISTORY = TypeAdapter(dict[str, Bar])


def summarise_prices(symbol: str, window: TrendWindow, history_json: str) -> str:
    """Turn agno's `{"<epoch ms>": {...}}` history into a small JSON summary."""
    no_data = f"No price data for {symbol} ({window})"
    try:
        bars = _HISTORY.validate_json(history_json)
    except ValidationError:
        return no_data
    try:
        ordered = sorted(bars.items(), key=lambda item: int(item[0]))
    except ValueError:
        return no_data
    closes = [bar.Close for _, bar in ordered]
    if not closes:
        return no_data
    step = math.ceil(len(closes) / MAX_SAMPLES)
    start, end = closes[0], closes[-1]
    summary = {
        "symbol": symbol,
        "window": window,
        "start": round(start, 2),
        "end": round(end, 2),
        "change_pct": round((end / start - 1) * 100, 2) if start else 0.0,
        "min": round(min(closes), 2),
        "max": round(max(closes), 2),
        "samples": [round(c, 2) for c in closes[::step]],
    }
    return json.dumps(summary)


def _run_symbol(symbol: str, run_context: RunContext | None) -> str:
    """The ticker of the run if it has one, else the model's symbol (a chat in AgentOS)."""
    dependencies = None if run_context is None else run_context.dependencies
    ticker: object = (dependencies or {}).get(TICKER_KEY)
    if not isinstance(ticker, str) or not ticker.strip():
        return symbol
    if symbol.strip().upper() != ticker.upper():
        _log.warning("price_trend: the model asked for %s, the run is on %s", symbol, ticker)
    return ticker


# agno fills run_context and leaves it out of the schema that the model sees. The docstring
# goes to the model, so it does not name it.
def price_trend(symbol: str, window: str = "quarter", run_context: RunContext | None = None) -> str:
    """Stock price trend for a ticker symbol.

    Args:
        symbol: The stock ticker, for example NVDA.
        window: The Trend Window: week, quarter or year.

    Returns:
        JSON with start, end, change_pct, min, max and up to 10 sample closes.
    """
    trend_window: TrendWindow = window if window in ("week", "year") else "quarter"
    period, interval = WINDOW_PERIOD[trend_window]
    # A small model guesses the symbol when its task names no company.
    symbol = _run_symbol(symbol, run_context)
    history = YFinanceTools(enable_historical_prices=True).get_historical_stock_prices(
        symbol, period=period, interval=interval
    )
    return summarise_prices(symbol, trend_window, history)
