"""Database engine, session factory, and lifecycle helpers."""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.base import Base

_connect_args = (
    {"check_same_thread": False}
    if settings.database_url.startswith("sqlite")
    else {}
)

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def init_db() -> None:
    """Create database tables if they do not exist, replacing legacy schema if needed."""
    import app.db.models  # noqa: F401

    inspector = inspect(engine)
    if inspector.has_table("reviews"):
        cols = {c["name"] for c in inspector.get_columns("reviews")}
        if "repository_url" not in cols:
            Base.metadata.drop_all(bind=engine)

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
