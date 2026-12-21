"""Recall: feedback notes in Agno Knowledge (PgVector), found by sector (M5, ADR 0004).

Each note is one vector row with {sector, dimension, ticker, run_id} metadata. Every Analyst
gets the same Knowledge with add_knowledge_to_context, and the workflow passes the run's
sector as knowledge_filters to Team.run; agno hands that filter to each member.
"""

from typing import Protocol
from uuid import uuid4

from agno.filters import FilterExpr
from agno.knowledge.document.base import Document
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

    def add_note_text(self, note_id: str, text: str, metadata: dict[str, str]) -> None:
        """Writes one note row; raises when the embedder or Postgres fails.

        Not Knowledge.insert: it logs a failed vector write and returns, so the feedback
        page would say "indexed" for a lost note. note_id is the row's content hash, so
        notes on the same run and dimension do not replace each other.
        """
        if self.vector_db is None:
            raise RuntimeError("recall has no vector database")
        _writer(self.vector_db).upsert(
            note_id, [Document(content=text, meta_data=dict(metadata), name=note_id)]
        )

    # No sector filter (a chat run): no notes, so notes from other sectors never leak in.
    def retrieve(
        self,
        query: str,
        max_results: int | None = None,
        filters: dict[str, object] | list[FilterExpr] | None = None,
        user_id: str | None = None,
        run_response: object | None = None,
        **kwargs: object,
    ) -> list[Document]:
        if not filters:
            return []
        return _base(super()).retrieve(query, max_results, filters, user_id, run_response, **kwargs)

    async def aretrieve(
        self,
        query: str,
        max_results: int | None = None,
        filters: dict[str, object] | list[FilterExpr] | None = None,
        user_id: str | None = None,
        run_response: object | None = None,
        **kwargs: object,
    ) -> list[Document]:
        if not filters:
            return []
        return await _base(super()).aretrieve(
            query, max_results, filters, user_id, run_response, **kwargs
        )


class _Retrieval(Protocol):
    """Typed view of agno's Knowledge.retrieve/aretrieve (their **kwargs are untyped)."""

    def retrieve(
        self,
        query: str,
        max_results: int | None = None,
        filters: dict[str, object] | list[FilterExpr] | None = None,
        user_id: str | None = None,
        run_response: object | None = None,
        **kwargs: object,
    ) -> list[Document]: ...

    async def aretrieve(
        self,
        query: str,
        max_results: int | None = None,
        filters: dict[str, object] | list[FilterExpr] | None = None,
        user_id: str | None = None,
        run_response: object | None = None,
        **kwargs: object,
    ) -> list[Document]: ...


def _base(knowledge: _Retrieval) -> _Retrieval:
    return knowledge


class _NoteWriter(Protocol):
    """Typed view of agno's VectorDb.upsert (Knowledge.vector_db is typed Any)."""

    def upsert(self, content_hash: str, documents: list[Document]) -> None: ...


def _writer(vector_db: _NoteWriter) -> _NoteWriter:
    return vector_db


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
        note_id = uuid4().hex
        self.knowledge.add_note_text(
            note_id,
            note_text(dimension, ticker, note),
            {
                "sector": sector,
                "dimension": dimension,
                "ticker": ticker,
                "run_id": run_id,
                "note_id": note_id,
            },
        )
