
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
    JSON,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.job import Job


class Interaction(Base):

    __tablename__ = "interactions"

    __table_args__ = (
        CheckConstraint(
            "interaction_type IN "
            "('view', 'click', 'save', 'unsave', "
            "'apply', 'withdraw', 'search', "
            "'voice_search', 'dismiss')",
            name="valid_interaction_type",
        ),
        CheckConstraint(
            "duration_seconds >= 0",
            name="valid_duration",
        ),
        Index(
            "ix_interactions_user_time",
            "user_id",
            "created_at",
        ),
        Index(
            "ix_interactions_job_type",
            "job_id",
            "interaction_type",
        ),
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

    job_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
    )

    interaction_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    search_query: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    source: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    duration_seconds: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    event_metadata: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped[User] = relationship(
        "User",
        foreign_keys=[user_id],
    )

    job: Mapped[Job | None] = relationship(
        "Job",
        foreign_keys=[job_id],
    )

    def __repr__(self) -> str:
        return (
            f"Interaction(id={self.id}, "
            f"type={self.interaction_type!r})"
        )
