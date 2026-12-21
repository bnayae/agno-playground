"""Our own tables: stored Scorecards and Feedback, plus the Feedback Digest (ADR 0004).

agno keeps its tables in the `ai` schema; these live next to them in `public`.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from pydantic import TypeAdapter
from sqlalchemy import DateTime, Engine, ForeignKey, String, Text, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from agno_demo.scorecard import Scorecard

NOTE_LIMIT = 200  # per note in the digest: five notes must not crowd the 8k context
DIGEST_NOTES = 5
_MEMBERS = TypeAdapter(list[str])


class Base(DeclarativeBase):
    pass


class EvaluationRow(Base):
    __tablename__ = "evaluations"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ticker: Mapped[str] = mapped_column(String(16))
    sector: Mapped[str] = mapped_column(String(64))
    scorecard_json: Mapped[str] = mapped_column(Text)
    members_called_json: Mapped[str] = mapped_column(Text)
    team_session_id: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FeedbackRow(Base):
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluations.run_id"), index=True)
    ticker: Mapped[str] = mapped_column(String(16))
    sector: Mapped[str] = mapped_column(String(64))
    dimension: Mapped[str] = mapped_column(String(32), index=True)
    rating: Mapped[int]
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


@dataclass(frozen=True)
class StoredEvaluation:
    run_id: str
    scorecard: Scorecard
    members_called: list[str]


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


class EvaluationStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def create_tables(self) -> None:
        Base.metadata.create_all(self._engine)

    def save_evaluation(
        self, run_id: str, scorecard: Scorecard, members_called: list[str], team_session_id: str
    ) -> None:
        with Session(self._engine) as session, session.begin():
            session.add(
                EvaluationRow(
                    run_id=run_id,
                    ticker=scorecard.ticker,
                    sector=scorecard.profile.sector,
                    scorecard_json=scorecard.model_dump_json(),
                    members_called_json=_MEMBERS.dump_json(members_called).decode(),
                    team_session_id=team_session_id,
                    created_at=datetime.now(UTC),
                )
            )

    def get_evaluation(self, run_id: str) -> StoredEvaluation | None:
        with Session(self._engine) as session:
            row = session.get(EvaluationRow, run_id)
            if row is None:
                return None
            return StoredEvaluation(
                run_id=row.run_id,
                scorecard=Scorecard.model_validate_json(row.scorecard_json),
                members_called=_MEMBERS.validate_json(row.members_called_json),
            )

    def add_feedback(self, run_id: str, ratings: Mapping[str, tuple[int, str]]) -> int:
        """Store one row per rated dimension. Raises KeyError for an unknown run."""
        with Session(self._engine) as session, session.begin():
            evaluation = session.get(EvaluationRow, run_id)
            if evaluation is None:
                raise KeyError(run_id)
            now = datetime.now(UTC)
            for dimension, (rating, note) in ratings.items():
                session.add(
                    FeedbackRow(
                        run_id=run_id,
                        ticker=evaluation.ticker,
                        sector=evaluation.sector,
                        dimension=dimension,
                        rating=rating,
                        note=note,
                        created_at=now,
                    )
                )
            return len(ratings)

    def feedback_rows(self, run_id: str) -> list[FeedbackRow]:
        with Session(self._engine, expire_on_commit=False) as session:
            query = select(FeedbackRow).where(FeedbackRow.run_id == run_id).order_by(FeedbackRow.id)
            return list(session.scalars(query))

    def digest(self, dimension: str) -> FeedbackDigest:
        """Average of all ratings for the dimension and its newest notes (ADR 0004)."""
        with Session(self._engine) as session:
            count, average = session.execute(
                select(func.count(FeedbackRow.id), func.avg(FeedbackRow.rating)).where(
                    FeedbackRow.dimension == dimension
                )
            ).one()
            notes = session.scalars(
                select(FeedbackRow.note)
                .where(FeedbackRow.dimension == dimension, FeedbackRow.note != "")
                .order_by(FeedbackRow.created_at.desc(), FeedbackRow.id.desc())
                .limit(DIGEST_NOTES)
            )
            return FeedbackDigest(
                dimension=dimension,
                count=int(count),
                average=None if average is None else round(float(average), 1),
                notes=list(notes),
            )
