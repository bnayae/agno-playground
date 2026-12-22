"""Run the M7 evals and print the report: `python -m agno_demo.evals` (in the app pod).

Exit 0 when the report prints, whatever the scores. Exit 1 only on an infrastructure
failure: no Classifier case got any answer, or an exception escaped.
"""

import os
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TextIO

from agno.db.base import BaseDb
from agno.db.postgres import PostgresDb
from agno.team.mode import TeamMode

from agno_demo.config import Settings
from agno_demo.decision import DecisionError, DecisionModel
from agno_demo.decision.gemma import GemmaDecisionModel
from agno_demo.evals.cases import load_cases
from agno_demo.evals.classifier import Judge, accuracy_judge, run_accuracy
from agno_demo.evals.perf import PerfLine, measure, perf_from_seconds
from agno_demo.evals.report import EvalReport, render_report
from agno_demo.evals.team_check import TEAM_CASE_TICKER, TeamCheck, run_team_check
from agno_demo.models import system1_model, system2_model
from agno_demo.profile import build_profile
from agno_demo.team import build_team

NO_ANSWERS = "no Classifier answers: is Ollama up?"
PROFILE_PERF = "profile gemma (4 questions)"
TEAM_PERF = "team run (coordinate)"
ERROR_CHARS = 160


@dataclass(frozen=True)
class EvalDeps:
    models: Mapping[str, DecisionModel]
    judge: Judge | None
    profile_fn: Callable[[], object]
    team_check: Callable[[], TeamCheck] | None
    team_skip: str | None
    db: BaseDb | None


def _team(check: Callable[[], TeamCheck]) -> TeamCheck:
    try:
        return check()
    except Exception as e:  # a failed team run must not cost the rest of the report
        problem = f"team check failed: {e}"[:ERROR_CHARS]
        return TeamCheck(TEAM_CASE_TICKER, 0.0, "error", [], "-", [problem])


def run_evals(deps: EvalDeps) -> EvalReport:
    accuracy = run_accuracy(deps.models, load_cases(), deps.judge)
    if not any(r.answer is not None for r in accuracy):
        # Ollama is down or the models are missing: the slow steps would only fail too.
        return EvalReport(accuracy, [], None, deps.team_skip, [NO_ANSWERS])
    perf: list[PerfLine] = [
        perf_from_seconds(
            f"classifier {m} (1 question)", [r.seconds for r in accuracy if r.model == m]
        )
        for m in deps.models
    ]
    perf.append(measure(PROFILE_PERF, deps.profile_fn, deps.db))
    team = None if deps.team_check is None else _team(deps.team_check)
    if team is not None:
        perf.append(perf_from_seconds(TEAM_PERF, [team.seconds]))
    return EvalReport(accuracy, perf, team, deps.team_skip, [])


def report_and_exit(deps: EvalDeps, out: TextIO) -> int:
    report = run_evals(deps)
    out.write(render_report(report))
    return 1 if NO_ANSWERS in report.notes else 0


def _real_deps(settings: Settings) -> EvalDeps:
    db = PostgresDb(db_url=settings.db_url)
    gemma = GemmaDecisionModel(system1_model(settings))
    # The same adapter on the System 2 model: ADR 0002's adapter comparison.
    qwen = GemmaDecisionModel(system2_model(settings, think=False))
    case = next(c for c in load_cases() if c.ticker == TEAM_CASE_TICKER)

    def profile() -> object:
        try:
            return build_profile(case.ticker, gemma, case.info)
        except DecisionError:
            return None  # the time still counts; accuracy reports the errors

    coordinate = settings.team_mode == TeamMode.coordinate
    return EvalDeps(
        models={settings.system1_model: gemma, settings.system2_model: qwen},
        judge=accuracy_judge(system2_model(settings, think=False), db),
        profile_fn=profile,
        team_check=(lambda: run_team_check(build_team(settings, db), db)) if coordinate else None,
        team_skip=None
        if coordinate
        else f"team check skipped: TEAM_MODE={settings.team_mode.value} "
        "(checks are written for coordinate)",
        db=db,
    )


def main(env: Mapping[str, str]) -> int:
    return report_and_exit(_real_deps(Settings.from_env(env)), sys.stdout)


if __name__ == "__main__":
    raise SystemExit(main(os.environ))
