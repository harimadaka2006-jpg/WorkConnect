
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from app.schemas.job import JobPublicResponse
from app.schemas.training import ShownListId


ApplicationStatus = Literal[
    "pending",
    "shortlisted",
    "accepted",
    "rejected",
    "withdrawn",
]


# What the worker is told about the job they
# applied for. "unavailable" covers jobs that are
# being edited, reviewed or were taken down.

ApplicationJobState = Literal[
    "open",
    "filled",
    "closed",
    "cancelled",
    "expired",
    "unavailable",
]


EmployerApplicationStatus = Literal[
    "shortlisted",
    "accepted",
    "rejected",
]


class ApplicationRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )


class ApplicationCreateRequest(ApplicationRequest):

    cover_message: str | None = Field(
        default=None,
        max_length=2000,
    )

    # The shown list this job was chosen from, if it was saved.
    shown_list_id: ShownListId | None = None

    @field_validator("cover_message", mode="before")
    @classmethod
    def normalize_message(cls, value):

        if isinstance(value, str):
            return value.strip() or None

        return value


class ApplicationReviewRequest(ApplicationRequest):

    status: EmployerApplicationStatus

    employer_note: str | None = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("employer_note", mode="before")
    @classmethod
    def normalize_note(cls, value):

        if isinstance(value, str):
            return value.strip() or None

        return value


class ApplicationBase(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: int

    job_id: int

    applicant_id: int

    cover_message: str | None

    status: ApplicationStatus

    employer_note: str | None

    reviewed_at: datetime | None

    created_at: datetime

    updated_at: datetime


class ApplicationResponse(ApplicationBase):

    # The worker's view. The employer's number is
    # only set once the application is accepted.

    employer_phone: str | None

    # The job stays visible to its applicants after it
    # leaves the public listing. It is null only while
    # its content is not approved by moderation.

    job: JobPublicResponse | None

    job_state: ApplicationJobState


class ApplicationListResponse(BaseModel):

    items: list[ApplicationResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(ge=1, le=100)


class EmployerApplicationResponse(ApplicationBase):

    # Only returned to the employer who owns the job.

    applicant_name: str

    # Only set once the application is accepted.

    applicant_phone: str | None


class EmployerApplicationListResponse(BaseModel):

    items: list[EmployerApplicationResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(ge=1, le=100)


class RecruitmentSummaryResponse(BaseModel):

    job_id: int

    job_title: str

    job_status: str

    workers_required: int = Field(gt=0)

    total_applications: int = Field(ge=0)

    pending: int = Field(ge=0)

    shortlisted: int = Field(ge=0)

    accepted: int = Field(ge=0)

    rejected: int = Field(ge=0)

    withdrawn: int = Field(ge=0)

    remaining_positions: int = Field(ge=0)

    hiring_complete: bool
