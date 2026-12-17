from agno.agent import Agent
from agno.models.ollama import Ollama
from agno.team.mode import TeamMode

from agno_demo.config import Settings
from agno_demo.runner import TeamRunnable
from agno_demo.team import ACTIVE_DIMENSIONS, EVALUATION_TEAM_ID, build_members, build_team


def test_team_wiring() -> None:
    team = build_team(Settings.from_env({}), None)
    assert team.id == EVALUATION_TEAM_ID == "evaluation-team"
    assert team.mode == TeamMode.coordinate
    assert isinstance(team.model, Ollama)
    assert team.model.request_params is None  # the Leader keeps thinking
    assert team.telemetry is False
    assert team.output_schema is None  # Ollama rejects a schema together with tools


def test_team_mode_from_settings() -> None:
    team = build_team(Settings.from_env({"TEAM_MODE": "tasks"}), None)
    assert team.mode == TeamMode.tasks


def test_active_dimensions() -> None:
    assert ACTIVE_DIMENSIONS == ["news", "market", "sentiment"]


def test_team_members() -> None:
    members = build_members(Settings.from_env({}), None)
    assert [m.id for m in members] == ["news-analyst", "market-analyst", "sentiment-analyst"]
    assert all(isinstance(m, Agent) and m.telemetry is False for m in members)


def _as_runnable(team: TeamRunnable) -> TeamRunnable:
    return team


def test_team_is_team_runnable() -> None:
    # Pyright checks this call: agno's Team must fit the Protocol run_team uses.
    team = build_team(Settings.from_env({}), None)
    assert _as_runnable(team) is team
