"""Eight-digit one-time codes for password reset and email verification."""
from __future__ import annotations

import secrets

from datetime import datetime, timedelta

from app.core.security import (
    hash_password,
    utc_now,
    verify_password,
)

from app.models.account_code import OneTimeCodeMixin


CODE_DIGITS = 8
MAX_FAILED_ATTEMPTS = 5

EMAIL_CODE_LIFETIME = timedelta(minutes=30)

EMAIL_COOLDOWN = timedelta(seconds=60)
EMAIL_WINDOW = timedelta(hours=24)
MAX_EMAILS_PER_WINDOW = 8

# Checked when there is no usable code, so every failure costs the same.
DUMMY_CODE_HASH = hash_password(secrets.token_urlsafe(24))


def now() -> datetime:

    # MySQL DateTime columns store naive UTC values without microseconds.
    return utc_now().replace(tzinfo=None, microsecond=0)


def issue_code(row: OneTimeCodeMixin, lifetime: timedelta) -> str:
    """Give the row a new code, replacing any earlier one."""

    code = "".join(
        secrets.choice("0123456789")
        for _ in range(CODE_DIGITS)
    )

    row.code_hash = hash_password(code)
    row.code_expires_at = now() + lifetime
    row.failed_attempts = 0

    return code


def issue_email_code(row: OneTimeCodeMixin) -> str | None:
    """Return a new code to email, or None while the account must wait."""

    current = now()

    if (
        row.last_emailed_at is not None
        and row.last_emailed_at > current - EMAIL_COOLDOWN
    ):
        return None

    if (
        row.email_window_started_at is None
        or row.email_window_started_at <= current - EMAIL_WINDOW
    ):
        row.email_window_started_at = current
        row.emails_in_window = 0

    if row.emails_in_window >= MAX_EMAILS_PER_WINDOW:
        return None

    row.emails_in_window += 1
    row.last_emailed_at = current

    return issue_code(row, EMAIL_CODE_LIFETIME)


def check_code(row: OneTimeCodeMixin | None, code: str) -> bool:
    """Check a code and count a wrong one. The caller must commit either way."""

    usable = (
        row is not None
        and row.code_hash is not None
        and row.code_expires_at is not None
        and row.code_expires_at > now()
    )

    matches = verify_password(
        code,
        row.code_hash if usable else DUMMY_CODE_HASH,
    )

    if usable and not matches:

        row.failed_attempts += 1

        if row.failed_attempts >= MAX_FAILED_ATTEMPTS:
            row.code_hash = None
            row.code_expires_at = None

    return usable and matches
