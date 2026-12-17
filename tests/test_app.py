from pathlib import Path

import pytest
from agno.db.sqlite import SqliteDb
from fastapi.testclient import TestClient

from agno_demo.app import build_app
from agno_demo.config import Settings
from agno_demo.profile import CompanyInfo
from tests.fakes import FakeDecisionModel, FakeFetch


def _client(
    tmp_path: Path, model: FakeDecisionModel | None = None, fetch: FakeFetch | None = None
) -> TestClient:
    db = SqliteDb(db_file=str(tmp_path / "app.db"))
    app = build_app(
        Settings.from_env({}),
        db,
        decision_model=model or FakeDecisionModel(),
        fetch=fetch or FakeFetch(),
    )
    return TestClient(app)


def test_health(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/health").status_code == 200


def test_agents_lists_market_analyst(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        resp = client.get("/agents")
        assert resp.status_code == 200
        ids = [a["id"] for a in resp.json()]
        assert "market-analyst" in ids


def test_profile_route_returns_profile(tmp_path: Path) -> None:
    fetch = FakeFetch()
    with _client(tmp_path, fetch=fetch) as client:
        resp = client.get("/profile/ nvda ")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ticker"] == "NVDA" and body["stage"] in {"early", "growth", "mature"}
        assert fetch.calls == ["NVDA"]


def test_profile_route_accepts_exchange_suffix(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        resp = client.get("/profile/0700.hk")
        assert resp.status_code == 200 and resp.json()["ticker"] == "0700.HK"


def test_profile_route_unknown_ticker_404(tmp_path: Path) -> None:
    with _client(tmp_path, fetch=FakeFetch(info=CompanyInfo())) as client:
        assert client.get("/profile/ZZZZQX").status_code == 404


def test_profile_route_rejects_bad_ticker(tmp_path: Path) -> None:
    fetch = FakeFetch()
    with _client(tmp_path, fetch=fetch) as client:
        assert client.get("/profile/;drop").status_code == 422
        assert fetch.calls == []


def test_profile_route_decision_error_502(tmp_path: Path) -> None:
    with _client(tmp_path, model=FakeDecisionModel(fail=True)) as client:
        assert client.get("/profile/NVDA").status_code == 502


def test_profile_route_yahoo_down_503(tmp_path: Path) -> None:
    with _client(tmp_path, fetch=FakeFetch(error=ConnectionError("down"))) as client:
        assert client.get("/profile/NVDA").status_code == 503


def test_telemetry_off_without_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Agno telemetry goes to os-api.agno.com (outside the network). The code alone must
    # turn it off: AgentOS's launch ping ignores AGNO_TELEMETRY.
    monkeypatch.delenv("AGNO_TELEMETRY", raising=False)
    with _client(tmp_path) as client:
        assert client.get("/config").json()["telemetry"]["enabled"] is False
