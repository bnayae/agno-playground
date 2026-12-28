"""The rules of scripts/verify-all.sh: the result, the exit code, and the settings."""

from collections.abc import Iterator

import pytest

from tests.full_run.harness import CLUSTER, HOST, LARGE, SMALL, Runs, Scenario, Settings, start

ALL_PARTS = ["m0 all", "m1 all", "m2 all", "chain cluster", "m5 models", "m6 confirm", "m7 all"]
FOUND = ("qwen2.5:1.5b", "learning", "tasks", CLUSTER)
# As in deploy/host: the fake `make up` sets the same values.
FOUND_HOST = (LARGE, "digest", "coordinate", HOST)
UNKNOWN = (SMALL, "digest", "coordinate", "http://192.0.2.1:11434")
UP_OUTPUT = [f"line {number} of make up" for number in range(1, 11)]


def _scenario(found: Settings = FOUND, **files: str) -> Scenario:
    names = {name.replace("_", "-"): f"{text}\n" for name, text in files.items()}
    return Scenario(("verify-all.sh",), found, names, fake_parts=True)


SCENARIOS = {
    "clean": _scenario(),
    # The chain also leaves the wrong mode behind, as one that was killed can do.
    "chain fails": _scenario(part_chain="FEEDBACK_MODE=learning\n3"),
    "m1 fails": _scenario(part_m1="1"),
    "wrong model": _scenario(part_m1=f"SYSTEM2_MODEL={SMALL}"),
    "wrong mode": _scenario(part_m1="FEEDBACK_MODE=learning"),
    "put back refused": _scenario(refuse='"TEAM_MODE": "tasks"'),
    "unknown Ollama": _scenario(UNKNOWN),
    "host": _scenario(FOUND_HOST),
    "host, make up fails": _scenario(FOUND_HOST, up_fails_cluster="\n".join(UP_OUTPUT)),
    "host, way back fails": _scenario(FOUND_HOST, up_fails_late_host="cannot delete deploy/ollama"),
}


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Runs]:
    with start(tmp_path_factory.mktemp("verify-all"), SCENARIOS) as started:
        yield started


def after_m0(count: int) -> list[str]:
    """The first `count` parts without m0, as the log shows them: with the right model and mode."""
    return [f"{part} {LARGE} digest" for part in ALL_PARTS[1:count]]


def test_clean_run_passes_and_puts_the_settings_back(runs: Runs) -> None:
    run = runs("clean")
    assert run.last_line.startswith("PASSED after "), run.output
    assert run.code == 0
    assert run.cluster.parts()[1:] == after_m0(7)
    assert run.cluster.settings() == FOUND


@pytest.mark.parametrize(("part", "code"), [("chain", 3), ("m1", 1)])
def test_failed_part_fails_the_run_but_not_the_other_parts(
    runs: Runs, part: str, code: int
) -> None:
    run = runs(f"{part} fails")
    assert f"FAIL {part} (exit code {code}, " in run.output
    assert run.last_line.startswith(f"FAILED {part} after "), run.output
    assert run.code == 1
    assert run.cluster.parts()[1:] == after_m0(7)
    assert run.cluster.settings() == FOUND


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("wrong model", f"the model of the app is '{SMALL}', not {LARGE}"),
        ("wrong mode", "the feedback mode of the app is 'learning', not digest"),
    ],
)
def test_wrong_model_or_mode_stops_the_run(runs: Runs, name: str, reason: str) -> None:
    run = runs(name)
    assert f"NOT RUN m2: stopped before m2: {reason}" in run.output, run.output
    assert run.last_line.startswith("FAILED (stopped before m2: "), run.output
    assert run.code == 2
    assert run.cluster.parts()[1:] == after_m0(2)
    assert run.cluster.settings() == FOUND


def test_refused_put_back_is_not_a_pass(runs: Runs) -> None:
    run = runs("put back refused")
    assert "WARN: the settings are not all back" in run.output, run.output
    assert run.last_line.startswith("FAILED put back after "), run.output
    assert run.code == 1


def test_unknown_ollama_stops_before_any_change(runs: Runs) -> None:
    run = runs("unknown Ollama")
    assert run.last_line.startswith("FAILED (the app uses the Ollama "), run.output
    assert "nothing was changed" in run.last_line
    assert run.code == 1
    assert run.cluster.log() == []
    assert run.cluster.settings() == UNKNOWN


def test_models_on_the_machine_move_to_the_cluster_and_back(runs: Runs) -> None:
    run = runs("host")
    # The reader must know it before it happens.
    assert run.output.index("reserves 6 GiB") < run.output.index("=== m0"), run.output
    assert run.last_line.startswith("PASSED after "), run.output
    assert run.code == 0
    assert run.cluster.log()[:2] == ["make up cluster", f"part m0 all {SMALL} digest"]
    assert run.cluster.settings() == FOUND_HOST


def test_failed_move_to_the_cluster_stops_the_run(runs: Runs) -> None:
    run = runs("host, make up fails")
    reason = "make up could not move the models to the cluster"
    assert all(line in run.output for line in UP_OUTPUT), run.output
    assert f"NOT RUN m0: {reason}" in run.output
    assert run.last_line.startswith(f"FAILED ({reason}"), run.output
    assert run.code == 1
    assert run.cluster.parts() == []
    assert run.cluster.log()[:2] == ["make up cluster", "make up host"]
    assert run.cluster.settings() == FOUND_HOST


def test_failed_way_back_to_the_machine_is_not_a_pass(runs: Runs) -> None:
    run = runs("host, way back fails")
    # All settings match again, but the Ollama pod can still be there.
    assert run.cluster.settings() == FOUND_HOST
    assert "cannot delete deploy/ollama" in run.output, run.output
    assert "  MODEL_SERVER=host make up\n" in run.output, run.output
    assert run.last_line.startswith("FAILED put back after "), run.output
    assert run.code == 1
