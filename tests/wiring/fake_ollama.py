"""A small HTTP server that answers like Ollama, with written replies and no model.

The real app talks to it through agno's Ollama client. Each reply depends only on the request:
the instructions in the system message say who asks. A request that nobody expects gives
HTTP 500 and one line in `errors`.
"""

import math
import re
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Literal

from pydantic import BaseModel, JsonValue

from agno_demo.analysts import fundamentals, guarded, market, news, peer, risk, sentiment
from agno_demo.decision import gemma
from agno_demo.recall import EMBED_DIMENSIONS
from agno_demo.scorecard import WRITER_INSTRUCTIONS, DraftDimension, ScorecardDraft
from agno_demo.team import LEADER_INSTRUCTIONS

Role = Literal[
    "classifier",
    "leader",
    "news",
    "market",
    "sentiment",
    "fundamentals",
    "risk",
    "peer",
    "guarded",
    "writer",
]

# The first instruction of each agent, read from the app: a changed prompt needs no change here.
# Not the name of the agent: the Leader's system message lists the names of all Analysts.
ROLE_INSTRUCTION: dict[Role, str] = {
    "classifier": gemma.INSTRUCTIONS[0],
    "leader": LEADER_INSTRUCTIONS[0],
    "news": news.INSTRUCTIONS[0],
    "market": market.INSTRUCTIONS[0],
    "sentiment": sentiment.INSTRUCTIONS[0],
    "fundamentals": fundamentals.INSTRUCTIONS[0],
    "risk": risk.INSTRUCTIONS[0],
    "peer": peer.INSTRUCTIONS[0],
    "guarded": guarded.INSTRUCTIONS[0],
    "writer": WRITER_INSTRUCTIONS[0],
}

# The Analysts that the Leader asks, by dimension. The Writer scores the same dimensions.
ASKED_ANALYSTS = {
    "news": news.NEWS_ANALYST_ID,
    "market": market.MARKET_ANALYST_ID,
    "peer": peer.PEER_ANALYST_ID,
}
DELEGATE_TOOL = "delegate_task_to_member"
# The Guarded Analyst asks for this one: a person must confirm it. agno sends the tools sorted by
# name, so its first tool would be one of the reasoning tools.
PRICE_TOOL = "get_current_stock_price"
# What every tool call asks for. In an evaluation the app must use the ticker of the run instead.
WRONG_SYMBOL = "ZZZZ"
# Inside every range that the Classifier can be asked for.
CLASSIFIER_NUMBER = 3


class ChatRequest(BaseModel):
    """What the fake received in one chat request."""

    role: Role
    prompt: str  # the text of all messages
    tools: list[str]
    answered_tools: list[str]  # tools that already ran in this conversation


class UnexpectedRequest(Exception):
    """No agent of the app should send this."""


# The parts of Ollama's API that the fake reads. Other fields, such as options, are accepted.
class _Function(BaseModel):
    name: str
    arguments: dict[str, JsonValue]


class _ToolCall(BaseModel):
    function: _Function


class _Message(BaseModel):
    role: str
    content: str | None = None
    tool_calls: list[_ToolCall] | None = None


class _Parameters(BaseModel):
    required: list[str] | None = None


class _ToolFunction(BaseModel):
    name: str
    parameters: _Parameters


class _Tool(BaseModel):
    function: _ToolFunction


class _Answer(BaseModel):
    enum: list[str] | None = None


class _Properties(BaseModel):
    answer: _Answer | None = None


class _Format(BaseModel):
    """The JSON schema of a typed answer."""

    properties: _Properties


class _ChatBody(BaseModel):
    model: str
    messages: list[_Message]
    tools: list[_Tool] | None = None
    format: _Format | None = None
    stream: bool = True  # Ollama's own default


class _EmbedBody(BaseModel):
    model: str
    input: str | list[str]


class _ChatReply(BaseModel):
    model: str
    message: _Message
    created_at: str = "2026-01-01T00:00:00Z"
    done: bool = True
    done_reason: str = "stop"
    prompt_eval_count: int = 10
    eval_count: int = 10


class _EmbedReply(BaseModel):
    model: str
    embeddings: list[list[float]]


class _ErrorReply(BaseModel):
    error: str


class _ClassifierAnswer(BaseModel):
    answer: str | int
    confidence: float


def _text(content: str) -> _Message:
    return _Message(role="assistant", content=content)


def _calls(*functions: _Function) -> _Message:
    return _Message(
        role="assistant", content="", tool_calls=[_ToolCall(function=f) for f in functions]
    )


def _role(messages: list[_Message]) -> Role:
    system = "\n".join(m.content or "" for m in messages if m.role == "system")
    roles: list[Role] = [role for role, line in ROLE_INSTRUCTION.items() if line in system]
    if len(roles) != 1:
        raise UnexpectedRequest(f"{len(roles)} roles match the system message: {system[:200]}")
    return roles[0]


def _answered_tools(messages: list[_Message]) -> list[str]:
    """agno sends no name with a tool result, so the names come from the calls before it."""
    called = [c.function.name for m in messages for c in m.tool_calls or []]
    return called[: sum(m.role == "tool" for m in messages)]


def _classifier(body: _ChatBody) -> _Message:
    answer = None if body.format is None else body.format.properties.answer
    if answer is None:
        raise UnexpectedRequest("the Classifier asked without a schema that has an answer")
    value = answer.enum[0] if answer.enum else CLASSIFIER_NUMBER
    return _text(_ClassifierAnswer(answer=value, confidence=0.9).model_dump_json())


def _leader(body: _ChatBody, answered: list[str]) -> _Message:
    if answered:
        return _text("The Analysts answered. Verdict: Neutral, confidence medium.")
    if DELEGATE_TOOL not in [t.function.name for t in body.tools or []]:
        raise UnexpectedRequest(f"the Leader has no tool {DELEGATE_TOOL}")
    return _calls(
        *(
            _Function(
                name=DELEGATE_TOOL,
                arguments={"member_id": member, "task": f"Study the {dimension} of the company."},
            )
            for dimension, member in ASKED_ANALYSTS.items()
        )
    )


def _analyst(role: Role, body: _ChatBody, answered: list[str]) -> _Message:
    if answered:
        return _text(f"The {role} analysis is ready.")
    tools = [t.function for t in body.tools or []]
    if role == "guarded":
        tools = [t for t in tools if t.name == PRICE_TOOL]
    if not tools or not tools[0].parameters.required:
        raise UnexpectedRequest(f"the first tool of {role} is missing or takes no argument")
    # The name of the argument differs: symbol for Yahoo, query for a search.
    arguments: dict[str, JsonValue] = {p: WRONG_SYMBOL for p in tools[0].parameters.required}
    return _calls(_Function(name=tools[0].name, arguments=arguments))


def _writer() -> _Message:
    draft = ScorecardDraft(
        dimensions=[
            DraftDimension(dimension=d, score=3, rationale=f"The {d} is average.")
            for d in ASKED_ANALYSTS
        ],
        verdict="Neutral",
        confidence="medium",
    )
    return _text(draft.model_dump_json())


def _vector(text: str) -> list[float]:
    """Counts words in 768 buckets, so texts with a shared word are closer."""
    vector = [0.0] * EMBED_DIMENSIONS
    # crc32 and not hash(): hash() of a text differs in each process.
    for word in re.findall(r"\w+", text.lower()) or [""]:
        vector[zlib.crc32(word.encode()) % EMBED_DIMENSIONS] += 1.0
    length = math.hypot(*vector)
    return [x / length for x in vector]


class FakeOllama:
    """Listens on a free port of 127.0.0.1 until `close`."""

    def __init__(self) -> None:
        self.requests: list[ChatRequest] = []
        self.errors: list[str] = []
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(self))
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        Thread(target=self._server.serve_forever, daemon=True).start()

    def prompts(self, role: Role) -> list[str]:
        return [r.prompt for r in self.requests if r.role == role]

    def reset(self) -> None:
        self.requests.clear()
        self.errors.clear()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def answer(self, method: str, path: str, body: bytes) -> tuple[int, BaseModel]:
        """The HTTP status and the reply. Every problem becomes one line in `errors`."""
        try:
            if (method, path) == ("POST", "/api/chat"):
                return 200, self._chat(_ChatBody.model_validate_json(body))
            if (method, path) == ("POST", "/api/embed"):
                return 200, _embed(_EmbedBody.model_validate_json(body))
            raise UnexpectedRequest("not expected")
        except Exception as e:  # also a body that the fake cannot read
            error = " ".join(f"{method} {path}: {e}".split())
            self.errors.append(error)
            return 500, _ErrorReply(error=error)

    def _chat(self, body: _ChatBody) -> _ChatReply:
        if body.stream:
            raise UnexpectedRequest("the fake does not stream")
        role = _role(body.messages)
        answered = _answered_tools(body.messages)
        self.requests.append(
            ChatRequest(
                role=role,
                prompt="\n".join(m.content or "" for m in body.messages),
                tools=[t.function.name for t in body.tools or []],
                answered_tools=answered,
            )
        )
        if role == "classifier":
            message = _classifier(body)
        elif role == "leader":
            message = _leader(body, answered)
        elif role == "writer":
            message = _writer()
        else:
            message = _analyst(role, body, answered)
        return _ChatReply(model=body.model, message=message)


def _embed(body: _EmbedBody) -> _EmbedReply:
    texts = [body.input] if isinstance(body.input, str) else body.input
    return _EmbedReply(model=body.model, embeddings=[_vector(t) for t in texts])


def _handler(ollama: FakeOllama) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _reply(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            status, reply = ollama.answer(self.command, self.path, body)
            payload = reply.model_dump_json(exclude_none=True).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _reply

        def log_message(self, format: str, *args: object) -> None:
            """Quiet: the tests read `requests` and `errors`."""

    return Handler
