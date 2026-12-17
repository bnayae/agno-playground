"""A typed view of `Agent.run` for pyright strict.

agno annotates `Agent.run` with bare `List`/`Dict`, so calling it directly is "partially
unknown" under strict mode. Passing the agent through a Protocol-typed parameter is
checked by pyright (an incompatible Agent would be rejected) and gives a typed result.
"""

from dataclasses import dataclass
from typing import Protocol

from agno.agent import Agent


class _Output(Protocol):
    @property
    def content(self) -> object: ...


class _Runnable(Protocol):
    def run(self, input: str) -> _Output: ...


def _run(runner: _Runnable, prompt: str) -> object:
    return runner.run(prompt).content


def run_agent(agent: Agent, prompt: str) -> object:
    """Run `agent` on `prompt` and return the run's content (a schema instance or text)."""
    return _run(agent, prompt)


@dataclass(frozen=True)
class MemberReply:
    """One Analyst's reply inside a team run."""

    name: str
    content: str


@dataclass(frozen=True)
class TeamResult:
    """What a team run gives the Scorecard Writer and the evaluation route."""

    content: str
    members: list[MemberReply]
    run_id: str | None
    session_id: str
