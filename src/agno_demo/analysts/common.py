"""Rules every Analyst follows, and the Feedback Digest line in its instructions."""

import logging
from collections.abc import Callable, Sequence

from agno_demo.digest import DigestSource, format_digest

ANALYST_RULES = [
    "Search by the company name, not only the ticker.",
    "If a search finds nothing, say so plainly. Do not invent facts.",
    "Answer in at most 5 short lines. Do not give investment advice.",
]

_log = logging.getLogger(__name__)


def digest_line(source: DigestSource | None, dimension: str) -> str:
    """The digest for one dimension. A store error must not end the run."""
    if source is None:
        return ""
    try:
        return format_digest(source.digest(dimension))
    except Exception:
        _log.warning("Feedback Digest for %s unavailable", dimension, exc_info=True)
        return f"Feedback Digest ({dimension}): unavailable."


def analyst_instructions(
    base: Sequence[str], source: DigestSource | None, dimension: str
) -> Callable[[], list[str]]:
    """agno calls this on every run, so each run reads the latest digest."""

    def instructions() -> list[str]:
        line = digest_line(source, dimension)
        return [*base, line] if line else list(base)

    return instructions
