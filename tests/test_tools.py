import inspect
import json

import httpx

from agno_demo.tools.hn import hn_comments, hn_search, hn_stories
from agno_demo.tools.prices import summarise_prices


def _bars(closes: dict[int, float]) -> str:
    return json.dumps({str(ts): {"Open": c, "Close": c} for ts, c in closes.items()})


def test_summarise_prices_basic() -> None:
    history = _bars({3000: 110.0, 1000: 100.0, 2000: 90.0})
    out = json.loads(summarise_prices("NVDA", "quarter", history))
    assert out["symbol"] == "NVDA"
    assert out["window"] == "quarter"
    assert out["start"] == 100
    assert out["end"] == 110
    assert out["change_pct"] == 10.0
    assert out["min"] == 90
    assert out["max"] == 110


def test_summarise_prices_caps_samples() -> None:
    history = _bars({i: float(100 + i) for i in range(300)})
    out = json.loads(summarise_prices("NVDA", "year", history))
    assert len(out["samples"]) <= 10


def test_summarise_prices_empty() -> None:
    assert summarise_prices("NVDA", "week", "{}").startswith("No price data for NVDA")
    assert summarise_prices("NVDA", "week", "not json").startswith("No price data for NVDA")


def _client(handler: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(transport=handler)


def test_hn_search_parses_comments() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        hits = [
            {"comment_text": "<p>Great <i>chips</i></p>", "created_at": "2026-12-01T00:00:00Z"},
            {"comment_text": "Too pricey", "created_at": "2026-12-02T00:00:00Z"},
        ]
        return httpx.Response(200, json={"hits": hits})

    out = json.loads(hn_search("NVIDIA", "comment", client=_client(httpx.MockTransport(handle))))
    assert len(out) == 2
    assert all("<p>" not in item["text"] and "<i>" not in item["text"] for item in out)
    assert seen[0].url.params["tags"] == "comment"
    assert seen[0].url.params["query"] == "NVIDIA"


def test_hn_search_empty() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"hits": []}))
    assert hn_search("NVIDIA", "story", client=_client(transport)) == "No HN results for NVIDIA"


def test_hn_search_handles_http_error() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(503))
    assert hn_search("NVIDIA", "story", client=_client(transport)).startswith("HN search failed")


def test_hn_tools_take_query_only() -> None:
    assert list(inspect.signature(hn_stories).parameters) == ["query"]
    assert list(inspect.signature(hn_comments).parameters) == ["query"]
