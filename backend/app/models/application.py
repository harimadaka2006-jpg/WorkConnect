
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.job import Job


class Application(Base, TimestampMixin):

    __tablename__ = "applications"

    __table_args__ = (
        UniqueConstraint(
            "job_id",
            "applicant_id",
            name="uq_applications_job_applicant",
        ),
        CheckConstraint(
            "status IN "
            "('pending', 'shortlisted', 'accepted', "
            "'rejected', 'withdrawn')",
            name="valid_status",
        ),
        Index(
            "ix_applications_job_status",
            "job_id",
            "status",
        ),
        Index(
            "ix_applications_applicant_status",
            "applicant_id",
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

    applicant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    cover_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        server_default="pending",
        nullable=False,
    )

    employer_note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    job: Mapped[Job] = relationship(
        "Job",
        foreign_keys=[job_id],
    )

    applicant: Mapped[User] = relationship(
        "User",
        foreign_keys=[applicant_id],
    )

    def __repr__(self) -> str:
        return (
            f"Application(id={self.id}, "
            f"job_id={self.job_id}, "
            f"status={self.status!r})"
        )
