"""An evaluation waits for a person before it is saved."""

from tests.wiring.conftest import Client, Sql
from tests.wiring.steps import evaluate, review


def test_saved_only_after_approval(client: Client, sql: Sql) -> None:
    app = client("digest")
    run = evaluate(app, "NVDA")
    saved = f"select count(*) from public.evaluations where run_id = '{run.run_id}'"

    assert run.status == "paused"
    assert app.get(run.review_url).status_code == 200
    assert sql(saved) == [(0,)]

    assert review(app, run.run_id, "approve") == 200
    assert sql(saved) == [(1,)]

    assert review(app, run.run_id, "approve") == 409
    assert sql(saved) == [(1,)]
