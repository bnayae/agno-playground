"""Dual trace export: Agno's DB exporter (AgentOS Traces view) plus OTLP (Aspire).

We let agno.tracing.setup_tracing own the global provider: AgentOS reports Traces as
enabled only when that provider is the active one. Then we add our OTLP processor to it.
"""

from agno.db.base import BaseDb
from agno.tracing import setup_tracing
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter

_installed: TracerProvider | None = None


def install_tracing(db: BaseDb, exporter: SpanExporter) -> TracerProvider:
    """Install Agno tracing and attach `exporter`. A second call is a no-op."""
    global _installed
    if _installed is not None:
        return _installed
    setup_tracing(db=db)
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        raise RuntimeError(f"expected an SDK TracerProvider, got {type(provider).__name__}")
    provider.add_span_processor(BatchSpanProcessor(exporter))
    _installed = provider
    return provider


def otlp_exporter(endpoint: str) -> OTLPSpanExporter:
    return OTLPSpanExporter(endpoint=endpoint, insecure=True)
