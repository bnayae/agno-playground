"""Performance: wall-clock seconds per call, through agno's PerformanceEval where affordable."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from agno.db.base import BaseDb
from agno.eval.performance import PerformanceEval


@dataclass(frozen=True)
class PerfLine:
    name: str
    n: int
    avg_s: float
    min_s: float
    max_s: float


def build_performance_eval(
    name: str, func: Callable[[], object], db: BaseDb | None
) -> PerformanceEval:
    # agno's defaults (10 warm-ups, 50 runs, memory on) take hours on CPU models. Memory
    # would measure this client process, not Ollama, so it is off. Telemetry ignores
    # AGNO_TELEMETRY.
    return PerformanceEval(
        func=func,
        name=name,
        warmup_runs=1,
        num_iterations=3,
        measure_memory=False,
        db=db,
        telemetry=False,
        show_spinner=False,
    )


def perf_from_seconds(name: str, seconds: Sequence[float]) -> PerfLine:
    """A line from times already measured (Classifier cases, the one team run)."""
    if not seconds:
        return PerfLine(name, 0, 0.0, 0.0, 0.0)
    return PerfLine(name, len(seconds), sum(seconds) / len(seconds), min(seconds), max(seconds))


def measure(name: str, func: Callable[[], object], db: BaseDb | None) -> PerfLine:
    result = build_performance_eval(name, func, db).run(print_summary=False, print_results=False)
    return perf_from_seconds(name, result.run_times)
