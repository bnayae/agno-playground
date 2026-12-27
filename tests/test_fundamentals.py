import pytest

from agno_demo.analysts.fundamentals import fundamentals_tools


class _Recommendations:
    def to_json(self, orient: str) -> str:
        return '{"0":{"period":"0m","buy":42}}'


class _Ticker:
    def __init__(self, symbol: str, session: object = None) -> None:
        self.recommendations = _Recommendations()


class _NoRecommendations:
    def __init__(self, symbol: str, session: object = None) -> None:
        raise RuntimeError("rate limited")


def test_recommendations_name_the_company(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("agno.tools.yfinance.yf.Ticker", _Ticker)
    assert fundamentals_tools().get_analyst_recommendations("AMD") == (
        'Analyst recommendations for AMD:\n{"0":{"period":"0m","buy":42}}'
    )


def test_failed_recommendations_keep_the_error_text(monkeypatch: pytest.MonkeyPatch) -> None:
    # agno returns error text instead of raising, and the text names the company.
    monkeypatch.setattr("agno.tools.yfinance.yf.Ticker", _NoRecommendations)
    assert fundamentals_tools().get_analyst_recommendations("AMD") == (
        "Error fetching analyst recommendations for AMD: rate limited"
    )
