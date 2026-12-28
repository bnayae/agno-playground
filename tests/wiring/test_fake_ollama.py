"""The fake Ollama itself, through the real `ollama.Client`. Needs no Postgres."""

import json
import math
import socket
import time
from collections.abc import Mapping, Sequence
from threading import Timer
from typing import Protocol

import httpx
import pytest
from curl_cffi import requests as curl
from curl_cffi.requests.exceptions import RequestException
from ollama import ChatResponse, Client, Message, ResponseError

from agno_demo.analysts.guarded import INSTRUCTIONS as GUARDED_INSTRUCTIONS
from agno_demo.analysts.market import INSTRUCTIONS as MARKET_INSTRUCTIONS
from agno_demo.config import Settings
from agno_demo.models import OLLAMA_CONTEXT
from agno_demo.recall import EMBED_DIMENSIONS
from tests.wiring.fake_ollama import (
    DELEGATE_TOOL,
    ROLE_INSTRUCTION,
    WRONG_SYMBOL,
    FakeOllama,
    Role,
    SentCall,
)

SETTINGS = Settings.from_env({})
PRICES = '{"symbol": "NVDA", "change_pct": -4.0}'


def symbol_tool(name: str) -> dict[str, object]:
    parameters = {
        "type": "object",
        "properties": {"symbol": {"type": "string"}},
        "required": ["symbol"],
    }
    return {"type": "function", "function": {"name": name, "parameters": parameters}}


class Chat(Protocol):
    """Typed view of `ollama.Client.chat`, whose tools are partly untyped."""

    def chat(
        self,
        model: str,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, object]],
        options: Mapping[str, object],
        think: bool,
    ) -> ChatResponse: ...


def chat(client: Chat, *messages: Message, tools: Sequence[str] = ("price_trend",)) -> Message:
    return client.chat(
        SETTINGS.system2_model,
        messages,
        tools=[symbol_tool(name) for name in tools],
        options={"num_ctx": OLLAMA_CONTEXT},
        think=False,
    ).message


def tool_calls(message: Message) -> list[tuple[str, dict[str, object]]]:
    return [(c.function.name, dict(c.function.arguments)) for c in message.tool_calls or []]


def embed(ollama: FakeOllama, *texts: str) -> list[Sequence[float]]:
    return list(Client(host=ollama.url).embed(model=SETTINGS.embed_model, input=texts).embeddings)


def distance(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine distance, as pgvector measures it."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return 1 - dot / (math.hypot(*a) * math.hypot(*b))


def test_embed_has_768_numbers(ollama: FakeOllama) -> None:
    vectors = embed(ollama, "margins fall", "")
    assert [len(v) for v in vectors] == [EMBED_DIMENSIONS, EMBED_DIMENSIONS]
    # The cosine distance of a zero vector is not a number.
    assert all(any(v) for v in vectors)


def test_shared_word_is_closer(ollama: FakeOllama) -> None:
    query, shared, other = embed(ollama, "Zebra trend", "a note on zebra", "a text on plums")
    assert distance(query, shared) < distance(query, other)


def test_unknown_role_is_an_error(ollama: FakeOllama) -> None:
    with pytest.raises(ResponseError) as raised:
        chat(Client(host=ollama.url), Message(role="system", content="You are a cook."))
    assert raised.value.status_code == 500
    assert len(ollama.errors) == 1
    assert "You are a cook." in ollama.errors[0]
    ollama.reset()  # this error was the point: the fixture must not fail the test on it


def test_unknown_path_is_an_error(ollama: FakeOllama) -> None:
    with pytest.raises(ResponseError) as raised:
        Client(host=ollama.url).list()
    assert raised.value.status_code == 500
    assert ollama.errors == ["GET /api/tags: not expected"]
    ollama.reset()


def test_market_analyst_first_calls_its_tool(ollama: FakeOllama) -> None:
    client = Client(host=ollama.url)
    system = Message(role="system", content="\n".join(MARKET_INSTRUCTIONS))
    user = Message(role="user", content="Study NVIDIA.")
    first = chat(client, system, user)
    assert tool_calls(first) == [("price_trend", {"symbol": WRONG_SYMBOL})]

    second = chat(client, system, user, first, Message(role="tool", content=PRICES))
    assert second.content and not second.tool_calls

    assert [r.role for r in ollama.requests] == ["market", "market"]
    assert [r.tools for r in ollama.requests] == [["price_trend"], ["price_trend"]]
    assert [r.answered_tools for r in ollama.requests] == [[], ["price_trend"]]
    assert PRICES in ollama.prompts("market")[1]
    assert ollama.prompts("news") == []
    assert ollama.sent_calls == [
        SentCall(role="market", tool="price_trend", arguments={"symbol": WRONG_SYMBOL})
    ]


def test_guarded_analyst_asks_for_the_price(ollama: FakeOllama) -> None:
    # The price is the call that a person must confirm. agno also sends the reasoning tools.
    reply = chat(
        Client(host=ollama.url),
        Message(role="system", content="\n".join(GUARDED_INSTRUCTIONS)),
        tools=["analyze", "get_current_stock_price", "think"],
    )
    assert tool_calls(reply) == [("get_current_stock_price", {"symbol": WRONG_SYMBOL})]


def chat_body(role: Role, **changes: object) -> dict[str, object]:
    """A request as the app sends it for this role. A change of None leaves the field out."""
    typed = role in ("classifier", "writer")
    schema = {"type": "object", "properties": {"answer": {"type": "number"}}}
    body: dict[str, object] = {
        "model": SETTINGS.system1_model if role == "classifier" else SETTINGS.system2_model,
        "messages": [{"role": "system", "content": ROLE_INSTRUCTION[role]}],
        "tools": None if typed else [symbol_tool("delegate_task_to_member")],
        "format": schema if typed else None,
        "options": {"num_ctx": OLLAMA_CONTEXT},
        "think": None if role in ("classifier", "leader") else False,
        "stream": False,
    }
    return {k: v for k, v in (body | changes).items() if v is not None}


def refused(ollama: FakeOllama, path: str, body: Mapping[str, object]) -> str:
    """The one line in `errors` that this request gives."""
    assert httpx.post(ollama.url + path, json=body).status_code == 500
    (error,) = ollama.errors
    ollama.reset()
    return error


@pytest.mark.parametrize("role", ["classifier", "leader", "market", "writer"])
def test_the_request_of_the_app_is_accepted(ollama: FakeOllama, role: Role) -> None:
    assert httpx.post(f"{ollama.url}/api/chat", json=chat_body(role)).status_code == 200


@pytest.mark.parametrize("think", [True, False])
def test_the_leader_may_think_or_not(ollama: FakeOllama, think: bool) -> None:
    body = chat_body("leader", think=think)
    assert httpx.post(f"{ollama.url}/api/chat", json=body).status_code == 200


SCHEMA: dict[str, object] = {"type": "object", "properties": {}}
TOOLS = [symbol_tool("price_trend")]


@pytest.mark.parametrize(
    ("role", "changes", "reason"),
    [
        ("leader", {"format": SCHEMA}, "a schema together with tools"),
        ("market", {"format": SCHEMA}, "a schema together with tools"),
        ("market", {"model": "nosuch:1b"}, "model nosuch:1b"),
        ("market", {"model": SETTINGS.system1_model}, "model gemma3:270m"),
        ("classifier", {"model": SETTINGS.system2_model}, "model qwen3:1.7b"),
        ("market", {"options": None}, "num_ctx None"),
        ("market", {"options": {"num_ctx": 4096}}, "num_ctx 4096"),
        ("market", {"think": "banana"}, "think 'banana'"),
        ("market", {"think": None}, "think None"),
        ("leader", {"think": "banana"}, "think 'banana'"),
        ("classifier", {"think": True}, "think True"),
        ("classifier", {"tools": TOOLS, "format": None}, "classifier has tools"),
        ("writer", {"tools": TOOLS, "format": None}, "writer has tools"),
        ("classifier", {"format": None}, "classifier has no schema"),
        ("writer", {"format": None}, "writer has no schema"),
        ("market", {"stream": True}, "does not stream"),
    ],
)
def test_wrong_chat_request_is_an_error(
    ollama: FakeOllama, role: Role, changes: dict[str, object], reason: str
) -> None:
    assert reason in refused(ollama, "/api/chat", chat_body(role, **changes))


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"model": SETTINGS.system2_model}, "model qwen3:1.7b"),
        ({"dimensions": 512}, "dimensions 512"),
    ],
)
def test_wrong_embed_request_is_an_error(
    ollama: FakeOllama, changes: dict[str, object], reason: str
) -> None:
    body: dict[str, object] = {"model": SETTINGS.embed_model, "input": "x"}
    assert reason in refused(ollama, "/api/embed", body | changes)


def tool_messages(role: Role, tool: str, *results: str) -> list[dict[str, object]]:
    """A conversation in which `tool` ran once for each result."""
    call = {"function": {"name": tool, "arguments": {"symbol": WRONG_SYMBOL}}}
    return [
        {"role": "system", "content": ROLE_INSTRUCTION[role]},
        {"role": "assistant", "content": "", "tool_calls": [call] * len(results)},
        *({"role": "tool", "content": r} for r in results),
    ]


@pytest.mark.parametrize("result", ["boom", "No price data for NVDA (week)", ""])
def test_failed_tool_is_an_error(ollama: FakeOllama, result: str) -> None:
    messages = tool_messages("market", "price_trend", result)
    error = refused(ollama, "/api/chat", chat_body("market", messages=messages))
    assert "price_trend gave no fixed answer" in error


def test_compact_json_of_a_tool_is_accepted(ollama: FakeOllama) -> None:
    messages = tool_messages("market", "price_trend", '{"symbol":"NVDA","change_pct":-4.0}')
    body = chat_body("market", messages=messages)
    assert httpx.post(f"{ollama.url}/api/chat", json=body).status_code == 200


LIMIT = "Tool call limit reached. Tool call delegate_task_to_member not executed."


def test_tool_limit_after_an_answer_is_accepted(ollama: FakeOllama) -> None:
    # agno writes this when the Leader asks for more Analysts than the limit allows.
    messages = tool_messages("leader", DELEGATE_TOOL, "The news analysis is ready.", LIMIT)
    body = chat_body("leader", messages=messages)
    assert httpx.post(f"{ollama.url}/api/chat", json=body).status_code == 200


@pytest.mark.parametrize(
    ("role", "tool"), [("leader", "delegate_task_to_member"), ("market", "price_trend")]
)
def test_tool_limit_without_an_answer_is_an_error(
    ollama: FakeOllama, role: Role, tool: str
) -> None:
    body = chat_body(role, messages=tool_messages(role, tool, LIMIT))
    assert f"{tool} gave no fixed answer" in refused(ollama, "/api/chat", body)


def test_every_method_reaches_the_errors(ollama: FakeOllama) -> None:
    assert httpx.patch(f"{ollama.url}/api/chat").status_code == 500
    assert "PATCH /api/chat" in ollama.errors[0]
    ollama.reset()


def test_late_bad_request_is_not_lost(ollama: FakeOllama) -> None:
    with socket.create_connection(("127.0.0.1", int(ollama.url.rsplit(":")[-1]))) as late:
        body = json.dumps({"model": "late"}).encode()
        head = f"POST /api/chat HTTP/1.1\r\nContent-Length: {len(body)}\r\n\r\n"
        late.sendall(head.encode())
        while ollama.open_requests == 0:
            time.sleep(0.01)
        Timer(0.3, late.sendall, [body]).start()
        errors = ollama.take_errors()  # what the fixtures call at the end of a test
    assert len(errors) == 1 and "POST /api/chat" in errors[0]
    assert ollama.errors == []


def test_open_request_is_an_error(ollama: FakeOllama) -> None:
    with socket.create_connection(("127.0.0.1", int(ollama.url.rsplit(":")[-1]))):
        while ollama.open_requests == 0:
            time.sleep(0.01)
        assert ollama.take_errors(timeout=0.1) == ["open requests: 1"]


def test_real_web_call_is_an_error(ollama: FakeOllama) -> None:
    # Yahoo and the peers go through curl, Hacker News through httpx. No such host exists.
    with pytest.raises(httpx.ProxyError):
        httpx.get("https://web.invalid/a")
    with pytest.raises(RequestException):
        curl.get("https://web.invalid/b")
    assert len(ollama.errors) == 2
    assert all("CONNECT web.invalid:443" in e for e in ollama.errors)
    ollama.reset()
