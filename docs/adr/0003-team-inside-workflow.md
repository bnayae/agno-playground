# A non-deterministic Team inside a deterministic Workflow

The Evaluation Workflow fixes the outer steps: classify, evaluate, store. Inside the evaluate step, the Evaluation Team's Leader freely chooses which Analysts to call. Control flow that must always happen (classification, storing, feedback) stays in plain code. Judgement calls stay with the model. This shows both Agno styles and where each fits.

## Considered Options

- Team only: the Leader would also decide whether to classify or store, which can silently skip steps.
- Workflow only: every Analyst always runs in a fixed order, so nothing is agentic.

Result (2026-12-17, M3): M3 built the Team part; the Workflow around it comes in M4. One `POST /evaluate/NVDA` per mode on CPU (`qwen3:1.7b`, Leader thinking on):

- `coordinate`: 160 s, Leader called News, Market and Sentiment once each (with `tool_call_limit=3`; without it one run repeated all three 5 times, 512 s).
- `broadcast`: 128 s, one call reached all three Analysts.
- `tasks`: 296–477 s, all three Analysts. One run called none: the Leader passed `[350d446d]` (with brackets) to `execute_task`. A tasks-only Leader rule fixed it in the next run. One run OOMKilled Ollama at 4Gi; the limit is now 6Gi.

The Leader's choice is visible: `members_called` in the reply and `<Name>_Analyst.run` spans in the trace. Since M4 the Team runs inside the Workflow, so look up the trace by the reply's `run_id` (the workflow run), not `team_run_id`. In all runs the Leader called every Analyst, so "pick which Analysts help" does not show yet with three Analysts; M5 adds three more.

Result (2026-12-21, M5, six Analysts, one `POST /evaluate/NVDA` per mode on CPU):

- `coordinate` (3 Leader calls): 202 s. The Leader picked News, Market and Sentiment, the first three in its member list. So it does choose, but not yet by fit.
- `broadcast` (1 call to all six): no reply within the 600 s client timeout. Six Analysts in a row on one CPU Ollama (`OLLAMA_NUM_PARALLEL=1`) are too slow.
- `tasks` (`max_iterations=4`): 376 s, all six Analysts, a Scorecard with all six dimensions.

Correction (2026-12-29): the sentence "So it does choose, but not yet by fit" above is wrong. In both later `coordinate` runs for lesson 3 (2026-12-24, `qwen3:1.7b`), the trace shows that the Leader asked for all six Analysts. The limit of three tool calls cut the list after the first three. So `members_called` shows who worked, not a choice of the Leader. The decision stays: the Leader is free to choose, but a small model does not do it well.
