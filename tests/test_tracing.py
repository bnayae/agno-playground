from pathlib import Path

from agno.db.sqlite import SqliteDb
from agno.tracing.setup import is_agno_tracing_active
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import create_engine

from agno_demo.app import build_app
from agno_demo.config import Settings
from agno_demo.store import EvaluationStore
from agno_demo.tracing import install_tracing
from tests.fakes import FakeDecisionModel, FakeFetch


def test_install_tracing_dual_and_idempotent(tmp_path: Path) -> None:
    # The global provider can be set once per process: keep all global assertions here.
    db = SqliteDb(db_file=str(tmp_path / "t.db"))
    mem = InMemorySpanExporter()
    p1 = install_tracing(db, mem)
    p2 = install_tracing(db, mem)
    assert p1 is p2
    assert is_agno_tracing_active()
    with p1.get_tracer("t").start_as_current_span("probe"):
        pass
    p1.force_flush()
    assert [s.name for s in mem.get_finished_spans()] == ["probe"]  # one processor, not two

    # HTTP requests must not create spans: probes would flood Aspire every 5 s.
    # (AgentOS(base_app=...) re-enables FastAPI request tracing; the route must not use it.)
    store = EvaluationStore(create_engine(f"sqlite:///{tmp_path / 'store.db'}"))
    store.create_tables()
    app = build_app(
        Settings.from_env({}),
        db,
        store=store,
        decision_model=FakeDecisionModel(),
        fetch=FakeFetch(),
    )
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/profile/NVDA").status_code == 200
    p1.force_flush()
    names = [s.name for s in mem.get_finished_spans()]
    assert not [n for n in names if n.startswith(("GET ", "fastapi."))], names
