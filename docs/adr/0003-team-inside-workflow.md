# A non-deterministic Team inside a deterministic Workflow

The Evaluation Workflow fixes the outer steps: classify, evaluate, store. Inside the evaluate step, the Evaluation Team's Leader freely chooses which Analysts to call. Control flow that must always happen (classification, storing, feedback) stays in plain code. Judgement calls stay with the model. This shows both Agno styles and where each fits.

## Considered Options

- Team only: the Leader would also decide whether to classify or store, which can silently skip steps.
- Workflow only: every Analyst always runs in a fixed order, so nothing is agentic.
