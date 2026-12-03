"""Tests that the Alembic migrations match the ORM models and reverse cleanly."""

from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

import api.database
from api.database import Base

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


@pytest.fixture
def migration_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Point alembic/env.py at an empty SQLite file of its own."""
    url = f"sqlite:///{(tmp_path / 'migrations.db').as_posix()}"
    # env.py reads api.database.DATABASE_URL each time a command runs.
    monkeypatch.setattr(api.database, "DATABASE_URL", url)
    return url


def alembic_config() -> Config:
    return Config(str(ALEMBIC_INI))


def table_names(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_upgrade_creates_tables_and_index(migration_db: str) -> None:
    command.upgrade(alembic_config(), "head")
    engine = create_engine(migration_db)
    try:
        inspector = inspect(engine)
        assert {"assessments", "answers"} <= set(inspector.get_table_names())
        indexes = {
            ix["name"]: ix["column_names"] for ix in inspector.get_indexes("answers")
        }
        assert indexes["ix_answers_assessment_id"] == ["assessment_id"]
    finally:
        engine.dispose()


def test_migrated_schema_matches_models(migration_db: str) -> None:
    """Fails if a model changed without a matching migration."""
    command.upgrade(alembic_config(), "head")
    engine = create_engine(migration_db)
    try:
        with engine.connect() as connection:
            diff = compare_metadata(
                MigrationContext.configure(connection), Base.metadata
            )
    finally:
        engine.dispose()
    assert diff == []


def test_downgrade_removes_everything_and_upgrade_restores_it(
    migration_db: str,
) -> None:
    config = alembic_config()
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    assert table_names(migration_db) == {"alembic_version"}
    command.upgrade(config, "head")
    assert {"assessments", "answers"} <= table_names(migration_db)
