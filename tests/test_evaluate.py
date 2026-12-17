import pytest

from agno_demo.evaluate import evaluate, team_prompt
from agno_demo.profile import CompanyInfo, CompanyProfile, UnknownTicker
from agno_demo.runner import MemberReply, TeamResult
from agno_demo.scorecard import DimensionScore, Scorecard
from tests.fakes import FakeDecisionModel

INFO = CompanyInfo(name="NVIDIA Corporation")


class FakeTeamRunner:
    def __init__(self, members: list[MemberReply] | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self.members = [MemberReply("Market Analyst", "Down.")] if members is None else members

    def __call__(self, prompt: str, session_id: str) -> TeamResult:
        self.calls.append((prompt, session_id))
        return TeamResult(
            content="Leader text", members=self.members, run_id="run-1", session_id=session_id
        )


class FakeWriter:
    def __init__(self) -> None:
        self.results: list[TeamResult] = []

    def __call__(self, result: TeamResult, ticker: str, profile: CompanyProfile) -> Scorecard:
        self.results.append(result)
        dims = [DimensionScore(dimension="market", score=2, rationale="Falling.")]
        return Scorecard(
            ticker=ticker, profile=profile, dimensions=dims, verdict="Neutral", confidence=0.6
        )


def test_team_prompt_has_name_and_profile() -> None:
    profile = CompanyProfile(
        ticker="NVDA",
        sector="technology",
        stage="mature",
        risk_tier=4,
        trend_window="quarter",
        decisions=[],
    )
    prompt = team_prompt("NVDA", INFO, profile)
    assert "NVDA" in prompt
    assert "NVIDIA Corporation" in prompt
    assert "Trend Window: quarter" in prompt


def test_evaluate_wires_steps() -> None:
    runner, writer = FakeTeamRunner(), FakeWriter()
    result = evaluate(
        "NVDA", info=INFO, decision_model=FakeDecisionModel(), team_runner=runner, writer=writer
    )
    prompt, session_id = runner.calls[0]
    assert "NVIDIA Corporation" in prompt
    assert session_id.startswith("eval-NVDA-")
    assert writer.results[0].content == "Leader text"
    assert result.members_called == ["Market Analyst"]
    assert result.team_run_id == "run-1"
    assert result.team_session_id == session_id
    assert result.scorecard.ticker == "NVDA"


def test_evaluate_new_session_each_call() -> None:
    runner = FakeTeamRunner()
    for _ in range(2):
        evaluate(
            "NVDA",
            info=INFO,
            decision_model=FakeDecisionModel(),
            team_runner=runner,
            writer=FakeWriter(),
        )
    assert runner.calls[0][1] != runner.calls[1][1]


def test_evaluate_no_members_still_returns_scorecard() -> None:
    result = evaluate(
        "NVDA",
        info=INFO,
        decision_model=FakeDecisionModel(),
        team_runner=FakeTeamRunner(members=[]),
        writer=FakeWriter(),
    )
    assert result.members_called == []
    assert result.scorecard.dimensions


def test_evaluate_unknown_ticker_raises() -> None:
    runner = FakeTeamRunner()
    with pytest.raises(UnknownTicker):
        evaluate(
            "ZZZZ",
            info=CompanyInfo(),
            decision_model=FakeDecisionModel(),
            team_runner=runner,
            writer=FakeWriter(),
        )
    assert runner.calls == []
