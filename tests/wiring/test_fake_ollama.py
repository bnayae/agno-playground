"""The fake Ollama itself, through the real `ollama.Client`. Needs no Postgres."""

import math
from collections.abc import Mapping, Sequence
from typing import Protocol

import pytest
from ollama import ChatResponse, Client, Message, ResponseError

from agno_demo.analysts.guarded import INSTRUCTIONS as GUARDED_INSTRUCTIONS
from agno_demo.analysts.market import INSTRUCTIONS as MARKET_INSTRUCTIONS
from agno_demo.recall import EMBED_DIMENSIONS
from tests.wiring.fake_ollama import WRONG_SYMBOL, FakeOllama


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
    ) -> ChatResponse: ...


def chat(client: Chat, *messages: Message, tools: Sequence[str] = ("price_trend",)) -> Message:
    return client.chat(
        "qwen3:1.7b",
        messages,
        tools=[symbol_tool(name) for name in tools],
        options={"num_ctx": 8192},
    ).message


def tool_calls(message: Message) -> list[tuple[str, dict[str, object]]]:
    return [(c.function.name, dict(c.function.arguments)) for c in message.tool_calls or []]


def embed(ollama: FakeOllama, *texts: str) -> list[Sequence[float]]:
    return list(Client(host=ollama.url).embed(model="nomic-embed-text", input=texts).embeddings)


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

    second = chat(client, system, user, first, Message(role="tool", content="down 3%"))
    assert second.content and not second.tool_calls

    assert [r.role for r in ollama.requests] == ["market", "market"]
    assert [r.tools for r in ollama.requests] == [["price_trend"], ["price_trend"]]
    assert [r.answered_tools for r in ollama.requests] == [[], ["price_trend"]]
    assert "down 3%" in ollama.prompts("market")[1]
    assert ollama.prompts("news") == []


def test_guarded_analyst_asks_for_the_price(ollama: FakeOllama) -> None:
    # The price is the call that a person must confirm. agno also sends the reasoning tools.
    reply = chat(
        Client(host=ollama.url),
        Message(role="system", content="\n".join(GUARDED_INSTRUCTIONS)),
        tools=["analyze", "get_current_stock_price", "think"],
    )
    assert tool_calls(reply) == [("get_current_stock_price", {"symbol": WRONG_SYMBOL})]
