import json

from agno_demo.tools.peers import PEER_LIMIT, parse_similar, peer_lines


def _fundamentals(symbol: str) -> str:
    return json.dumps(
        {
            "symbol": symbol,
            "company_name": f"{symbol} Inc",
            "sector": "Technology",
            "industry": "Semiconductors",
            "market_cap": 1_000_000_000,
            "pe_ratio": 20.5,
        }
    )


def test_peer_fundamentals_lists_three() -> None:
    text = peer_lines("NVDA", lambda _: ["AMD", "INTC", "AVGO", "QCOM", "TSM"], _fundamentals)
    header, *lines = text.splitlines()
    assert header == "Companies similar to NVDA:"
    assert len(lines) == PEER_LIMIT == 3
    assert lines[0].startswith("AMD: AMD Inc, Semiconductors")
    assert "P/E 20.5" in lines[0]
    assert len(text) <= 1500


def test_peer_fundamentals_no_peers() -> None:
    assert peer_lines("NVDA", lambda _: [], _fundamentals) == "no peers found for NVDA"


def test_peer_fundamentals_skips_bad_peer() -> None:
    def fundamentals(symbol: str) -> str:
        if symbol == "INTC":
            raise RuntimeError("rate limited")
        return _fundamentals(symbol)

    text = peer_lines("NVDA", lambda _: ["AMD", "INTC", "AVGO"], fundamentals)
    assert [line.split(":")[0] for line in text.splitlines()[1:]] == ["AMD", "AVGO"]


def test_peer_fundamentals_skips_error_text() -> None:
    # agno's YFinanceTools returns error text instead of raising.
    lines = peer_lines("NVDA", lambda _: ["AMD"], lambda _: "Error fetching fundamentals")
    assert lines == "no peers found for NVDA"


def test_similar_symbols_bad_json() -> None:
    assert parse_similar("not json") == []
    assert parse_similar('{"finance": {"result": []}}') == []


def test_similar_symbols_parses_yahoo() -> None:
    body = {
        "finance": {
            "result": [{"symbol": "NVDA", "recommendedSymbols": [{"symbol": "AMD", "score": 0.1}]}]
        }
    }
    assert parse_similar(json.dumps(body)) == ["AMD"]
