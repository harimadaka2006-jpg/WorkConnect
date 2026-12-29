"""Search results and choices kept for improving the AI, with permission only."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class TrainingConsent(Base):
    """Every answer a person gave. The newest row is their current choice."""

    __tablename__ = "training_consents"

    __table_args__ = (
        Index("ix_training_consents_user", "user_id", "id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    allowed: Mapped[bool] = mapped_column(Boolean, nullable=False)

    # Which text the person agreed to, and in which language it was shown.

    notice_version: Mapped[str] = mapped_column(String(20), nullable=False)

    language: Mapped[str] = mapped_column(String(10), nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class JobSnapshot(Base):
    """A job's text as it was when shown, stored once per version."""

    __tablename__ = "job_snapshots"

    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)

    content: Mapped[dict] = mapped_column(JSON, nullable=False)


class ShownList(Base):
    """One list of jobs shown to one person: a search or the Home suggestions."""

    __tablename__ = "shown_lists"

    __table_args__ = (
        CheckConstraint(
            "kind IN ('search', 'voice_search', "
            "'recommendation', 'browse')",
            name="valid_shown_list_kind",
        ),
        Index("ix_shown_lists_user", "user_id", "id"),
        Index("ix_shown_lists_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    kind: Mapped[str] = mapped_column(String(20), nullable=False)

    query_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    normalized_query: Mapped[str | None] = mapped_column(Text, nullable=True)

    language: Mapped[str | None] = mapped_column(String(16), nullable=True)

    filters: Mapped[dict] = mapped_column(JSON, nullable=False)

    # Null for keyword browsing, which does not use the AI.

    model_version: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # How many jobs the shown ones were chosen from.

    candidates: Mapped[int] = mapped_column(Integer, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class ShownJob(Base):
    """One job in a shown list, and what the person did with it."""

    __tablename__ = "shown_jobs"

    __table_args__ = (
        Index("ix_shown_jobs_job_id", "job_id"),
        Index("ix_shown_jobs_content_hash", "content_hash"),
    )

    list_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("shown_lists.id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )

    # 1 is the top of the list.

    position: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=False,
    )

    job_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
    )

    content_hash: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("job_snapshots.content_hash"),
        nullable=False,
    )

    scores: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    opened_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    view_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)

    saved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    dismissed_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    applied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
