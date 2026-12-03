"""Pydantic v2 request and response models for the API."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from api.scoring import QUESTION_IDS


class AssessmentCreate(BaseModel):
    """A submitted assessment: question ID -> ticked."""

    sector: str | None = Field(default=None, max_length=50)
    answers: dict[str, bool] = Field(min_length=1)

    @field_validator("answers")
    @classmethod
    def answers_use_known_question_ids(
        cls, answers: dict[str, bool]
    ) -> dict[str, bool]:
        """Reject question IDs that are not in data/questions.yml."""
        unknown = sorted(set(answers) - QUESTION_IDS)
        if unknown:
            raise ValueError(f"Unknown question IDs: {', '.join(unknown)}")
        return answers


class Gap(BaseModel):
    """An unanswered or "no" question."""

    question_id: str
    text: str
    subcategory: str
    weight: float
    subcategory_covered: bool


class AssessmentOut(BaseModel):
    """A saved assessment with its score and gaps.

    `score` and `data_version` are fixed when the assessment is saved. `gaps`
    is recomputed on every read from the stored answers and the current data,
    so it can differ from submission time if data_version has since changed.
    """

    id: int
    created_at: datetime
    sector: str | None
    score: float
    data_version: str
    gaps: list[Gap]
