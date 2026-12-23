"""Process entry point for uvicorn: `uvicorn agno_demo.main:app`."""

import os

from agno.db.postgres import PostgresDb
from sqlalchemy import create_engine

from agno_demo.app import build_app
from agno_demo.config import Settings
from agno_demo.learning import (
    AllNotes,
    LearningNoteIndex,
    build_learnings,
    learning_rows,
    learnings_store,
)
from agno_demo.recall import KnowledgeNoteIndex, build_recall
from agno_demo.store import EvaluationStore
from agno_demo.tracing import install_tracing, otlp_exporter

settings = Settings.from_env(os.environ)
db = PostgresDb(db_url=settings.db_url)
# Must run before AgentOS(tracing=True), whose own setup_tracing call then does nothing.
install_tracing(db, otlp_exporter(settings.otlp_endpoint))
# Our own tables (evaluations, feedback) next to agno's; pre-ping survives Postgres restarts.
store = EvaluationStore(create_engine(settings.db_url, pool_pre_ping=True))
store.create_tables()
# Recall (M5): feedback notes as vectors in ai.feedback_notes; creates the table if missing.
recall = build_recall(settings)
# Learnings (M8): every note also becomes a learning in ai.feedback_learnings (both modes);
# FEEDBACK_MODE decides whether the Analysts read learnings or digests. The writer store's
# own namespace is unused: each save passes the note's dimension.
learnings = build_learnings(settings)
notes = AllNotes(
    {
        "recall": KnowledgeNoteIndex(recall),
        "learnings": LearningNoteIndex(
            learnings_store(learnings, "global"), learning_rows(learnings)
        ),
    }
)
app = build_app(settings, db, store=store, notes=notes, knowledge=recall, learnings=learnings)
