"""The recipes of the Makefile that decide something: the ports and the end of an evaluation."""

import json
from pathlib import Path

import pytest

from tests.full_run.harness import FakeCluster

ALL_PORTS = "7777\n18888\n5432\n11434\n"


def warnings(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith("WARN")]


def forwards(cluster: FakeCluster) -> set[str]:
    return {line.removeprefix("forward ") for line in cluster.log()}


def test_ports_uses_the_default_ports(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    code, output = cluster.make("ports")
    assert code == 0, output
    assert warnings(output) == []
    assert "Postgres    localhost:5432 (agno/agno, db agno)" in output
    assert "Ollama      http://localhost:11434\n" in output
    assert forwards(cluster) == {
        "app 7777:7777",
        "aspire-dashboard 18888:18888",
        "postgres 5432:5432",
        "ollama 11434:11434",
    }


def test_ports_warns_for_each_port_in_use(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("used-ports", ALL_PORTS)
    _, output = cluster.make("ports")
    assert [line.partition(". Try: ")[2] for line in warnings(output)] == [
        "make ports APP_PORT=7778",
        "make ports ASPIRE_UI_PORT=18898",
        "make ports PG_PORT=5433",
        "make ports OLLAMA_LOCAL_PORT=11435",
    ]


def test_ports_can_all_change(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("used-ports", ALL_PORTS)
    _, output = cluster.make(
        "ports", "APP_PORT=7778", "ASPIRE_UI_PORT=18898", "PG_PORT=5433", "OLLAMA_LOCAL_PORT=11435"
    )
    assert warnings(output) == []
    assert "Postgres    localhost:5433 (" in output
    assert "Ollama      http://localhost:11435\n" in output
    assert forwards(cluster) == {
        "app 7778:7777",
        "aspire-dashboard 18898:18888",
        "postgres 5433:5432",
        "ollama 11435:11434",
    }


def test_ports_leaves_the_ollama_of_the_host_alone(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.save_choice("host\n")
    cluster.write("used-ports", "11434\n")
    # The variable is for the forward. The Ollama of the host keeps its own address.
    _, output = cluster.make("ports", "OLLAMA_LOCAL_PORT=11435")
    assert warnings(output) == []
    assert "Ollama      http://localhost:11434 (on this machine)" in output
    assert not any(line.startswith("ollama ") for line in forwards(cluster))


HINT = "Not saved yet: make review R=<run_id> D=approve (or D=reject)"
NOTHING = "No result to review"
RUNNING = "can still be running in the pod"


def test_evaluate_shows_the_reply_and_the_hint(tmp_path: Path) -> None:
    code, output = FakeCluster(tmp_path).make("evaluate", "T=NVDA")
    assert code == 0, output
    assert '    "run_id": "run-1",\n' in output
    assert output.splitlines()[-1] == HINT
    assert "\ntook " in output
    assert NOTHING not in output


@pytest.mark.parametrize(
    ("reply", "shown"),
    [
        ("", "the app sent an empty reply with HTTP status 502"),
        ('{"detail": "unknown ticker, or Yahoo returned no data: ZZZZQQ"}', "unknown ticker"),
        ("Internal Server Error", "Internal Server Error"),
        ('{"run_id": "run-1", "status": "failed"}', '"status": "failed"'),
        ('{"run_id": "", "status": "paused"}', '"status": "paused"'),
        ('["run_id"]', '"run_id"'),
    ],
)
def test_evaluate_without_a_result_gives_no_hint(tmp_path: Path, reply: str, shown: str) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("evaluate-reply", reply)
    cluster.write("evaluate-code", "502")
    code, output = cluster.make("evaluate", "T=NVDA")
    assert code != 0
    assert shown in output
    assert "HTTP status 502" in output
    assert output.count(NOTHING) == 1, output
    assert HINT not in output
    assert RUNNING not in output
    assert "Traceback" not in output


@pytest.mark.parametrize(("curl", "running"), [("28", True), ("52", False)])
def test_evaluate_without_an_answer(tmp_path: Path, curl: str, running: bool) -> None:
    cluster = FakeCluster(tmp_path)
    cluster.write("evaluate-exit", curl)
    code, output = cluster.make("evaluate", "T=NVDA")
    assert code != 0
    assert f"curl: ({curl})" in output
    assert output.count(NOTHING) == 1, output
    assert HINT not in output
    assert (RUNNING in output) is running


def smoke(cluster: FakeCluster, **reply: object) -> str:
    cluster.write("agent-reply", json.dumps({"run_id": "run-1", **reply}))
    code, output = cluster.make("smoke")
    assert code != 0
    return output


@pytest.mark.parametrize("tools", [[], ["price_trend"]])
def test_smoke_after_a_failed_run_does_not_blame_the_model(
    tmp_path: Path, tools: list[str]
) -> None:
    failed = "Server disconnected without sending a response."
    output = smoke(FakeCluster(tmp_path), status="ERROR", content=failed, tools=tools)
    assert f"FAIL smoke: the run failed: {failed}" in output
    assert "First look at the memory" in output
    assert "12421" not in output
    assert "qwen2.5" not in output


def test_smoke_with_an_empty_answer_names_the_bug_of_agno(tmp_path: Path) -> None:
    output = smoke(FakeCluster(tmp_path), status="COMPLETED", content="", tools=["price_trend"])
    assert "FAIL smoke: empty answer or no tool call" in output
    assert "Possible agno #12421" in output
    assert "memory" not in output


def test_smoke_with_a_tool_call_and_an_answer_passes(tmp_path: Path) -> None:
    cluster = FakeCluster(tmp_path)
    reply = {"run_id": "run-1", "status": "COMPLETED", "content": "Up.", "tools": ["price_trend"]}
    cluster.write("agent-reply", json.dumps(reply))
    code, output = cluster.make("smoke")
    assert "PASS smoke" in output
    assert code == 0
