"""Fixed answers instead of Yahoo Finance, web search and Hacker News."""

from dataclasses import dataclass, field
from typing import Literal, Self

from pydantic import JsonValue, RootModel

PEERS = ["PEERA", "PEERB"]
_DAY_MS = 86_400_000
# A part of the fixed answer of each tool that the fake Ollama asks for.
TOOL_ANSWERS = {
    "price_trend": '"change_pct": -4.0',
    "get_current_stock_price": "100.0000",
    "get_analyst_recommendations": '"buy":3',
    "peer_fundamentals": "PEERA Company",
    "hn_stories": "A fixed story",
    "hn_comments": "A fixed comment",
    "search_news": "A news story",
}

# What the app read: `history` is the price trend, `info` is company info, size or price.
YahooMethod = Literal["info", "history", "recommendations", "similar"]


@dataclass(frozen=True)
class YahooCall:
    symbol: str
    method: YahooMethod


@dataclass
class WebCalls:
    """What the app asked the internet for. A test reads it through the fixture `web`."""

    yahoo: list[YahooCall] = field(default_factory=list[YahooCall])
    queries: list[str] = field(default_factory=list[str])  # web, news and Hacker News searches

    def symbols(self, method: YahooMethod) -> list[str]:
        return [c.symbol for c in self.yahoo if c.method == method]

    def reset(self) -> None:
        self.yahoo.clear()
        self.queries.clear()


class _Table:
    """The one method of a pandas DataFrame that agno calls."""

    def __init__(self, rows: dict[str, JsonValue]) -> None:
        self._rows = rows

    def to_json(self, orient: str) -> str:
        assert orient == "index"
        return RootModel[dict[str, JsonValue]](self._rows).model_dump_json()


class FakeTicker:
    """The parts of `yfinance.Ticker` that the app uses through agno."""

    def __init__(self, symbol: str, calls: WebCalls) -> None:
        self._symbol = symbol
        self._calls = calls

    def _record(self, method: YahooMethod) -> None:
        self._calls.yahoo.append(YahooCall(self._symbol, method))

    @property
    def info(self) -> dict[str, JsonValue]:
        self._record("info")
        return {
            "symbol": self._symbol,
            "shortName": f"{self._symbol} Company",
            "longName": f"{self._symbol} Company",
            "sector": "Technology",
            "industry": "Semiconductors",
            "marketCap": 2_000_000_000,
            "forwardPE": 20.0,
            "priceToBook": 4.0,
            "regularMarketPrice": 100.0,
            "currency": "USD",
            "fullTimeEmployees": 1000,
            "revenueGrowth": 0.1,
            "longBusinessSummary": f"{self._symbol} Company makes chips.",
        }

    @property
    def recommendations(self) -> _Table:
        self._record("recommendations")
        return _Table({"0": {"period": "0m", "buy": 3, "hold": 2, "sell": 1}})

    def history(self, period: str, interval: str) -> _Table:
        self._record("history")
        return _Table({str(day * _DAY_MS): {"Close": 100.0 - day} for day in range(5)})


class FakeSearch:
    """The parts of `ddgs.DDGS` that agno uses."""

    def __init__(self, calls: WebCalls) -> None:
        self._calls = calls

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *error: object) -> None: ...

    def text(self, query: str, max_results: int, backend: str) -> list[dict[str, str]]:
        self._calls.queries.append(query)
        return [{"title": "A web page", "href": "https://example.com", "body": "Fixed text."}]

    def news(self, query: str, max_results: int, backend: str) -> list[dict[str, str]]:
        self._calls.queries.append(query)
        return [{"title": "A news story", "url": "https://example.com", "body": "Fixed text."}]
