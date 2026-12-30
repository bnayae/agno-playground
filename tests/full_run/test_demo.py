"""make demo starts everything in the right order, and stops early with a clear message."""

import os
import time
from pathlib import Path

import pytest

from tests.full_run.harness import FakeCluster

STARTED = [
    "make up",
    "make ports APP_PORT=7777 ASPIRE_UI_PORT=18888 PG_PORT=5432 OLLAMA_LOCAL_PORT=11434",
    "open http://localhost:18888",
    "open https://os.agno.com",
]


def test_demo_starts_everything_when_docker_is_off(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("docker-off", "")
    cluster.write("kubernetes-off", "2")
    code, output = cluster.make("demo")
    assert code == 0, output
    assert cluster.log() == ["docker desktop start", *STARTED]
    assert output.count("Waiting for Kubernetes") == 1


def test_demo_leaves_a_running_docker_alone(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    code, output = cluster.make("demo")
    assert code == 0, output
    assert cluster.log() == STARTED


def test_demo_uses_the_ports_of_the_reader(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("used-ports", "7777\n18888\n5432\n11434\n")
    ports = ("APP_PORT=7001", "ASPIRE_UI_PORT=7002", "PG_PORT=7003", "OLLAMA_LOCAL_PORT=7004")
    code, output = cluster.make("demo", *ports)
    assert code == 0, output
    assert f"make ports {' '.join(ports)}" in cluster.log()
    assert "open http://localhost:7002" in cluster.log()
    assert "connect to http://localhost:7001" in output


def test_demo_goes_around_the_ports_of_other_containers(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("docker-off", "")
    # They are free until Docker starts.
    cluster.write("ports-of-docker", "18888\n5432\n11434\n")
    code, output = cluster.make("demo")
    assert code == 0, output
    ports = "APP_PORT=7777 ASPIRE_UI_PORT=18898 PG_PORT=5433 OLLAMA_LOCAL_PORT=11435"
    assert f"make ports {ports}" in cluster.log()
    assert "open http://localhost:18898" in cluster.log()
    assert "Port 18888 is in use, so the demo uses 18898 (ASPIRE_UI_PORT)." in output


def test_demo_stops_when_the_other_port_is_taken_too(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("used-ports", "18888\n18898\n")
    code, output = cluster.make("demo")
    assert code != 0
    assert "make demo ASPIRE_UI_PORT=<port>" in output
    assert cluster.log() == ["make up"]


def test_demo_stops_first_when_the_port_of_the_app_is_taken(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("docker-off", "")
    cluster.write("used-ports", "7777\n")
    code, output = cluster.make("demo")
    assert code != 0
    assert "port 7777 is in use" in output
    assert "make demo APP_PORT=7778" in output
    assert cluster.log() == []


def test_demo_stops_when_docker_does_not_start(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("docker-off", "")
    cluster.write("docker-broken", "")
    code, output = cluster.make("demo")
    assert code != 0
    assert "Docker Desktop did not start" in output
    assert cluster.log() == ["docker desktop start"]


def test_demo_waits_for_a_docker_that_starts_slowly(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("docker-off", "")
    cluster.write("docker-slow", "1\n2\n")
    code, output = cluster.make("demo")
    assert code == 0, output
    assert cluster.log() == ["docker desktop start", *STARTED]


def test_demo_names_a_docker_desktop_that_hangs(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("docker-off", "")
    cluster.write("docker-hangs", "")
    code, output = cluster.make("demo", "WAIT_S=1")
    assert code != 0
    assert "Quit Docker Desktop, then run make demo again" in output
    assert cluster.log() == ["docker desktop start"]


def test_demo_does_not_wait_forever_for_one_answer_of_docker(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("docker-blocks", "")
    code, output = cluster.make("demo", "WAIT_S=1", "ANSWER_S=1")
    assert code != 0
    assert "Quit Docker Desktop, then run make demo again" in output
    assert cluster.log() == ["docker desktop start"]


def test_a_signal_to_the_script_ends_the_ports(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("ports-stay", "")
    process = cluster.start([cluster.root / "scripts" / "demo.sh"])
    ports = cluster.state / "ports-stay"
    end = time.monotonic() + 60
    while not ports.read_text().strip() and time.monotonic() < end:
        time.sleep(0.1)
    pid = int(ports.read_text().split()[1])
    process.terminate()
    # The output ends only when no program of the run is left.
    process.communicate(timeout=60)
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_demo_stops_when_kubernetes_does_not_answer(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("kubernetes-off", "1000000")
    code, output = cluster.make("demo", "WAIT_S=1")
    assert code != 0
    assert "Kubernetes does not answer" in output
    assert cluster.log() == []


def test_demo_opens_nothing_when_up_fails(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("up-fails", "")
    code, output = cluster.make("demo")
    assert code != 0
    assert "make up failed" in output
    assert cluster.log() == ["make up"]


def test_demo_needs_the_ollama_of_the_host(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    script = cluster.root / "scripts" / "model-server.sh"
    script.unlink()
    script.write_text('#!/bin/sh\n[ "$1" = show ] && echo host && exit\necho no Ollama\nexit 1\n')
    script.chmod(0o755)
    code, output = cluster.make("demo")
    assert code != 0
    assert "no Ollama" in output
    assert cluster.log() == []


@pytest.mark.parametrize("target", ["demo", "demo-down"])
def test_another_cluster_is_refused(tmp_path: Path, target: str) -> None:
    cluster = FakeCluster(tmp_path)
    code, output = cluster.make(target, "KUBE_CONTEXT=production")
    assert code != 0
    assert "is not docker-desktop" in output
    assert cluster.log() == []


def test_demo_down_only_scales(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    code, output = cluster.make("demo-down")
    assert code == 0, output
    assert cluster.log() == ["scale 0"]
