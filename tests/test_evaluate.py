from agno_demo.evaluate import team_prompt
from agno_demo.profile import CompanyInfo, CompanyProfile

INFO = CompanyInfo(name="NVIDIA Corporation")


def test_team_prompt_has_name_and_profile() -> None:
    profile = CompanyProfile(
        ticker="NVDA",
        sector="technology",
        stage="mature",
        risk_tier=4,
        trend_window="quarter",
        decisions=[],
    )
    prompt = team_prompt("NVDA", INFO, profile)
    assert "NVDA" in prompt
    assert "NVIDIA Corporation" in prompt
    assert "Trend Window: quarter" in prompt
