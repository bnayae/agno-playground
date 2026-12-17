"""Runtime settings, read from environment variables."""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    ollama_host: str
    system1_model: str
    system2_model: str
    db_url: str
    otlp_endpoint: str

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
        )
