
import re

from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)


# ========================================
# User response
# ========================================

class UserResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: int

    full_name: str

    email: EmailStr

    phone: str | None = None

    is_active: bool

    is_admin: bool

    is_email_verified: bool

    created_at: datetime

    updated_at: datetime


# ========================================
# Account update request
# ========================================

class UserUpdateRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )

    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
    )

    phone: str | None = Field(
        default=None,
        max_length=20,
    )

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_full_name(cls, value):

        if value is None:

            raise ValueError(
                "Full name cannot be null"
            )

        if isinstance(value, str):

            return " ".join(value.split())

        return value

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value):

        if value is None:
            return None

        if not isinstance(value, str):
            return value

        value = value.strip()

        if not value:
            return None

        value = re.sub(
            r"[\s()-]",
            "",
            value,
        )

        if re.fullmatch(
            r"[6-9][0-9]{9}",
            value,
        ):

            value = "+91" + value

        elif re.fullmatch(
            r"91[6-9][0-9]{9}",
            value,
        ):

            value = "+" + value

        if not re.fullmatch(
            r"\+[1-9][0-9]{7,14}",
            value,
        ):

            raise ValueError(
                "Invalid phone number format"
            )

        return value

