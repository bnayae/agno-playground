# One OpenTelemetry provider exports to both Aspire and AgentOS

We build our own `TracerProvider` with two processors: OTLP to the Aspire dashboard, and Agno's `DatabaseSpanExporter` to Postgres for the AgentOS Traces view. `AgnoInstrumentor` (OpenInference) creates the spans. We do not call `agno.tracing.setup_tracing`, because it returns early when a provider already exists and would then skip one of the two targets.

## Consequences

- This combination comes from reading the Agno source, not from docs, and is untested. M1 tests it first. The fallback is Aspire only.
- Upgrading Agno may break the database exporter path. Recheck it on upgrade.
