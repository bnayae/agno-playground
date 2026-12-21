# Changelog

## M5: Six Analysts and sector Recall (2026-12-21)

### Changed (breaking)

- `TeamRunner` (`agno_demo.evaluate`) is now `(prompt, session_id, sector)`. Custom team runners passed to `build_app(team_runner=...)` must take the sector.
- `run_team(team, prompt, session_id, knowledge_filters=None)` passes `knowledge_filters` to `Team.run`. A `TeamRunnable` must accept it.
- A Scorecard can now hold up to six dimensions: `fundamentals`, `risk` and `peer` join `news`, `market` and `sentiment`.
- Ollama needs a third model, `nomic-embed-text`. After pulling this change, run `make pull-models` (`make up` says so).

### Added

- Fundamentals, Risk and Peer Analysts. In `coordinate` mode the Leader still has 3 calls, so it asks at most 3 of the 6.
- `build_app(notes=..., knowledge=...)`: `POST /feedback` stores each note in `ai.feedback_notes` for sector Recall.
- `EMBED_MODEL` setting (default `nomic-embed-text`).

## M4: Evaluation Workflow and feedback (2026-12-21)

### Changed (breaking)

- `POST /evaluate/{ticker}` now runs the Evaluation Workflow. The trace of an evaluation belongs to the workflow run, so `ai.agno_traces.run_id` is the reply's new `run_id`. Looking up a trace by `team_run_id` returns nothing. Callers must use `run_id`.
- An unexpected error during an evaluation now returns 502 `evaluation failed: <message>` instead of 500.

### Added

- `run_id` in the `POST /evaluate/{ticker}` reply.
- `GET /feedback/{run_id}` (HTML form) and `POST /feedback/{run_id}`.
- The app creates the `public.evaluations` and `public.feedback` tables at startup, so it needs Postgres to start.
