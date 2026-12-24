"""A typed view of `Agent.run` for pyright strict.

agno annotates `Agent.run` with bare `List`/`Dict`, so calling it directly is "partially
unknown" under strict mode. Passing the agent through a Protocol-typed parameter is
checked by pyright (an incompatible Agent would be rejected) and gives a typed result.
"""

from dataclasses import dataclass
from typing import Protocol

from agno.agent import Agent
from agno.run.agent import RunOutput
from agno.run.base import RunStatus
from agno.run.team import TeamRunOutput

# The key of the run's ticker in agno's `dependencies`, which a Team passes on to its members.
TICKER_KEY = "ticker"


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


class TeamRunError(Exception):
    """The team run failed. agno does not raise: it returns the error text as content."""


class _TeamOutput(Protocol):
    @property
    def content(self) -> object: ...
    @property
    def status(self) -> RunStatus: ...
    @property
    def run_id(self) -> str | None: ...
    @property
    def member_responses(self) -> list[TeamRunOutput | RunOutput]: ...


class TeamRunnable(Protocol):
    """The part of `Team` that `run_team` uses; agno's `Team` satisfies it."""

    def run(
        self,
        input: str,
        *,
        session_id: str,
        knowledge_filters: dict[str, object] | None,
        dependencies: dict[str, object] | None,
    ) -> _TeamOutput: ...


def _member_name(output: TeamRunOutput | RunOutput) -> str:
    name = output.agent_name if isinstance(output, RunOutput) else output.team_name
    return name or "unknown"


def run_team(
    team: TeamRunnable,
    prompt: str,
    session_id: str,
    knowledge_filters: dict[str, object] | None = None,
    ticker: str | None = None,
) -> TeamResult:
    """Run the team in its own session and keep each member's reply for the Writer.

    agno passes knowledge_filters on to every member that has knowledge (Recall).
    With a ticker, the Market, Fundamentals and Peer tools look up that company, whatever
    symbol the model passes.
    """
    output = team.run(
        prompt,
        session_id=session_id,
        knowledge_filters=knowledge_filters,
        dependencies=None if ticker is None else {TICKER_KEY: ticker},
    )
    content = "" if output.content is None else str(output.content)
    if output.status in (RunStatus.error, RunStatus.cancelled):
        raise TeamRunError(content[:200] or f"team run ended with status {output.status.value}")
    members = [
        MemberReply(_member_name(m), "" if m.content is None else str(m.content))
        for m in output.member_responses
    ]
    return TeamResult(content=content, members=members, run_id=output.run_id, session_id=session_id)
