"""The rules of scripts/verify-chain.sh: the result, the exit code, and the cleanup."""

from collections.abc import Iterator

import pytest

from tests.full_run.harness import CLUSTER, LARGE, Runs, Scenario, start

FOUND = (LARGE, "digest", "coordinate", CLUSTER)


def _scenario(mode: str, **files: str) -> Scenario:
    return Scenario(
        ("verify-chain.sh", mode), FOUND, {name: f"{text}\n" for name, text in files.items()}
    )


MODES = ("cluster", "local")
NEWS_ONLY = '["News Analyst"]'
# Faults of recall. In each one, evaluation 2 is in the sector healthcare.
BROKEN = {
    "copy for another sector": {
        "sector2": "healthcare",
        "recalled": "same-healthcare\nsame-technology",
    },
    "moved note": {"sector2": "healthcare", "recalled": "same-healthcare\nother"},
    "no copy": {"sector2": "healthcare", "recalled": ""},
    "wrong number of copies": {
        "sector2": "healthcare",
        "copies": "11 right copies in 11 rows",
    },
    "unknown sector": {"sector2": "space travel"},
}
REASONS = {
    "copy for another sector": "spans with a note that is not for this sector: '1'",
    "moved note": "spans with a note that is not for this sector: '1'",
    "no copy": "Analyst model calls with the copy for this sector: '0'",
    "wrong number of copies": "'11 right copies in 11 rows' (expected 12 right copies in 12 rows)",
    "unknown sector": "'space travel', which is not in SECTORS",
}

SCENARIOS = {
    "cluster": _scenario("cluster"),
    "cluster, put-back refused": _scenario("cluster", refuse='"FEEDBACK_MODE": "digest"'),
    "cluster, delete refused": _scenario("cluster", refuse="delete from public.feedback"),
    "cluster, two sectors": _scenario("cluster", sector2="healthcare"),
    "cluster, no market score": _scenario("cluster", dimension="news"),
    "cluster, no Market Analyst": _scenario("cluster", members=NEWS_ONLY),
    "local": _scenario("local"),
    "local, drop refused": _scenario("local", refuse="drop database"),
    "local, two sectors": _scenario("local", sector2="healthcare"),
    "local, sector with a space": _scenario("local", sector2="real estate"),
    "local, no market score": _scenario("local", dimension="news"),
    "local, no Market Analyst": _scenario("local", members=NEWS_ONLY),
    **{
        f"{mode}, {name}": _scenario(mode, **files)
        for mode in MODES
        for name, files in BROKEN.items()
    },
}


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Runs]:
    with start(tmp_path_factory.mktemp("verify-chain"), SCENARIOS) as started:
        yield started


def test_clean_run_in_the_cluster_passes(runs: Runs) -> None:
    run = runs("cluster")
    assert run.last_line.startswith("PASSED after "), run.output
    assert run.code == 0
    # Evaluation 3 ran in the mode learning. Then the notes went away and the mode came back.
    assert run.cluster.log() == [
        "evaluate NVDA",
        "evaluate AMD",
        'patch {"data": {"FEEDBACK_MODE": "learning"}}',
        "evaluate NVDA",
        "delete notes",
        'patch {"data": {"FEEDBACK_MODE": "digest"}}',
    ]
    assert run.cluster.settings() == FOUND


@pytest.mark.parametrize(
    ("name", "left"),
    [
        ("cluster, put-back refused", "FEEDBACK_MODE is not back to digest"),
        ("cluster, delete refused", "notes with verify-chain-"),
    ],
)
def test_failed_cleanup_in_the_cluster_is_not_a_pass(runs: Runs, name: str, left: str) -> None:
    run = runs(name)
    assert "PASS learning_in_trace" in run.output, run.output
    assert run.last_line.startswith(f"FAILED cleanup (left behind: {left}"), run.output
    assert run.code == 1


def test_clean_local_run_passes_and_drops_its_database(runs: Runs) -> None:
    run = runs("local")
    assert run.last_line.startswith("PASSED after "), run.output
    assert run.code == 0
    log = run.cluster.log()
    created = log[0].removeprefix("create ")
    assert log[-1] == f"drop database if exists {created} with (force)"


def test_refused_drop_of_the_database_is_not_a_pass(runs: Runs) -> None:
    run = runs("local, drop refused")
    created = run.cluster.log()[0].removeprefix("create ")
    left = f"test database {created}"
    assert run.last_line.startswith(f"FAILED cleanup (left behind: {left})"), run.output
    assert run.code == 1


@pytest.mark.parametrize(
    ("name", "sector"),
    [
        ("cluster, two sectors", "healthcare"),
        ("local, two sectors", "healthcare"),
        ("local, sector with a space", "real estate"),
    ],
)
def test_recall_does_not_need_one_sector(runs: Runs, name: str, sector: str) -> None:
    run = runs(name)
    assert "PASS recall" in run.output, run.output
    calls = f"sectors: NVDA 'technology', AMD '{sector}'. The note reached 1 Analyst model call(s)"
    assert calls in run.output, run.output
    assert run.last_line.startswith("PASSED after "), run.output
    assert run.code == 0


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("fault", BROKEN)
def test_fault_of_recall_fails_every_run(runs: Runs, mode: str, fault: str) -> None:
    run = runs(f"{mode}, {fault}")
    line = next((x for x in run.output.splitlines() if x.startswith("FAIL recall: ")), "")
    assert REASONS[fault] in line, run.output
    assert run.last_line.startswith("FAILED recall, after "), run.output
    assert run.code == 1


# The page reference/troubleshooting quotes these reasons.
NO_SCORE = "evaluation 1 has no market score, so there is no market note"
NOT_ASKED = "the Leader did not ask the Market Analyst"


@pytest.mark.parametrize(
    ("name", "checks", "reason"),
    [
        ("no market score", "feedback learning digest_in_trace recall", NO_SCORE),
        ("no Market Analyst", "digest_in_trace", NOT_ASKED),
    ],
)
def test_choice_of_the_model_makes_a_local_run_incomplete(
    runs: Runs, name: str, checks: str, reason: str
) -> None:
    run = runs(f"local, {name}")
    assert f"NOT RUN digest_in_trace: {reason}" in run.output, run.output
    assert run.last_line.startswith(f"INCOMPLETE, not run: {checks}, after "), run.output
    assert run.code == 3


@pytest.mark.parametrize(
    ("name", "checks", "reason"),
    [
        (
            "no market score",
            "feedback learning digest_in_trace recall learning_in_trace",
            NO_SCORE,
        ),
        ("no Market Analyst", "digest_in_trace learning_in_trace", NOT_ASKED),
    ],
)
def test_choice_of_the_model_fails_a_run_in_the_cluster(
    runs: Runs, name: str, checks: str, reason: str
) -> None:
    run = runs(f"cluster, {name}")
    assert f"FAIL digest_in_trace: {reason}" in run.output, run.output
    assert run.last_line.startswith(f"FAILED {checks}, after "), run.output
    assert run.code == 1
