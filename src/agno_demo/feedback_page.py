"""The feedback form: plain HTML, no JavaScript. Every value is HTML-escaped."""

from collections.abc import Mapping, Sequence
from html import escape

from agno_demo.store import StoredEvaluation

NOTE_MAX = 1000
RATINGS = range(1, 6)


def render_form(run_id: str, evaluation: StoredEvaluation) -> str:
    card = evaluation.scorecard
    blocks: list[str] = []
    for d in card.dimensions:
        dim = escape(d.dimension)
        options = '<option value="">skip</option>' + "".join(
            f'<option value="{r}">{r}</option>' for r in RATINGS
        )
        blocks.append(
            "<fieldset>"
            f"<legend>{dim}: {d.score}/5</legend>"
            f"<p>{escape(d.rationale)}</p>"
            f'<label>Your rating <select name="rating_{dim}">{options}</select></label><br>'
            f'<label>Note <textarea name="note_{dim}" maxlength="{NOTE_MAX}"></textarea></label>'
            "</fieldset>"
        )
    rid = escape(run_id)
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>Feedback {escape(card.ticker)}</title></head><body>"
        f"<h1>{escape(card.ticker)}: {escape(card.verdict)} "
        f"(confidence {card.confidence:.1f})</h1>"
        f"<p>Run {rid}. Members called: {escape(', '.join(evaluation.members_called))}</p>"
        f'<form method="post" action="/feedback/{rid}">'
        + "".join(blocks)
        + '<button type="submit">Save feedback</button></form>'
        "<p>Learning demo, not financial advice.</p></body></html>"
    )


def parse_feedback(
    form: Mapping[str, str], dimensions: Sequence[str]
) -> dict[str, tuple[int, str]]:
    """dimension → (rating, note). Empty ratings are skipped. Raises ValueError on bad input."""
    for key in form:
        prefix, _, dim = key.partition("_")
        if prefix in ("rating", "note") and dim not in dimensions:
            raise ValueError(f"unknown dimension {dim!r}")
    parsed: dict[str, tuple[int, str]] = {}
    for dim in dimensions:
        raw = form.get(f"rating_{dim}", "").strip()
        if not raw:
            continue
        if not raw.isdigit() or int(raw) not in RATINGS:
            raise ValueError(f"rating for {dim} must be 1-5, got {raw[:20]!r}")
        note = form.get(f"note_{dim}", "").strip()[:NOTE_MAX]
        parsed[dim] = (int(raw), note)
    return parsed
