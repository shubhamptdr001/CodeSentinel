"""SQLAlchemy ORM model for persisted code reviews.

Kept strictly separate from Pydantic API schemas.
Never stores API keys or credentials.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ReviewRecord(Base):
    """Persisted code review record in SQLite."""

    __tablename__ = "reviews"

    review_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    language: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    detection_status: Mapped[str] = mapped_column(String(32), nullable=False)
    detection_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    source_code: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    statistics_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    findings_json: Mapped[list] = mapped_column(JSON, nullable=False)
    analyzer_status_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        index=True,
    )
