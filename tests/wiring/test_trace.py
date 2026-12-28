"""What one evaluation leaves in Postgres, and which company its tools look up."""

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from tests.wiring.conftest import Client, Sql
from tests.wiring.fake_ollama import WRONG_SYMBOL, FakeOllama
from tests.wiring.fake_web import PEERS, WebCalls
from tests.wiring.steps import evaluate


def test_trace_and_session(client: Client, sql: Sql) -> None:
    run = evaluate(client("digest"), "NVDA")

    # The run id of the workflow finds the trace: the team and its Analysts are in the same one.
    spans = sql(
        "select distinct s.name from ai.agno_spans s"
        " join ai.agno_traces t on s.trace_id = t.trace_id"
        f" where t.run_id = '{run.run_id}'"
    )
    expected = {
        "Evaluation_Workflow.run",
        "classify.execute",
        "evaluate.execute",
        "Evaluation_Team.run",
        "Market_Analyst.run",
        "Ollama.invoke",
    }
    assert expected - {name for (name,) in spans} == set()

    assert sql(
        "select count(*) from ai.agno_sessions"
        f" where session_id = '{run.team_session_id}'"
        " and session_type = 'team' and team_id = 'evaluation-team'"
    ) == [(1,)]


def test_spans_reach_the_otlp_exporter(client: Client, exported: InMemorySpanExporter) -> None:
    app = client("digest")
    exported.clear()
    evaluate(app, "NVDA")

    provider = trace.get_tracer_provider()
    assert isinstance(provider, TracerProvider)
    assert provider.force_flush()  # this exporter gets its spans in batches
    names = {span.name for span in exported.get_finished_spans()}
    assert {"Evaluation_Workflow.run", "Market_Analyst.run", "Ollama.invoke"} - names == set()


def test_tools_get_the_ticker_of_the_run(client: Client, ollama: FakeOllama, web: WebCalls) -> None:
    evaluate(client("digest"), "NVDA")

    asked = [(c.tool, c.arguments) for c in ollama.sent_calls if c.role in ("market", "peer")]
    assert asked == [
        ("price_trend", {"symbol": WRONG_SYMBOL}),
        ("peer_fundamentals", {"symbol": WRONG_SYMBOL}),
    ]
    assert web.symbols("history") == ["NVDA"]
    assert web.symbols("similar") == ["NVDA"]
    # The company info of the run, then the size of each peer.
    assert web.symbols("info") == ["NVDA", *PEERS]
