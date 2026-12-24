import pytest
from agno.run.agent import RunOutput
from agno.run.base import RunStatus
from agno.run.team import TeamRunOutput

from agno_demo.runner import MemberReply, TeamRunError, run_team


class FakeTeam:
    def __init__(self, output: TeamRunOutput) -> None:
        self.output = output
        self.session_ids: list[str] = []
        self.filters: list[dict[str, object] | None] = []
        self.dependencies: list[dict[str, object] | None] = []

    def run(
        self,
        input: str,
        *,
        session_id: str,
        knowledge_filters: dict[str, object] | None,
        dependencies: dict[str, object] | None,
    ) -> TeamRunOutput:
        self.session_ids.append(session_id)
        self.filters.append(knowledge_filters)
        self.dependencies.append(dependencies)
        return self.output


def test_run_team_raises_on_error_status() -> None:
    team = FakeTeam(TeamRunOutput(content="Failed to connect to Ollama", status=RunStatus.error))
    with pytest.raises(TeamRunError, match="Failed to connect to Ollama"):
        run_team(team, "Evaluate NVDA", "eval-NVDA-1")


def test_run_team_collects_members() -> None:
    members: list[TeamRunOutput | RunOutput] = [
        RunOutput(agent_name="News Analyst", content="No news."),
        RunOutput(agent_name="Market Analyst", content="Down 43%."),
    ]
    output = TeamRunOutput(
        content="Leader text", run_id="run-1", status=RunStatus.completed, member_responses=members
    )
    team = FakeTeam(output)
    result = run_team(team, "Evaluate NVDA", "eval-NVDA-1")
    assert result.members == [
        MemberReply("News Analyst", "No news."),
        MemberReply("Market Analyst", "Down 43%."),
    ]
    assert result.content == "Leader text"
    assert result.run_id == "run-1"
    assert result.session_id == "eval-NVDA-1"
    assert team.session_ids == ["eval-NVDA-1"]


def test_team_run_passes_sector_filter() -> None:
    team = FakeTeam(TeamRunOutput(content="x", status=RunStatus.completed))
    run_team(team, "Evaluate XOM", "eval-XOM-1", knowledge_filters={"sector": "energy"})
    run_team(team, "Evaluate NVDA", "eval-NVDA-1")
    assert team.filters == [{"sector": "energy"}, None]


def test_team_run_carries_the_ticker() -> None:
    team = FakeTeam(TeamRunOutput(content="x", status=RunStatus.completed))
    run_team(team, "Evaluate AMD", "eval-AMD-1", ticker="AMD")
    run_team(team, "Hello", "s-1")
    assert team.dependencies == [{"ticker": "AMD"}, None]
