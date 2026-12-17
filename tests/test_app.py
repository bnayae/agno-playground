from pathlib import Path

from agno.db.sqlite import SqliteDb
from fastapi.testclient import TestClient

from agno_demo.app import build_app
from agno_demo.config import Settings


def _client(tmp_path: Path) -> TestClient:
    db = SqliteDb(db_file=str(tmp_path / "app.db"))
    return TestClient(build_app(Settings.from_env({}), db))


def test_health(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/health").status_code == 200


def test_agents_lists_market_analyst(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        resp = client.get("/agents")
        assert resp.status_code == 200
        ids = [a["id"] for a in resp.json()]
        assert "market-analyst" in ids
