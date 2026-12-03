"""Tests for the SME Check API routes.

Each test gets its own in-memory SQLite database. StaticPool keeps a single
connection, so every session (the app's and the test's) sees the same data.
get_db is overridden to use it, and the tables are created before and dropped
after each test.
"""

import re
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, func, inspect, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import scoring as core
from api import scoring
from api.database import Base, get_db
from api.main import app
from api.models import Answer, Assessment

VALID = {
    "sector": "healthcare",
    "answers": {"mfa_email": True, "backups_offline": True, "endpoint_av": False},
}
ALL_YES = {"answers": {question_id: True for question_id in scoring.QUESTION_IDS}}


# --- Fixtures ----------------------------------------------------------------


@pytest.fixture
def engine() -> Iterator[Engine]:
    """An in-memory database with the tables created; dropped afterwards."""
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    yield test_engine
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    """A test client whose requests use the in-memory database."""

    def override_get_db() -> Iterator[Session]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def commits() -> Iterator[list[Session]]:
    """Record every session commit made while the test runs."""
    seen: list[Session] = []

    def record(session: Session) -> None:
        seen.append(session)

    event.listen(Session, "after_commit", record)
    yield seen
    event.remove(Session, "after_commit", record)


def row_counts(session_factory: sessionmaker[Session]) -> tuple[int, int]:
    """(assessments, answers) currently in the database."""
    with session_factory() as db:
        return (
            db.scalar(select(func.count()).select_from(Assessment)),
            db.scalar(select(func.count()).select_from(Answer)),
        )


# --- POST and GET ------------------------------------------------------------


def test_post_returns_201_with_score_in_range_and_gaps_sorted_by_weight(
    client: TestClient,
) -> None:
    response = client.post("/assessments", json=VALID)
    assert response.status_code == 201
    body = response.json()
    assert 0 <= body["score"] <= 100
    assert body["score"] == pytest.approx(scoring.score(VALID["answers"]))
    weights = [gap["weight"] for gap in body["gaps"]]
    assert weights, "a partial assessment should have gaps"
    assert weights == sorted(weights, reverse=True)


def test_all_yes_answers_score_100_with_no_gaps(client: TestClient) -> None:
    response = client.post("/assessments", json=ALL_YES)
    assert response.status_code == 201
    body = response.json()
    assert body["score"] == pytest.approx(100.0)
    assert body["gaps"] == []


def test_get_returns_the_same_data_as_post(client: TestClient) -> None:
    created = client.post("/assessments", json=VALID).json()
    response = client.get(f"/assessments/{created['id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_post_response_fields(client: TestClient) -> None:
    body = client.post("/assessments", json=VALID).json()
    assert body["sector"] == "healthcare"
    assert body["created_at"].endswith("Z")


# --- Errors ------------------------------------------------------------------


def test_unknown_assessment_id_returns_404(client: TestClient) -> None:
    response = client.get("/assessments/9999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Assessment 9999 not found"}


def test_non_integer_assessment_id_returns_422(client: TestClient) -> None:
    assert client.get("/assessments/abc").status_code == 422


def test_empty_answers_return_422(client: TestClient) -> None:
    assert client.post("/assessments", json={"answers": {}}).status_code == 422


def test_unknown_question_id_returns_422_listing_it(client: TestClient) -> None:
    response = client.post(
        "/assessments",
        json={"answers": {"mfa_email": True, "zzz": True, "typo_id": False}},
    )
    assert response.status_code == 422
    assert "Unknown question IDs: typo_id, zzz" in response.text


@pytest.mark.parametrize(
    "payload",
    [{"sector": "retail"}, {"answers": {"mfa_email": [1]}}],
    ids=["missing-answers", "non-bool-value"],
)
def test_other_invalid_payloads_return_422(client: TestClient, payload: dict) -> None:
    assert client.post("/assessments", json=payload).status_code == 422


# --- One commit per request, no partial saves --------------------------------


def test_valid_post_saves_assessment_and_answers_in_one_commit(
    client: TestClient,
    commits: list[Session],
    session_factory: sessionmaker[Session],
) -> None:
    client.post("/assessments", json=VALID)
    assert len(commits) == 1
    assert row_counts(session_factory) == (1, len(VALID["answers"]))


def test_rejected_post_saves_nothing(
    client: TestClient,
    commits: list[Session],
    session_factory: sessionmaker[Session],
) -> None:
    client.post("/assessments", json={"answers": {"mfa_email": True, "zzz": True}})
    assert commits == []
    assert row_counts(session_factory) == (0, 0)


def test_failure_during_request_saves_nothing(
    client: TestClient,
    commits: list[Session],
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken_score(answers: dict[str, bool]) -> float:
        raise RuntimeError("scoring failed")

    monkeypatch.setattr(scoring, "score", broken_score)
    with pytest.raises(RuntimeError):
        client.post("/assessments", json=VALID)
    assert commits == []
    assert row_counts(session_factory) == (0, 0)


# --- Gaps are recomputed, not stored -----------------------------------------


def test_gaps_are_not_stored_in_the_database(engine: Engine) -> None:
    columns = {
        column["name"]
        for table in ("assessments", "answers")
        for column in inspect(engine).get_columns(table)
    }
    assert not any("gap" in name for name in columns)


def test_get_recomputes_gaps_from_stored_answers(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    created = client.post("/assessments", json=VALID).json()
    seen: list[dict[str, bool]] = []

    def fake_gaps(answers: dict[str, bool]) -> list[dict]:
        seen.append(answers)
        return []

    monkeypatch.setattr(scoring, "gaps", fake_gaps)
    body = client.get(f"/assessments/{created['id']}").json()
    assert body["gaps"] == []
    assert seen == [VALID["answers"]]


def test_gap_weights_match_priority_table(client: TestClient) -> None:
    gaps = client.post("/assessments", json=VALID).json()["gaps"]
    priority = core.load_priority()
    for gap in gaps:
        expected = priority.at[gap["subcategory"], "combined_score"]
        assert gap["weight"] == pytest.approx(expected)


# --- Data version ------------------------------------------------------------


def test_data_version_is_saved_and_returned(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    created = client.post("/assessments", json=VALID).json()
    assert created["data_version"] == scoring.DATA_VERSION
    with session_factory() as db:
        assert db.get(Assessment, created["id"]).data_version == scoring.DATA_VERSION


def test_data_version_has_expected_format() -> None:
    assert re.fullmatch(r"q[0-9a-f]{8}-p[0-9a-f]{8}", scoring.DATA_VERSION)


def test_stored_score_and_version_survive_a_data_refresh(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    created = client.post("/assessments", json=VALID).json()
    monkeypatch.setattr(scoring, "DATA_VERSION", "q00000000-p00000000")
    monkeypatch.setattr(scoring, "score", lambda answers: 0.0)
    body = client.get(f"/assessments/{created['id']}").json()
    assert body["score"] == created["score"]
    assert body["data_version"] == created["data_version"]


def test_file_digest_ignores_line_endings(tmp_path) -> None:
    lf = tmp_path / "lf.txt"
    crlf = tmp_path / "crlf.txt"
    lf.write_bytes(b"a\nb\n")
    crlf.write_bytes(b"a\r\nb\r\n")
    assert scoring.file_digest(lf) == scoring.file_digest(crlf)
