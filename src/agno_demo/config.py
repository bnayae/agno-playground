"""Runtime settings, read from environment variables."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from agno.team.mode import TeamMode

# design.md "Team": the three modes the demo compares. `route` is not used.
TEAM_MODES: tuple[TeamMode, ...] = (TeamMode.coordinate, TeamMode.broadcast, TeamMode.tasks)


def parse_team_mode(value: str) -> TeamMode:
    for mode in TEAM_MODES:
        if mode.value == value:
            return mode
    valid = ", ".join(mode.value for mode in TEAM_MODES)
    raise ValueError(f"TEAM_MODE must be one of {valid}; got '{value}'")


# How feedback reaches the Analysts (M8): our Feedback Digest, or agno's LearningMachine.
FeedbackMode = Literal["digest", "learning"]
FEEDBACK_MODES: tuple[FeedbackMode, ...] = ("digest", "learning")


def parse_feedback_mode(value: str) -> FeedbackMode:
    for mode in FEEDBACK_MODES:
        if mode == value:
            return mode
    raise ValueError(f"FEEDBACK_MODE must be one of {', '.join(FEEDBACK_MODES)}; got '{value}'")


@dataclass(frozen=True)
class Settings:
    ollama_host: str
    system1_model: str
    system2_model: str
    db_url: str
    otlp_endpoint: str
    team_mode: TeamMode
    embed_model: str
    feedback_mode: FeedbackMode = "digest"

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        # DB_HOST/DB_PORT, not POSTGRES_HOST/POSTGRES_PORT: Kubernetes service links
        # set POSTGRES_PORT=tcp://<ip>:5432 in every pod of the namespace.
        user = env.get("POSTGRES_USER", "agno")
        password = env.get("POSTGRES_PASSWORD", "agno")
        db = env.get("POSTGRES_DB", "agno")
        host = env.get("DB_HOST", "postgres")
        port = env.get("DB_PORT", "5432")
        return cls(
            ollama_host=env.get("OLLAMA_HOST", "http://ollama:11434"),
            system1_model=env.get("SYSTEM1_MODEL", "gemma3:270m"),
            system2_model=env.get("SYSTEM2_MODEL", "qwen3:1.7b"),
            db_url=f"postgresql+psycopg://{user}:{password}@{host}:{port}/{db}",
            otlp_endpoint=env.get("OTEL_EXPORTER_OTLP_ENDPOINT", "http://aspire-dashboard:18889"),
            team_mode=parse_team_mode(env.get("TEAM_MODE", TeamMode.coordinate.value)),
            embed_model=env.get("EMBED_MODEL", "nomic-embed-text"),
            feedback_mode=parse_feedback_mode(env.get("FEEDBACK_MODE", "digest")),
        )
