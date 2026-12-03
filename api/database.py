"""
Database setup for the SME Check API (SQLAlchemy 2.0).

The connection string comes from the DATABASE_URL environment variable and
defaults to a local SQLite file. `*.db` is gitignored, so the default file is
never committed.
"""

import os
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DEFAULT_DATABASE_URL = "sqlite:///./sme_check.db"
DATABASE_URL = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)

# SQLite connections refuse use from another thread by default, but FastAPI
# may run a request's dependency and handler on different threads.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Declarative base for all API models."""


def get_db() -> Iterator[Session]:
    """FastAPI dependency: yield a database session and always close it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
