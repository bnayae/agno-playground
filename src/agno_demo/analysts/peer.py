"""Peer Analyst: how the company compares with similar companies."""

from collections.abc import Callable

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.knowledge.knowledge import Knowledge

from agno_demo.analysts.common import ANALYST_RULES, analyst_instructions
from agno_demo.config import Settings
from agno_demo.digest import DigestSource
from agno_demo.learning import feedback_learning
from agno_demo.models import system2_model
from agno_demo.tools.peers import peer_fundamentals

PEER_ANALYST_ID = "peer-analyst"
PEER_ANALYST_NAME = "Peer Analyst"

INSTRUCTIONS = [
    "Call peer_fundamentals with the ticker.",
    "Say if the company is bigger or smaller, and cheaper or dearer (P/E), than its peers.",
    *ANALYST_RULES,
]


def peer_tools() -> list[Callable[[str], str]]:
    return [peer_fundamentals]


def peer_instructions(digests: DigestSource | None) -> Callable[[], list[str]]:
    return analyst_instructions(INSTRUCTIONS, digests, "peer")


def build_peer_analyst(
    settings: Settings,
    db: BaseDb | None,
    digests: DigestSource | None = None,
    knowledge: Knowledge | None = None,
    learnings: Knowledge | None = None,
) -> Agent:
    return Agent(
        id=PEER_ANALYST_ID,
        name=PEER_ANALYST_NAME,
        role="Compares the company with similar companies",
        model=system2_model(settings, think=False),
        tools=list(peer_tools()),
        instructions=peer_instructions(digests),
        # Recall: notes of the run's sector go into the message, no search tool call.
        knowledge=knowledge,
        add_knowledge_to_context=knowledge is not None,
        search_knowledge=False,
        db=db,
        # M8: FEEDBACK_MODE=learning reads its dimension's learnings (needs db; else agno skips it).
        learning=feedback_learning(learnings, "peer"),
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
