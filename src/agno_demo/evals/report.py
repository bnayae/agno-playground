"""The M7 report: plain text, rendered from results only (no model calls here)."""

from collections.abc import Sequence
from dataclasses import dataclass

from agno_demo.evals.classifier import CaseResult, calibration, constant_confidence
from agno_demo.evals.perf import PerfLine
from agno_demo.evals.team_check import TeamCheck

TITLE = "M7 evals (learning demo: small models on CPU; not financial advice)"


@dataclass(frozen=True)
class EvalReport:
    accuracy: list[CaseResult]
    perf: list[PerfLine]
    team: TeamCheck | None
    team_skip: str | None
    notes: list[str]


def _models(results: Sequence[CaseResult]) -> list[str]:
    return list(dict.fromkeys(r.model for r in results))


def _accuracy(results: Sequence[CaseResult]) -> list[str]:
    lines = [
        "== Classifier accuracy (sector, exact match) ==",
        f"{'model':<16}{'correct':<9}{'errors':<8}{'accuracy':<10}judge avg",
    ]
    for model in _models(results):
        rs = [r for r in results if r.model == model]
        correct = sum(r.correct for r in rs)
        errors = sum(r.error is not None for r in rs)
        scores = [r.judge_score for r in rs if r.judge_score is not None]
        judge = f"{sum(scores) / len(scores):.1f}" if scores else "-"
        pct = f"{round(100 * correct / len(rs))}%"  # errors count as wrong
        lines.append(f"{model:<16}{f'{correct}/{len(rs)}':<9}{errors:<8}{pct:<10}{judge}")
    lines.append("")
    lines.append(f"{'ticker':<8}{'expected':<24}{'model':<16}{'answer':<24}{'conf':<6}result")
    for r in results:
        conf = "-" if r.confidence is None else f"{r.confidence:.2f}"
        verdict = "ok" if r.correct else "WRONG"
        if r.error is not None:
            verdict = f"ERROR: {r.error}"
        answer = r.answer or "-"
        lines.append(f"{r.ticker:<8}{r.expected:<24}{r.model:<16}{answer:<24}{conf:<6}{verdict}")
    return lines


def _confidence(results: Sequence[CaseResult]) -> list[str]:
    lines = ["== Confidence vs correctness =="]
    for model in _models(results):
        rs = [r for r in results if r.model == model]
        constant = constant_confidence(rs)
        if constant is not None:
            lines.append(f"{model}: confidence is always {constant:.2f}: it carries no signal")
            continue
        lines.append(model)
        lines += [f"  {b.label}  n={b.n}  correct={b.correct}" for b in calibration(rs)]
    return lines


def _team(team: TeamCheck | None, skip: str | None) -> list[str]:
    lines = ["== Team reliability (coordinate) =="]
    if team is None:
        return [*lines, skip or "team check not run"]
    verdict = "PASSED" if team.passed else "FAILED"
    asked = ", ".join(team.asked) or "none"
    lines.append(f"{team.ticker}: {verdict} in {team.seconds:.0f} s; asked: {asked}")
    lines.append(f"agno ReliabilityEval: {team.agno_status}")
    return [*lines, *(f"- {p}" for p in team.problems), *(f"note: {n}" for n in team.notes)]


def _perf(perf: Sequence[PerfLine]) -> list[str]:
    lines = ["== Performance ==", f"{'name':<36}{'n':<4}{'avg':<8}{'min':<8}max  (seconds)"]
    for p in perf:
        lines.append(f"{p.name:<36}{p.n:<4}{p.avg_s:<8.1f}{p.min_s:<8.1f}{p.max_s:.1f}")
    return lines


def render_report(report: EvalReport) -> str:
    parts = [
        [TITLE],
        _accuracy(report.accuracy),
        _confidence(report.accuracy),
        _team(report.team, report.team_skip),
        _perf(report.perf),
    ]
    if report.notes:
        parts.append([f"- {n}" for n in report.notes])
    return "\n\n".join("\n".join(p) for p in parts) + "\n"
