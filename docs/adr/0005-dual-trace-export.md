# One OpenTelemetry provider exports to both Aspire and AgentOS

One `TracerProvider` has two processors: Agno's `DatabaseSpanExporter` to Postgres for the AgentOS Traces view, and OTLP to the Aspire dashboard. `AgnoInstrumentor` (OpenInference) creates the spans.

Result (2026-12-17, M1 spike): we first planned to build the provider ourselves. That hides the Traces view, because AgentOS reports Traces as enabled only when `is_agno_tracing_active()` is true, which needs the provider `setup_tracing` installed. So we call `agno.tracing.setup_tracing(db)` first and then add a `BatchSpanProcessor(OTLPSpanExporter)` to that provider. One run wrote a trace to `ai.agno_traces` and showed in Aspire under `service.name` `agno-demo-app`.

## Consequences

- This combination relies on Agno internals (`is_agno_tracing_active`, the global provider). It is tested in M1 (`tests/test_tracing.py`, `make verify`).
- Upgrading Agno may break the database exporter path. Recheck it on upgrade.
