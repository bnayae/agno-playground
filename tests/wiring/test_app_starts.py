"""The real app starts on the fake Ollama and on a new Postgres database."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from agno_demo.config import FeedbackMode


def test_app_starts(
    client: Callable[[FeedbackMode], TestClient],
    sql: Callable[[str], list[tuple[object, ...]]],
) -> None:
    assert client("digest").get("/health").status_code == 200
    assert sql("select to_regclass('public.evaluations') is not null") == [(True,)]
