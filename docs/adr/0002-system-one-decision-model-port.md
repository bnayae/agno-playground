# System 1 uses a Decision Model port shaped like Jev

The Classifier answers typed Decision Questions (Choice, Score) and returns Decisions with a confidence. This copies the interface of TypeSafe's Jev "System One" model. Jev itself is a hosted product with no downloadable weights, so it cannot run in the cluster. The first adapter is `gemma3:270m` with a Pydantic output schema. Its confidence is self-reported, not a real probability.

## Considered Options

- Call the Jev API: true System One behaviour, but hosted and outside Kubernetes.
- Local zero-shot classifier (an NLI encoder): real probabilities, but not an Agno agent, so it would hide the two-model agent setup we want to learn.

Result (2026-12-17, M2): the gemma adapter asks one question per Agno agent call. Ollama enforces the label enum (every answer was a valid label), but not numeric bounds, so confidences and scores are normalised in code. Answers are often wrong (NVDA came back as sector "other"). That is the expected quality of a 270M-parameter model, and the reason to compare adapters in M7.

Result (2026-12-22, M7): on 8 frozen Yahoo snapshots, sector exact match was gemma3:270m 4/8 and qwen3:1.7b 8/8 through the same adapter. Both reported confidence 1.00 on every case, so the self-reported confidence is no signal at all. The average time per question was 2.5 s for qwen3:1.7b and 4.3 s for gemma3:270m on CPU, but one slow gemma call of 21 s caused that difference. Without it, gemma needed about 1.9 s. The port held: swapping the model was one constructor argument.

## Consequences

- A Jev client or a zero-shot classifier can later replace gemma behind the same port, and we can compare them in traces and evals.
