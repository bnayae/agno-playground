"""The lock for live runs in scripts/test-env.sh knows its own run by the start time."""

from pathlib import Path

import pytest

from tests.full_run.harness import FakeCluster

NOW = "Fri Jan 1 00:00:01 2027"


def take(cluster: FakeCluster, saved: str) -> tuple[int, str]:
    """Another run has the lock, with this start time. `ps` says that its process started at NOW."""
    cluster.write("lstart", f"{NOW}\n")
    cluster.live_lock.mkdir()
    (cluster.live_lock / "pid").write_text("4242")
    (cluster.live_lock / "started").write_text(saved)
    script = "source scripts/test-env.sh && _change_live_lock take"
    return cluster.execute("bash", "-c", script)


@pytest.mark.parametrize(
    "saved",
    [NOW, "Fri Jan 1 00:00:03 2027", "Thu Dec 31 23:59:59 2026", ""],
)
def test_lock_of_a_live_run_stays(tmp_path: Path, saved: str) -> None:
    assert take(FakeCluster(tmp_path), saved) == (0, "4242\n")


@pytest.mark.parametrize(
    "saved",
    ["Fri Jan 1 00:00:04 2027", "Thu Dec 31 23:59:58 2026", "not a time"],
)
def test_lock_of_another_process_goes_away(tmp_path: Path, saved: str) -> None:
    code, output = take(FakeCluster(tmp_path), saved)
    assert code == 0, output
    assert output == "removed the lock of a run that is gone (pid 4242)\ntaken\n"
