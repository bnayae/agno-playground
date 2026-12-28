"""The steps of a user that several wiring tests share, through the HTTP routes of the app."""

import re
from uuid import uuid4

from fastapi.testclient import TestClient

from agno_demo.app import EvaluationResponse

_REFERENCES = re.compile(r"<references>(.*?)</references>", re.DOTALL)


def random_word() -> str:
    """Each test has its own words in its notes, so it never finds the note of another test."""
    return f"word{uuid4().hex}"


def evaluate(app: TestClient, ticker: str) -> EvaluationResponse:
    reply = app.post(f"/evaluate/{ticker}")
    assert reply.status_code == 200, reply.text
    return EvaluationResponse.model_validate_json(reply.content)


def review(app: TestClient, run_id: str, decision: str) -> int:
    return app.post(f"/review/{run_id}", data={"decision": decision}).status_code


def evaluate_and_approve(app: TestClient, ticker: str) -> str:
    """The id of a saved run."""
    run_id = evaluate(app, ticker).run_id
    assert review(app, run_id, "approve") == 200
    return run_id


def rate_market(app: TestClient, run_id: str, note: str) -> None:
    reply = app.post(f"/feedback/{run_id}", data={"rating_market": "2", "note_market": note})
    assert reply.status_code == 200, reply.text
    # The page also gives 200 when a note is saved but not indexed.
    assert "Recall: 1 notes indexed." in reply.text


def references(prompt: str) -> str:
    """The notes that recall put into a prompt."""
    return "\n".join(_REFERENCES.findall(prompt))
