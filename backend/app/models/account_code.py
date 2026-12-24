from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class OneTimeCodeMixin:
    """Columns shared by the one-time codes. Only a code's hash is stored."""

    code_hash: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    code_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    failed_attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    # Limits on how often one account can be sent an email.

    last_emailed_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    email_window_started_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    emails_in_window: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )


class PasswordReset(OneTimeCodeMixin, Base):
    """One open "forgot password" request per account.

    The row is deleted once the password has been changed.
    """

    __tablename__ = "password_resets"

    __table_args__ = (
        Index(
            "ix_password_resets_requested_at",
            "requested_at",
        ),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )

    requested_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )


class EmailVerification(OneTimeCodeMixin, Base):
    """An email address that still has to be confirmed.

    The row is deleted once the address has been confirmed.
    """

    __tablename__ = "email_verifications"

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )

    # True for accounts created while the site can send email. Accounts from
    # before that may confirm their address, but are never blocked.
    required: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="0",
        nullable=False,
    )
