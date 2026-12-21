from typing import Protocol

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


class RecordingKnowledge(RecallKnowledge):
    def __init__(self) -> None:
        super().__init__()
        self.inserted: list[tuple[str, dict[str, str]]] = []

    def add_note_text(self, text: str, metadata: dict[str, str]) -> None:
        self.inserted.append((text, metadata))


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
    knowledge = RecordingKnowledge()
    KnowledgeNoteIndex(knowledge).add_note(
        run_id="run-1", ticker="NVDA", sector="technology", dimension="market", note="too short"
    )
    [(text, metadata)] = knowledge.inserted
    assert text == "market note on NVDA: too short"
    assert {k: v for k, v in metadata.items() if k != "note_id"} == {
        "sector": "technology",
        "dimension": "market",
        "ticker": "NVDA",
        "run_id": "run-1",
    }


def test_same_run_notes_stay_apart() -> None:
    # agno's upsert hashes name + metadata, not the text: two notes on one run and
    # dimension had the same hash, and the second deleted the first (seen live).
    knowledge = RecordingKnowledge()
    index = KnowledgeNoteIndex(knowledge)
    for note in ["first", "second"]:
        index.add_note(
            run_id="run-1", ticker="NVDA", sector="technology", dimension="market", note=note
        )
    first, second = (metadata for _, metadata in knowledge.inserted)
    assert first["note_id"] and first["note_id"] != second["note_id"]
