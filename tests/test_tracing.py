from pathlib import Path

from agno.db.sqlite import SqliteDb
from agno.tracing.setup import is_agno_tracing_active
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from agno_demo.tracing import install_tracing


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
