"""AgentOS app. Tracing is installed by the caller (see main.py), not here."""

from agno.db.base import BaseDb
from agno.os import AgentOS
from fastapi import FastAPI

from agno_demo.analysts.market import build_market_analyst
from agno_demo.config import Settings


def build_app(settings: Settings, db: BaseDb) -> FastAPI:
    agent_os = AgentOS(
        id="agno-demo",
        name="Agno Demo",
        db=db,
        agents=[build_market_analyst(settings, db)],
        tracing=True,
    )
    return agent_os.get_app()
