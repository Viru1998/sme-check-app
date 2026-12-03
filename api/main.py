"""
SME Check API.

The schema is managed by Alembic, not created on startup. Run from the repo
root (api/scoring.py imports the top-level scoring.py):
    alembic upgrade head            # create or update the tables first
    uvicorn api.main:app --reload
"""

from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy.orm import Session

from api import scoring
from api.database import get_db
from api.models import Answer, Assessment
from api.schemas import AssessmentCreate, AssessmentOut

app = FastAPI(title="SME Check API")

DbSession = Annotated[Session, Depends(get_db)]


def as_utc(value: datetime) -> datetime:
    """Mark a naive timestamp as UTC.

    SQLite stores func.now() as naive UTC and drops the timezone; databases
    that keep it (e.g. PostgreSQL) are returned unchanged.
    """
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def to_out(assessment: Assessment) -> AssessmentOut:
    """Build the response, recomputing gaps from the stored answers."""
    answers = {a.question_id: a.value for a in assessment.answers}
    return AssessmentOut(
        id=assessment.id,
        created_at=as_utc(assessment.created_at),
        sector=assessment.sector,
        score=assessment.score,
        data_version=assessment.data_version,
        gaps=scoring.gaps(answers),
    )


@app.post(
    "/assessments",
    response_model=AssessmentOut,
    status_code=status.HTTP_201_CREATED,
)
def create_assessment(payload: AssessmentCreate, db: DbSession) -> AssessmentOut:
    """Score and save an assessment. Unknown question IDs are rejected with 422."""
    assessment = Assessment(
        sector=payload.sector,
        score=scoring.score(payload.answers),
        data_version=scoring.DATA_VERSION,
        answers=[
            Answer(question_id=question_id, value=value)
            for question_id, value in payload.answers.items()
        ],
    )
    db.add(assessment)
    db.commit()
    db.refresh(assessment)  # load the server-generated created_at
    return to_out(assessment)


@app.get("/assessments/{assessment_id}", response_model=AssessmentOut)
def read_assessment(assessment_id: int, db: DbSession) -> AssessmentOut:
    """Return a saved assessment, or 404 if it does not exist."""
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Assessment {assessment_id} not found",
        )
    return to_out(assessment)
