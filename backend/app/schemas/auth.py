
from __future__ import annotations

import re

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)

from app.core.config import settings
from app.core.security import validate_password
from app.schemas.phone import normalize_indian_mobile
from app.schemas.user import UserResponse


# ----------------------------------------
# Common request configuration
# ----------------------------------------

class AuthRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )


# ----------------------------------------
# User registration
# ----------------------------------------

class RegisterRequest(AuthRequest):

    full_name: str = Field(
        min_length=2,
        max_length=100,
    )

    email: EmailStr = Field(
        max_length=255,
    )

    phone: str | None = Field(
        default=None,
        max_length=20,
    )

    password: SecretStr

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_full_name(cls, value):

        if isinstance(value, str):
            return " ".join(value.split())

        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):

        if isinstance(value, str):
            return value.strip().lower()

        return value

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value):

        return normalize_indian_mobile(value)

    @field_validator("password")
    @classmethod
    def validate_registration_password(
        cls,
        value: SecretStr,
    ) -> SecretStr:

        validate_password(
            value.get_secret_value()
        )

        return value


# ----------------------------------------
# User login
# ----------------------------------------

class LoginRequest(AuthRequest):

    email: EmailStr = Field(
        max_length=255,
    )

    password: SecretStr

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):

        if isinstance(value, str):
            return value.strip().lower()

        return value

    @field_validator("password")
    @classmethod
    def validate_login_password(
        cls,
        value: SecretStr,
    ) -> SecretStr:

        password = value.get_secret_value()

        if not password:
            raise ValueError(
                "Password cannot be empty"
            )

        if len(password) > settings.PASSWORD_MAX_LENGTH:
            raise ValueError(
                "Password exceeds maximum length"
            )

        return value


# ----------------------------------------
# Refresh token request
# ----------------------------------------

class RefreshTokenRequest(AuthRequest):

    refresh_token: SecretStr

    @field_validator("refresh_token")
    @classmethod
    def validate_token(
        cls,
        value: SecretStr,
    ) -> SecretStr:

        token = value.get_secret_value()

        if not re.fullmatch(
            r"[A-Za-z0-9_-]{86}",
            token,
        ):
            raise ValueError(
                "Invalid refresh token format"
            )

        return value


# ----------------------------------------
# Logout request
# ----------------------------------------

class LogoutRequest(RefreshTokenRequest):

    pass


# ----------------------------------------
# Token response
# ----------------------------------------

class TokenResponse(BaseModel):

    access_token: str

    refresh_token: str

    token_type: Literal["bearer"] = "bearer"

    expires_in: int = Field(gt=0)


# ----------------------------------------
# Authentication response
# ----------------------------------------

class AuthResponse(TokenResponse):

    user: UserResponse


# ----------------------------------------
# General message response
# ----------------------------------------

class MessageResponse(BaseModel):

    message: str
