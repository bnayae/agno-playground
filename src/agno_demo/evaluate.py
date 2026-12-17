"""One evaluation: Company Profile → Evaluation Team → Scorecard."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4

from agno_demo.decision import DecisionModel
from agno_demo.profile import CompanyInfo, CompanyProfile, build_profile
from agno_demo.runner import TeamResult
from agno_demo.scorecard import Scorecard

TeamRunner = Callable[[str, str], TeamResult]
Writer = Callable[[TeamResult, str, CompanyProfile], Scorecard]


@dataclass(frozen=True)
class Evaluation:
    scorecard: Scorecard
    members_called: list[str]
    team_run_id: str | None
    team_session_id: str


def team_prompt(ticker: str, info: CompanyInfo, profile: CompanyProfile) -> str:
    return (
        f"Ticker: {ticker}\n"
        f"Company: {info.name}\n"
        "Company Profile: "
        f"Sector: {profile.sector}, Stage: {profile.stage}, "
        f"Risk Tier: {profile.risk_tier}, Trend Window: {profile.trend_window}\n"
        "Evaluate this company."
    )


def evaluate(
    ticker: str,
    *,
    info: CompanyInfo,
    decision_model: DecisionModel,
    team_runner: TeamRunner,
    writer: Writer,
) -> Evaluation:
    profile = build_profile(ticker, decision_model, info)  # raises UnknownTicker first
    # A fresh session per evaluation: the same Team instance also serves AgentOS chat.
    session_id = f"eval-{ticker}-{uuid4().hex[:8]}"
    result = team_runner(team_prompt(ticker, info, profile), session_id)
    return Evaluation(
        scorecard=writer(result, ticker, profile),
        members_called=[m.name for m in result.members],
        team_run_id=result.run_id,
        team_session_id=result.session_id,
    )
