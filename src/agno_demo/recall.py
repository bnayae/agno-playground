"""Recall: feedback notes in Agno Knowledge (PgVector), found by sector (M5, ADR 0004).

Each note is one vector row with {sector, dimension, ticker, run_id} metadata. Every Analyst
gets the same Knowledge with add_knowledge_to_context, and the workflow passes the run's
sector as knowledge_filters to Team.run; agno hands that filter to each member.
"""

from typing import Protocol
from uuid import uuid4

from agno.knowledge.embedder.ollama import OllamaEmbedder
from agno.knowledge.knowledge import Knowledge
from agno.vectordb.pgvector import PgVector

from agno_demo.config import Settings

EMBED_DIMENSIONS = 768  # nomic-embed-text
NOTES_TABLE = "feedback_notes"
RECALL_RESULTS = 3


def note_text(dimension: str, ticker: str, note: str) -> str:
    return f"{dimension} note on {ticker}: {note}"


class RecallKnowledge(Knowledge):
    """Knowledge for feedback notes.

    A failed search does not end an Analyst run: agno's Knowledge.search logs the error
    and returns no documents (pinned by test_recall_survives_search_error).
    """

    def add_note_text(self, text: str, metadata: dict[str, str]) -> None:
        # Through a typed view: agno's insert overloads include an untyped one.
        _typed_insert(self).insert(text_content=text, metadata=dict(metadata), upsert=True)


class _NoteInserter(Protocol):
    def insert(
        self,
        *,
        text_content: str | None = None,
        metadata: dict[str, str] | None = None,
        upsert: bool = True,
    ) -> None: ...


def _typed_insert(knowledge: _NoteInserter) -> _NoteInserter:
    return knowledge


def recall_vector_db(settings: Settings) -> PgVector:
    """The notes table. Building it does not connect; Knowledge creates the table."""
    return PgVector(
        table_name=NOTES_TABLE,
        schema="ai",
        db_url=settings.db_url,
        embedder=OllamaEmbedder(
            id=settings.embed_model, dimensions=EMBED_DIMENSIONS, host=settings.ollama_host
        ),
    )


def build_recall(settings: Settings, vector_db: object | None = None) -> RecallKnowledge:
    """Connects to Postgres: agno's Knowledge creates the table when it is missing."""
    # No contents_db: with one, agno validates filter keys and may search without a filter.
    return RecallKnowledge(
        vector_db=recall_vector_db(settings) if vector_db is None else vector_db,
        max_results=RECALL_RESULTS,
        contents_db=None,
    )


class NoteIndex(Protocol):
    def add_note(
        self, *, run_id: str, ticker: str, sector: str, dimension: str, note: str
    ) -> None: ...


class KnowledgeNoteIndex:
    def __init__(self, knowledge: RecallKnowledge) -> None:
        self.knowledge = knowledge

    def add_note(self, *, run_id: str, ticker: str, sector: str, dimension: str, note: str) -> None:
        self.knowledge.add_note_text(
            note_text(dimension, ticker, note),
            {
                "sector": sector,
                "dimension": dimension,
                "ticker": ticker,
                "run_id": run_id,
                # agno's upsert key hashes name + metadata, not the text: without a unique
                # id a second note on the same run and dimension deleted the first.
                "note_id": uuid4().hex,
            },
        )
