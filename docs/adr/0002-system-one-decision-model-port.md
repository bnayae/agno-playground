# System 1 uses a Decision Model port shaped like Jev

The Classifier answers typed Decision Questions (Choice, Score) and returns Decisions with a confidence. This copies the interface of TypeSafe's Jev "System One" model. Jev itself is a hosted product with no downloadable weights, so it cannot run in the cluster. The first adapter is `gemma3:270m` with a Pydantic output schema. Its confidence is self-reported, not a real probability.

## Considered Options

- Call the Jev API: true System One behaviour, but hosted and outside Kubernetes.
- Local zero-shot classifier (an NLI encoder): real probabilities, but not an Agno agent, so it would hide the two-model agent setup we want to learn.

## Consequences

- A Jev client or a zero-shot classifier can later replace gemma behind the same port, and we can compare them in traces and evals.
