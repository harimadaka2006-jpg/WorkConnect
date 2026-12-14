
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.job import Job


class JobEmbedding(Base):

    __tablename__ = "job_embeddings"

    __table_args__ = (
        UniqueConstraint(
            "job_id",
            "model_name",
            "model_version",
            name="uq_job_embeddings_job_model_version",
        ),
        CheckConstraint(
            "embedding_dimension > 0",
            name="positive_dimension",
        ),
        CheckConstraint(
            "OCTET_LENGTH(embedding) = "
            "embedding_dimension * 4",
            name="valid_embedding_size",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    job_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
    )

    embedding: Mapped[bytes] = mapped_column(
        LargeBinary,
        nullable=False,
    )

    embedding_dimension: Mapped[int] = mapped_column(
        Integer,
        default=384,
        server_default="384",
        nullable=False,
    )

    model_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    model_version: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    job: Mapped[Job] = relationship(
        "Job",
        foreign_keys=[job_id],
    )

    def __repr__(self) -> str:
        return (
            f"JobEmbedding(id={self.id}, "
            f"job_id={self.job_id}, "
            f"dimension={self.embedding_dimension})"
        )
