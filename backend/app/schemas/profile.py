
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


# ========================================
# Supported languages
# ========================================

SupportedLanguage = Literal[
    "en",
    "te",
    "hi",
]


# ========================================
# Profile update request
# ========================================

class ProfileUpdateRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )

    bio: str | None = Field(
        default=None,
        max_length=2000,
    )

    location: str | None = Field(
        default=None,
        max_length=255,
    )

    city: str | None = Field(
        default=None,
        max_length=100,
    )

    state: str | None = Field(
        default=None,
        max_length=100,
    )

    country: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
    )

    latitude: Decimal | None = Field(
        default=None,
        ge=-90,
        le=90,
        max_digits=9,
        decimal_places=6,
    )

    longitude: Decimal | None = Field(
        default=None,
        ge=-180,
        le=180,
        max_digits=9,
        decimal_places=6,
    )

    preferred_language: SupportedLanguage | None = None

    experience_years: Decimal | None = Field(
        default=None,
        ge=0,
        le=80,
        max_digits=5,
        decimal_places=2,
    )

    is_available_for_work: bool | None = None

    profile_image_url: str | None = Field(
        default=None,
        max_length=500,
    )

    # ----------------------------------------
    # Normalize optional text fields
    # ----------------------------------------

    @field_validator(
        "bio",
        "location",
        "city",
        "state",
        mode="before",
    )
    @classmethod
    def normalize_optional_text(
        cls,
        value,
    ):

        if isinstance(value, str):

            value = value.strip()

            return value or None

        return value

    # ----------------------------------------
    # Normalize country
    # ----------------------------------------

    @field_validator("country", mode="before")
    @classmethod
    def normalize_country(cls, value):

        if isinstance(value, str):

            return " ".join(value.split())

        return value

    # ----------------------------------------
    # Normalize language
    # ----------------------------------------

    @field_validator(
        "preferred_language",
        mode="before",
    )
    @classmethod
    def normalize_language(cls, value):

        if isinstance(value, str):

            return value.strip().lower()

        return value

    # ----------------------------------------
    # Validate profile image URL
    # ----------------------------------------

    @field_validator("profile_image_url")
    @classmethod
    def validate_image_url(cls, value):

        if value is None:
            return None

        from pydantic import HttpUrl, TypeAdapter

        value = value.strip()

        if not value:
            return None

        parsed = TypeAdapter(
            HttpUrl
        ).validate_python(value)

        if parsed.username or parsed.password:

            raise ValueError(
                "Image URL cannot contain credentials"
            )

        return value

    # ----------------------------------------
    # Validate partial updates
    # ----------------------------------------

    @model_validator(mode="after")
    def validate_profile_update(self):

        provided = self.model_fields_set

        non_nullable_fields = {
            "country",
            "preferred_language",
            "experience_years",
            "is_available_for_work",
        }

        for field_name in non_nullable_fields:

            if (
                field_name in provided
                and getattr(self, field_name) is None
            ):

                raise ValueError(
                    f"{field_name} cannot be null"
                )

        latitude_provided = (
            "latitude" in provided
        )

        longitude_provided = (
            "longitude" in provided
        )

        if latitude_provided != longitude_provided:

            raise ValueError(
                "Latitude and longitude "
                "must be updated together"
            )

        if latitude_provided:

            if (
                (self.latitude is None)
                != (self.longitude is None)
            ):

                raise ValueError(
                    "Latitude and longitude must "
                    "both contain values or both be null"
                )

        return self


# ========================================
# Profile response
# ========================================

class ProfileResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: int

    user_id: int

    bio: str | None

    location: str | None

    city: str | None

    state: str | None

    country: str

    latitude: Decimal | None

    longitude: Decimal | None

    preferred_language: str

    experience_years: Decimal

    is_available_for_work: bool

    profile_image_url: str | None

    created_at: datetime

    updated_at: datetime


# ========================================
# Profile completeness response
# ========================================

class ProfileCompletenessResponse(BaseModel):

    completeness_percentage: int = Field(
        ge=0,
        le=100,
    )

    completed_fields: list[str]

    missing_fields: list[str]

    is_complete: bool
