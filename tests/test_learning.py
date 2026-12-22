import pytest
from agno.knowledge.knowledge import Knowledge
from agno.learn import LearningMode

from agno_demo.learning import (
    AllNotes,
    LearningNoteIndex,
    LearningNotSaved,
    RecallOnlyLearnings,
    feedback_learning,
    learning_text,
    learnings_store,
)


class _FakeWriter:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.saves: list[dict[str, object]] = []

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
    ) -> bool:
        self.saves.append(
            {
                "title": title,
                "learning": learning,
                "context": context,
                "tags": tags,
                "ns": namespace,
            }
        )
        return self.ok


class _Recorder:
    def __init__(self) -> None:
        self.notes: list[str] = []

    def add_note(self, *, run_id: str, ticker: str, sector: str, dimension: str, note: str) -> None:
        self.notes.append(note)


class _FailIndex:
    def add_note(self, *, run_id: str, ticker: str, sector: str, dimension: str, note: str) -> None:
        raise RuntimeError("embedder down")


def _add(index: LearningNoteIndex | AllNotes, note: str = "check volume") -> None:
    index.add_note(run_id="r1", ticker="NVDA", sector="technology", dimension="market", note=note)


def test_recall_only_store_has_no_guidance_or_tools() -> None:
    store = learnings_store(Knowledge(vector_db=None), "market")
    assert store.instructions() == ""
    assert store.config.mode == LearningMode.AGENTIC
    assert store.config.enable_agent_tools is False
    assert store.config.namespace == "market"


def test_feedback_learning_none_without_knowledge() -> None:
    assert feedback_learning(None, "market") is None


def test_feedback_learning_uses_dimension_namespace() -> None:
    machine = feedback_learning(Knowledge(vector_db=None), "risk")
    assert machine is not None
    store = machine.learned_knowledge
    assert isinstance(store, RecallOnlyLearnings)
    assert store.config.namespace == "risk"


def test_learning_note_index_saves_one_learning() -> None:
    writer = _FakeWriter()
    _add(LearningNoteIndex(writer))
    [save] = writer.saves
    assert save["ns"] == "market"
    assert save["tags"] == ["market", "technology"]
    assert save["learning"] == learning_text("market", "NVDA", "check volume")
    assert str(save["title"]).startswith("market feedback on NVDA (")
    assert save["context"] == "run r1, sector technology"


def test_learning_titles_are_unique() -> None:
    writer = _FakeWriter()
    index = LearningNoteIndex(writer)
    _add(index)
    _add(index)
    assert writer.saves[0]["title"] != writer.saves[1]["title"]


def test_learning_not_saved_raises() -> None:
    with pytest.raises(LearningNotSaved, match="learning for market on run r1 not saved"):
        _add(LearningNoteIndex(_FakeWriter(ok=False)))


def test_all_notes_tries_every_index() -> None:
    recorder = _Recorder()
    with pytest.raises(RuntimeError, match="embedder down"):
        _add(AllNotes([_FailIndex(), recorder]))
    assert recorder.notes == ["check volume"]
