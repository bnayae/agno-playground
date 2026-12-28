"""An evaluation uses its Analysts, and waits for a person before it is saved."""

from tests.wiring.conftest import Client, Sql
from tests.wiring.fake_ollama import FakeOllama
from tests.wiring.steps import evaluate, review


def test_saved_only_after_approval(client: Client, ollama: FakeOllama, sql: Sql) -> None:
    app = client("digest")
    run = evaluate(app, "NVDA")
    saved = f"select count(*) from public.evaluations where run_id = '{run.run_id}'"

    assert run.members_called == ["News Analyst", "Market Analyst", "Peer Analyst"]
    assert [d.dimension for d in run.scorecard.dimensions] == ["news", "market", "peer"]
    (writer_prompt,) = ollama.prompts("writer")
    assert "The market analysis is ready." in writer_prompt

    assert run.status == "paused"
    assert app.get(run.review_url).status_code == 200
    assert sql(saved) == [(0,)]

    assert review(app, run.run_id, "approve") == 200
    assert sql(saved) == [(1,)]

    assert review(app, run.run_id, "approve") == 409
    assert sql(saved) == [(1,)]
