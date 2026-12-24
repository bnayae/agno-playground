"""The Team prompt and the step types the Evaluation Workflow uses."""

from collections.abc import Callable

from agno_demo.profile import CompanyInfo, CompanyProfile
from agno_demo.runner import TeamResult
from agno_demo.scorecard import Scorecard

# (prompt, session_id, sector, ticker): the sector filters the Analysts' Recall, the ticker
# decides whose prices the Market Analyst gets.
TeamRunner = Callable[[str, str, str, str], TeamResult]
Writer = Callable[[TeamResult, str, CompanyProfile], Scorecard]


def team_prompt(ticker: str, info: CompanyInfo, profile: CompanyProfile) -> str:
    return (
        f"Ticker: {ticker}\n"
        f"Company: {info.name}\n"
        "Company Profile: "
        f"Sector: {profile.sector}, Stage: {profile.stage}, "
        f"Risk Tier: {profile.risk_tier}, Trend Window: {profile.trend_window}\n"
        "Evaluate this company."
    )
