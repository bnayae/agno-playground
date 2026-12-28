"""scripts/check-docs.sh shows every line of a failed npm script."""

from pathlib import Path

from tests.full_run.harness import FakeCluster


def test_failed_check_prints_all_problems(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    (cluster.root / "site" / "node_modules").mkdir(parents=True)
    problems = [f"lessons/{n}: tag m{n} not found" for n in range(9)]
    cluster.write("npm-output", "\n".join(problems) + "\n")
    cluster.write("npm-code", "1\n")
    code, output = cluster.run("check-docs.sh", "samples")
    assert "FAIL samples: " in output
    assert [line for line in output.splitlines() if "not found" in line] == problems
    assert code == 1
