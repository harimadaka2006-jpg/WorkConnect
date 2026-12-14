
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.job import Job


class IndexingTask(Base, TimestampMixin):

    __tablename__ = "indexing_tasks"

    __table_args__ = (
        CheckConstraint(
            "operation IN ('upsert', 'delete')",
            name="valid_operation",
        ),
        CheckConstraint(
            "status IN "
            "('pending', 'processing', "
            "'completed', 'failed', 'cancelled')",
            name="valid_status",
        ),
        CheckConstraint(
            "attempts >= 0",
            name="nonnegative_attempts",
        ),
        CheckConstraint(
            "max_attempts > 0",
            name="positive_max_attempts",
        ),
        CheckConstraint(
            "attempts <= max_attempts",
            name="attempt_limit",
        ),
        Index(
            "ix_indexing_tasks_status_available",
            "status",
            "available_at",
        ),
        Index(
            "ix_indexing_tasks_job_status",
            "job_id",
            "status",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    job_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("jobs.id", ondelete="RESTRICT"),
        nullable=False,
    )

    operation: Mapped[str] = mapped_column(
        String(20),
        default="upsert",
        server_default="upsert",
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        server_default="pending",
        nullable=False,
    )

    content_hash: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    max_attempts: Mapped[int] = mapped_column(
        Integer,
        default=3,
        server_default="3",
        nullable=False,
    )

    available_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False,
    )

    locked_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    locked_by: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    last_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    job: Mapped[Job] = relationship(
        "Job",
        foreign_keys=[job_id],
    )

    def __repr__(self) -> str:
        return (
            f"IndexingTask(id={self.id}, "
            f"job_id={self.job_id}, "
            f"status={self.status!r})"
        )
