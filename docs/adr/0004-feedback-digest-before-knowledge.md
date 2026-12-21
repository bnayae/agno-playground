# Feedback reaches Analysts as a plain digest first, Knowledge later

In M4, each Analyst receives a Feedback Digest built by our own code from a plain `feedback` table: average rating and last 5 notes. Only in M5 do notes also go into Agno Knowledge (PgVector) for search by sector. We start with the plain table so the mechanism is visible and easy to debug. Then we swap in the Agno-native part and compare.

Result (2026-12-21, M4): a rating of 2 with a note on the market dimension reached the next run. The `Ollama.invoke` span under `Market_Analyst.run` held `Feedback Digest (market): avg 2.0 from 1 ratings. Notes: 'verify-m4-jdph0wx8kj'.` (`scripts/verify-m4.sh`, second run 82 s). The digest is a callable instruction, so agno re-reads it on every run without an app restart.

## Considered Options

- Agno Memory or Knowledge from the start: less code, but the "how does feedback reach the prompt" part would be hidden.
- `LearningMachine` (`agno.learn`): new in v3 and unknown to us. Deferred to optional M8.
