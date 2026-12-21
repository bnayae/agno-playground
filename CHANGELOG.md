# Changelog

## M4: Evaluation Workflow and feedback (2026-12-21)

### Changed (breaking)

- `POST /evaluate/{ticker}` now runs the Evaluation Workflow. The trace of an evaluation belongs to the workflow run, so `ai.agno_traces.run_id` is the reply's new `run_id`. Looking up a trace by `team_run_id` returns nothing. Callers must use `run_id`.
- An unexpected error during an evaluation now returns 502 `evaluation failed: <message>` instead of 500.

### Added

- `run_id` in the `POST /evaluate/{ticker}` reply.
- `GET /feedback/{run_id}` (HTML form) and `POST /feedback/{run_id}`.
- The app creates the `public.evaluations` and `public.feedback` tables at startup, so it needs Postgres to start.
