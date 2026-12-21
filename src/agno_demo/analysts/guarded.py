"""Guarded Analyst (M6): a chat-only agent in AgentOS that shows three agent controls.

- Tool confirmation: get_current_stock_price pauses the run until a person confirms it
  (os.agno.com shows the request; the API continues it at /agents/{id}/runs/{run_id}/continue).
- ReasoningTools: think and analyze tools for step-by-step reasoning.
- A guardrail: PromptInjectionGuardrail blocks known injection phrases before any model call.

Not a Team member: a member that pauses inside the Evaluation Workflow is a different flow.
"""

from agno.agent import Agent
from agno.db.base import BaseDb
from agno.guardrails import PromptInjectionGuardrail
from agno.tools.reasoning import ReasoningTools
from agno.tools.yfinance import YFinanceTools

from agno_demo.config import Settings
from agno_demo.models import system2_model

GUARDED_ANALYST_ID = "guarded-analyst"
GUARDED_ANALYST_NAME = "Guarded Analyst"

INSTRUCTIONS = [
    "Answer questions about a stock's current price.",
    "Use think to plan before you answer.",
    "Call get_current_stock_price for the price; a person must confirm the call.",
    "Give numbers from the tools. Do not give investment advice.",
]


def guarded_tools() -> tuple[YFinanceTools, ReasoningTools]:
    return (
        YFinanceTools(
            enable_stock_price=True,
            requires_confirmation_tools=["get_current_stock_price"],
        ),
        ReasoningTools(),
    )


def build_guarded_analyst(settings: Settings, db: BaseDb | None) -> Agent:
    return Agent(
        id=GUARDED_ANALYST_ID,
        name=GUARDED_ANALYST_NAME,
        model=system2_model(settings, think=False),
        tools=list(guarded_tools()),
        instructions=INSTRUCTIONS,
        pre_hooks=[PromptInjectionGuardrail()],
        db=db,
        markdown=True,
        telemetry=False,  # no run telemetry to os-api.agno.com
    )
