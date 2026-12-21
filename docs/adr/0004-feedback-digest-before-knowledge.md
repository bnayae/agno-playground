# Feedback reaches Analysts as a plain digest first, Knowledge later

In M4, each Analyst receives a Feedback Digest built by our own code from a plain `feedback` table: average rating and last 5 notes. Only in M5 do notes also go into Agno Knowledge (PgVector) for search by sector. We start with the plain table so the mechanism is visible and easy to debug. Then we swap in the Agno-native part and compare.

Result (2026-12-21, M4): a rating of 2 with a note on the market dimension reached the next run. The `Ollama.invoke` span under `Market_Analyst.run` held `Feedback Digest (market): avg 2.0 from 1 ratings. Notes: 'verify-m4-jdph0wx8kj'.` (`scripts/verify-m4.sh`, second run 82 s). The digest is a callable instruction, so agno re-reads it on every run without an app restart.

Result (2026-12-21, M5): notes now also go to Agno Knowledge (`PgVector` table `ai.feedback_notes`, `nomic-embed-text`), filtered by the run's sector. A market note rated on NVDA (technology) reached 4 Analyst model calls in the next AMD run (also technology), for example the Sentiment Analyst's input held `<references>` with `"sector": "technology", "ticker": "NVDA", "dimension": "market"` and the note. A note moved to another sector reached none (`scripts/verify-m5.sh recall`). Compared with the digest: the digest is per dimension and across all tickers; Recall is per sector and across dimensions. Two lessons from the swap: agno's upsert key hashes name and metadata, not the text (a second note on the same run and dimension deleted the first until each note got a `note_id`), and the sector match depends on the 270M Classifier (it once labelled AMD "communication services").

## Considered Options

- Agno Memory or Knowledge from the start: less code, but the "how does feedback reach the prompt" part would be hidden.
- `LearningMachine` (`agno.learn`): new in v3 and unknown to us. Deferred to optional M8.
