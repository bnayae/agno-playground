"""The Evaluation Team: a Leader and six Analysts (design.md "Team")."""

from collections.abc import Callable

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.guardrails import PromptInjectionGuardrail
from agno.knowledge.knowledge import Knowledge
from agno.team import Team
from agno.team.mode import TeamMode

from agno_demo.analysts.common import digest_line
from agno_demo.analysts.fundamentals import build_fundamentals_analyst
from agno_demo.analysts.market import build_market_analyst
from agno_demo.analysts.news import build_news_analyst
from agno_demo.analysts.peer import build_peer_analyst
from agno_demo.analysts.risk import build_risk_analyst
from agno_demo.analysts.sentiment import build_sentiment_analyst
from agno_demo.config import Settings
from agno_demo.digest import DigestSource
from agno_demo.models import system2_model

EVALUATION_TEAM_ID = "evaluation-team"
# Dimensions the Analysts study (one each); the Scorecard Writer scores only these.
ACTIVE_DIMENSIONS = ["news", "market", "sentiment", "fundamentals", "risk", "peer"]

# Leader tool calls per run. A 1.7B Leader repeated all three delegations 5 times
# (512 s) in one live run; past the limit agno answers "Tool call limit reached" and
# the Leader must write its answer. tasks mode runs its own loop (max_iterations).
LEADER_TOOL_CALL_LIMIT: dict[TeamMode, int | None] = {
    TeamMode.coordinate: 3,  # 3 of 6 Analysts: the Leader must pick (ADR 0003)
    TeamMode.broadcast: 1,
    TeamMode.tasks: None,
}

# tasks mode applies tool_call_limit per iteration, so its loop is capped instead.
# Live tasks runs took 296-477 s with agno's default of 10 iterations; the client waits 600 s.
TASKS_MAX_ITERATIONS = 4
AGNO_DEFAULT_MAX_ITERATIONS = 10

LEADER_INSTRUCTIONS = [
    "Read the Company Profile in the message.",
    "Ask only the Analysts that help for this company. Give them the company name.",
    "Pass the Trend Window to the Market Analyst.",
    "End with one score from 1 to 5 and one short reason for each dimension you studied "
    "(news, market, sentiment, fundamentals, risk or peer), "
    "a verdict (Attractive, Neutral or Concerning) and a confidence.",
    "This is a learning demo, not financial advice.",
]

# tasks mode only: agno prints "Task created: [350d446d]" and a 1.7B Leader copied the
# brackets into execute_task, so agno found no task and no Analyst ran.
TASK_ID_RULE = "When you call execute_task, pass the task id without the square brackets."


def leader_instructions(mode: TeamMode) -> list[str]:
    extra = [TASK_ID_RULE] if mode == TeamMode.tasks else []
    return [*LEADER_INSTRUCTIONS, *extra]


def leader_instruction_fn(mode: TeamMode, source: DigestSource | None) -> Callable[[], list[str]]:
    """The Leader's rules plus every Analyst's Feedback Digest, read on each run."""

    def instructions() -> list[str]:
        lines = [digest_line(source, d) for d in ACTIVE_DIMENSIONS]
        return [*leader_instructions(mode), *(line for line in lines if line)]

    return instructions


def build_members(
    settings: Settings,
    db: BaseDb | None,
    digests: DigestSource | None = None,
    knowledge: Knowledge | None = None,
    learnings: Knowledge | None = None,
) -> list[Agent]:
    """FEEDBACK_MODE picks the feedback channel: digests or learnings, never both (M8)."""
    if settings.feedback_mode == "learning":
        digests = None
    else:
        learnings = None
    # Typed list: agno types Team.members as a list or a callable, which strict mode cannot read.
    return [
        build_news_analyst(settings, db, digests, knowledge, learnings),
        build_market_analyst(settings, db, digests, knowledge, learnings),
        build_sentiment_analyst(settings, db, digests, knowledge, learnings),
        build_fundamentals_analyst(settings, db, digests, knowledge, learnings),
        build_risk_analyst(settings, db, digests, knowledge, learnings),
        build_peer_analyst(settings, db, digests, knowledge, learnings),
    ]


def build_team(
    settings: Settings,
    db: BaseDb | None,
    digests: DigestSource | None = None,
    knowledge: Knowledge | None = None,
    learnings: Knowledge | None = None,
) -> Team:
    # No output_schema: Ollama rejects a JSON schema together with the delegation tools.
    return Team(
        id=EVALUATION_TEAM_ID,
        name="Evaluation Team",
        mode=settings.team_mode,
        model=system2_model(settings, think=True),
        members=list(build_members(settings, db, digests, knowledge, learnings)),
        # In learning mode the Leader gets no feedback: learnings are per Analyst (M8).
        instructions=leader_instruction_fn(
            settings.team_mode, digests if settings.feedback_mode == "digest" else None
        ),
        tool_call_limit=LEADER_TOOL_CALL_LIMIT.get(settings.team_mode),
        max_iterations=(
            TASKS_MAX_ITERATIONS
            if settings.team_mode == TeamMode.tasks
            else AGNO_DEFAULT_MAX_ITERATIONS
        ),
        db=db,
        # M6: known injection phrases (in chat, or in Yahoo text) end the run before any model call.
        pre_hooks=[PromptInjectionGuardrail()],
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
