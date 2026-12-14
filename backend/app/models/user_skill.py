
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Numeric,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin


if TYPE_CHECKING:
    from app.models.user import User
    from app.models.skill import Skill


class UserSkill(Base, TimestampMixin):

    __tablename__ = "user_skills"

    __table_args__ = (
        CheckConstraint(
            "experience_years >= 0",
            name="experience_nonnegative",
        ),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    skill_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("skills.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )

    experience_years: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        default=0,
        server_default="0.00",
        nullable=False,
    )

    user: Mapped[User] = relationship(
        "User",
        back_populates="skills",
    )

    skill: Mapped[Skill] = relationship(
        "Skill",
        back_populates="users",
    )

    def __repr__(self) -> str:
        return (
            f"UserSkill(user_id={self.user_id}, "
            f"skill_id={self.skill_id})"
        )
