"""The commands that write into site/ wait for each other: make docs, docs-check and test-fast."""

import fcntl
from pathlib import Path

import pytest

from tests.full_run.harness import FakeCluster

WAITING = "waiting for another run in this folder"


def site(folder: Path) -> FakeCluster:
    cluster = FakeCluster(folder)
    (cluster.root / "site" / "node_modules").mkdir(parents=True)
    cluster.write("npm-output", "the output of npm\n")
    cluster.write("npm-code", "0\n")
    return cluster


@pytest.mark.parametrize(("target", "last"), [("docs", "build"), ("docs-check", "--strict")])
def test_site_command_runs_npm(tmp_path: Path, target: str, last: str) -> None:
    cluster = site(tmp_path)
    code, output = cluster.make(target)
    assert code == 0, output
    assert WAITING not in output
    assert cluster.log()[-1].endswith(last)


@pytest.mark.parametrize("target", ["docs", "docs-check"])
def test_site_command_waits_for_the_other_one(tmp_path: Path, target: str) -> None:
    cluster = site(tmp_path)
    with (cluster.root / "site" / ".docs.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        code, output = cluster.make(target, "DOCS_WAIT_S=1")
        assert code != 0
        assert WAITING in output
        assert "still has" in output
        assert cluster.log() == []


def test_command_inside_the_lock_does_not_wait_for_itself(tmp_path: Path) -> None:
    cluster = site(tmp_path)
    lock = cluster.root / "scripts" / "site-lock.sh"
    code, output = cluster.execute("bash", "-c", f"{lock} /usr/bin/make docs DOCS_WAIT_S=1 3>&2")
    assert code == 0, output
    assert WAITING not in output
    assert cluster.log() == ["npm run build"]


def test_lock_holds_without_descriptor_3(tmp_path: Path) -> None:
    cluster = site(tmp_path)
    lock = cluster.root / "scripts" / "site-lock.sh"
    # The inner one does not know that it runs inside the lock, so it is a second run.
    code, output = cluster.execute(
        "bash",
        "-c",
        f"{lock} env -u SITE_LOCK_HELD {lock} echo both 3>&-",
        variables={"DOCS_WAIT_S": "1"},
    )
    assert code == 1
    assert WAITING in output
    assert "both" not in output
