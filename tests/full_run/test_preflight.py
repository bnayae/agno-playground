"""scripts/preflight.sh warns about the memory of Docker, and never stops because of it."""

from pathlib import Path

import pytest

from tests.full_run.harness import FakeCluster

MIB = 1024**2


def preflight(cluster: FakeCluster) -> tuple[int, str]:
    return cluster.run("preflight.sh", "docker-desktop", "agno-demo")


def test_docker_off_is_a_warning(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("docker-off", "")
    warning = "WARN: cannot read the memory of Docker (is Docker running?)\n"
    assert preflight(cluster) == (0, warning)


@pytest.mark.parametrize(
    ("choice", "mib", "warning"),
    [
        # 9.6 GiB are 9830 MiB, and 3.6 GiB are 3686 MiB.
        ("cluster\n", 9830, ""),
        ("cluster\n", 9829, "Docker has 9.5 GiB of memory; 9.6 GiB needed with the models in"),
        ("cluster\n", 512, "Docker has 0.5 GiB of memory; 9.6 GiB needed"),
        ("host\n", 3686, ""),
        ("host\n", 3685, "Docker has 3.5 GiB of memory; 3.6 GiB needed with the models on"),
        # `make up` reports the wrong choice. preflight.sh takes the default.
        ("clutser\n", 9830, ""),
        ("clutser\n", 8192, "Docker has 8.0 GiB of memory; 9.6 GiB needed"),
    ],
)
def test_limit_of_the_memory(tmp_path: Path, choice: str, mib: int, warning: str) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.save_choice(choice)
    cluster.write("memory", f"{mib * MIB}\n")
    code, output = preflight(cluster)
    assert code == 0, output
    if warning:
        assert output.startswith(f"WARN: {warning}"), output
        assert output.count("\n") == 1
    else:
        assert output == ""
