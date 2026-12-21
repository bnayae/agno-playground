"""The review page (M6): approve or reject an Evaluation Run before it is saved.

Plain HTML, no JavaScript. Every value is HTML-escaped.
"""

from html import escape

from agno_demo.workflow import EvaluateStep, Outcome

_HEAD = "<!doctype html><html><head><meta charset='utf-8'>"
_FOOT = "<p>Learning demo, not financial advice.</p></body></html>"


def render_review(run_id: str, step: EvaluateStep) -> str:
    card = step.scorecard
    rows = "".join(
        f"<li>{escape(d.dimension)}: {d.score}/5. {escape(d.rationale)}</li>"
        for d in card.dimensions
    )
    rid = escape(run_id)
    return (
        f"{_HEAD}<title>Review {escape(card.ticker)}</title></head><body>"
        f"<h1>{escape(card.ticker)}: {escape(card.verdict)} "
        f"(confidence {card.confidence:.1f})</h1>"
        f"<p>Run {rid}. Members called: {escape(', '.join(step.members_called))}</p>"
        f"<ul>{rows}</ul>"
        "<p>Save this evaluation? Only saved evaluations can be rated.</p>"
        f'<form method="post" action="/review/{rid}">'
        '<button type="submit" name="decision" value="approve">Approve</button> '
        '<button type="submit" name="decision" value="reject">Reject</button>'
        f"</form>{_FOOT}"
    )


def render_review_done(run_id: str, outcome: Outcome) -> str:
    rid = escape(run_id)
    if outcome == "saved":
        text = f'Saved. <a href="/feedback/{rid}">Rate this evaluation</a>.'
    else:
        text = "Discarded: not saved."
    return f"{_HEAD}<title>Review</title></head><body><p>{text}</p>{_FOOT}"
