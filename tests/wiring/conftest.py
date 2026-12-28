"""The real app in this process, on a fake Ollama, a fake web and a new Postgres database.

agno's tracing is set once for each process, so these tests run in their own pytest process:
`uv run pytest -m wiring tests/wiring`. scripts/test-env.sh makes the database. Nothing here
may run at import: `make check` imports this file too.
"""

import importlib
import os
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from agno_demo.config import FeedbackMode
from tests.wiring.fake_ollama import FakeOllama
from tests.wiring.fake_web import PEERS, FakeSearch, FakeTicker, WebCalls, YahooCall

HERE = Path(__file__).parent
DB_VARIABLES = ("WIRING_DB_HOST", "WIRING_DB_PORT", "WIRING_DB_NAME")
# The same rule as in scripts/test-env.sh. The demo database `agno` can never match.
TEST_DB_NAME = re.compile(r"test_[a-z]{8}")
NOTE_TABLES = ("ai.feedback_notes", "ai.feedback_learnings")
# Settings of the shell that would change the app under test.
UNSET = (
    "OS_SECURITY_KEY",
    "JWT_VERIFICATION_KEY",
    "JWT_JWKS_FILE",
    "OLLAMA_API_KEY",
    "SYSTEM1_MODEL",
    "SYSTEM2_MODEL",
    "EMBED_MODEL",
    "TEAM_MODE",
    "OTEL_SDK_DISABLED",
)

type Client = Callable[[FeedbackMode], TestClient]
type Sql = Callable[[str], list[tuple[object, ...]]]


@pytest.hookimpl(tryfirst=True)  # before pytest applies -m
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    # pytest passes the tests of all folders to this function.
    for item in items:
        if HERE in item.path.parents:
            item.add_marker(pytest.mark.wiring)


@pytest.fixture(scope="session")
def environment() -> Iterator[pytest.MonkeyPatch]:
    """Removes the settings of the shell that would change the tests."""
    with pytest.MonkeyPatch.context() as patch:
        for variable in list(os.environ):
            # PG...: PGHOSTADDR, for example, sends psycopg to another server.
            proxy = variable.upper().endswith("_PROXY")
            if variable in UNSET or proxy or variable.startswith("PG"):
                patch.delenv(variable)
        yield patch


@pytest.fixture(scope="session")
def ollama_server(environment: pytest.MonkeyPatch) -> Iterator[FakeOllama]:
    server = FakeOllama()
    # The fake is also the proxy for all other hosts, so a real web call becomes an error too.
    for variable in ("http_proxy", "https_proxy", "all_proxy"):
        environment.setenv(variable, server.url)
        environment.setenv(variable.upper(), server.url)
    for variable in ("no_proxy", "NO_PROXY"):
        environment.setenv(variable, "127.0.0.1,localhost")
    yield server
    errors = server.take_errors()
    server.close()
    assert errors == [], "requests after the last test"


@pytest.fixture
def ollama(ollama_server: FakeOllama) -> Iterator[FakeOllama]:
    """The fake Ollama. The test fails when a request came that the fake did not expect."""
    late = ollama_server.take_errors()
    assert late == [], "requests of an earlier test, not of this one"
    ollama_server.reset()
    yield ollama_server
    assert ollama_server.take_errors() == []


@pytest.fixture(scope="session")
def database(environment: pytest.MonkeyPatch) -> Iterator[psycopg.Connection]:
    """A connection to the test database. Without Postgres the whole run fails, never skips."""
    host, port, name = (os.environ.get(v, "") for v in DB_VARIABLES)
    if not (host and port and name):
        pytest.exit(f"The wiring tests need Postgres: set {', '.join(DB_VARIABLES)}", returncode=1)
    if not TEST_DB_NAME.fullmatch(name):
        pytest.exit(f"WIRING_DB_NAME must be test_<8 letters>, got {name!r}", returncode=1)
    try:
        connection = psycopg.connect(
            host=host,
            port=port,
            dbname=name,
            user=os.environ.get("POSTGRES_USER", "agno"),
            password=os.environ.get("POSTGRES_PASSWORD", "agno"),
            connect_timeout=5,
            autocommit=True,
        )
    except psycopg.Error as e:
        pytest.exit(f"Postgres does not answer on {host}:{port}/{name}: {e}", returncode=1)
    with connection:
        yield connection


@pytest.fixture
def sql(database: psycopg.Connection) -> Sql:
    """Runs one statement on the test database and gives its rows. It can also change rows."""

    def run(statement: str) -> list[tuple[object, ...]]:
        # Bytes and no parameters: a % in LIKE stays a %.
        cursor = database.execute(statement.encode())
        return [] if cursor.description is None else list(cursor.fetchall())

    return run


@pytest.fixture(autouse=True)
def empty_notes(request: pytest.FixtureRequest) -> None:
    """Every test of the app starts without notes: recall gives only 3 notes of a sector."""
    if "apps" in request.fixturenames:
        database: psycopg.Connection = request.getfixturevalue("database")
        delete_notes(database)


def delete_notes(database: psycopg.Connection) -> None:
    if not TEST_DB_NAME.fullmatch(database.info.dbname):
        pytest.exit(f"{database.info.dbname} is not a test database", returncode=1)
    for table in NOTE_TABLES:
        # The app makes the tables, so they are missing before the first test.
        if database.execute("select to_regclass(%s)", [table]).fetchone() != (None,):
            database.execute(f"delete from {table}".encode())


@pytest.fixture(scope="session")
def web_calls() -> WebCalls:
    return WebCalls()


@pytest.fixture
def web(web_calls: WebCalls) -> WebCalls:
    """What the app asked Yahoo and the web searches for in this test."""
    web_calls.reset()
    return web_calls


@pytest.fixture(scope="session")
def exported() -> InMemorySpanExporter:
    """Holds the spans that the app would send to Aspire."""
    return InMemorySpanExporter()


@pytest.fixture(scope="session")
def apps(
    database: psycopg.Connection,
    ollama_server: FakeOllama,
    web_calls: WebCalls,
    exported: InMemorySpanExporter,
) -> Iterator[Client]:
    """Builds the app once for each feedback mode, as `uvicorn agno_demo.main:app` does."""

    def ticker(symbol: str, session: object = None) -> FakeTicker:
        return FakeTicker(symbol, web_calls)

    def similar_symbols(symbol: str) -> list[str]:
        web_calls.yahoo.append(YahooCall(symbol, "similar"))
        return PEERS

    def search(proxy: object, timeout: object, verify: object) -> FakeSearch:
        return FakeSearch(web_calls)

    def hn_search(query: str, kind: str) -> str:
        web_calls.queries.append(query)
        return f'[{{"title": "A fixed {kind}"}}]'

    def exporter(endpoint: str) -> InMemorySpanExporter:
        return exported

    started: dict[FeedbackMode, TestClient] = {}
    with pytest.MonkeyPatch.context() as patch, ExitStack() as running:
        patch.setenv("OLLAMA_HOST", ollama_server.url)
        patch.setenv("DB_HOST", os.environ["WIRING_DB_HOST"])
        patch.setenv("DB_PORT", os.environ["WIRING_DB_PORT"])
        patch.setenv("POSTGRES_DB", os.environ["WIRING_DB_NAME"])
        patch.setenv("AGNO_TELEMETRY", "false")
        patch.setattr("agno_demo.tracing.otlp_exporter", exporter)
        patch.setattr("yfinance.Ticker", ticker)
        # Not ddgs.DDGS: agno's module already holds the class when the Analysts are imported.
        patch.setattr("agno.tools.websearch.DDGS", search)
        patch.setattr("agno_demo.tools.peers.similar_symbols", similar_symbols)
        patch.setattr("agno_demo.tools.hn.hn_search", hn_search)

        def start(mode: FeedbackMode) -> TestClient:
            if mode not in started:
                patch.setenv("FEEDBACK_MODE", mode)
                loaded = "agno_demo.main" in sys.modules
                # Not at the top of the file: the import reads the settings and builds the app.
                from agno_demo import main

                if loaded:
                    importlib.reload(main)
                started[mode] = running.enter_context(TestClient(main.app))
            return started[mode]

        yield start


@pytest.fixture
def client(apps: Client, ollama: FakeOllama, web: WebCalls) -> Client:
    """The running app for one feedback mode: client("digest").post("/evaluate/NVDA")."""
    return apps
