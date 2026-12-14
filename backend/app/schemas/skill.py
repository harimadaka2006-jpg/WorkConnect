
from datetime import datetime
from decimal import Decimal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


MAX_BIGINT = 9223372036854775807


# ========================================
# Common skill request
# ========================================

class SkillRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )


# ========================================
# Create skill
# ========================================

class SkillCreateRequest(SkillRequest):

    name: str = Field(
        min_length=2,
        max_length=150,
    )

    category: str = Field(
        min_length=1,
        max_length=100,
    )

    @field_validator(
        "name",
        "category",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value):

        if isinstance(value, str):
            return " ".join(value.split())

        return value


# ========================================
# Update skill
# ========================================

class SkillUpdateRequest(SkillRequest):

    name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    category: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    @field_validator(
        "name",
        "category",
        mode="before",
    )
    @classmethod
    def normalize_text(cls, value):

        if value is None:

            raise ValueError(
                "Skill name and category cannot be null"
            )

        if isinstance(value, str):
            return " ".join(value.split())

        return value


# ========================================
# Skill response
# ========================================

class SkillResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: int

    name: str

    category: str

    created_at: datetime

    updated_at: datetime


# ========================================
# Add skill to user profile
# ========================================

class UserSkillCreateRequest(SkillRequest):

    skill_id: int = Field(
        gt=0,
        le=MAX_BIGINT,
    )

    experience_years: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        le=80,
        max_digits=5,
        decimal_places=2,
    )


# ========================================
# Update user's skill experience
# ========================================

class UserSkillUpdateRequest(SkillRequest):

    experience_years: Decimal = Field(
        ge=0,
        le=80,
        max_digits=5,
        decimal_places=2,
    )


# ========================================
# User skill response
# ========================================

class UserSkillResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    user_id: int

    skill_id: int

    experience_years: Decimal

    skill: SkillResponse

    created_at: datetime

    updated_at: datetime


# ========================================
# Paginated skill catalogue response
# ========================================

class SkillListResponse(BaseModel):

    items: list[SkillResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(
        ge=1,
        le=100,
    )
