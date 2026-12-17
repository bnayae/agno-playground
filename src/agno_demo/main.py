"""Process entry point for uvicorn: `uvicorn agno_demo.main:app`."""

import os

from agno.db.postgres import PostgresDb

from agno_demo.app import build_app
from agno_demo.config import Settings
from agno_demo.tracing import install_tracing, otlp_exporter

settings = Settings.from_env(os.environ)
db = PostgresDb(db_url=settings.db_url)
# Must run before AgentOS(tracing=True), whose own setup_tracing call then does nothing.
install_tracing(db, otlp_exporter(settings.otlp_endpoint))
app = build_app(settings, db)
