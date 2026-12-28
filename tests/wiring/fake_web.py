"""Fixed answers instead of Yahoo Finance, web search and Hacker News."""

from dataclasses import dataclass, field
from typing import Self

from pydantic import JsonValue, RootModel

PEERS = ["PEERA", "PEERB"]
_DAY_MS = 86_400_000


@dataclass
class WebCalls:
    """What the app asked the internet for. A test reads it through the fixture `web`."""

    symbols: list[str] = field(default_factory=list[str])  # asked from Yahoo
    queries: list[str] = field(default_factory=list[str])  # web, news and Hacker News searches

    def reset(self) -> None:
        self.symbols.clear()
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

    def __init__(self, symbol: str) -> None:
        self.info: dict[str, JsonValue] = {
            "symbol": symbol,
            "shortName": f"{symbol} Company",
            "longName": f"{symbol} Company",
            "sector": "Technology",
            "industry": "Semiconductors",
            "marketCap": 2_000_000_000,
            "forwardPE": 20.0,
            "priceToBook": 4.0,
            "regularMarketPrice": 100.0,
            "currency": "USD",
            "fullTimeEmployees": 1000,
            "revenueGrowth": 0.1,
            "longBusinessSummary": f"{symbol} Company makes chips.",
        }
        self.recommendations = _Table({"0": {"period": "0m", "buy": 3, "hold": 2, "sell": 1}})

    def history(self, period: str, interval: str) -> _Table:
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
