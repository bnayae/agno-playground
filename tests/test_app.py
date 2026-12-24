from pathlib import Path

import pytest
from agno.db.base import BaseDb
from agno.db.sqlite import SqliteDb
from agno.knowledge.knowledge import Knowledge
from agno.team import Team
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

import agno_demo.app as app_module
from agno_demo.app import build_app
from agno_demo.config import Settings
from agno_demo.digest import DigestSource
from agno_demo.learning import AllNotes
from agno_demo.profile import CompanyInfo
from agno_demo.recall import KnowledgeNoteIndex, NoteIndex, build_recall
from agno_demo.runner import TeamResult, TeamRunError
from agno_demo.scorecard import DimensionScore, ScorecardError
from agno_demo.store import EvaluationStore
from agno_demo.team import build_team
from tests.fakes import (
    FakeDecisionModel,
    FakeFetch,
    FakeNoteIndex,
    FakeTeamRunner,
    FakeVectorDb,
    FakeWriter,
    fake_scorecard,
)


def _store(tmp_path: Path) -> EvaluationStore:
    store = EvaluationStore(create_engine(f"sqlite:///{tmp_path / 'store.db'}"))
    store.create_tables()
    return store


def _client(
    tmp_path: Path,
    model: FakeDecisionModel | None = None,
    fetch: FakeFetch | None = None,
    runner: FakeTeamRunner | None = None,
    writer: FakeWriter | None = None,
    store: EvaluationStore | None = None,
    notes: NoteIndex | None = None,
    learnings: Knowledge | None = None,
) -> TestClient:
    db = SqliteDb(db_file=str(tmp_path / "app.db"))
    app = build_app(
        Settings.from_env({}),
        db,
        store=store or _store(tmp_path),
        decision_model=model or FakeDecisionModel(),
        fetch=fetch or FakeFetch(),
        team_runner=runner or FakeTeamRunner(),
        writer=writer or FakeWriter(),
        notes=notes,
        learnings=learnings,
    )
    return TestClient(app)


def test_health(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/health").status_code == 200


def test_agents_lists_market_analyst(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        resp = client.get("/agents")
        assert resp.status_code == 200
        ids = [a["id"] for a in resp.json()]
        assert "market-analyst" in ids
        assert "guarded-analyst" in ids


def test_profile_route_returns_profile(tmp_path: Path) -> None:
    fetch = FakeFetch()
    with _client(tmp_path, fetch=fetch) as client:
        resp = client.get("/profile/ nvda ")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ticker"] == "NVDA" and body["stage"] in {"early", "growth", "mature"}
        assert fetch.calls == ["NVDA"]


def test_profile_route_accepts_exchange_suffix(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        resp = client.get("/profile/0700.hk")
        assert resp.status_code == 200 and resp.json()["ticker"] == "0700.HK"


def test_profile_route_unknown_ticker_404(tmp_path: Path) -> None:
    with _client(tmp_path, fetch=FakeFetch(info=CompanyInfo())) as client:
        assert client.get("/profile/ZZZZQX").status_code == 404


def test_profile_route_rejects_bad_ticker(tmp_path: Path) -> None:
    fetch = FakeFetch()
    with _client(tmp_path, fetch=fetch) as client:
        assert client.get("/profile/;drop").status_code == 422
        assert fetch.calls == []


def test_profile_route_decision_error_502(tmp_path: Path) -> None:
    with _client(tmp_path, model=FakeDecisionModel(fail=True)) as client:
        assert client.get("/profile/NVDA").status_code == 502


def test_profile_route_yahoo_down_503(tmp_path: Path) -> None:
    with _client(tmp_path, fetch=FakeFetch(error=ConnectionError("down"))) as client:
        assert client.get("/profile/NVDA").status_code == 503


def test_telemetry_off_without_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Agno telemetry goes to os-api.agno.com (outside the network). The code alone must
    # turn it off: AgentOS's launch ping ignores AGNO_TELEMETRY.
    monkeypatch.delenv("AGNO_TELEMETRY", raising=False)
    with _client(tmp_path) as client:
        assert client.get("/config").json()["telemetry"]["enabled"] is False


def test_teams_lists_evaluation_team(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        resp = client.get("/teams")
        assert resp.status_code == 200
        assert "evaluation-team" in [t["id"] for t in resp.json()]


def test_evaluate_route_returns_scorecard(tmp_path: Path) -> None:
    runner = FakeTeamRunner()
    store = _store(tmp_path)
    with _client(tmp_path, runner=runner, store=store) as client:
        resp = client.post("/evaluate/ nvda ")
        assert resp.status_code == 200
        body = resp.json()
        assert body["scorecard"]["ticker"] == "NVDA"
        assert body["members_called"] == ["Market Analyst"]
        assert body["team_run_id"] == "run-1"
        assert body["team_session_id"].startswith("eval-NVDA-")
        assert len(runner.calls) == 1


def test_default_team_runner_passes_the_ticker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tickers: list[str | None] = []

    def fake_run_team(
        team: Team,
        prompt: str,
        session_id: str,
        knowledge_filters: dict[str, object] | None = None,
        ticker: str | None = None,
    ) -> TeamResult:
        tickers.append(ticker)
        return TeamResult(content="x", members=[], run_id="run-1", session_id=session_id)

    monkeypatch.setattr(app_module, "run_team", fake_run_team)
    app = build_app(
        Settings.from_env({}),
        SqliteDb(db_file=str(tmp_path / "app.db")),
        store=_store(tmp_path),
        decision_model=FakeDecisionModel(),
        fetch=FakeFetch(),
        writer=FakeWriter(),
    )
    with TestClient(app) as client:
        assert client.post("/evaluate/amd").status_code == 200
    assert tickers == ["AMD"]


def test_evaluate_pauses(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with _client(tmp_path, store=store) as client:
        body = client.post("/evaluate/NVDA").json()
        run_id = body["run_id"]
        assert body["status"] == "paused"
        assert body["review_url"] == f"/review/{run_id}"
        assert body["scorecard"]["ticker"] == "NVDA"
        assert store.get_evaluation(run_id) is None


def _evaluate(client: TestClient) -> str:
    resp = client.post("/evaluate/NVDA")
    assert resp.status_code == 200
    run_id: str = resp.json()["run_id"]
    return run_id


def test_review_page_shows_scorecard(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        run_id = _evaluate(client)
        resp = client.get(f"/review/{run_id}")
        assert resp.status_code == 200
        assert "NVDA" in resp.text and ">Approve</button>" in resp.text
        assert ">Reject</button>" in resp.text


def test_review_approve_saves(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with _client(tmp_path, store=store) as client:
        run_id = _evaluate(client)
        resp = client.post(f"/review/{run_id}", data={"decision": "approve"})
        assert resp.status_code == 200
        assert "Saved." in resp.text
        assert store.get_evaluation(run_id) is not None
        assert client.get(f"/feedback/{run_id}").status_code == 200


def test_review_reject(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with _client(tmp_path, store=store) as client:
        run_id = _evaluate(client)
        resp = client.post(f"/review/{run_id}", data={"decision": "reject"})
        assert resp.status_code == 200
        assert "Discarded: not saved." in resp.text
        assert store.get_evaluation(run_id) is None
        assert client.get(f"/feedback/{run_id}").status_code == 404


def test_review_twice_409(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        run_id = _evaluate(client)
        assert client.post(f"/review/{run_id}", data={"decision": "approve"}).status_code == 200
        again = client.post(f"/review/{run_id}", data={"decision": "approve"})
        assert again.status_code == 409
        assert again.json()["detail"] == f"run {run_id} is not waiting for review"
        assert client.get(f"/review/{run_id}").status_code == 409


def test_review_unknown_404(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/review/no-such-run").status_code == 404
        assert client.post("/review/no-such-run", data={"decision": "approve"}).status_code == 404


def test_review_bad_decision_422(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with _client(tmp_path, store=store) as client:
        run_id = _evaluate(client)
        assert client.post(f"/review/{run_id}", data={"decision": "maybe"}).status_code == 422
        assert client.post(f"/review/{run_id}").status_code == 422
        assert store.get_evaluation(run_id) is None


def test_feedback_before_review_404_hint(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        run_id = _evaluate(client)
        for resp in (
            client.get(f"/feedback/{run_id}"),
            client.post(f"/feedback/{run_id}", data={"rating_market": "2"}),
        ):
            assert resp.status_code == 404
            assert resp.json()["detail"] == (
                f"no saved evaluation {run_id}; review it at /review/{run_id}"
            )


def test_evaluate_route_rejects_bad_ticker(tmp_path: Path) -> None:
    fetch = FakeFetch()
    with _client(tmp_path, fetch=fetch) as client:
        assert client.post("/evaluate/;drop").status_code == 422
        assert fetch.calls == []


def test_evaluate_route_unknown_ticker_404(tmp_path: Path) -> None:
    with _client(tmp_path, fetch=FakeFetch(info=CompanyInfo())) as client:
        resp = client.post("/evaluate/ZZZZ")
        assert resp.status_code == 404
        assert "unknown ticker" in resp.json()["detail"]


@pytest.mark.parametrize(
    ("runner", "writer", "model", "text"),
    [
        (
            FakeTeamRunner(),
            FakeWriter(error=ScorecardError("no dimension scored")),
            None,
            "no dimension scored",
        ),
        (
            FakeTeamRunner(error=TeamRunError("Failed to connect to Ollama")),
            FakeWriter(),
            None,
            "Failed to connect",
        ),
        (FakeTeamRunner(), FakeWriter(), FakeDecisionModel(fail=True), "classifier failed"),
        (FakeTeamRunner(), FakeWriter(error=RuntimeError("boom")), None, "boom"),
    ],
)
def test_evaluate_route_model_errors_502(
    tmp_path: Path,
    runner: FakeTeamRunner,
    writer: FakeWriter,
    model: FakeDecisionModel | None,
    text: str,
) -> None:
    with _client(tmp_path, runner=runner, writer=writer, model=model) as client:
        resp = client.post("/evaluate/NVDA")
        assert resp.status_code == 502
        assert text in resp.json()["detail"]


def test_evaluate_route_yahoo_down_503(tmp_path: Path) -> None:
    runner = FakeTeamRunner()
    fetch = FakeFetch(error=ConnectionError("down"))
    with _client(tmp_path, fetch=fetch, runner=runner) as client:
        assert client.post("/evaluate/NVDA").status_code == 503
        assert runner.calls == []


def _stored(store: EvaluationStore) -> str:
    store.save_evaluation("run-1", fake_scorecard("NVDA"), ["Market Analyst"], "s")
    return "run-1"


def test_feedback_form_shows_scorecard(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with _client(tmp_path, store=store) as client:
        resp = client.get(f"/feedback/{_stored(store)}")
        assert resp.status_code == 200
        assert 'name="rating_market"' in resp.text


def test_feedback_form_404_unknown_run(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        assert client.get("/feedback/missing").status_code == 404
        assert client.post("/feedback/missing", data={"rating_market": "2"}).status_code == 404


def test_feedback_post_saves_and_shows_digest(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with _client(tmp_path, store=store) as client:
        run_id = _stored(store)
        resp = client.post(
            f"/feedback/{run_id}", data={"rating_market": "2", "note_market": "too short"}
        )
        assert resp.status_code == 200
        assert (
            "Feedback Digest (market): avg 2.0 from 1 ratings. Notes: &#x27;too short&#x27;."
            in resp.text
        )
        assert len(store.feedback_rows(run_id)) == 1


@pytest.mark.parametrize(
    "form",
    [{"rating_market": "6"}, {"rating_market": "abc"}, {"rating_peer": "3"}, {"note_market": "x"}],
)
def test_feedback_post_rejects_bad_input(tmp_path: Path, form: dict[str, str]) -> None:
    store = _store(tmp_path)
    with _client(tmp_path, store=store) as client:
        run_id = _stored(store)
        assert client.post(f"/feedback/{run_id}", data=form).status_code == 422
        assert store.feedback_rows(run_id) == []


def _stored_two_dimensions(store: EvaluationStore) -> str:
    card = fake_scorecard("NVDA")
    news = DimensionScore(dimension="news", score=3, rationale="Mixed.")
    store.save_evaluation(
        "run-2", card.model_copy(update={"dimensions": [*card.dimensions, news]}), [], "s"
    )
    return "run-2"


def test_feedback_indexes_notes(tmp_path: Path) -> None:
    store, notes = _store(tmp_path), FakeNoteIndex()
    with _client(tmp_path, store=store, notes=notes) as client:
        run_id = _stored_two_dimensions(store)
        resp = client.post(
            f"/feedback/{run_id}",
            data={"rating_market": "2", "note_market": "  too short  ", "rating_news": "4"},
        )
        assert resp.status_code == 200
        assert "Recall: 1 notes indexed." in resp.text
    # Only rated dimensions with a note; ticker and sector come from the stored Scorecard.
    assert notes.notes == [
        {
            "run_id": run_id,
            "ticker": "NVDA",
            "sector": "technology",
            "dimension": "market",
            "note": "too short",
        }
    ]


def test_feedback_index_failure_still_saves(tmp_path: Path) -> None:
    store = _store(tmp_path)
    notes = FakeNoteIndex(error=RuntimeError("embedder down"))
    with _client(tmp_path, store=store, notes=notes) as client:
        run_id = _stored(store)
        resp = client.post(f"/feedback/{run_id}", data={"rating_market": "2", "note_market": "x"})
        assert resp.status_code == 200
        assert "recall indexing failed" in resp.text
    assert len(store.feedback_rows(run_id)) == 1


def test_feedback_reports_lost_recall_note(tmp_path: Path) -> None:
    # The real index over a vector DB whose write fails: agno's Knowledge.insert hid this,
    # and the page said the note was indexed.
    store = _store(tmp_path)
    knowledge = build_recall(Settings.from_env({}), vector_db=FakeVectorDb(fail_writes=True))
    with _client(tmp_path, store=store, notes=KnowledgeNoteIndex(knowledge)) as client:
        run_id = _stored(store)
        resp = client.post(f"/feedback/{run_id}", data={"rating_market": "2", "note_market": "x"})
        assert resp.status_code == 200
        assert "recall indexing failed" in resp.text
    assert len(store.feedback_rows(run_id)) == 1


def test_feedback_failed_note_does_not_stop_the_others(tmp_path: Path) -> None:
    store = _store(tmp_path)
    learnings = FakeNoteIndex(error=RuntimeError("embedder down"), fail_dimension="market")
    notes = AllNotes({"recall": FakeNoteIndex(), "learnings": learnings})
    with _client(tmp_path, store=store, notes=notes) as client:
        run_id = _stored_two_dimensions(store)
        resp = client.post(
            f"/feedback/{run_id}",
            data={
                "rating_market": "2",
                "note_market": "a",
                "rating_news": "4",
                "note_news": "b",
            },
        )
        assert resp.status_code == 200
        assert "recall indexing failed for 1 of 2 notes (learnings)" in resp.text
    assert [n["dimension"] for n in learnings.notes] == ["news"]


# OS_SECURITY_KEY (M6 lesson, ADR 0007): off by default; when set, AgentOS guards our routes.
KEY = "test-key-not-a-secret"
BEARER = {"Authorization": f"Bearer {KEY}"}


def test_health_open_with_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OS_SECURITY_KEY", KEY)
    with _client(tmp_path) as client:
        assert client.get("/health").status_code == 200


def test_routes_need_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OS_SECURITY_KEY", KEY)
    with _client(tmp_path) as client:
        assert client.get("/profile/NVDA").status_code == 401
        assert client.post("/evaluate/NVDA").status_code == 401
        assert client.get("/agents").status_code == 401
        assert client.get("/profile/NVDA", headers=BEARER).status_code == 200
        assert client.post("/evaluate/NVDA", headers=BEARER).status_code == 200
        wrong = {"Authorization": "Bearer wrong"}
        assert client.get("/profile/NVDA", headers=wrong).status_code == 401


def test_no_key_no_auth(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OS_SECURITY_KEY", raising=False)
    with _client(tmp_path) as client:
        assert client.get("/profile/NVDA").status_code == 200


def test_build_app_passes_learnings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: list[Knowledge | None] = []

    def recording_build_team(
        settings: Settings,
        db: BaseDb | None,
        digests: DigestSource | None = None,
        knowledge: Knowledge | None = None,
        learnings: Knowledge | None = None,
    ) -> Team:
        recorded.append(learnings)
        return build_team(settings, db, digests, knowledge, learnings)

    monkeypatch.setattr(app_module, "build_team", recording_build_team)
    learnings = Knowledge(vector_db=None)
    _client(tmp_path, learnings=learnings)
    assert recorded == [learnings]
