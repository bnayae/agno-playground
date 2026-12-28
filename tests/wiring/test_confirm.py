"""The Guarded Analyst waits for a person before its tool call, through the AgentOS routes."""

from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, TypeAdapter

from tests.wiring.conftest import Client
from tests.wiring.fake_web import WebCalls

RUNS = "/agents/guarded-analyst/runs"


class ToolCall(BaseModel):
    # The continue route wants the whole call back, so the other fields stay.
    model_config = ConfigDict(extra="allow")

    tool_name: str
    requires_confirmation: bool | None = None
    confirmed: bool | None = None
    result: str | None = None


class AgentRun(BaseModel):
    run_id: str
    session_id: str
    status: str
    tools: list[ToolCall]


TOOL_CALLS = TypeAdapter(list[ToolCall])


def post(app: TestClient, path: str, **form: str) -> AgentRun:
    reply = app.post(path, data={**form, "stream": "false"})
    assert reply.status_code == 200, reply.text
    return AgentRun.model_validate_json(reply.content)


def test_guarded_analyst_waits(client: Client, web: WebCalls) -> None:
    app = client("digest")
    paused = post(app, RUNS, message="What is the current stock price of NVDA?")
    waiting = [t for t in paused.tools if t.requires_confirmation]
    assert paused.status == "PAUSED"
    assert [t.tool_name for t in waiting] == ["get_current_stock_price"]
    assert web.yahoo == []  # nothing ran before the person agreed

    for call in waiting:
        call.confirmed = True
    done = post(
        app,
        f"{RUNS}/{paused.run_id}/continue",
        session_id=paused.session_id,
        tools=TOOL_CALLS.dump_json(waiting).decode(),
    )
    assert done.status == "COMPLETED"
    assert [(t.tool_name, t.result) for t in done.tools] == [
        ("get_current_stock_price", "100.0000")
    ]
