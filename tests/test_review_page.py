from agno_demo.review_page import render_review, render_review_done
from agno_demo.scorecard import DimensionScore
from agno_demo.workflow import EvaluateStep
from tests.fakes import fake_scorecard


def _step(rationale: str = "steady trend") -> EvaluateStep:
    card = fake_scorecard("NVDA")
    card = card.model_copy(
        update={"dimensions": [DimensionScore(dimension="market", score=4, rationale=rationale)]}
    )
    return EvaluateStep(
        run_id="run-1",
        scorecard=card,
        members_called=["Market Analyst"],
        team_run_id=None,
        team_session_id="s",
    )


def test_review_page_shows_scorecard_and_buttons() -> None:
    page = render_review("run-1", _step())
    assert "NVDA" in page and "steady trend" in page and "market: 4/5" in page
    assert '<form method="post" action="/review/run-1">' in page
    assert '<button type="submit" name="decision" value="approve">Approve</button>' in page
    assert '<button type="submit" name="decision" value="reject">Reject</button>' in page


def test_review_page_escapes() -> None:
    page = render_review("run-<1>", _step("<script>alert(1)</script>"))
    assert "<script>" not in page
    assert "&lt;script&gt;" in page
    assert "run-&lt;1&gt;" in page


def test_review_done_saved_links_feedback() -> None:
    page = render_review_done("run-1", "saved")
    assert 'Saved. <a href="/feedback/run-1">Rate this evaluation</a>.' in page


def test_review_done_rejected() -> None:
    assert "Discarded: not saved." in render_review_done("run-1", "rejected")
