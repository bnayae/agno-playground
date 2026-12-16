# Feedback reaches Analysts as a plain digest first, Knowledge later

In M4, each Analyst receives a Feedback Digest built by our own code from a plain `feedback` table: average rating and last 5 notes. Only in M5 do notes also go into Agno Knowledge (PgVector) for search by sector. We start with the plain table so the mechanism is visible and easy to debug. Then we swap in the Agno-native part and compare.

## Considered Options

- Agno Memory or Knowledge from the start: less code, but the "how does feedback reach the prompt" part would be hidden.
- `LearningMachine` (`agno.learn`): new in v3 and unknown to us. Deferred to optional M8.
