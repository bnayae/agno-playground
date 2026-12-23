"""Feedback as agno learnings (M8): the LearningMachine alternative to the Feedback Digest.

Every feedback note is saved as a learning, namespace = its dimension. In
FEEDBACK_MODE=learning each Analyst gets a recall-only LearningMachine: agno searches its
dimension's learnings with the run's task text and puts the matches in the system
message as <relevant_learnings>. No extraction (LearningMode.ALWAYS invented learnings and
cost 130 s per run in the M8 spike) and no learning tools.
"""

import logging
from collections.abc import Mapping
from typing import Protocol
from uuid import uuid4

from agno.knowledge.embedder.ollama import OllamaEmbedder
from agno.knowledge.knowledge import Knowledge
from agno.learn import LearnedKnowledgeConfig, LearningMachine, LearningMode
from agno.learn.stores import LearnedKnowledgeStore
from agno.vectordb.pgvector import PgVector

from agno_demo.config import Settings
from agno_demo.recall import EMBED_DIMENSIONS, NoteIndex

LEARNINGS_TABLE = "feedback_learnings"

_log = logging.getLogger(__name__)


class RecallOnlyLearnings(LearnedKnowledgeStore):
    """AGENTIC mode without tools: recall only.

    AGENTIC's default guidance tells the model to call search_learnings and
    save_learning, which this Analyst does not have, so the guidance is empty.
    """

    def instructions(self) -> str:
        return ""


def learnings_store(knowledge: Knowledge, dimension: str) -> RecallOnlyLearnings:
    return RecallOnlyLearnings(
        config=LearnedKnowledgeConfig(
            knowledge=knowledge,
            mode=LearningMode.AGENTIC,
            enable_agent_tools=False,
            namespace=dimension,
        )
    )


def feedback_learning(knowledge: Knowledge | None, dimension: str) -> LearningMachine | None:
    """One machine per Analyst: agno sets its db, model and knowledge from the Agent."""
    if knowledge is None:
        return None
    return LearningMachine(learned_knowledge=learnings_store(knowledge, dimension))


def learning_title(dimension: str, ticker: str, note_id: str) -> str:
    # agno skips a save whose title exists (and still returns True): the id keeps each note.
    return f"{dimension} feedback on {ticker} ({note_id})"


def learning_text(dimension: str, ticker: str, note: str) -> str:
    return f"A reviewer's note on the {dimension} analysis of {ticker}: {note}"


class LearningWriter(Protocol):
    """The part of agno's LearnedKnowledgeStore that saves a learning."""

    def save(
        self,
        title: str,
        learning: str,
        context: str | None = None,
        tags: list[str] | None = None,
        user_id: str | None = None,
        agent_id: str | None = None,
        team_id: str | None = None,
        namespace: str | None = None,
    ) -> bool: ...


class SavedNames(Protocol):
    """The part of agno's VectorDb that says whether a row with this name exists."""

    def name_exists(self, name: str) -> bool: ...


class LearningNotSaved(Exception):
    """No learning row after save: agno logs the cause and does not raise."""


class LearningNoteIndex:
    """NoteIndex that saves each note as a learning in its dimension's namespace."""

    def __init__(self, writer: LearningWriter, rows: SavedNames) -> None:
        self.writer = writer
        self.rows = rows

    def add_note(self, *, run_id: str, ticker: str, sector: str, dimension: str, note: str) -> None:
        title = learning_title(dimension, ticker, uuid4().hex)
        saved = self.writer.save(
            title=title,
            learning=learning_text(dimension, ticker, note),
            context=f"run {run_id}, sector {sector}",
            tags=[dimension, sector],
            namespace=dimension,
        )
        # save returns True when Knowledge.insert logged a failed vector write (embedder or
        # Postgres down), so only the row proves the note was kept. The title is unique.
        if not saved or not self.rows.name_exists(title):
            raise LearningNotSaved(f"learning for {dimension} on run {run_id} not saved")


class NotesNotIndexed(Exception):
    """One note did not reach every store; stores names the ones that failed."""

    def __init__(self, stores: list[str]) -> None:
        super().__init__(", ".join(stores))
        self.stores = stores


class AllNotes:
    """Every index (by store name) gets every note; one failure does not skip the others."""

    def __init__(self, indexes: Mapping[str, NoteIndex]) -> None:
        self.indexes = dict(indexes)

    def add_note(self, *, run_id: str, ticker: str, sector: str, dimension: str, note: str) -> None:
        failed: list[str] = []
        for name, index in self.indexes.items():
            try:
                index.add_note(
                    run_id=run_id, ticker=ticker, sector=sector, dimension=dimension, note=note
                )
            except Exception:  # tried all, then raised below with the store names
                _log.warning("%s indexing failed for run %s", name, run_id, exc_info=True)
                failed.append(name)
        if failed:
            raise NotesNotIndexed(failed)


def learning_rows(knowledge: Knowledge) -> SavedNames:
    if knowledge.vector_db is None:
        raise RuntimeError("learnings have no vector database")
    return knowledge.vector_db


def build_learnings(settings: Settings) -> Knowledge:
    """The learnings table. Building it does not connect; Knowledge creates the table."""
    return Knowledge(
        vector_db=PgVector(
            table_name=LEARNINGS_TABLE,
            schema="ai",
            db_url=settings.db_url,
            embedder=OllamaEmbedder(
                id=settings.embed_model, dimensions=EMBED_DIMENSIONS, host=settings.ollama_host
            ),
        ),
        contents_db=None,
    )
