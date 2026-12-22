"""Eval cases: frozen Yahoo snapshots with the expected sector.

Frozen, so an Eval measures the model and not the network. The label is Yahoo's own
sector, lower case: the only Profile answer with an objective truth.
"""

from importlib.resources import files

from pydantic import BaseModel, TypeAdapter

from agno_demo.profile import CompanyInfo

# One ticker per sector, so a model that always answers one label scores 1/8.
EVAL_TICKERS = ["NVDA", "JNJ", "JPM", "AMZN", "KO", "CAT", "XOM", "NEE"]
CASES_FILE = "cases.json"


class EvalCase(BaseModel):
    ticker: str
    expected_sector: str
    info: CompanyInfo


_CASES = TypeAdapter(list[EvalCase])


def load_cases() -> list[EvalCase]:
    """Read the snapshots that ship inside the package (and the image)."""
    return _CASES.validate_json(files("agno_demo.evals").joinpath(CASES_FILE).read_text())


def dump_cases(cases: list[EvalCase]) -> str:
    return _CASES.dump_json(cases, indent=2).decode() + "\n"
