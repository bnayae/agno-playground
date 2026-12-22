"""Record the Eval cases from Yahoo once: `python -m agno_demo.evals.record > cases.json`."""

from collections.abc import Callable, Sequence

from agno_demo.evals.cases import EVAL_TICKERS, EvalCase, dump_cases
from agno_demo.profile import CompanyInfo, fetch_info


def record_cases(tickers: Sequence[str], fetch: Callable[[str], CompanyInfo]) -> list[EvalCase]:
    cases: list[EvalCase] = []
    for ticker in tickers:
        info = fetch(ticker)
        if not info.sector:
            raise ValueError(f"{ticker}: no sector")
        cases.append(EvalCase(ticker=ticker, expected_sector=info.sector.lower(), info=info))
    return cases


if __name__ == "__main__":
    print(dump_cases(record_cases(EVAL_TICKERS, fetch_info)), end="")
