import pytest

from agno_demo.feedback_page import NOTE_MAX, parse_feedback, render_form
from agno_demo.scorecard import DimensionScore
from agno_demo.store import StoredEvaluation
from tests.fakes import fake_scorecard

DIMS = ["news", "market"]


def test_render_form_escapes() -> None:
    card = fake_scorecard("NVDA")
    card = card.model_copy(
        update={
            "dimensions": [
                DimensionScore(dimension="market", score=2, rationale="<script>alert(1)</script>")
            ]
        }
    )
    html = render_form("run-<1>", StoredEvaluation("run-<1>", card, []))
    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert 'name="rating_market"' in html
    assert 'name="note_market"' in html
    assert "run-&lt;1&gt;" in html


def test_parse_feedback_valid() -> None:
    form = {
        "rating_market": "2",
        "note_market": "  too short  ",
        "rating_news": "",
        "note_news": "",
    }
    assert parse_feedback(form, DIMS) == {"market": (2, "too short")}


@pytest.mark.parametrize("bad", ["0", "6", "abc", "2.5"])
def test_parse_feedback_rejects_bad_rating(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_feedback({"rating_market": bad}, DIMS)


def test_parse_feedback_rejects_unknown_dimension() -> None:
    with pytest.raises(ValueError):
        parse_feedback({"rating_peer": "3"}, DIMS)


def test_parse_feedback_cuts_note() -> None:
    parsed = parse_feedback({"rating_market": "4", "note_market": "x" * 5000}, DIMS)
    assert len(parsed["market"][1]) == NOTE_MAX


def test_parse_feedback_note_without_rating_is_skipped() -> None:
    assert parse_feedback({"rating_market": "", "note_market": "hi"}, DIMS) == {}
