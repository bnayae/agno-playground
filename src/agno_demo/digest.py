"""Feedback Digest: the short summary of past Feedback an Analyst gets (ADR 0004).

No project imports here: Analysts, the Team and the store all use it.
"""

from dataclasses import dataclass
from typing import Protocol

NOTE_LIMIT = 200  # per note: five notes must not crowd the 8k context
DIGEST_NOTES = 5


@dataclass(frozen=True)
class FeedbackDigest:
    dimension: str
    count: int
    average: float | None
    notes: list[str]


class DigestSource(Protocol):
    def digest(self, dimension: str) -> FeedbackDigest: ...


def format_digest(d: FeedbackDigest) -> str:
    head = f"Feedback Digest ({d.dimension}):"
    if d.count == 0 or d.average is None:
        return f"{head} no feedback yet."
    text = f"{head} avg {d.average:.1f} from {d.count} ratings."
    notes = [" ".join(n.split())[:NOTE_LIMIT] for n in d.notes]
    if notes:
        text += " Notes: " + "; ".join(f"'{n}'" for n in notes) + "."
    return text
