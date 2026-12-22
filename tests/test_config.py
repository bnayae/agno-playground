import pytest
from agno.team.mode import TeamMode

from agno_demo.config import Settings


def test_defaults_match_cluster_endpoints() -> None:
    s = Settings.from_env({})
    assert s.ollama_host == "http://ollama:11434"
    assert s.system2_model == "qwen3:1.7b"
    assert s.db_url == "postgresql+psycopg://agno:agno@postgres:5432/agno"
    assert s.otlp_endpoint == "http://aspire-dashboard:18889"


def test_env_overrides() -> None:
    s = Settings.from_env(
        {
            "SYSTEM2_MODEL": "qwen2.5:1.5b",
            "DB_HOST": "localhost",
            "DB_PORT": "25432",
            "POSTGRES_PASSWORD": "x",
        }
    )
    assert s.system2_model == "qwen2.5:1.5b"
    assert s.db_url == "postgresql+psycopg://agno:x@localhost:25432/agno"


def test_ignores_kubernetes_service_link_vars() -> None:
    # Kubernetes injects these for Service "postgres"; they must not leak into db_url.
    s = Settings.from_env(
        {"POSTGRES_PORT": "tcp://10.96.58.70:5432", "POSTGRES_HOST": "10.96.58.70"}
    )
    assert s.db_url == "postgresql+psycopg://agno:agno@postgres:5432/agno"


def test_system1_model_default() -> None:
    assert Settings.from_env({}).system1_model == "gemma3:270m"


def test_team_mode_default() -> None:
    assert Settings.from_env({}).team_mode == TeamMode.coordinate


def test_team_mode_from_env() -> None:
    assert Settings.from_env({"TEAM_MODE": "broadcast"}).team_mode == TeamMode.broadcast


def test_team_mode_rejects_unknown() -> None:
    with pytest.raises(ValueError) as error:
        Settings.from_env({"TEAM_MODE": "collaborate"})
    message = str(error.value)
    assert "collaborate" in message
    assert all(mode in message for mode in ("coordinate", "broadcast", "tasks"))


def test_feedback_mode_default() -> None:
    assert Settings.from_env({}).feedback_mode == "digest"


def test_feedback_mode_from_env() -> None:
    assert Settings.from_env({"FEEDBACK_MODE": "learning"}).feedback_mode == "learning"


def test_feedback_mode_rejects_unknown() -> None:
    expected = "FEEDBACK_MODE must be one of digest, learning; got 'lerning'"
    with pytest.raises(ValueError, match=expected):
        Settings.from_env({"FEEDBACK_MODE": "lerning"})
