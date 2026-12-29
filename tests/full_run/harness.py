"""Runs the real scripts of `scripts/` against a cluster that is only a folder.

Each run gets its own root folder. The scripts in it are links to the real files, so nothing here
is a copy of their code. All programs that could reach a cluster come from `fakes/`.
The scripts mostly wait, so the runs of one test file go at the same time (`start`).
"""

import os
import signal
import subprocess
import sys
from collections.abc import Callable, Generator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from agno_demo.profile import SECTORS

REPO = Path(__file__).parents[2]
FAKES = Path(__file__).parent / "fakes"
CLUSTER = "http://ollama:11434"
HOST = "http://host.docker.internal:11434"
SMALL = "qwen3:0.6b"
LARGE = "qwen3:1.7b"
PARTS = ("m0", "m1", "m2", "chain", "m5", "m6", "m7")
SETTINGS = ("SYSTEM2_MODEL", "FEEDBACK_MODE", "TEAM_MODE", "OLLAMA_HOST")
# Only for a script that hangs. A machine with a load above 150 needs many minutes for a good run.
LIMIT_S = 900


type Settings = tuple[str, str, str, str]


@dataclass(frozen=True)
class Scenario:
    """One run of a script: the settings that it finds, and files for the fake programs."""

    command: tuple[str, ...]
    found: Settings
    files: Mapping[str, str] = field(default_factory=dict[str, str])
    fake_parts: bool = False
    variables: Mapping[str, str] = field(default_factory=dict[str, str])


class FakeCluster:
    """A root folder with links to the real scripts, and the state of the fake programs."""

    def __init__(self, folder: Path) -> None:
        self.root = folder / "root"
        self.state = folder / "state"
        self._bin = folder / "bin"
        self._tmp = folder / "tmp"
        for path in (
            self.root / "scripts",
            self.state / "config",
            self.state / "pod",
            self._bin,
            self._tmp,
        ):
            path.mkdir(parents=True)
        for fake in FAKES.iterdir():
            if fake.name != "part":
                (self._bin / fake.name).symlink_to(fake)
        # The real program behind the one of the virtual environment. The scripts need no packages.
        (self._bin / "python3").symlink_to(Path(sys.executable).resolve())
        for script in (REPO / "scripts").glob("*.sh"):
            (self.root / "scripts" / script.name).symlink_to(script)
        (self.root / "Makefile").symlink_to(REPO / "Makefile")
        # verify-chain.sh reads the sectors from the code of the app.
        (self.root / "src").symlink_to(REPO / "src")
        self.write("log", "")
        self.write("refuse", "")
        self.write("memory", f"{16 * 1024**3}\n")
        self.write("sector1", "technology\n")
        self.write("sector2", "technology\n")
        self.write("members", '["Market Analyst"]\n')
        self.write("dimension", "market\n")
        self.write("copies", f"{len(SECTORS)} right copies in {len(SECTORS)} rows\n")

    def fake_parts(self) -> None:
        """Puts stubs in the place of the parts of verify-all.sh."""
        for part in PARTS:
            link = self.root / "scripts" / f"verify-{part}.sh"
            link.unlink()
            link.symlink_to(FAKES / "part")

    def write(self, name: str, text: str) -> None:
        (self.state / name).write_text(text)

    def set(self, settings: Settings) -> None:
        for name, value in zip(SETTINGS, settings, strict=True):
            self.write(f"config/{name}", f"{value}\n")
            self.write(f"pod/{name}", f"{value}\n")

    def settings(self) -> tuple[str, ...]:
        """The settings of the ConfigMap. The running app must use the same ones."""
        config, pod = (
            tuple((self.state / folder / name).read_text().strip() for name in SETTINGS)
            for folder in ("config", "pod")
        )
        assert pod == config
        return config

    def log(self) -> list[str]:
        return (self.state / "log").read_text().splitlines()

    def parts(self) -> list[str]:
        """The parts that ran, each with its arguments, the model and the feedback mode."""
        return [line.removeprefix("part ") for line in self.log() if line.startswith("part ")]

    def save_choice(self, text: str) -> None:
        """What `make model-server` saves: where the models run."""
        (self.root / "deploy").mkdir(exist_ok=True)
        (self.root / "deploy" / ".model-server").write_text(text)

    def start(
        self, command: Sequence[str | Path], variables: Mapping[str, str] | None = None
    ) -> subprocess.Popen[str]:
        """Starts a program in the root folder, in a process group of its own."""
        # Nothing comes from the shell of the reader: no kube config, no saved choice, and no real
        # lock for live runs, which is in TMPDIR. On a Mac, bash is then /bin/bash 3.2.
        environment = {
            "PATH": f"{self._bin}:/usr/bin:/bin:/usr/sbin:/sbin",
            "HOME": str(self._tmp),
            "TMPDIR": str(self._tmp),
            "KUBECONFIG": str(self._tmp / "no-kube-config"),
            "DOCKER_HOST": f"unix://{self._tmp}/no-docker",
            "FAKE_STATE": str(self.state),
            # On a very busy machine, a fake answer can take longer than the real limits.
            "SQL_LIMIT_S": str(LIMIT_S),
            "CLEANUP_LIMIT_S": str(LIMIT_S),
            **(variables or {}),
        }
        return subprocess.Popen(
            command,
            cwd=self.root,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )

    def execute(
        self, *command: str | Path, variables: Mapping[str, str] | None = None
    ) -> tuple[int, str]:
        """Returns the exit code and the output of a program."""
        process = self.start(command, variables)
        try:
            output, _ = process.communicate(timeout=LIMIT_S)
        except subprocess.TimeoutExpired:
            # First the way that lets the script stop its own programs.
            process.terminate()
            try:
                output, _ = process.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                raise
            raise AssertionError(f"{command} did not end in {LIMIT_S} s:\n{output}") from None
        unexpected = self.state / "unexpected"
        assert not unexpected.exists(), f"{unexpected.read_text()}\n{output}"
        return process.returncode, output

    def run(
        self, script: str, *arguments: str, variables: Mapping[str, str] | None = None
    ) -> tuple[int, str]:
        """Runs a script of `scripts/`."""
        result = self.execute(self.root / "scripts" / script, *arguments, variables=variables)
        assert not self.live_lock.exists(), "the lock is still there"
        return result

    def make(self, *arguments: str) -> tuple[int, str]:
        """Runs the real make with the real Makefile. The one in `fakes/` is for the scripts."""
        return self.execute("/usr/bin/make", *arguments)

    @property
    def live_lock(self) -> Path:
        return self._tmp / "agno-demo-live.lock"


@dataclass(frozen=True)
class Run:
    """A finished run."""

    cluster: FakeCluster
    code: int
    output: str

    @property
    def last_line(self) -> str:
        return self.output.rstrip().splitlines()[-1]


type Runs = Callable[[str], Run]


def _play(folder: Path, scenario: Scenario) -> Run:
    cluster = FakeCluster(folder)
    if scenario.fake_parts:
        cluster.fake_parts()
    cluster.set(scenario.found)
    for name, text in scenario.files.items():
        cluster.write(name, text)
    return Run(cluster, *cluster.run(*scenario.command, variables=scenario.variables))


@contextmanager
def start(folder: Path, scenarios: Mapping[str, Scenario]) -> Generator[Runs]:
    """Starts all scenarios. The value waits for one of them by its name."""
    with ThreadPoolExecutor(max_workers=len(scenarios)) as pool:
        runs = {
            name: pool.submit(_play, folder / str(number), scenario)
            for number, (name, scenario) in enumerate(scenarios.items())
        }
        yield lambda name: runs[name].result()
