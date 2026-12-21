from pathlib import Path

import pytest
from sqlalchemy import create_engine

from agno_demo.digest import FeedbackDigest, format_digest
from agno_demo.store import EvaluationStore
from tests.fakes import fake_scorecard


@pytest.fixture
def store(tmp_path: Path) -> EvaluationStore:
    s = EvaluationStore(create_engine(f"sqlite:///{tmp_path / 'store.db'}"))
    s.create_tables()
    return s


def test_save_and_get_evaluation(store: EvaluationStore) -> None:
    card = fake_scorecard("NVDA")
    store.save_evaluation("run-1", card, ["Market Analyst"], "eval-NVDA-1")
    stored = store.get_evaluation("run-1")
    assert stored is not None
    assert stored.run_id == "run-1"
    assert stored.scorecard == card
    assert stored.members_called == ["Market Analyst"]
    assert store.get_evaluation("missing") is None


def test_add_feedback_copies_ticker_and_sector(store: EvaluationStore) -> None:
    store.save_evaluation("run-1", fake_scorecard("NVDA"), [], "s")
    assert store.add_feedback("run-1", {"market": (2, "too short")}) == 1
    rows = store.feedback_rows("run-1")
    assert [(r.ticker, r.sector, r.dimension, r.rating, r.note) for r in rows] == [
        ("NVDA", "technology", "market", 2, "too short")
    ]


def test_add_feedback_unknown_run_raises(store: EvaluationStore) -> None:
    with pytest.raises(KeyError):
        store.add_feedback("missing", {"market": (2, "")})
    assert store.digest("market").count == 0


def test_digest_average_and_latest_notes(store: EvaluationStore) -> None:
    store.save_evaluation("run-1", fake_scorecard("NVDA"), [], "s1")
    store.save_evaluation("run-2", fake_scorecard("NVDA"), [], "s2")
    for i, rating in enumerate([2, 3, 4, 2, 3, 4], start=1):
        store.add_feedback("run-1" if i <= 3 else "run-2", {"market": (rating, f"n{i}")})
    store.add_feedback("run-2", {"news": (5, "")})
    digest = store.digest("market")
    assert digest.count == 6
    assert digest.average == 3.0
    assert digest.notes == ["n6", "n5", "n4", "n3", "n2"]
    assert store.digest("news").notes == []


def test_digest_empty(store: EvaluationStore) -> None:
    digest = store.digest("news")
    assert digest.count == 0
    assert digest.average is None
    assert format_digest(digest) == "Feedback Digest (news): no feedback yet."


def test_digest_cuts_long_notes() -> None:
    text = format_digest(FeedbackDigest("market", 1, 2.0, ["x" * 5000]))
    assert len(text) < 300


def test_format_digest_example() -> None:
    digest = FeedbackDigest("market", 4, 2.8, ["only the last week matters for small caps"])
    assert format_digest(digest) == (
        "Feedback Digest (market): avg 2.8 from 4 ratings. "
        "Notes: 'only the last week matters for small caps'."
    )


def test_format_digest_flattens_newlines() -> None:
    text = format_digest(FeedbackDigest("market", 1, 2.0, ["line one\nline two"]))
    assert "\n" not in text
