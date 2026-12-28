"""The rules of scripts/verify-chain.sh: the result, the exit code, and the cleanup."""

from collections.abc import Iterator

import pytest

from tests.full_run.harness import CLUSTER, LARGE, Runs, Scenario, start

FOUND = (LARGE, "digest", "coordinate", CLUSTER)


def _scenario(mode: str, **files: str) -> Scenario:
    return Scenario(
        ("verify-chain.sh", mode), FOUND, {name: f"{text}\n" for name, text in files.items()}
    )


SCENARIOS = {
    "cluster": _scenario("cluster"),
    "cluster, put-back refused": _scenario("cluster", refuse='"FEEDBACK_MODE": "digest"'),
    "cluster, delete refused": _scenario("cluster", refuse="delete from public.feedback"),
    "cluster, two sectors": _scenario("cluster", sector2="healthcare"),
    "local": _scenario("local"),
    "local, drop refused": _scenario("local", refuse="drop database"),
    "local, two sectors": _scenario("local", sector2="healthcare"),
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


def test_choice_of_the_model_makes_a_local_run_incomplete(runs: Runs) -> None:
    run = runs("local, two sectors")
    assert run.last_line.startswith("INCOMPLETE, not run: recall, after "), run.output
    assert run.code == 3


def test_choice_of_the_model_fails_a_run_in_the_cluster(runs: Runs) -> None:
    run = runs("cluster, two sectors")
    # The page reference/troubleshooting quotes this text.
    reason = "the Classifier gave NVDA 'technology' and AMD 'healthcare'. Recall needs one sector"
    assert f"FAIL recall: {reason}" in run.output, run.output
    assert run.last_line.startswith("FAILED recall, after "), run.output
    assert run.code == 1
