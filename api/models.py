"""ORM models for saved assessments."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.database import Base


class Assessment(Base):
    """One completed assessment and its score."""

    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    sector: Mapped[str | None] = mapped_column(String(50))
    score: Mapped[float] = mapped_column(Float)
    # api.scoring.DATA_VERSION at the time of scoring, e.g. "q1a2b3c4d-p5e6f7a8b".
    data_version: Mapped[str] = mapped_column(String(32))

    answers: Mapped[list["Answer"]] = relationship(
        back_populates="assessment", cascade="all, delete-orphan"
    )


class Answer(Base):
    """A single question's tick state within an assessment."""

    __tablename__ = "answers"

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"), index=True
    )
    # Question IDs from questions.yml; the longest today is 27 characters.
    question_id: Mapped[str] = mapped_column(String(50))
    value: Mapped[bool] = mapped_column(Boolean)

    assessment: Mapped[Assessment] = relationship(back_populates="answers")
