import asyncio
from typing import Protocol

import pytest
from agno.knowledge.document.base import Document
from agno.knowledge.embedder.ollama import OllamaEmbedder

from agno_demo.config import Settings
from agno_demo.recall import (
    EMBED_DIMENSIONS,
    NOTES_TABLE,
    RECALL_RESULTS,
    KnowledgeNoteIndex,
    RecallKnowledge,
    build_recall,
    note_text,
    recall_vector_db,
)
from tests.fakes import FakeVectorDb


class BrokenVectorDb:
    """The vector search fails, as when Ollama or Postgres is down."""

    def exists(self) -> bool:
        return True

    def search(self, query: str, limit: int = 5, filters: object = None) -> list[Document]:
        raise RuntimeError("embedder down")


class _Retriever(Protocol):
    """Typed view: agno's retrieve has untyped **kwargs."""

    def retrieve(
        self, query: str, *, filters: dict[str, object] | None = None
    ) -> list[Document]: ...


def _retriever(knowledge: _Retriever) -> _Retriever:
    return knowledge


class _AsyncRetriever(Protocol):
    async def aretrieve(
        self, query: str, *, filters: dict[str, object] | None = None
    ) -> list[Document]: ...


def _async_retriever(knowledge: _AsyncRetriever) -> _AsyncRetriever:
    return knowledge


def _index(vector_db: FakeVectorDb) -> KnowledgeNoteIndex:
    return KnowledgeNoteIndex(build_recall(Settings.from_env({}), vector_db=vector_db))


def _add(index: KnowledgeNoteIndex, note: str = "too short") -> None:
    index.add_note(
        run_id="run-1", ticker="NVDA", sector="technology", dimension="market", note=note
    )


def test_recall_survives_search_error() -> None:
    # Guards agno behaviour we rely on: a down embedder or database gives no notes,
    # and the Analyst run goes on (agno 3.3.4 Knowledge.search logs and returns []).
    knowledge = _retriever(RecallKnowledge(vector_db=BrokenVectorDb()))
    assert knowledge.retrieve(query="price trend", filters={"sector": "technology"}) == []


def test_note_text() -> None:
    assert note_text("market", "NVDA", "too short") == "market note on NVDA: too short"


def test_build_recall_settings() -> None:
    knowledge = build_recall(Settings.from_env({}), vector_db=BrokenVectorDb())
    assert knowledge.max_results == RECALL_RESULTS == 3
    assert knowledge.contents_db is None  # agno keeps our filter only without a contents db


def test_recall_vector_db_settings() -> None:
    vector_db = recall_vector_db(Settings.from_env({"EMBED_MODEL": "nomic-embed-text"}))
    assert (
        (vector_db.table_name, vector_db.schema) == (NOTES_TABLE, "ai") == ("feedback_notes", "ai")
    )
    assert isinstance(vector_db.embedder, OllamaEmbedder)
    assert (vector_db.embedder.id, vector_db.embedder.dimensions) == ("nomic-embed-text", 768)
    assert EMBED_DIMENSIONS == 768


def test_note_index_metadata() -> None:
    vector_db = FakeVectorDb()
    _add(_index(vector_db))
    [(content_hash, [document])] = vector_db.writes
    assert document.content == "market note on NVDA: too short"
    assert document.meta_data["note_id"] == content_hash
    assert {k: v for k, v in document.meta_data.items() if k != "note_id"} == {
        "sector": "technology",
        "dimension": "market",
        "ticker": "NVDA",
        "run_id": "run-1",
    }


def test_same_run_notes_stay_apart() -> None:
    # agno's upsert key hashed name + metadata, not the text: two notes on one run and
    # dimension had the same key, and the second deleted the first (seen live).
    vector_db = FakeVectorDb()
    index = _index(vector_db)
    _add(index, "first")
    _add(index, "second")
    first, second = (content_hash for content_hash, _ in vector_db.writes)
    assert first and first != second


def test_note_index_reports_write_failure() -> None:
    # agno's Knowledge.insert logs a failed vector write and returns: the feedback page
    # then said "indexed" for a lost note. The index must raise instead.
    with pytest.raises(RuntimeError, match="embedder down"):
        _add(_index(FakeVectorDb(fail_writes=True)))


def test_no_recall_without_sector_filter() -> None:
    # A chat run passes no knowledge_filters: notes from every sector must not leak in.
    vector_db = FakeVectorDb()
    knowledge = build_recall(Settings.from_env({}), vector_db=vector_db)
    assert _retriever(knowledge).retrieve(query="price trend") == []
    assert asyncio.run(_async_retriever(knowledge).aretrieve(query="price trend")) == []
    assert vector_db.searches == []


def test_recall_searches_with_sector_filter() -> None:
    vector_db = FakeVectorDb()
    knowledge = build_recall(Settings.from_env({}), vector_db=vector_db)
    _retriever(knowledge).retrieve(query="price trend", filters={"sector": "technology"})
    asyncio.run(
        _async_retriever(knowledge).aretrieve(query="price trend", filters={"sector": "technology"})
    )
    assert vector_db.searches == [{"sector": "technology"}, {"sector": "technology"}]
