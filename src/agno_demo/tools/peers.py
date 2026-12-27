"""Peer fundamentals: Yahoo's similar symbols, one short line each (Peer Analyst tool)."""

import json
import logging
from collections.abc import Callable

from agno.run.base import RunContext
from agno.tools.yfinance import YFinanceTools
from curl_cffi import requests
from pydantic import BaseModel, ValidationError

from agno_demo.tools.run_ticker import run_symbol

# "People also watch" tickers, not true competitors: NVDA gets AMD, but also TSLA.
SIMILAR_URL = "https://query2.finance.yahoo.com/v6/finance/recommendationsbysymbol/{symbol}"
SIMILAR_TIMEOUT_S = 15
PEER_LIMIT = 3

_log = logging.getLogger(__name__)


class _Recommended(BaseModel):
    symbol: str


class _Result(BaseModel):
    recommendedSymbols: list[_Recommended] = []  # noqa: N815 (Yahoo's field name)


class _Finance(BaseModel):
    result: list[_Result] = []


class _Similar(BaseModel):
    finance: _Finance


class _Fundamentals(BaseModel):
    company_name: str | None = None
    industry: str | None = None
    market_cap: float | None = None
    pe_ratio: float | None = None


def parse_similar(body: str) -> list[str]:
    try:
        results = _Similar.model_validate_json(body).finance.result
    except ValidationError:
        return []
    return [r.symbol for r in results[0].recommendedSymbols] if results else []


def similar_symbols(symbol: str) -> list[str]:
    try:
        reply = requests.get(
            SIMILAR_URL.format(symbol=symbol), impersonate="chrome", timeout=SIMILAR_TIMEOUT_S
        )
        return parse_similar(reply.text)
    except Exception:  # network errors, rate limits
        _log.warning("similar symbols for %s unavailable", symbol, exc_info=True)
        return []


def _line(symbol: str, raw: str) -> str | None:
    try:
        f = _Fundamentals.model_validate(json.loads(raw))
    except (ValueError, ValidationError):  # agno returns error text instead of JSON
        return None
    cap = "n/a" if f.market_cap is None else f"{f.market_cap / 1e9:.1f}B"
    pe = "n/a" if f.pe_ratio is None else f"{f.pe_ratio:.1f}"
    return (
        f"{symbol}: {f.company_name or symbol}, {f.industry or 'n/a'}, market cap {cap}, P/E {pe}"
    )


def peer_lines(
    symbol: str,
    similar: Callable[[str], list[str]],
    fundamentals: Callable[[str], str],
) -> str:
    lines: list[str] = []
    for peer in similar(symbol)[:PEER_LIMIT]:
        try:
            line = _line(peer, fundamentals(peer))
        except Exception:  # one bad peer must not end the Analyst run
            _log.warning("fundamentals for peer %s unavailable", peer, exc_info=True)
            continue
        if line is not None:
            lines.append(line)
    if not lines:
        return f"no peers found for {symbol}"
    # The model may have asked for another company: say whose peers these are.
    return "\n".join([f"Companies similar to {symbol}:", *lines])


# agno fills run_context and leaves it out of the schema that the model sees.
def peer_fundamentals(symbol: str, run_context: RunContext | None = None) -> str:
    """Size and valuation of up to 3 companies similar to the given ticker symbol."""
    symbol = run_symbol("peer_fundamentals", symbol, run_context)
    yahoo = YFinanceTools(enable_stock_price=False, enable_stock_fundamentals=True)
    return peer_lines(symbol, similar_symbols, yahoo.get_stock_fundamentals)
