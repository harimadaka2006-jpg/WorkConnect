
from __future__ import annotations

import hashlib
import secrets

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import jwt

from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from app.core.config import settings


# ----------------------------------------
# Password hashing configuration
# ----------------------------------------

password_hasher = PasswordHash.recommended()


# ----------------------------------------
# Custom security exceptions
# ----------------------------------------

class PasswordValidationError(ValueError):
    pass


class AccessTokenError(ValueError):
    pass


# ----------------------------------------
# UTC datetime utility
# ----------------------------------------

def utc_now() -> datetime:
    return datetime.now(timezone.utc)


# ----------------------------------------
# Password validation
# ----------------------------------------

def validate_password(password: str) -> None:

    if len(password) < settings.PASSWORD_MIN_LENGTH:

        raise PasswordValidationError(
            f"Password must contain at least "
            f"{settings.PASSWORD_MIN_LENGTH} characters"
        )

    if len(password) > settings.PASSWORD_MAX_LENGTH:

        raise PasswordValidationError(
            f"Password cannot exceed "
            f"{settings.PASSWORD_MAX_LENGTH} characters"
        )

    if not password.strip():

        raise PasswordValidationError(
            "Password cannot contain only whitespace"
        )


# ----------------------------------------
# Password hashing
# ----------------------------------------

def hash_password(password: str) -> str:

    validate_password(password)

    return password_hasher.hash(password)


# ----------------------------------------
# Password verification
# ----------------------------------------

def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:

    if not plain_password or not hashed_password:
        return False

    if len(plain_password) > settings.PASSWORD_MAX_LENGTH:
        return False

    try:

        return password_hasher.verify(
            plain_password,
            hashed_password,
        )

    except (UnknownHashError, ValueError):

        return False


# ----------------------------------------
# JWT access token generation
# ----------------------------------------

def create_access_token(user_id: int) -> str:

    if user_id <= 0:
        raise ValueError("Invalid user ID")

    now = utc_now()

    expires_at = now + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": now,
        "nbf": now,
        "exp": expires_at,
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "jti": str(uuid4()),
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


# ----------------------------------------
# JWT access token validation
# ----------------------------------------

def decode_access_token(
    token: str,
) -> dict[str, Any]:

    try:

        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={
                "require": [
                    "sub",
                    "type",
                    "iat",
                    "nbf",
                    "exp",
                    "iss",
                    "aud",
                    "jti",
                ]
            },
        )

    except InvalidTokenError as exc:

        raise AccessTokenError(
            "Invalid or expired access token"
        ) from exc

    if payload.get("type") != "access":

        raise AccessTokenError(
            "Invalid token type"
        )

    subject = payload.get("sub")

    if (
        not isinstance(subject, str)
        or not subject.isascii()
        or not subject.isdecimal()
        or len(subject) > 19
    ):

        raise AccessTokenError(
            "Invalid token subject"
        )

    user_id = int(subject)

    if not 0 < user_id <= 9223372036854775807:

        raise AccessTokenError(
            "Invalid user ID"
        )

    return payload


# ----------------------------------------
# Extract authenticated user ID
# ----------------------------------------

def get_token_user_id(token: str) -> int:

    payload = decode_access_token(token)

    return int(payload["sub"])


# ----------------------------------------
# Secure refresh token generation
# ----------------------------------------

def generate_refresh_token() -> str:

    return secrets.token_urlsafe(64)


# ----------------------------------------
# Refresh token hashing
# ----------------------------------------

def hash_refresh_token(token: str) -> str:

    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


# ----------------------------------------
# Refresh token expiration
# ----------------------------------------

def get_refresh_token_expiry() -> datetime:

    expires_at = utc_now() + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )

    # MySQL DateTime columns store naive UTC values.
    return expires_at.replace(tzinfo=None)


# ----------------------------------------
# Refresh token family identification
# ----------------------------------------

def generate_token_family_id() -> str:

    return str(uuid4())
