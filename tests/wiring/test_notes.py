"""The three ways in which a note of a reviewer reaches a later evaluation."""

import re

from tests.wiring.conftest import Client, Sql
from tests.wiring.fake_ollama import ASKED_ANALYSTS, FakeOllama
from tests.wiring.steps import evaluate, evaluate_and_approve, random_word, rate_market, references

MARKET_DIGEST = "Feedback Digest (market)"


def test_note_reaches_the_next_digest(client: Client, ollama: FakeOllama, sql: Sql) -> None:
    app, word = client("digest"), random_word()
    run_id = evaluate_and_approve(app, "NVDA")
    rate_market(app, run_id, word)
    assert sql(f"select run_id, dimension, rating, note from feedback where note = '{word}'") == [
        (run_id, "market", 2, word)
    ]

    ollama.reset()
    evaluate(app, "NVDA")
    for prompt in ollama.prompts("market"):
        digest = "".join(prompt.partition(MARKET_DIGEST)[2].splitlines()[:1])
        assert word in digest
    assert ollama.prompts("market")


def test_recall_stays_in_the_sector(client: Client, ollama: FakeOllama, sql: Sql) -> None:
    app, same_sector, other_sector = client("digest"), random_word(), random_word()
    run_id = evaluate_and_approve(app, "NVDA")
    rate_market(app, run_id, same_sector)
    rate_market(app, run_id, other_sector)
    # The fake Classifier gives every company the same sector, so the test moves one note.
    assert sql(
        "update ai.feedback_notes set meta_data = jsonb_set(meta_data, '{sector}', '\"other\"')"
        f" where content like '%{other_sector}%' returning meta_data->>'sector'"
    ) == [("other",)]

    ollama.reset()
    evaluate(app, "AMD")
    # An Analyst must get the note: the Leader alone is not enough. The other note reaches nobody.
    analysts = [references(r.prompt) for r in ollama.requests if r.role in ASKED_ANALYSTS]
    everyone = [references(r.prompt) for r in ollama.requests]
    assert any(same_sector in notes for notes in analysts)
    assert not any(other_sector in notes for notes in everyone)


def test_learning_mode(client: Client, ollama: FakeOllama, sql: Sql) -> None:
    app, words = client("learning"), [random_word(), random_word()]
    run_id = evaluate_and_approve(app, "NVDA")
    for word in words:
        rate_market(app, run_id, word)
    for word in words:
        rows = sql(f"select count(*) from ai.feedback_learnings where content like '%{word}%'")
        assert rows == [(1,)]

    ollama.reset()
    evaluate(app, "NVDA")
    assert ollama.prompts("market")
    for prompt in ollama.prompts("market"):
        learnings = re.findall(r"<relevant_learnings>(.*?)</relevant_learnings>", prompt, re.DOTALL)
        assert len(learnings) == 1
        assert all(word in learnings[0] for word in words)
        assert MARKET_DIGEST not in prompt
