
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.training import ShownListId


# ========================================
# Supported values
# ========================================

WageType = Literal[
    "hourly",
    "daily",
    "monthly",
]

JobStatus = Literal[
    "draft",
    "open",
    "closed",
    "cancelled",
    "filled",
]

ModerationStatus = Literal[
    "pending",
    "approved",
    "flagged",
    "rejected",
]

JobLanguage = Literal[
    "en",
    "te",
    "hi",
]

Currency = Literal["INR"]


# ========================================
# Reusable constrained types
# ========================================

JobId = Annotated[
    int,
    Field(
        gt=0,
        le=9223372036854775807,
    ),
]

JobTitle = Annotated[
    str,
    Field(min_length=5, max_length=255),
]

JobDescription = Annotated[
    str,
    Field(min_length=10, max_length=5000),
]

JobCategory = Annotated[
    str,
    Field(min_length=1, max_length=100),
]

JobSubcategory = Annotated[
    str,
    Field(min_length=1, max_length=150),
]

WageAmount = Annotated[
    Decimal,
    Field(
        gt=0,
        max_digits=12,
        decimal_places=2,
        allow_inf_nan=False,
    ),
]

WorkersRequired = Annotated[
    int,
    Field(
        ge=1,
        le=10000,
        strict=True,
    ),
]

ExperienceRequired = Annotated[
    Decimal,
    Field(
        ge=0,
        le=80,
        max_digits=5,
        decimal_places=2,
        allow_inf_nan=False,
    ),
]

RequiredSkills = Annotated[
    str,
    Field(max_length=2000),
]

JobLocation = Annotated[
    str,
    Field(min_length=2, max_length=255),
]

CityOrState = Annotated[
    str,
    Field(min_length=1, max_length=100),
]

Country = Annotated[
    str,
    Field(min_length=2, max_length=100),
]

Latitude = Annotated[
    Decimal,
    Field(
        ge=-90,
        le=90,
        max_digits=9,
        decimal_places=6,
        allow_inf_nan=False,
    ),
]

Longitude = Annotated[
    Decimal,
    Field(
        ge=-180,
        le=180,
        max_digits=9,
        decimal_places=6,
        allow_inf_nan=False,
    ),
]


# ========================================
# Normalization helpers
# ========================================

def normalize_text(value):

    if isinstance(value, str):
        return " ".join(value.split())

    return value


def normalize_optional_text(value):

    value = normalize_text(value)

    if isinstance(value, str):
        return value or None

    return value


def normalize_description(value):

    if isinstance(value, str):
        return value.strip()

    return value


def validate_future_datetime(
    value: datetime | None,
) -> datetime | None:

    if value is None:
        return None

    normalized = value.astimezone(
        timezone.utc
    )

    if normalized <= datetime.now(
        timezone.utc
    ):

        raise ValueError(
            "Expiration must be in the future"
        )

    return normalized


# ========================================
# Base request schema
# ========================================

class JobRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )


# ========================================
# Shared job field validation
# ========================================

class JobContentRequest(JobRequest):

    @field_validator(
        "title",
        "location",
        "country",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def normalize_required_fields(
        cls,
        value,
    ):

        return normalize_text(value)

    @field_validator(
        "category",
        "subcategory",
        "required_skills",
        "city",
        "state",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def normalize_optional_fields(
        cls,
        value,
    ):

        return normalize_optional_text(
            value
        )

    @field_validator(
        "description",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def normalize_job_description(
        cls,
        value,
    ):

        return normalize_description(
            value
        )

    @field_validator(
        "wage_type",
        "language",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def normalize_lowercase_fields(
        cls,
        value,
    ):

        if isinstance(value, str):
            return value.strip().lower()

        return value

    @field_validator(
        "currency",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def normalize_currency(
        cls,
        value,
    ):

        if isinstance(value, str):
            return value.strip().upper()

        return value

    @field_validator(
        "wage_amount",
        "experience_required",
        "latitude",
        "longitude",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def reject_boolean_numbers(
        cls,
        value,
    ):

        if isinstance(value, bool):

            raise ValueError(
                "Boolean values are not valid numbers"
            )

        return value

    @field_validator(
        "expires_at",
        check_fields=False,
    )
    @classmethod
    def validate_expiration(
        cls,
        value,
    ):

        return validate_future_datetime(
            value
        )

    @model_validator(mode="after")
    def validate_coordinate_pair(self):

        fields = self.model_fields_set

        has_latitude = "latitude" in fields

        has_longitude = "longitude" in fields

        if has_latitude != has_longitude:

            raise ValueError(
                "Latitude and longitude "
                "must be supplied together"
            )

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
# Create job request
# ========================================

class JobCreateRequest(JobContentRequest):

    title: JobTitle

    description: JobDescription

    category: JobCategory | None = None

    subcategory: JobSubcategory | None = None

    wage_amount: WageAmount

    wage_type: WageType

    currency: Currency = "INR"

    workers_required: WorkersRequired = 1

    experience_required: ExperienceRequired = (
        Decimal("0.00")
    )

    required_skills: RequiredSkills | None = None

    location: JobLocation

    city: CityOrState | None = None

    state: CityOrState | None = None

    country: Country = "India"

    latitude: Latitude | None = None

    longitude: Longitude | None = None

    language: JobLanguage = "en"

    expires_at: AwareDatetime | None = None


# ========================================
# Update job request
# ========================================

class JobUpdateRequest(JobContentRequest):

    title: JobTitle | None = None

    description: JobDescription | None = None

    category: JobCategory | None = None

    subcategory: JobSubcategory | None = None

    wage_amount: WageAmount | None = None

    wage_type: WageType | None = None

    currency: Currency | None = None

    workers_required: WorkersRequired | None = None

    experience_required: ExperienceRequired | None = None

    required_skills: RequiredSkills | None = None

    location: JobLocation | None = None

    city: CityOrState | None = None

    state: CityOrState | None = None

    country: Country | None = None

    latitude: Latitude | None = None

    longitude: Longitude | None = None

    language: JobLanguage | None = None

    expires_at: AwareDatetime | None = None

    @field_validator(
        "title",
        "description",
        "wage_amount",
        "wage_type",
        "currency",
        "workers_required",
        "experience_required",
        "location",
        "country",
        "language",
        mode="before",
    )
    @classmethod
    def reject_explicit_null(
        cls,
        value,
    ):

        if value is None:

            raise ValueError(
                "This field cannot be null"
            )

        return value


# ========================================
# Public job response
# ========================================

class JobPublicResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: int

    employer_id: int

    title: str

    description: str

    category: str | None

    subcategory: str | None

    wage_amount: Decimal

    wage_type: WageType

    currency: str

    workers_required: int

    experience_required: Decimal

    required_skills: str | None

    location: str

    city: str | None

    state: str | None

    country: str

    latitude: Decimal | None

    longitude: Decimal | None

    language: str

    status: JobStatus

    published_at: datetime | None

    expires_at: datetime | None

    created_at: datetime

    updated_at: datetime


# ========================================
# Authorized job management response
# ========================================

class JobResponse(JobPublicResponse):

    moderation_status: ModerationStatus

    risk_score: Decimal | None

    risk_reason: str | None

    moderation_reason: str | None = None

    content_hash: str | None = None

# ========================================
# Paginated responses
# ========================================

class JobListResponse(BaseModel):

    items: list[JobPublicResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(
        ge=1,
        le=100,
    )

    # Set only when this list was saved with the person's permission.
    shown_list_id: ShownListId | None = None


class EmployerJobListResponse(BaseModel):

    items: list[JobResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(
        ge=1,
        le=100,
    )


# ========================================
# Job search and filtering
# ========================================

class JobSearchRequest(JobRequest):

    search: Annotated[
        str,
        Field(max_length=255),
    ] | None = None

    category: JobCategory | None = None

    subcategory: JobSubcategory | None = None

    city: CityOrState | None = None

    state: CityOrState | None = None

    wage_type: WageType | None = None

    min_wage: Annotated[
        Decimal,
        Field(
            ge=0,
            max_digits=12,
            decimal_places=2,
            allow_inf_nan=False,
        ),
    ] | None = None

    max_wage: WageAmount | None = None

    max_experience_required: (
        ExperienceRequired | None
    ) = None

    language: JobLanguage | None = None

    sort_by: Literal[
        "newest",
        "oldest",
        "wage_high",
        "wage_low",
    ] = "newest"

    page: int = Field(
        default=1,
        ge=1,
        le=1000000,
    )

    page_size: int = Field(
        default=20,
        ge=1,
        le=100,
    )

    @field_validator(
        "search",
        "category",
        "subcategory",
        "city",
        "state",
        mode="before",
    )
    @classmethod
    def normalize_filters(
        cls,
        value,
    ):

        return normalize_optional_text(
            value
        )

    @field_validator(
        "wage_type",
        "language",
        "sort_by",
        mode="before",
    )
    @classmethod
    def normalize_filter_choices(
        cls,
        value,
    ):

        if isinstance(value, str):
            return value.strip().lower()

        return value

    @field_validator(
        "min_wage",
        "max_wage",
        "max_experience_required",
        mode="before",
    )
    @classmethod
    def reject_boolean_filters(
        cls,
        value,
    ):

        if isinstance(value, bool):

            raise ValueError(
                "Boolean values are not valid numbers"
            )

        return value

    @model_validator(mode="after")
    def validate_wage_filters(self):

        if (
            self.min_wage is not None
            and self.max_wage is not None
            and self.min_wage > self.max_wage
        ):

            raise ValueError(
                "Minimum wage cannot exceed maximum wage"
            )

        # Hourly, daily and monthly wages
        # cannot be directly compared.

        has_wage_filter = (
            self.min_wage is not None
            or self.max_wage is not None
        )

        has_wage_sort = self.sort_by in {
            "wage_high",
            "wage_low",
        }

        if (
            has_wage_filter or has_wage_sort
        ) and self.wage_type is None:

            raise ValueError(
                "Wage type is required for "
                "wage filtering or sorting"
            )

        return self


# ========================================
# Request job publication
# ========================================

class JobPublishRequest(JobRequest):

    expires_at: AwareDatetime | None = None

    @field_validator("expires_at")
    @classmethod
    def validate_expiration(
        cls,
        value,
    ):

        return validate_future_datetime(
            value
        )


# ========================================
# Request lifecycle transition
# ========================================

class JobStatusUpdateRequest(JobRequest):

    status: Literal[
        "closed",
        "cancelled",
        "filled",
    ]


# ========================================
# Administrator moderation request
# ========================================

class JobModerationRequest(JobRequest):

    moderation_status: Literal[
        "approved",
        "flagged",
        "rejected",
    ]

    reason: Annotated[
        str,
        Field(max_length=2000),
    ] | None = None

    expected_content_hash: Annotated[
        str,
        Field(pattern=r"^[a-f0-9]{64}$"),
    ] | None = None

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value):

        return normalize_optional_text(value)

    @model_validator(mode="after")
    def require_moderation_reason(self):

        if (
            self.moderation_status in {
                "flagged",
                "rejected",
            }
            and self.reason is None
        ):

            raise ValueError(
                "A reason is required for "
                "flagging or rejecting a job"
            )

        return self

class JobScreeningResult(JobRequest):

    expected_content_hash: Annotated[
        str,
        Field(pattern=r"^[a-f0-9]{64}$"),
    ]

    risk_score: Annotated[
        Decimal,
        Field(
            ge=0,
            le=1,
            max_digits=6,
            decimal_places=5,
            allow_inf_nan=False,
        ),
    ]

    risk_reason: Annotated[
        str,
        Field(min_length=1, max_length=2000),
    ]

    flagged: bool = Field(strict=True)

    @field_validator("risk_reason", mode="before")
    @classmethod
    def normalize_risk_reason(cls, value):

        return normalize_text(value)

    @field_validator("risk_score", mode="before")
    @classmethod
    def reject_boolean_score(cls, value):

        if isinstance(value, bool):
            raise ValueError("Invalid risk score")

        return value