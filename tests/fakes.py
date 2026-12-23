"""Shared test doubles (no network)."""

from collections.abc import Sequence

from agno.knowledge.document.base import Document

from agno_demo.decision import Decision, DecisionError, Question
from agno_demo.digest import FeedbackDigest
from agno_demo.profile import CompanyInfo, CompanyProfile
from agno_demo.runner import MemberReply, TeamResult
from agno_demo.scorecard import DimensionScore, Scorecard

GOOD_DECISIONS = [
    Decision(question_id="sector", answer="technology", confidence=0.5),
    Decision(question_id="stage", answer="growth", confidence=0.5),
    Decision(question_id="risk_tier", answer=3.6, confidence=0.5),
    Decision(question_id="trend_window", answer="quarter", confidence=0.5),
]


class FakeDecisionModel:
    def __init__(self, decisions: list[Decision] | None = None, fail: bool = False) -> None:
        self.decisions = GOOD_DECISIONS if decisions is None else decisions
        self.fail = fail

    def decide(self, evidence: str, questions: Sequence[Question]) -> list[Decision]:
        if self.fail:
            raise DecisionError("no valid answer for stage")
        return self.decisions


class FakeFetch:
    def __init__(self, info: CompanyInfo | None = None, error: Exception | None = None) -> None:
        self.info = CompanyInfo(name="NVIDIA Corporation") if info is None else info
        self.error = error
        self.calls: list[str] = []

    def __call__(self, ticker: str) -> CompanyInfo:
        self.calls.append(ticker)
        if self.error is not None:
            raise self.error
        return self.info


def fake_scorecard(ticker: str) -> Scorecard:
    profile = CompanyProfile(
        ticker=ticker,
        sector="technology",
        stage="mature",
        risk_tier=4,
        trend_window="quarter",
        decisions=[],
    )
    dims = [DimensionScore(dimension="market", score=2, rationale="Falling.")]
    return Scorecard(
        ticker=ticker, profile=profile, dimensions=dims, verdict="Neutral", confidence=0.6
    )


class FakeDigests:
    """DigestSource double: fixed digests per dimension, or an error."""

    def __init__(self, error: Exception | None = None) -> None:
        self.digests: dict[str, FeedbackDigest] = {}
        self.error = error

    def digest(self, dimension: str) -> FeedbackDigest:
        if self.error is not None:
            raise self.error
        return self.digests.get(dimension, FeedbackDigest(dimension, 0, None, []))


class FakeTeamRunner:
    def __init__(
        self, members: list[MemberReply] | None = None, error: Exception | None = None
    ) -> None:
        self.calls: list[tuple[str, str]] = []
        self.sectors: list[str] = []
        self.members = [MemberReply("Market Analyst", "Down.")] if members is None else members
        self.error = error

    def __call__(self, prompt: str, session_id: str, sector: str) -> TeamResult:
        self.calls.append((prompt, session_id))
        self.sectors.append(sector)
        if self.error is not None:
            raise self.error
        return TeamResult(
            content="Leader text", members=self.members, run_id="run-1", session_id=session_id
        )


class FakeWriter:
    def __init__(self, error: Exception | None = None) -> None:
        self.results: list[TeamResult] = []
        self.error = error

    def __call__(self, result: TeamResult, ticker: str, profile: CompanyProfile) -> Scorecard:
        self.results.append(result)
        if self.error is not None:
            raise self.error
        dims = [DimensionScore(dimension="market", score=2, rationale="Falling.")]
        return Scorecard(
            ticker=ticker, profile=profile, dimensions=dims, verdict="Neutral", confidence=0.6
        )


class FakeNoteIndex:
    """NoteIndex double: records notes, or raises (the embedder is down)."""

    def __init__(self, error: Exception | None = None, fail_dimension: str | None = None) -> None:
        self.notes: list[dict[str, str]] = []
        self.error = error
        self.fail_dimension = fail_dimension

    def add_note(self, *, run_id: str, ticker: str, sector: str, dimension: str, note: str) -> None:
        if self.error is not None and self.fail_dimension in (None, dimension):
            raise self.error
        self.notes.append(
            {
                "run_id": run_id,
                "ticker": ticker,
                "sector": sector,
                "dimension": dimension,
                "note": note,
            }
        )


class FakeVectorDb:
    """Records note writes and searches. fail_writes: the embedder or Postgres is down."""

    def __init__(self, fail_writes: bool = False) -> None:
        self.fail_writes = fail_writes
        self.writes: list[tuple[str, list[Document]]] = []
        self.searches: list[object] = []

    def exists(self) -> bool:
        return True

    def upsert_available(self) -> bool:
        return True

    def content_hash_exists(self, content_hash: str, user_id: str | None = None) -> bool:
        return False

    def upsert(
        self,
        content_hash: str,
        documents: list[Document],
        filters: dict[str, object] | None = None,
        user_id: str | None = None,
    ) -> None:
        if self.fail_writes:
            raise RuntimeError("embedder down")
        self.writes.append((content_hash, documents))

    def search(self, query: str, limit: int = 5, filters: object = None) -> list[Document]:
        self.searches.append(filters)
        return []

    async def async_search(
        self, query: str, limit: int = 5, filters: object = None
    ) -> list[Document]:
        self.searches.append(filters)
        return []
