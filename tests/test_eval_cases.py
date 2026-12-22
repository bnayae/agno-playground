import pytest

from agno_demo.evals.cases import EVAL_TICKERS, load_cases
from agno_demo.evals.record import record_cases
from agno_demo.profile import SECTORS, CompanyInfo
from tests.fakes import FakeFetch


def test_record_cases_labels_from_yahoo_sector() -> None:
    fetch = FakeFetch(CompanyInfo(name="NVIDIA Corporation", sector="Technology"))
    [case] = record_cases(["NVDA"], fetch)
    assert case.ticker == "NVDA"
    assert case.expected_sector == "technology"
    assert case.info.name == "NVIDIA Corporation"


def test_record_cases_rejects_missing_sector() -> None:
    with pytest.raises(ValueError, match="NVDA: no sector"):
        record_cases(["NVDA"], FakeFetch(CompanyInfo(name="NVIDIA Corporation")))


def test_load_cases_reads_packaged_file() -> None:
    cases = load_cases()
    assert [c.ticker for c in cases] == EVAL_TICKERS
    for c in cases:
        assert c.info.name
        assert c.info.sector
        assert c.expected_sector == c.info.sector.lower()
        assert c.expected_sector in SECTORS
